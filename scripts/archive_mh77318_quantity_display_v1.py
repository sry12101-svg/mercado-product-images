from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path


ROOT = Path(r"E:\墨西哥电商商品作图")
DATE = "2026-11-28"
SKU = "MH-77318"
ORDERS = (1, 2, 3, 4, 6, 7)
DB = ROOT / "数据库" / "product_image.db"
PENDING = ROOT / "输出" / "商品图" / DATE / SKU / "待审核"
HISTORY = ROOT / "数据库" / "生图历史" / DATE / SKU / "quantity_display_adjustment"
NOW = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def main() -> None:
    HISTORY.mkdir(parents=True, exist_ok=True)
    moves: list[tuple[int, Path, Path]] = []
    for order in ORDERS:
        source = PENDING / f"{order:02d}_v1.jpeg"
        destination = HISTORY / f"{order:02d}_v1_full_10pcs_display.jpeg"
        if not source.exists():
            raise RuntimeError(f"缺少待替代旧图: {source}")
        if destination.exists():
            raise RuntimeError(f"归档目标已存在: {destination}")
        moves.append((order, source, destination))

    for _, source, destination in moves:
        shutil.move(str(source), str(destination))

    connection = sqlite3.connect(DB)
    try:
        for order, _, destination in moves:
            cursor = connection.execute(
                """
                UPDATE output_image
                SET file_path=?, review_status='已替代', review_reason=?, updated_at=?
                WHERE output_id=(
                    SELECT o.output_id FROM output_image o
                    JOIN image_plan p ON p.plan_id=o.plan_id
                    JOIN sku_task t ON t.task_id=o.task_id
                    JOIN batch b ON b.batch_id=t.batch_id
                    WHERE b.batch_date=? AND t.sku=? AND p.image_order=? AND o.version=1
                    ORDER BY o.output_id DESC LIMIT 1
                )
                """,
                (str(destination), "用户确认仅一张图片展示完整10片数量；旧版已替代", NOW, DATE, SKU, order),
            )
            if cursor.rowcount != 1:
                raise RuntimeError(f"第{order}张旧输出登记更新数量异常: {cursor.rowcount}")
        connection.commit()
    except Exception:
        connection.rollback()
        for _, source, destination in reversed(moves):
            if destination.exists() and not source.exists():
                shutil.move(str(destination), str(source))
        raise
    finally:
        connection.close()

    print(f"已归档旧图 {len(moves)} 张；第5张数量图保留")


if __name__ == "__main__":
    main()
