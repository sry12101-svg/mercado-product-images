from pathlib import Path
import sqlite3


ROOT = Path(r"E:\墨西哥电商商品作图")
DATABASE = ROOT / "数据库" / "product_image.db"
REPAIRS = {
    322: "MH-5716-8 vainilla",
    327: "MH-5716-9 Coco",
    332: "MH-5717-0 ciruela roja",
    337: "MH-5717-1 spa",
}


def main() -> None:
    connection = sqlite3.connect(DATABASE)
    try:
        for output_id, sku in REPAIRS.items():
            row = connection.execute(
                "SELECT review_status, file_path FROM output_image WHERE output_id=?",
                (output_id,),
            ).fetchone()
            if row is None:
                raise RuntimeError(f"Missing output record: {output_id}")
            review_status, old_path = row
            expected_suffix = str(Path(sku) / "已通过" / "04.jpeg")
            if review_status != "需重做" or not old_path.endswith(expected_suffix):
                raise RuntimeError(
                    f"Unexpected record state for {output_id}: {review_status}, {old_path}"
                )
            history_path = (
                ROOT / "数据库" / "生图历史" / "2026-11-14" / sku / "04_v1.jpeg"
            )
            if not history_path.is_file():
                raise FileNotFoundError(history_path)
            connection.execute(
                """
                UPDATE output_image
                SET file_name=?, file_path=?, updated_at=datetime('now', '+8 hours')
                WHERE output_id=?
                """,
                (history_path.name, str(history_path), output_id),
            )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    main()
