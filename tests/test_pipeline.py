import tempfile
import unittest
import json
import sqlite3
from pathlib import Path

from openpyxl import Workbook

from mexico_product_imaging.pipeline import (
    Database,
    MatchedTask,
    ProductRecord,
    classify_category,
    deduplicate_records,
    apply_image_observation,
    make_plan,
    normalize_date_name,
    prepare_codex_jobs,
    get_job_context,
    read_product_records,
    register_output,
    return_batch_to_review,
    review_output,
    rule_metadata_is_current,
    run_batch,
    sync_rule_catalog,
    validate_output_image,
    write_plan_files,
)


class PipelineTests(unittest.TestCase):
    def test_normalize_date_name(self) -> None:
        self.assertEqual(normalize_date_name("2026-11-8"), "2026-11-08")
        self.assertEqual(normalize_date_name("2026.1.2"), "2026-01-02")

    def test_read_product_records_ignores_invalid_sheet(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            temp_dir = Path(directory)
            workbook = Workbook()
            valid = workbook.active
            valid.title = "商品"
            valid.append(["商品编码", "商品SKU", "商品名称"])
            valid.append(["A1", "SKU-1", "测试商品"])
            invalid = workbook.create_sheet("说明")
            invalid.append(["说明"])
            path = temp_dir / "任意文件名.xlsx"
            workbook.save(path)

            records, warnings = read_product_records(temp_dir)

            self.assertEqual(warnings, [])
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0].sku, "SKU-1")

    def test_duplicate_conflict_is_blocked(self) -> None:
        root = Path("C:/test")
        first = ProductRecord(
            "SKU-1", "商品A", {"商品SKU": "SKU-1", "商品名称": "商品A"}, root / "a.xlsx", "A", 2
        )
        second = ProductRecord(
            "SKU-1", "商品B", {"商品SKU": "SKU-1", "商品名称": "商品B"}, root / "b.xlsx", "B", 2
        )

        records, conflicts = deduplicate_records([first, second])

        self.assertEqual(len(records), 1)
        self.assertEqual(conflicts["SKU-1"], "同一批次内存在内容不一致的重复SKU记录")

    def test_output_validation(self) -> None:
        from PIL import Image

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "output.jpg"
            Image.new("RGB", (1200, 1200), "white").save(path, quality=90)
            rules = {
                "technical": {
                    "width": 1200,
                    "height": 1200,
                    "color_mode": "RGB",
                    "max_size_mb": 5,
                }
            }
            result = validate_output_image(path, rules)
            self.assertEqual(result["errors"], [])

    def test_single_sku_prompt_is_not_written(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output_dir = Path(directory) / "SKU-1"
            record = ProductRecord(
                "SKU-1",
                "测试香薰",
                {"商品SKU": "SKU-1", "商品名称": "测试香薰"},
                Path(directory) / "data.xlsx",
                "商品",
                2,
            )
            task = MatchedTask(record, "香薰", Path(directory), [])
            plan = [{
                "image_order": 1,
                "image_type": "商品主图",
                "requirement": "纯白背景",
                "category_prompt_id": 1,
                "evidence": [],
                "allowed": True,
                "status": "待生成",
                "review_status": "待审核",
            }]

            write_plan_files(output_dir, task, plan)

            payload = json.loads((output_dir / "生图计划.json").read_text(encoding="utf-8"))
            self.assertNotIn("prompt", json.dumps(payload, ensure_ascii=False).lower())
            self.assertFalse((output_dir / "提示词").exists())

    def test_category_needs_more_than_one_text_keyword_source(self) -> None:
        rules = {
            "categories": {
                "香薰": {
                    "keywords": ["aromaterapia"],
                    "exclude_keywords": ["perfume"],
                }
            }
        }
        record = ProductRecord(
            "SKU-1",
            "aromaterapia 120ML",
            {"商品名称": "aromaterapia 120ML"},
            Path("C:/data.xlsx"),
            "商品",
            2,
        )
        self.assertEqual(classify_category(record, rules)["status"], "待确认")
        record.values["图片观察"] = "包装标签确认用于家居 aromaterapia"
        self.assertEqual(classify_category(record, rules)["category"], "香薰")

    def test_codex_image_observation_can_supply_visible_facts(self) -> None:
        record = ProductRecord(
            "SKU-1",
            "aromaterapia 120ML",
            {"商品名称": "aromaterapia 120ML"},
            Path("C:/data.xlsx"),
            "商品",
            2,
        )
        apply_image_observation(
            record,
            {
                "image_observation": "原图可见家居香薰、扩香棒和Aceite Esencial标签",
                "front_confirmation": "原图左侧为商品正面主要角度",
                "actual_quantity": "1件",
                "package_form": "单瓶配图示扩香棒",
                "color_style": "透明瓶款",
            },
        )
        self.assertIn("家居香薰", record.values["图片观察"])
        self.assertEqual(record.values["实际销售数量"], "1件")

    def test_plan_does_not_infer_main_image_evidence_or_pad_to_six(self) -> None:
        record = ProductRecord(
            "SKU-1",
            "aromaterapia 120ML",
            {"商品SKU": "SKU-1", "商品名称": "aromaterapia 120ML"},
            Path("C:/data.xlsx"),
            "商品",
            2,
        )
        task = MatchedTask(record, "香薰", Path("C:/images"), [Path("C:/images/front.jpg")])
        plan = make_plan(task, {"technical": {"max_count": 9}})
        main = next(item for item in plan if item["image_type"] == "商品主图")
        self.assertFalse(main["allowed"])
        self.assertIn("实际销售数量", main["missing_info"])
        self.assertLess(sum(item["allowed"] for item in plan), 6)
        self.assertTrue(any(item["image_type"] == "功能说明图" for item in plan))

    def test_database_schema_has_traceability_and_review_tables(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Database(Path(directory) / "test.db")
            try:
                tables = {
                    row[0]
                    for row in database.connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                self.assertIn("image_plan_source", tables)
                self.assertIn("image_plan_rule", tables)
                self.assertIn("image_rule_application", tables)
                self.assertIn("review_event", tables)
            finally:
                database.close()

    def test_rule_freshness_is_monthly(self) -> None:
        from datetime import datetime

        metadata = {"status": "有效", "checked_at": "2026-11-08"}
        self.assertTrue(rule_metadata_is_current(metadata, datetime(2026, 11, 30)))
        self.assertFalse(rule_metadata_is_current(metadata, datetime(2026, 12, 1)))

    def test_rule_sync_stops_legacy_duplicate_without_deleting_history(self) -> None:
        from datetime import datetime

        with tempfile.TemporaryDirectory() as directory:
            database = Database(Path(directory) / "rules.db")
            checked_at = datetime.now().strftime("%Y-%m-%d")
            legacy_metadata = {
                "platform": "通用",
                "country": "Mexico",
                "version": datetime.now().strftime("%Y-%m"),
                "status": "有效",
                "checked_at": checked_at,
            }
            database.add_rule("通用", "通用规则1", "旧规则", 10, legacy_metadata)
            current_metadata = dict(legacy_metadata)
            current_metadata["platform"] = "TikTok Shop Mexico, Mercado Libre Mexico"
            rules = {
                "technical": {
                    "width": 1200, "height": 1200, "ratio": "1:1",
                    "color_mode": "RGB", "format": "JPG", "max_size_mb": 5,
                    "default_count": 6, "max_count": 9,
                },
                "rule_metadata": current_metadata,
                "general_rules": ["旧规则"],
                "project_internal_rules": [],
                "categories": {},
            }
            result = sync_rule_catalog(database, rules)
            self.assertEqual(result["stopped_duplicates"], 1)
            statuses = database.connection.execute(
                "SELECT platform,status FROM image_rule WHERE rule_name='通用规则1' ORDER BY platform"
            ).fetchall()
            self.assertEqual({row["status"] for row in statuses}, {"有效", "停止使用"})
            database.close()

    def test_planning_keeps_batch_in_progress_and_builds_traceability(self) -> None:
        from datetime import datetime
        from PIL import Image

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            date_name = "2026-11-12"
            data_dir = root / "输入" / "商品资料" / date_name
            image_dir = root / "输入" / "商品原图" / date_name / "SKU-1"
            config_dir = root / "配置"
            data_dir.mkdir(parents=True)
            image_dir.mkdir(parents=True)
            config_dir.mkdir(parents=True)

            workbook = Workbook()
            sheet = workbook.active
            sheet.append([
                "商品SKU", "商品名称", "图片观察", "正面原图确认",
                "实际销售数量", "实际包装形式", "颜色或款式", "商品用途", "使用方式",
            ])
            sheet.append([
                "SKU-1", "aromaterapia 120ML", "家居 aromaterapia 包装标签",
                "已确认第一张为正面原图", "1件", "无外盒单瓶", "透明瓶",
                "室内香氛", "置于室内空间使用",
            ])
            workbook.save(data_dir / "data.xlsx")
            Image.new("RGB", (600, 600), "white").save(image_dir / "front.jpg")
            checked_at = datetime.now().strftime("%Y-%m-%d")
            metadata = {
                "platform": "Mercado Libre Mexico",
                "country": "Mexico",
                "version": datetime.now().strftime("%Y-%m"),
                "status": "有效",
                "checked_at": checked_at,
                "next_review_month": "2099-01",
                "source_name": "测试官方规则",
                "source_url": "https://example.invalid/official",
                "query_keywords": [],
                "query_result": "测试规则",
            }
            rules = {
                "technical": {
                    "width": 1200, "height": 1200, "ratio": "1:1",
                    "color_mode": "RGB", "format": "JPG", "max_size_mb": 5,
                    "default_count": 6, "max_count": 9,
                },
                "rule_metadata": metadata,
                "general_rules": ["首图使用纯白背景、商品正面、无附加文字。", "不得虚构"],
                "project_process_rules": [
                    {
                        "name": "最终审核归用户",
                        "content": "预检合格版本必须先进入待审核，用户确认后才能通过。",
                        "stage": "review",
                    }
                ],
                "categories": {
                    "香薰": {
                        "keywords": ["aromaterapia"],
                        "exclude_keywords": [],
                        "rule_metadata": metadata,
                        "rules": ["保持商品一致"],
                        "prompt_templates": {
                            "商品主图": "纯白背景，保持商品一致",
                            "商品尺寸图": "只使用已确认尺寸或容量",
                            "包装清单图": "只展示确认包含物",
                            "使用场景图": "场景符合真实用途",
                        },
                    }
                },
            }
            (config_dir / "规则.json").write_text(
                json.dumps(rules, ensure_ascii=False), encoding="utf-8"
            )

            report = run_batch(root, date_name)

            self.assertEqual(report["status"], "处理中")
            database = Database(root / "数据库" / "product_image.db")
            try:
                batch_status = database.connection.execute(
                    "SELECT status FROM batch"
                ).fetchone()[0]
                self.assertEqual(batch_status, "处理中")
                self.assertGreater(
                    database.connection.execute("SELECT count(*) FROM image_plan_source").fetchone()[0],
                    0,
                )
                self.assertGreater(
                    database.connection.execute("SELECT count(*) FROM image_plan_rule").fetchone()[0],
                    0,
                )
            finally:
                database.close()

            codex_jobs = prepare_codex_jobs(root, date_name)
            self.assertFalse(codex_jobs["api_key_required"])
            self.assertGreater(len(codex_jobs["jobs"]), 0)

            self.assertTrue(
                all(
                    "sources" in job and "version" in job
                    and job.get("context_required") is True
                    and "context_command" in job
                    and "rule_set_hash" not in job
                    for job in codex_jobs["jobs"]
                )
            )
            manifest = Path(codex_jobs["manifest"])
            self.assertTrue(manifest.is_file())
            self.assertNotIn("prompt", manifest.read_text(encoding="utf-8").lower())

            database = Database(root / "数据库" / "product_image.db")
            try:
                plan_id = database.connection.execute(
                    """
                    SELECT p.plan_id FROM batch b JOIN sku_task t ON t.batch_id=b.batch_id
                    JOIN image_plan p ON p.task_id=t.task_id
                    WHERE b.source_date_name=? AND t.sku='SKU-1' AND p.image_order=1
                    """,
                    (date_name,),
                ).fetchone()[0]
                prompt_id = database.connection.execute(
                    "SELECT category_prompt_id FROM image_plan WHERE plan_id=?", (plan_id,)
                ).fetchone()[0]
                original_prompt = database.connection.execute(
                    "SELECT template_content FROM category_prompt WHERE prompt_id=?", (prompt_id,)
                ).fetchone()[0]
                database.connection.execute(
                    "UPDATE category_prompt SET template_content='暖白背景' WHERE prompt_id=?",
                    (prompt_id,),
                )
                database.connection.commit()
                with self.assertRaisesRegex(ValueError, "规则冲突"):
                    get_job_context(root, date_name, "SKU-1", 1)
                database.connection.execute(
                    "UPDATE category_prompt SET template_content=? WHERE prompt_id=?",
                    (original_prompt, prompt_id),
                )
                technical_rule_id = database.connection.execute(
                    """
                    SELECT r.rule_id FROM image_plan_rule pr JOIN image_rule r ON r.rule_id=pr.rule_id
                    WHERE pr.plan_id=? AND r.rule_type='技术标准'
                    """,
                    (plan_id,),
                ).fetchone()[0]
                database.connection.execute(
                    "DELETE FROM image_plan_rule WHERE plan_id=? AND rule_id=?",
                    (plan_id, technical_rule_id),
                )
                database.connection.commit()
                with self.assertRaisesRegex(ValueError, "技术标准"):
                    get_job_context(root, date_name, "SKU-1", 1)
                database.connection.execute(
                    "INSERT INTO image_plan_rule(plan_id,rule_id) VALUES(?,?)",
                    (plan_id, technical_rule_id),
                )
                database.connection.commit()
            finally:
                database.close()

            pending = root / "输出" / "商品图" / date_name / "SKU-1" / "待审核" / "01_v1.jpeg"
            pending.parent.mkdir(parents=True)
            Image.new("RGB", (1200, 1200), "white").save(pending, quality=90)
            context = get_job_context(root, date_name, "SKU-1", 1)
            database = Database(root / "数据库" / "product_image.db")
            try:
                process_rule_ids = {
                    row[0]
                    for row in database.connection.execute(
                        "SELECT rule_id FROM image_rule WHERE rule_type='流程控制规则' AND status='有效'"
                    ).fetchall()
                }
            finally:
                database.close()
            self.assertTrue(process_rule_ids)
            self.assertTrue(process_rule_ids.issubset(set(context["rule_ids"])))
            self.assertNotIn("预检合格版本必须先进入待审核", context["prompt"])
            database = Database(root / "数据库" / "product_image.db")
            try:
                changed_rule_id = context["rule_ids"][-1]
                original_rule = database.connection.execute(
                    "SELECT rule_content,checked_at FROM image_rule WHERE rule_id=?",
                    (changed_rule_id,),
                ).fetchone()
                database.connection.execute(
                    "UPDATE image_rule SET rule_content=rule_content || '；新版' WHERE rule_id=?",
                    (changed_rule_id,),
                )
                database.connection.commit()
            finally:
                database.close()
            changed_context = get_job_context(root, date_name, "SKU-1", 1)
            self.assertNotEqual(context["rule_set_hash"], changed_context["rule_set_hash"])
            context = changed_context
            database = Database(root / "数据库" / "product_image.db")
            try:
                database.connection.execute(
                    "UPDATE image_rule SET checked_at='2000-01-01' WHERE rule_id=?",
                    (changed_rule_id,),
                )
                database.connection.commit()
            finally:
                database.close()
            with self.assertRaisesRegex(ValueError, "过期"):
                get_job_context(root, date_name, "SKU-1", 1)
            database = Database(root / "数据库" / "product_image.db")
            try:
                database.connection.execute(
                    "UPDATE image_rule SET checked_at=? WHERE rule_id=?",
                    (original_rule["checked_at"], changed_rule_id),
                )
                database.connection.commit()
            finally:
                database.close()
            context = get_job_context(root, date_name, "SKU-1", 1)
            checklist = {item["key"]: "通过" for item in context["quality_checks"]}
            with self.assertRaises(ValueError):
                register_output(root, date_name, "SKU-1", 1, pending, 1)
            with self.assertRaisesRegex(ValueError, "预检项目"):
                register_output(
                    root,
                    date_name,
                    "SKU-1",
                    1,
                    pending,
                    1,
                    rule_set_hash=context["rule_set_hash"],
                    content_checklist={"source_identity": "通过"},
                )
            registered = register_output(
                root,
                date_name,
                "SKU-1",
                1,
                pending,
                1,
                rule_set_hash=context["rule_set_hash"],
                content_checklist=checklist,
            )
            self.assertEqual(registered["rule_set_hash"], context["rule_set_hash"])
            with self.assertRaises(ValueError):
                review_output(
                    root,
                    date_name,
                    "SKU-1",
                    1,
                    "approved",
                    reviewer="tester",
                    checklist_confirmed=True,
                )
            reviewed = review_output(
                root,
                date_name,
                "SKU-1",
                1,
                "approved",
                reviewer="tester",
                checklist_confirmed=True,
                user_confirmed=True,
            )
            self.assertTrue(Path(reviewed["final_output"]).is_file())
            self.assertFalse(pending.exists())
            self.assertFalse(pending.parent.exists())
            self.assertEqual(reviewed["reviewed_output"], reviewed["final_output"])
            refreshed_jobs = prepare_codex_jobs(root, date_name)
            self.assertNotIn(
                ("SKU-1", 1),
                {(job["sku"], job["order"]) for job in refreshed_jobs["jobs"]},
            )

            connection = sqlite3.connect(root / "数据库" / "product_image.db")
            try:
                stored_path = connection.execute(
                    "SELECT file_path FROM output_image ORDER BY output_id DESC LIMIT 1"
                ).fetchone()[0]
            finally:
                connection.close()
            self.assertEqual(Path(stored_path), Path(reviewed["final_output"]))
            returned = return_batch_to_review(root, date_name)
            self.assertEqual(returned["returned"], 1)
            self.assertFalse(Path(reviewed["final_output"]).exists())
            self.assertTrue(Path(returned["outputs"][0]["path"]).is_file())

            rework = review_output(
                root,
                date_name,
                "SKU-1",
                1,
                "rework",
                reason="预检不合格",
                reviewer="tester",
                checklist_confirmed=True,
            )
            reviewed_path = Path(rework["reviewed_output"])
            self.assertTrue(reviewed_path.is_file())
            self.assertEqual(
                reviewed_path.parent.resolve(),
                (root / "数据库" / "生图历史" / date_name / "SKU-1").resolve(),
            )
            self.assertFalse((root / "输出" / "商品图" / date_name / "SKU-1" / "需重做").exists())
            next_jobs = prepare_codex_jobs(root, date_name)
            next_job = next(
                job for job in next_jobs["jobs"]
                if job["sku"] == "SKU-1" and job["order"] == 1
            )
            self.assertEqual(next_job["version"], 2)
            self.assertTrue(next_job["output"].endswith("01_v2.jpeg"))


if __name__ == "__main__":
    unittest.main()

