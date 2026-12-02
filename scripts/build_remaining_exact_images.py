import json
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont


ROOT = Path(r"E:\墨西哥电商商品作图")
SRC = ROOT / "输入" / "商品原图" / "2026-11-27"
OUT = ROOT / "输出" / "精确排版" / "2026-11-27"
SIZE = (1200, 1200)


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    name = "arialbd.ttf" if bold else "arial.ttf"
    return ImageFont.truetype(str(Path(r"C:\Windows\Fonts") / name), size)


def cover(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    src = img.convert("RGB")
    scale = max(size[0] / src.width, size[1] / src.height)
    resized = src.resize((round(src.width * scale), round(src.height * scale)), Image.Resampling.LANCZOS)
    left = (resized.width - size[0]) // 2
    top = (resized.height - size[1]) // 2
    return resized.crop((left, top, left + size[0], top + size[1]))


def contain(img: Image.Image, size: tuple[int, int], bg=(250, 250, 248)) -> Image.Image:
    src = img.convert("RGB")
    scale = min(size[0] / src.width, size[1] / src.height)
    resized = src.resize((round(src.width * scale), round(src.height * scale)), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", size, bg)
    canvas.paste(resized, ((size[0] - resized.width) // 2, (size[1] - resized.height) // 2))
    return canvas


def panel(canvas: Image.Image, img: Image.Image, box: tuple[int, int, int, int]) -> None:
    x1, y1, x2, y2 = box
    fitted = cover(img, (x2 - x1, y2 - y1))
    mask = Image.new("L", fitted.size, 255)
    canvas.paste(fitted, (x1, y1), mask)


def title(canvas: Image.Image, text: str, y: int = 55, size: int = 44) -> None:
    draw = ImageDraw.Draw(canvas)
    f = font(size, True)
    box = draw.textbbox((0, 0), text, font=f)
    x = (canvas.width - (box[2] - box[0])) // 2
    draw.text((x, y), text, font=f, fill=(41, 61, 54))


def save(img: Image.Image, sku: str, order: int) -> None:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    env["PYTHONUTF8"] = "1"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "mexico_product_imaging",
            "job-context",
            "--project-root",
            str(ROOT),
            "--date",
            "2026-11-27",
            "--sku",
            sku,
            "--order",
            str(order),
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
    )
    context = json.loads(result.stdout)
    checks = {item["key"] for item in context["quality_checks"]}
    if "mexico_spanish_only" not in checks or "不得出现中文" not in context["prompt"]:
        raise RuntimeError(f"Missing current Spanish-only rule for {sku} image {order}")
    folder = OUT / sku
    folder.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(folder / f"{order:02d}.png", quality=96)


def build_91095() -> None:
    folder = SRC / "ME-91095-3"
    raw = Image.open(folder / "fe98419a23e9423d89cba4497279f152.jpg")
    holder = Image.open(folder / "0fcb79060b934af5952d3d6f95b67286.jpg")
    spoon = Image.open(folder / "49597ae265574547a63120b26321c2dc.jpg")
    cooking = Image.open(folder / "f26b946433354a04885139f3ea4272d4.jpg")

    # Exact flat-lay crop: eleven tools plus the holder, with no source Chinese text.
    flat = raw.crop((710, 225, 1275, 805))
    main = raw.crop((20, 145, 700, 895)).convert("RGB")
    pixels = main.load()
    for y in range(main.height):
        for x in range(main.width):
            r, g, b = pixels[x, y]
            annotation_zone = x < 150 or y < 130 or y > 720 or (x > 620 and y > 480)
            if annotation_zone and r > 140 and r > g + 2 and r > b + 2:
                pixels[x, y] = (255, 255, 255)
    main_canvas = contain(main, SIZE, (255, 255, 255))
    draw = ImageDraw.Draw(main_canvas)
    draw.rectangle((0, 0, 1200, 135), fill=(255, 255, 255))
    draw.rectangle((0, 0, 165, 1200), fill=(255, 255, 255))
    final_pixels = main_canvas.load()
    for y in range(1020, 1200):
        for x in range(1200):
            r, g, b = final_pixels[x, y]
            if r > 145 and g < 190 and b < 190 and r > g + 5 and r > b + 5:
                final_pixels[x, y] = (255, 255, 255)
    save(contain(flat, SIZE, (255, 255, 255)), "ME-91095-3", 1)

    c2 = Image.new("RGB", SIZE, (244, 240, 232))
    panel(c2, holder, (45, 45, 580, 1155))
    panel(c2, flat, (620, 45, 1155, 1155))
    save(c2, "ME-91095-3", 2)

    c3 = Image.new("RGB", SIZE, (248, 246, 241))
    panel(c3, spoon, (45, 45, 770, 1155))
    # Exact source crops show the whisk, tongs, brush and pasta server without added claims.
    upper = raw.crop((700, 225, 1275, 520))
    lower = raw.crop((700, 500, 1120, 805))
    panel(c3, upper, (810, 45, 1155, 565))
    panel(c3, lower, (810, 635, 1155, 1155))
    save(c3, "ME-91095-3", 3)

    # The original measurement diagram is retained without the Chinese inventory strip.
    measured = raw.crop((20, 145, 700, 895))
    c4 = contain(measured, SIZE, (250, 248, 243))
    save(c4, "ME-91095-3", 4)

    c5 = Image.new("RGB", SIZE, (243, 239, 231))
    panel(c5, flat, (80, 150, 1120, 1110))
    title(c5, "Contenido: 12 piezas", 54, 46)
    save(c5, "ME-91095-3", 5)

    c6 = Image.new("RGB", SIZE, (248, 246, 241))
    title(c6, "Para cocinar, servir, mezclar y sujetar", 45, 40)
    panel(c6, cooking, (45, 125, 585, 1155))
    panel(c6, spoon, (615, 125, 1155, 1155))
    save(c6, "ME-91095-3", 6)

    save(cover(cooking, SIZE), "ME-91095-3", 7)


def build_91445() -> None:
    folder = SRC / "ME-91445"
    package = Image.open(folder / "3cc1d14a51554228a13c4aedb65652e3.jpg")
    c = Image.new("RGB", SIZE, (245, 240, 231))
    # Keep the real package, manual, cable and chopper exactly as photographed.
    panel(c, package.crop((100, 200, 2950, 2800)), (65, 150, 1135, 1135))
    title(c, "Contenido: picadora, cable USB, manual y caja", 52, 38)
    save(c, "ME-91445", 5)


def build_91756() -> None:
    folder = SRC / "ME-91756-2"
    raw = Image.open(folder / "4c7b23420e3049989ec98ac20ce80eb4.jpg")

    c3 = Image.new("RGB", SIZE, (247, 244, 238))
    top = raw.crop((235, 215, 520, 500))
    glass = raw.crop((220, 435, 535, 815))
    scene = raw.crop((710, 245, 1015, 785))
    panel(c3, top, (45, 45, 565, 565))
    panel(c3, glass, (45, 635, 565, 1155))
    panel(c3, scene, (635, 45, 1155, 1155))
    save(c3, "ME-91756-2", 3)

    single = raw.crop((220, 205, 540, 795))
    c5 = Image.new("RGB", SIZE, (244, 239, 230))
    fitted = contain(single, (960, 960), (255, 255, 255))
    c5.paste(fitted, (120, 150))
    title(c5, "Contenido: 1 molinillo", 55, 46)
    save(c5, "ME-91756-2", 5)



if __name__ == "__main__":
    build_91095()
    build_91445()
    build_91756()
