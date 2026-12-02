from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path


ROOT = Path(r"E:\墨西哥电商商品作图")
BATCH_DATE = "2026-11-22"
DB_PATH = ROOT / "数据库" / "product_image.db"
TZ = timezone(timedelta(hours=8))

FAMILY_SOURCES = [
    ROOT / "输入" / "商品原图" / BATCH_DATE / "MH-5716-2 Rosa" / "60f4ac9e28a14726a16b6314ce8374d3.jpg",
    ROOT / "输入" / "商品原图" / BATCH_DATE / "MH-5716-3 Lavanda" / "252312d0caa144ce9f17e6b424ac53f4.jpg",
    ROOT / "输入" / "商品原图" / BATCH_DATE / "MH-5716-4 bambu" / "413cfef560af49f48b4725b705c708b7.jpg",
    ROOT / "输入" / "商品原图" / BATCH_DATE / "MH-5716-5 toalla" / "7262672fc5274b5d88d56dba815249a4.jpg",
]

FAMILY_REQUIREMENT = (
    "将本批次ROSA、LAVANDA、BAMBU、ROPA LIMPIO四款30ml藤条扩香制作成组合全家福主图。"
    "四款必须同时完整可见并落在同一连续家居台面上，当前SKU在前景略突出，其余三款作为同系列展示；"
    "保持各自真实透明圆柱瓶、浅木色瓶口、6根浅色扩香棒、标签主题和30ml标识。"
    "使用克制低对比的自然家居背景、统一柔和侧光、透视、玻璃反射和接触阴影；"
    "不使用纯白无缝底，不出现人物、额外配件、价格、水印、促销贴纸、SKU或商品编码。"
    "组合展示不得暗示一单包含四瓶，不添加未经确认的套装或随机发货文字。"
)

SCENE_REQUIREMENT = (
    "制作自然真实的人物使用场景：商品先完整平稳落在连续家居台面上，再由人物手部轻柔摆放扩香瓶或整理扩香棒，"
    "体现已确认的室内藤条扩香使用方式。人物不得遮挡瓶体、标签、瓶底或关键结构，不得手持悬空展示已插棒的开口瓶；"
    "商品相对手掌、家具、毛巾或洗手台保持可信小型比例，光线、透视和接触阴影一致。"
    "禁止饮用、涂抹、点燃等错误用法，禁止通用假场景、巨型商品、功效宣传或把道具表现为订单包含。"
)


def applies(rule_data_json: str | None, image_type: str) -> bool:
    data = json.loads(rule_data_json or "{}")
    image_types = data.get("image_types", [])
    return not image_types or image_type in image_types


def main() -> None:
    for path in FAMILY_SOURCES:
        if not path.is_file():
            raise FileNotFoundError(path)

    now = datetime.now(TZ).isoformat(timespec="seconds")
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    try:
        batch = db.execute(
            "SELECT batch_id FROM batch WHERE batch_date=?", (BATCH_DATE,)
        ).fetchone()
        if not batch:
            raise RuntimeError("批次不存在")

        combo_prompt = db.execute(
            """
            SELECT prompt_id FROM category_prompt
            WHERE category='香薰' AND image_type='组合全家福主图' AND status='有效'
            ORDER BY prompt_id DESC LIMIT 1
            """
        ).fetchone()
        if not combo_prompt:
            raise RuntimeError("缺少组合全家福主图类目模板")

        tasks = db.execute(
            "SELECT task_id, sku FROM sku_task WHERE batch_id=? ORDER BY sku",
            (batch["batch_id"],),
        ).fetchall()
        if len(tasks) != 4:
            raise RuntimeError(f"预期4个SKU，实际{len(tasks)}个")

        selected_source_ids: list[int] = []
        for path in FAMILY_SOURCES:
            row = db.execute(
                "SELECT source_id FROM source_file WHERE file_path=?",
                (str(path),),
            ).fetchone()
            if not row:
                raise RuntimeError(f"数据库缺少原图来源：{path}")
            selected_source_ids.append(row["source_id"])

        for task in tasks:
            main_plan = db.execute(
                "SELECT plan_id FROM image_plan WHERE task_id=? AND image_order=1",
                (task["task_id"],),
            ).fetchone()
            scene_plan = db.execute(
                "SELECT plan_id FROM image_plan WHERE task_id=? AND image_order=7",
                (task["task_id"],),
            ).fetchone()
            if not main_plan or not scene_plan:
                raise RuntimeError(f"计划不完整：{task['sku']}")

            evidence = [str(path) for path in FAMILY_SOURCES] + [
                "用户明确要求2026-11-22批次主图采用四款组合全家福。",
                "四个SKU原图均可见单瓶30ml室内藤条扩香，瓶口插有6根浅色扩香棒。",
                "组合展示仅说明本批次四款可见外观，不作为四件套或每单数量依据。",
            ]
            db.execute(
                """
                UPDATE image_plan
                SET image_type='组合全家福主图', requirement=?, category_prompt_id=?,
                    evidence_json=?, rule_set_hash=NULL, rule_checked_at=NULL, updated_at=?
                WHERE plan_id=?
                """,
                (
                    FAMILY_REQUIREMENT,
                    combo_prompt["prompt_id"],
                    json.dumps(evidence, ensure_ascii=False),
                    now,
                    main_plan["plan_id"],
                ),
            )
            db.execute("DELETE FROM image_plan_source WHERE plan_id=?", (main_plan["plan_id"],))
            for source_id in selected_source_ids:
                db.execute(
                    "INSERT INTO image_plan_source(plan_id, source_id, purpose) VALUES(?,?,?)",
                    (main_plan["plan_id"], source_id, "本批次四款组合全家福商品身份依据"),
                )

            db.execute("DELETE FROM image_plan_rule WHERE plan_id=?", (main_plan["plan_id"],))
            task_rules = db.execute(
                """
                SELECT r.rule_id, r.rule_data_json
                FROM task_rule tr JOIN image_rule r ON r.rule_id=tr.rule_id
                WHERE tr.task_id=? AND r.status='有效'
                """,
                (task["task_id"],),
            ).fetchall()
            applicable = [r["rule_id"] for r in task_rules if applies(r["rule_data_json"], "组合全家福主图")]
            if not applicable:
                raise RuntimeError(f"组合全家福没有有效规则：{task['sku']}")
            for rule_id in applicable:
                db.execute(
                    "INSERT INTO image_plan_rule(plan_id, rule_id) VALUES(?,?)",
                    (main_plan["plan_id"], rule_id),
                )
            db.execute("DELETE FROM image_rule_application WHERE plan_id=?", (main_plan["plan_id"],))

            db.execute(
                """
                UPDATE image_plan
                SET requirement=?, rule_set_hash=NULL, rule_checked_at=NULL, updated_at=?
                WHERE plan_id=?
                """,
                (SCENE_REQUIREMENT, now, scene_plan["plan_id"]),
            )
            db.execute("DELETE FROM image_rule_application WHERE plan_id=?", (scene_plan["plan_id"],))

            plan_path = ROOT / "输出" / "商品图" / BATCH_DATE / task["sku"] / "生图计划.json"
            payload = json.loads(plan_path.read_text(encoding="utf-8"))
            main_item = next(item for item in payload["plans"] if item["image_order"] == 1)
            main_item.update(
                {
                    "image_type": "组合全家福主图",
                    "requirement": FAMILY_REQUIREMENT,
                    "evidence": evidence,
                    "source_images": [str(path) for path in FAMILY_SOURCES],
                    "source_purpose": "本批次四款组合全家福商品身份依据",
                }
            )
            scene_item = next(item for item in payload["plans"] if item["image_order"] == 7)
            scene_item["requirement"] = SCENE_REQUIREMENT
            plan_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
