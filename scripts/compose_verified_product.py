from __future__ import annotations

import argparse
from collections import deque
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont


def extract_product(source: Path, crop: tuple[int, int, int, int]) -> Image.Image:
    image = Image.open(source).convert("RGB").crop(crop)
    width, height = image.size
    pixels = image.load()
    background = [[False] * width for _ in range(height)]
    queue: deque[tuple[int, int]] = deque()

    def candidate(x: int, y: int) -> bool:
        red, green, blue = pixels[x, y]
        return min(red, green, blue) >= 238 and max(red, green, blue) - min(red, green, blue) <= 18

    for x in range(width):
        for y in (0, height - 1):
            if candidate(x, y) and not background[y][x]:
                background[y][x] = True
                queue.append((x, y))
    for y in range(height):
        for x in (0, width - 1):
            if candidate(x, y) and not background[y][x]:
                background[y][x] = True
                queue.append((x, y))

    while queue:
        x, y = queue.popleft()
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < width and 0 <= ny < height and not background[ny][nx] and candidate(nx, ny):
                background[ny][nx] = True
                queue.append((nx, ny))

    alpha = Image.new("L", (width, height), 255)
    alpha_pixels = alpha.load()
    for y in range(height):
        for x in range(width):
            if background[y][x]:
                alpha_pixels[x, y] = 0
    alpha = alpha.filter(ImageFilter.GaussianBlur(0.45))
    result = image.convert("RGBA")
    result.putalpha(alpha)
    bbox = alpha.getbbox()
    if bbox:
        result = result.crop(bbox)
    return result


def fit_height(image: Image.Image, target_height: int) -> Image.Image:
    target_width = max(1, round(image.width * target_height / image.height))
    return image.resize((target_width, target_height), Image.Resampling.LANCZOS)


def place_with_shadow(canvas: Image.Image, product: Image.Image, xy: tuple[int, int]) -> None:
    shadow = Image.new("RGBA", product.size, (0, 0, 0, 0))
    shadow.putalpha(product.getchannel("A").filter(ImageFilter.GaussianBlur(12)).point(lambda value: value * 45 // 255))
    dark = Image.new("RGBA", product.size, (45, 34, 24, 0))
    dark.putalpha(shadow.getchannel("A"))
    canvas.alpha_composite(dark, (xy[0] + 10, xy[1] + 14))
    canvas.alpha_composite(product, xy)


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        Path("C:/Windows/Fonts/segoeui.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return ImageFont.truetype(str(candidate), size=size)
    return ImageFont.load_default()


def render(
    source: Path,
    crop: tuple[int, int, int, int],
    background: Path,
    output: Path,
    image_type: str,
    capacity: str,
    dimensions: str,
) -> None:
    canvas = Image.open(background).convert("RGB").resize((1200, 1200), Image.Resampling.LANCZOS).convert("RGBA")
    product = extract_product(source, crop)
    draw = ImageDraw.Draw(canvas)
    color = (74, 65, 56, 255)

    if image_type == "main":
        product = fit_height(product, 900)
        xy = ((1200 - product.width) // 2, 245)
    elif image_type == "detail":
        product = fit_height(product, 1260)
        xy = (560 - product.width // 2, 40)
    elif image_type == "size":
        product = fit_height(product, 760)
        xy = (780 - product.width // 2, 365)
        draw.text((95, 470), "CAPACIDAD", font=load_font(27), fill=color)
        draw.text((95, 515), capacity, font=load_font(58), fill=color)
        draw.line((95, 610, 390, 610), fill=(125, 112, 98, 180), width=2)
        draw.text((95, 645), "TAMAÑO", font=load_font(27), fill=color)
        draw.text((95, 690), dimensions, font=load_font(42), fill=color)
    elif image_type == "contents":
        product = fit_height(product, 650)
        xy = (820 - product.width // 2, 470)
        draw.text((110, 520), "CONTENIDO", font=load_font(31), fill=color)
        draw.text((110, 575), "1 pieza", font=load_font(55), fill=color)
        draw.text((110, 655), "Difusor con varillas", font=load_font(28), fill=color)
    elif image_type == "scene":
        product = fit_height(product, 500)
        xy = (790 - product.width // 2, 585)
    else:
        raise ValueError(f"Unknown image type: {image_type}")

    place_with_shadow(canvas, product, xy)
    output.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(output, "JPEG", quality=95, optimize=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--crop", nargs=4, type=int, required=True)
    parser.add_argument("--background", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--type", choices=["main", "detail", "size", "contents", "scene"], required=True)
    parser.add_argument("--capacity", required=True)
    parser.add_argument("--dimensions", required=True)
    args = parser.parse_args()
    render(
        args.source,
        tuple(args.crop),
        args.background,
        args.output,
        args.type,
        args.capacity,
        args.dimensions,
    )


if __name__ == "__main__":
    main()
