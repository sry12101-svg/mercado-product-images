from __future__ import annotations

import json
import hashlib
import shutil
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path


ROOT = Path(r"E:\墨西哥电商商品作图")
DB = ROOT / "数据库" / "product_image.db"
SKU = "MH-77318"
TARGET_DATE = "2026-11-28"
SOURCE_DATE = "2026-11-29"
NOW = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def replace_date(value):
    if isinstance(value, str):
        return value.replace(SOURCE_DATE, TARGET_DATE)
    if isinstance(value, list):
        return [replace_date(item) for item in value]
    if isinstance(value, dict):
        return {key: replace_date(item) for key, item in value.items()}
    return value


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    target_sku_dir = ROOT / "输出" / "商品图" / TARGET_DATE / SKU
    source_sku_dir = ROOT / "输出" / "商品图" / SOURCE_DATE / SKU
    target_pending = target_sku_dir / "待审核"
    source_pending = source_sku_dir / "待审核"
    target_plan_file = target_sku_dir / "生图计划.json"
    source_plan_file = source_sku_dir / "生图计划.json"
    old_history = ROOT / "数据库" / "生图历史" / TARGET_DATE / SKU / "quantity_correction_5_to_10"
    merged_history = ROOT / "数据库" / "生图历史" / SOURCE_DATE / SKU / "merged_into_2026-11-28"
    backup_dir = ROOT / "版本备份" / "2026-11-28_MH-77318归并前"

    source_files = sorted(source_pending.glob("*.jpeg"))
    if [path.name for path in source_files] != [f"{order:02d}_v1.jpeg" for order in range(1, 8)]:
        raise RuntimeError(f"更正批次图片不完整: {[path.name for path in source_files]}")
    existing_target_files = sorted(target_pending.glob("*.jpeg")) if target_pending.exists() else []
    if existing_target_files:
        if [path.name for path in existing_target_files] != [path.name for path in source_files]:
            raise RuntimeError("原批次待审核目录含有未知文件，停止以避免覆盖")
        for source, target in zip(source_files, existing_target_files):
            if file_hash(source) != file_hash(target):
                raise RuntimeError(f"原批次已有同名但内容不同的文件: {target.name}")
    if merged_history.exists():
        raise RuntimeError(f"归并历史目录已存在: {merged_history}")

    backup_dir.mkdir(parents=True, exist_ok=True)
    if not (backup_dir / DB.name).exists():
        shutil.copy2(DB, backup_dir / DB.name)
    if target_plan_file.exists() and not (old_history / "生图计划_5片装.json").exists():
        old_history.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target_plan_file, old_history / "生图计划_5片装.json")

    target_pending.mkdir(parents=True, exist_ok=True)
    for source in source_files:
        target = target_pending / source.name
        if not target.exists():
            shutil.copy2(source, target)

    corrected_plan = replace_date(json.loads(source_plan_file.read_text(encoding="utf-8")))
    target_plan_file.write_text(
        json.dumps(corrected_plan, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    connection = sqlite3.connect(DB)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        target_task = connection.execute(
            """
            SELECT t.* FROM sku_task t JOIN batch b ON b.batch_id=t.batch_id
            WHERE b.batch_date=? AND t.sku=?
            """,
            (TARGET_DATE, SKU),
        ).fetchone()
        source_task = connection.execute(
            """
            SELECT t.* FROM sku_task t JOIN batch b ON b.batch_id=t.batch_id
            WHERE b.batch_date=? AND t.sku=?
            """,
            (SOURCE_DATE, SKU),
        ).fetchone()
        if not target_task or not source_task:
            raise RuntimeError("找不到原批次或更正批次的 SKU 任务")

        target_plans = {
            row["image_order"]: row
            for row in connection.execute(
                "SELECT * FROM image_plan WHERE task_id=?", (target_task["task_id"],)
            )
        }
        source_plans = {
            row["image_order"]: row
            for row in connection.execute(
                "SELECT * FROM image_plan WHERE task_id=?", (source_task["task_id"],)
            )
        }
        if set(target_plans) != set(range(1, 9)) or set(source_plans) != set(range(1, 9)):
            raise RuntimeError("原批次或更正批次的生图计划不是完整的 1-8")

        task_fields = [
            "product_code", "product_name", "category", "barcode", "color_style",
            "quantity", "package_info", "random_shipping", "remarks", "raw_data_json",
        ]
        connection.execute(
            "UPDATE sku_task SET "
            + ", ".join(f"{field}=?" for field in task_fields)
            + ", status='待审核', block_reason=NULL, updated_at=? WHERE task_id=?",
            [*(source_task[field] for field in task_fields), NOW, target_task["task_id"]],
        )

        plan_fields = [
            "image_type", "requirement", "prompt", "evidence_json", "missing_info",
            "allowed", "status", "review_status", "category_prompt_id", "requires_text",
            "rule_compliant", "rule_set_hash", "rule_checked_at",
        ]
        output_fields = [
            "width", "height", "file_format", "file_size", "auto_check_result",
            "review_status", "review_reason", "content_check_result", "image_type",
            "image_order", "version", "content_check_json", "rule_set_hash",
        ]

        for order in range(1, 9):
            target_plan = target_plans[order]
            source_plan = source_plans[order]
            connection.execute(
                "UPDATE image_plan SET "
                + ", ".join(f"{field}=?" for field in plan_fields)
                + ", updated_at=? WHERE plan_id=?",
                [*(source_plan[field] for field in plan_fields), NOW, target_plan["plan_id"]],
            )
            connection.execute("DELETE FROM image_plan_rule WHERE plan_id=?", (target_plan["plan_id"],))
            source_rules = connection.execute(
                "SELECT rule_id FROM image_plan_rule WHERE plan_id=?", (source_plan["plan_id"],)
            ).fetchall()
            connection.executemany(
                "INSERT INTO image_plan_rule(plan_id, rule_id) VALUES (?, ?)",
                [(target_plan["plan_id"], row["rule_id"]) for row in source_rules],
            )
            application = connection.execute(
                "SELECT * FROM image_rule_application WHERE plan_id=? ORDER BY application_id DESC LIMIT 1",
                (source_plan["plan_id"],),
            ).fetchone()
            if application:
                existing_application = connection.execute(
                    "SELECT application_id FROM image_rule_application WHERE plan_id=?",
                    (target_plan["plan_id"],),
                ).fetchone()
                if existing_application:
                    connection.execute(
                        "UPDATE image_rule_application SET rule_set_hash=?, rule_ids_json=?, applied_at=? WHERE plan_id=?",
                        (application["rule_set_hash"], application["rule_ids_json"], NOW, target_plan["plan_id"]),
                    )
                else:
                    connection.execute(
                        "INSERT INTO image_rule_application(plan_id, rule_set_hash, rule_ids_json, applied_at) VALUES (?, ?, ?, ?)",
                        (target_plan["plan_id"], application["rule_set_hash"], application["rule_ids_json"], NOW),
                    )

            if order <= 7:
                target_output = connection.execute(
                    "SELECT * FROM output_image WHERE plan_id=? ORDER BY output_id DESC LIMIT 1",
                    (target_plan["plan_id"],),
                ).fetchone()
                source_output = connection.execute(
                    "SELECT * FROM output_image WHERE plan_id=? ORDER BY output_id DESC LIMIT 1",
                    (source_plan["plan_id"],),
                ).fetchone()
                if not target_output or not source_output:
                    raise RuntimeError(f"第{order}张缺少原输出或更正输出登记")
                target_path = target_pending / f"{order:02d}_v1.jpeg"
                connection.execute(
                    "UPDATE output_image SET file_name=?, file_path=?, "
                    + ", ".join(f"{field}=?" for field in output_fields)
                    + ", updated_at=? WHERE output_id=?",
                    [
                        target_path.name,
                        str(target_path),
                        *(source_output[field] for field in output_fields),
                        NOW,
                        target_output["output_id"],
                    ],
                )

        target_batch_id = target_task["batch_id"]
        source_batch_id = source_task["batch_id"]
        connection.execute(
            "UPDATE batch SET status='处理中', note=? WHERE batch_id=?",
            ("SKU总数5；MH-77318十片装更正结果已归并，5个SKU均待人工审核", target_batch_id),
        )
        connection.execute(
            "UPDATE sku_task SET status='已替代', block_reason=?, updated_at=? WHERE task_id=?",
            (f"更正结果已归并至{TARGET_DATE}原批次", NOW, source_task["task_id"]),
        )
        connection.execute(
            "UPDATE image_plan SET review_status='已替代', updated_at=? WHERE task_id=?",
            (NOW, source_task["task_id"]),
        )
        connection.execute(
            "UPDATE output_image SET review_status='已替代', review_reason=?, updated_at=? WHERE task_id=?",
            (f"已归并至{TARGET_DATE}原批次", NOW, source_task["task_id"]),
        )
        connection.execute(
            "UPDATE batch SET status='已替代', note=? WHERE batch_id=?",
            (f"MH-77318十片装更正结果已归并至{TARGET_DATE}；本批次仅保留追溯记录", source_batch_id),
        )
        connection.execute(
            "INSERT INTO process_log(batch_id, task_id, process_step, result, source_summary, rule_summary, message, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                target_batch_id,
                target_task["task_id"],
                "数量更正归并",
                "已完成",
                f"来源：{SOURCE_DATE}更正批次，7张十片装待审核图片",
                "保留旧五片装历史；未执行人工批准",
                "MH-77318十片装结果已替换到原批次待审核目录并同步计划与输出登记",
                NOW,
            ),
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    merged_history.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source_sku_dir), str(merged_history))

    connection = sqlite3.connect(DB)
    try:
        for order in range(1, 8):
            archived_path = merged_history / "待审核" / f"{order:02d}_v1.jpeg"
            connection.execute(
                """
                UPDATE output_image SET file_path=?, updated_at=?
                WHERE output_id=(
                    SELECT o.output_id FROM output_image o
                    JOIN image_plan p ON p.plan_id=o.plan_id
                    JOIN sku_task t ON t.task_id=o.task_id
                    JOIN batch b ON b.batch_id=t.batch_id
                    WHERE b.batch_date=? AND t.sku=? AND p.image_order=?
                    ORDER BY o.output_id DESC LIMIT 1
                )
                """,
                (str(archived_path), NOW, SOURCE_DATE, SKU, order),
            )
        connection.commit()
    finally:
        connection.close()

    target_names = sorted(path.name for path in target_pending.glob("*.jpeg"))
    if target_names != [f"{order:02d}_v1.jpeg" for order in range(1, 8)]:
        raise RuntimeError("归并后原批次待审核图片校验失败")
    print(json.dumps({
        "sku": SKU,
        "target": str(target_pending),
        "target_files": target_names,
        "correction_archive": str(merged_history),
        "database_backup": str(backup_dir / DB.name),
        "approved": False,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
