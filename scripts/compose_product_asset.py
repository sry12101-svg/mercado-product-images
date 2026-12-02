from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont


FONT_REGULAR = Path(r"C:\Windows\Fonts\segoeui.ttf")
FONT_SEMIBOLD = Path(r"C:\Windows\Fonts\seguisb.ttf")


def cutout(path: Path) -> Image.Image:
    image = Image.open(path).convert("RGBA")
    rgb = image.convert("RGB")
    diff = ImageChops.difference(rgb, Image.new("RGB", rgb.size, "white")).convert("L")
    alpha = diff.point(lambda value: 0 if value <= 5 else min(255, int((value - 5) * 8.5)))
    alpha = alpha.filter(ImageFilter.GaussianBlur(0.45))
    image.putalpha(alpha)
    bbox = alpha.getbbox()
    if bbox is None:
        raise RuntimeError(f"无法提取商品：{path}")
    return image.crop(bbox)


def resize_height(image: Image.Image, height: int) -> Image.Image:
    return image.resize((round(image.width * height / image.height), height), Image.Resampling.LANCZOS)


def paste_with_shadow(canvas: Image.Image, product: Image.Image, center_x: int, base_y: int, height: int) -> None:
    product = resize_height(product, height)
    x = round(center_x - product.width / 2)
    y = base_y - product.height
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(shadow)
    radius_x = max(55, round(product.width * 0.5))
    draw.ellipse((center_x - radius_x, base_y - 27, center_x + radius_x, base_y + 20), fill=(65, 40, 22, 82))
    canvas.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(16)))
    canvas.alpha_composite(product, (x, y))


def draw_text_block(canvas: Image.Image, kind: str) -> None:
    draw = ImageDraw.Draw(canvas)
    dark = (68, 60, 54, 255)
    muted = (101, 91, 83, 255)
    title = ImageFont.truetype(str(FONT_SEMIBOLD), 34)
    large = ImageFont.truetype(str(FONT_REGULAR), 66)
    body = ImageFont.truetype(str(FONT_REGULAR), 36)
    if kind == "size":
        draw.text((78, 440), "CAPACIDAD", font=title, fill=muted)
        draw.text((78, 492), "30 ml", font=large, fill=dark)
        draw.line((80, 584, 390, 584), fill=(135, 122, 111, 190), width=2)
    elif kind == "contents":
        draw.text((76, 430), "CONTENIDO", font=title, fill=muted)
        draw.text((76, 490), "1 frasco", font=large, fill=dark)
        draw.text((78, 585), "+ 6 varillas", font=body, fill=muted)
        draw.line((80, 650, 380, 650), fill=(135, 122, 111, 190), width=2)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--background", type=Path, required=True)
    parser.add_argument("--product", type=Path, required=True)
    parser.add_argument("--kind", choices=["detail", "size", "contents", "scene"], required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    canvas = Image.open(args.background).convert("RGB").resize((1200, 1200), Image.Resampling.LANCZOS).convert("RGBA")
    product = cutout(args.product)
    if args.kind == "detail":
        top = round(product.height * 0.22)
        detail = product.crop((0, top, product.width, product.height))
        paste_with_shadow(canvas, detail, 660, 1170, 1040)
    elif args.kind == "size":
        draw_text_block(canvas, "size")
        paste_with_shadow(canvas, product, 900, 1090, 850)
    elif args.kind == "contents":
        draw_text_block(canvas, "contents")
        paste_with_shadow(canvas, product, 870, 1090, 820)
    else:
        paste_with_shadow(canvas, product, 665, 1110, 830)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(args.output, "JPEG", quality=94, optimize=True, progressive=True)


if __name__ == "__main__":
    main()
