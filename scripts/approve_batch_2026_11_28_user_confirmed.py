from __future__ import annotations

import json
import sqlite3
from collections import Counter
from pathlib import Path

from mexico_product_imaging.pipeline import review_output


ROOT = Path(r"E:\墨西哥电商商品作图")
DATE = "2026-11-28"
DB = ROOT / "数据库" / "product_image.db"


def main() -> None:
    connection = sqlite3.connect(DB)
    connection.row_factory = sqlite3.Row
    rows = connection.execute(
        """
        SELECT t.sku, p.image_order, o.file_path
        FROM output_image o
        JOIN image_plan p ON p.plan_id=o.plan_id
        JOIN sku_task t ON t.task_id=o.task_id
        JOIN batch b ON b.batch_id=t.batch_id
        WHERE b.batch_date=? AND o.review_status='待人工审核'
        ORDER BY t.sku, p.image_order
        """,
        (DATE,),
    ).fetchall()
    connection.close()

    if len(rows) != 38:
        raise RuntimeError(f"预期38张当前待审核图片，实际{len(rows)}张，停止批准")
    missing = [row["file_path"] for row in rows if not Path(row["file_path"]).is_file()]
    if missing:
        raise RuntimeError(f"待审核文件缺失: {missing}")

    results = []
    for row in rows:
        results.append(
            review_output(
                ROOT,
                DATE,
                row["sku"],
                int(row["image_order"]),
                "approved",
                reviewer="用户",
                checklist_confirmed=True,
                user_confirmed=True,
            )
        )

    counts = Counter(item["sku"] for item in results)
    print(json.dumps({
        "date": DATE,
        "approved_count": len(results),
        "approved_by_sku": dict(counts),
        "user_confirmed": True,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
