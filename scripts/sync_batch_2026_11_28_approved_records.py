from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path


ROOT = Path(r"E:\墨西哥电商商品作图")
DATE = "2026-11-28"
DB = ROOT / "数据库" / "product_image.db"
REPORT = ROOT / "输出" / "批次报告" / f"{DATE}.json"
MANIFEST = ROOT / "输出" / "Codex生图任务" / f"{DATE}.json"
NOW = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def main() -> None:
    connection = sqlite3.connect(DB)
    connection.row_factory = sqlite3.Row
    approved = connection.execute(
        """
        SELECT t.sku, p.image_order, o.version, o.file_path
        FROM output_image o
        JOIN image_plan p ON p.plan_id=o.plan_id
        JOIN sku_task t ON t.task_id=o.task_id
        JOIN batch b ON b.batch_id=t.batch_id
        WHERE b.batch_date=? AND o.review_status='已通过'
        ORDER BY t.sku, p.image_order
        """,
        (DATE,),
    ).fetchall()
    connection.close()
    if len(approved) != 38:
        raise RuntimeError(f"预期38张已通过图片，实际{len(approved)}张")
    approved_map = {(row["sku"], row["image_order"]): row for row in approved}

    report = json.loads(REPORT.read_text(encoding="utf-8"))
    report["status"] = "已完成"
    report["summary"] = "SKU总数5；用户明确批准全部当前有效图片；已通过38张，待审核0张"
    report["updated_at"] = NOW
    for task in report["tasks"]:
        task["status"] = "已完成"
        task["block_reason"] = None
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for job in manifest["jobs"]:
        row = approved_map.get((job["sku"], int(job["order"])))
        if not row:
            raise RuntimeError(f"任务缺少已通过输出: {job['sku']} order {job['order']}")
        job["version"] = row["version"]
        job["job_id"] = f"{DATE}:{job['sku']}:{job['order']}:v{row['version']}"
        job["output"] = row["file_path"]
        job["status"] = "已通过"
    manifest["ready"] = 0
    manifest["registered"] = 38
    manifest["approved"] = 38
    manifest["updated_at"] = NOW
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"report": "已完成", "approved": 38, "pending": 0}, ensure_ascii=False))


if __name__ == "__main__":
    main()
