import json
import sqlite3
from datetime import datetime
from pathlib import Path


ROOT = Path(r"E:\墨西哥电商商品作图")
DB = ROOT / "数据库" / "product_image.db"
DATE = "2026-11-24"
VARIANTS = {
    2: "制作无文字商品详情图，使用已核对原图中的另一种近景构图，聚焦可直接确认的主体表面、边缘、连接处、刻度或纹理；与现有详情图明显不同，不推测材质、隐藏结构或性能。",
    6: "制作无文字商品结构详情图，使用已核对原图展示另一组可直接确认的关键结构、轮廓、支撑方式、手柄、双耳、挂孔、表盘或锅底图案；不得增加配件、功效、材质或营销文字。",
}


def main() -> None:
    connection = sqlite3.connect(DB)
    connection.row_factory = sqlite3.Row
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        batch = connection.execute(
            "SELECT batch_id FROM batch WHERE source_date_name=? ORDER BY batch_id DESC LIMIT 1",
            (DATE,),
        ).fetchone()
        if batch is None:
            raise RuntimeError(f"Batch not found: {DATE}")
        tasks = connection.execute(
            "SELECT task_id, sku FROM sku_task WHERE batch_id=? ORDER BY sku",
            (batch["batch_id"],),
        ).fetchall()
        with connection:
            for task in tasks:
                detail = connection.execute(
                    "SELECT * FROM image_plan WHERE task_id=? AND image_order=3",
                    (task["task_id"],),
                ).fetchone()
                if detail is None or not int(detail["allowed"]):
                    raise RuntimeError(f"Missing allowed detail plan for {task['sku']}")
                for order, requirement in VARIANTS.items():
                    plan = connection.execute(
                        "SELECT plan_id FROM image_plan WHERE task_id=? AND image_order=?",
                        (task["task_id"], order),
                    ).fetchone()
                    if plan is None:
                        raise RuntimeError(f"Missing plan slot {task['sku']}/{order}")
                    plan_id = int(plan["plan_id"])
                    connection.execute(
                        """
                        UPDATE image_plan
                        SET image_type='商品细节图', requirement=?, evidence_json=?,
                            missing_info=NULL, allowed=1, status='待生成', review_status='待审核',
                            category_prompt_id=?, requires_text=0, rule_compliant=1,
                            rule_set_hash=NULL, rule_checked_at=NULL, updated_at=?
                        WHERE plan_id=?
                        """,
                        (
                            requirement,
                            detail["evidence_json"],
                            detail["category_prompt_id"],
                            now,
                            plan_id,
                        ),
                    )
                    connection.execute("DELETE FROM image_plan_rule WHERE plan_id=?", (plan_id,))
                    connection.execute(
                        """
                        INSERT INTO image_plan_rule(plan_id, rule_id)
                        SELECT ?, rule_id FROM image_plan_rule WHERE plan_id=?
                        """,
                        (plan_id, detail["plan_id"]),
                    )
                    connection.execute("DELETE FROM image_plan_source WHERE plan_id=?", (plan_id,))
                    connection.execute(
                        """
                        INSERT OR IGNORE INTO image_plan_source(plan_id, source_id, purpose)
                        SELECT ?, source_id,
                               CASE WHEN source_type='商品原图'
                                    THEN '追加详情图的商品身份与可见细节依据'
                                    ELSE '追加详情图的资料依据' END
                        FROM source_file
                        WHERE task_id=? AND is_valid=1
                          AND source_type IN ('商品原图','Excel商品资料','Codex原图观察','用户确认')
                        """,
                        (plan_id, task["task_id"]),
                    )
                    connection.execute(
                        "DELETE FROM image_rule_application WHERE plan_id=?", (plan_id,)
                    )
                connection.execute(
                    """
                    INSERT INTO process_log(batch_id, task_id, process_step, result, message, created_at)
                    VALUES(?, ?, '追加商品详情图计划', '成功', '用户要求每个SKU新增2张商品详情图，启用第2和第6图位。', ?)
                    """,
                    (batch["batch_id"], task["task_id"], now),
                )
        for task in tasks:
            plan_path = ROOT / "输出" / "商品图" / DATE / task["sku"] / "生图计划.json"
            payload = json.loads(plan_path.read_text(encoding="utf-8"))
            for item in payload.get("plans", []):
                order = int(item.get("image_order", 0))
                if order not in VARIANTS:
                    continue
                item.update(
                    {
                        "image_type": "商品细节图",
                        "requirement": VARIANTS[order],
                        "allowed": True,
                        "missing_info": "",
                        "requires_text": False,
                        "rule_compliant": True,
                        "status": "待生成",
                        "review_status": "待审核",
                        "source_purpose": "追加详情图的商品身份与可见细节依据",
                    }
                )
            plan_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        print(f"prepared={len(tasks) * len(VARIANTS)}")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
