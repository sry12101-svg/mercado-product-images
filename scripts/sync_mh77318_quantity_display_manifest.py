from __future__ import annotations

import json
from datetime import datetime, timezone, timedelta
from pathlib import Path


ROOT = Path(r"E:\墨西哥电商商品作图")
DATE = "2026-11-28"
SKU = "MH-77318"
MANIFEST = ROOT / "输出" / "Codex生图任务" / f"{DATE}.json"
PENDING = ROOT / "输出" / "商品图" / DATE / SKU / "待审核"
NOW = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def main() -> None:
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for job in data.get("jobs", []):
        if job.get("sku") != SKU:
            continue
        order = int(job["order"])
        version = 1 if order == 5 else 2
        output = PENDING / f"{order:02d}_v{version}.jpeg"
        if not output.exists():
            raise RuntimeError(f"缺少当前待审核文件: {output}")
        job["version"] = version
        job["job_id"] = f"{DATE}:{SKU}:{order}:v{version}"
        job["output"] = str(output)
        job["status"] = "已登记待审核"

    data["registered"] = sum(
        1 for job in data.get("jobs", []) if Path(job["output"]).exists()
    )
    data["ready"] = sum(
        1 for job in data.get("jobs", []) if job.get("status") == "等待Codex生图"
    )
    data["updated_at"] = NOW
    MANIFEST.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"MH-77318清单已同步；当前已登记文件数: {data['registered']}")


if __name__ == "__main__":
    main()
