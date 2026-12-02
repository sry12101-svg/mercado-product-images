from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone, timedelta
from pathlib import Path


ROOT = Path(r"E:\墨西哥电商商品作图")
BACKUP = ROOT / "版本备份" / "2026-11-28_MH-77318归并前"
SKU = "MH-77318"
NOW = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def backup(path: Path) -> None:
    BACKUP.mkdir(parents=True, exist_ok=True)
    destination = BACKUP / path.name
    if not destination.exists():
        shutil.copy2(path, destination)


def main() -> None:
    report_28_path = ROOT / "输出" / "批次报告" / "2026-11-28.json"
    report_29_path = ROOT / "输出" / "批次报告" / "2026-11-29.json"
    manifest_28_path = ROOT / "输出" / "Codex生图任务" / "2026-11-28.json"
    manifest_29_path = ROOT / "输出" / "Codex生图任务" / "2026-11-29.json"
    for path in (report_28_path, report_29_path, manifest_28_path, manifest_29_path):
        backup(path)

    report_28 = load(report_28_path)
    task_28 = next(task for task in report_28["tasks"] if task["sku"] == SKU)
    task_28["status"] = "待审核"
    task_28["block_reason"] = None
    task_28["planned_image_count"] = 7
    report_28["status"] = "处理中"
    report_28["summary"] = "SKU总数5，可处理5，阻塞0；MH-77318十片装更正结果已归并至本批次"
    report_28["updated_at"] = NOW
    save(report_28_path, report_28)

    report_29 = load(report_29_path)
    task_29 = next(task for task in report_29["tasks"] if task["sku"] == SKU)
    task_29["status"] = "已替代"
    task_29["block_reason"] = "十片装更正结果已归并至2026-11-28原批次"
    report_29["status"] = "已替代"
    report_29["summary"] = "本批次MH-77318更正结果已归并至2026-11-28；仅保留追溯记录"
    report_29["updated_at"] = NOW
    save(report_29_path, report_29)

    manifest_28 = load(manifest_28_path)
    registered = 0
    for job in manifest_28.get("jobs", []):
        output = Path(job["output"])
        if output.exists():
            job["status"] = "已登记待审核"
            registered += 1
    manifest_28["registered"] = registered
    manifest_28["ready"] = sum(1 for job in manifest_28.get("jobs", []) if job["status"] == "等待Codex生图")
    manifest_28["updated_at"] = NOW
    save(manifest_28_path, manifest_28)

    manifest_29 = load(manifest_29_path)
    for job in manifest_29.get("jobs", []):
        if job.get("sku") == SKU:
            job["status"] = "已替代并归并至2026-11-28"
    manifest_29["ready"] = 0
    manifest_29["registered"] = 0
    manifest_29["updated_at"] = NOW
    save(manifest_29_path, manifest_29)

    print(json.dumps({
        "report_2026_11_28": task_28["status"],
        "report_2026_11_29": task_29["status"],
        "manifest_2026_11_28_registered": registered,
        "approved": False,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
