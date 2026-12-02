from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter


SOURCES = {
    "MH-5716-2 Rosa": Path(r"E:\墨西哥电商商品作图\输入\商品原图\2026-11-22\MH-5716-2 Rosa\60f4ac9e28a14726a16b6314ce8374d3.jpg"),
    "MH-5716-3 Lavanda": Path(r"E:\墨西哥电商商品作图\输入\商品原图\2026-11-22\MH-5716-3 Lavanda\252312d0caa144ce9f17e6b424ac53f4.jpg"),
    "MH-5716-4 bambu": Path(r"E:\墨西哥电商商品作图\输入\商品原图\2026-11-22\MH-5716-4 bambu\413cfef560af49f48b4725b705c708b7.jpg"),
    "MH-5716-5 toalla": Path(r"E:\墨西哥电商商品作图\输入\商品原图\2026-11-22\MH-5716-5 toalla\7262672fc5274b5d88d56dba815249a4.jpg"),
}


def cutout(path: Path) -> Image.Image:
    image = Image.open(path).convert("RGBA")
    rgb = image.convert("RGB")
    white = Image.new("RGB", rgb.size, "white")
    diff = ImageChops.difference(rgb, white).convert("L")
    alpha = diff.point(lambda value: 0 if value <= 5 else min(255, int((value - 5) * 8.5)))
    alpha = alpha.filter(ImageFilter.GaussianBlur(0.45))
    image.putalpha(alpha)
    bbox = alpha.getbbox()
    if bbox is None:
        raise RuntimeError(f"无法提取商品：{path}")
    return image.crop(bbox)


def fit_height(image: Image.Image, height: int) -> Image.Image:
    width = round(image.width * height / image.height)
    return image.resize((width, height), Image.Resampling.LANCZOS)


def add_product(canvas: Image.Image, product: Image.Image, center_x: int, base_y: int, height: int) -> None:
    product = fit_height(product, height)
    x = round(center_x - product.width / 2)
    y = base_y - product.height
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(shadow)
    radius_x = max(45, round(product.width * 0.48))
    draw.ellipse(
        (center_x - radius_x, base_y - 25, center_x + radius_x, base_y + 18),
        fill=(76, 45, 24, 78),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(14))
    canvas.alpha_composite(shadow)
    canvas.alpha_composite(product, (x, y))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--background", type=Path, required=True)
    parser.add_argument("--foreground-sku", choices=list(SOURCES), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    canvas = Image.open(args.background).convert("RGB").resize((1200, 1200), Image.Resampling.LANCZOS).convert("RGBA")
    products = {sku: cutout(path) for sku, path in SOURCES.items()}
    others = [sku for sku in SOURCES if sku != args.foreground_sku]
    for sku, x in zip(others, (150, 790, 1040)):
        add_product(canvas, products[sku], x, 955, 500)
    add_product(canvas, products[args.foreground_sku], 470, 1115, 645)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(args.output, "JPEG", quality=94, optimize=True, progressive=True)


if __name__ == "__main__":
    main()
