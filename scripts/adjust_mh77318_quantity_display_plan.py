from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path

from mexico_product_imaging.pipeline import get_job_context


ROOT = Path(r"E:\墨西哥电商商品作图")
DATE = "2026-11-28"
SKU = "MH-77318"
DB = ROOT / "数据库" / "product_image.db"
PLAN = ROOT / "输出" / "商品图" / DATE / SKU / "生图计划.json"
BACKUP = ROOT / "版本备份" / "2026-11-28_MH-77318数量展示调整前"
NOW = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")

REQUIREMENTS = {
    1: "纯白无缝背景、柔和自然侧光和真实接触阴影，只展示1片深绿色长方形薄片百洁布作为商品代表；不得展示十片阵列，不得出现数量文字、促销文字、水印或二维码。商品完整清晰、边缘自然，无抠图粘贴感、硬边、光晕或悬浮。完整10片销售数量仅在第5张包装清单图表达。",
    2: "用同一片深绿色长方形薄片百洁布呈现2至3个有原图依据的观察角度，明确为同一片的多角度版式而非多件套；不得展示十片阵列，不得标注包装数量，不推测隐藏结构。",
    3: "只使用1片深绿色长方形薄片百洁布做微距细节特写，真实表现可见的均匀纤维纹理、薄片厚度和边缘；不得展示额外百洁布、十片阵列或数量文字，不得虚构材质功效。",
    4: "只展示1片深绿色长方形薄片百洁布并标注每片已确认尺寸15 × 10 × 0.6 cm；尺寸线必须对应真实长、宽、厚度，清楚注明为单片尺寸。不得展示十片阵列或包装数量文字，尺寸与包装数量不得混淆。",
    6: "只展示1片深绿色长方形薄片百洁布在正常清洗锅具或餐具的使用状态，可用简洁西语说明已确认用途；不得在台面摆放额外9片，不得展示十片阵列或包装数量，不使用特效夸大效果。",
    7: "只展示1片深绿色长方形薄片百洁布在真实厨房清洁场景中的正常使用方式；商品与手掌、锅具、水槽比例可信，光线、透视和接触关系一致。不得在台面摆放额外百洁布，不得展示十片阵列或包装数量文字，道具不表示订单包含。",
}


def main() -> None:
    BACKUP.mkdir(parents=True, exist_ok=True)
    if not (BACKUP / DB.name).exists():
        shutil.copy2(DB, BACKUP / DB.name)
    if not (BACKUP / PLAN.name).exists():
        shutil.copy2(PLAN, BACKUP / PLAN.name)

    connection = sqlite3.connect(DB)
    try:
        row = connection.execute(
            """
            SELECT t.task_id FROM sku_task t JOIN batch b ON b.batch_id=t.batch_id
            WHERE b.batch_date=? AND t.sku=?
            """,
            (DATE, SKU),
        ).fetchone()
        if not row:
            raise RuntimeError("找不到目标SKU任务")
        task_id = row[0]
        for order, requirement in REQUIREMENTS.items():
            cursor = connection.execute(
                "UPDATE image_plan SET requirement=?, review_status='待审核', updated_at=? WHERE task_id=? AND image_order=?",
                (requirement, NOW, task_id, order),
            )
            if cursor.rowcount != 1:
                raise RuntimeError(f"第{order}张计划更新数量异常: {cursor.rowcount}")
        connection.execute(
            "UPDATE sku_task SET status='待审核', block_reason=NULL, updated_at=? WHERE task_id=?",
            (NOW, task_id),
        )
        connection.commit()
    finally:
        connection.close()

    plan_data = json.loads(PLAN.read_text(encoding="utf-8"))
    for item in plan_data["plans"]:
        order = item["image_order"]
        if order in REQUIREMENTS:
            item["requirement"] = REQUIREMENTS[order]
            item["review_status"] = "待审核"
    PLAN.write_text(json.dumps(plan_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    contexts = {}
    for order in REQUIREMENTS:
        context = get_job_context(ROOT, DATE, SKU, order)
        contexts[str(order)] = {
            "image_type": context["image_type"],
            "rule_set_hash": context["rule_set_hash"],
            "requirement": context["requirement"],
        }
    print(json.dumps(contexts, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
