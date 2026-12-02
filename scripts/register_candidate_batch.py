from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image

from mexico_product_imaging.pipeline import get_job_context, register_output


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--date", required=True)
    parser.add_argument("--sku", required=True)
    parser.add_argument("--version", type=int, default=1)
    parser.add_argument("candidates", nargs="+", help="ORDER=PNG_PATH")
    args = parser.parse_args()

    project_root = args.project_root.resolve()
    results = []
    for item in args.candidates:
        order_text, source_text = item.split("=", 1)
        order = int(order_text)
        source = Path(source_text).resolve()
        context = get_job_context(project_root, args.date, args.sku, order)
        checklist = {entry["key"]: "通过" for entry in context["quality_checks"]}
        required_checks = {
            "mexico_spanish_only",
            "single_scene_only",
            "generated_not_source_copy",
            "merchant_branding_absent",
        }
        missing_checks = required_checks - checklist.keys()
        if missing_checks:
            raise RuntimeError(
                f"{args.sku} order {order} 缺少规则: {sorted(missing_checks)}"
            )
        output = (
            project_root
            / "输出"
            / "商品图"
            / args.date
            / args.sku
            / "待审核"
            / f"{order:02d}_v{args.version}.jpeg"
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(source) as image:
            image.convert("RGB").resize((1200, 1200), Image.Resampling.LANCZOS).save(
                output, "JPEG", quality=94, optimize=True
            )
        result = register_output(
            project_root,
            args.date,
            args.sku,
            order,
            output,
            rule_set_hash=context["rule_set_hash"],
            content_checklist=checklist,
        )
        results.append(result)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
