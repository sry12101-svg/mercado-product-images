from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "输入" / "商品原图" / "2026-11-27" / "10403"
OUT = ROOT / "输出" / "精确排版" / "2026-11-27" / "10403"
OUT.mkdir(parents=True, exist_ok=True)


def fit(image: Image.Image, size: tuple[int, int], color=(255, 255, 255)) -> Image.Image:
    canvas = Image.new("RGB", size, color)
    copy = image.copy()
    copy.thumbnail(size, Image.Resampling.LANCZOS)
    canvas.paste(copy, ((size[0] - copy.width) // 2, (size[1] - copy.height) // 2))
    return canvas


def product_layer() -> Image.Image:
    source = Image.open(SRC / "e5387fc61eb0404bacd33f57ecfd7c65.jpg").convert("RGBA")
    mask = Image.new("L", source.size, 0)
    draw = ImageDraw.Draw(mask)
    draw.polygon([(345, 245), (995, 385), (855, 885), (125, 715), (195, 595)], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(0.7))
    source.putalpha(mask)
    crop = source.crop((105, 220, 1010, 900))
    return crop.rotate(-12.3, expand=True, resample=Image.Resampling.BICUBIC)


def paste_product(canvas: Image.Image, max_size: tuple[int, int], y: int) -> None:
    product = product_layer()
    product.thumbnail(max_size, Image.Resampling.LANCZOS)
    x = (canvas.width - product.width) // 2
    canvas.alpha_composite(product, (x, y))


font_path = Path("C:/Windows/Fonts/arial.ttf")
font_bold_path = Path("C:/Windows/Fonts/arialbd.ttf")

# 01: exact product identity on a pure white background.
main = Image.new("RGBA", (1200, 1200), "white")
paste_product(main, (1040, 820), 190)
main.convert("RGB").save(OUT / "01.png")

# 02: use the original Spanish multi-view source without regenerating its markings.
multi = Image.open(SRC / "6d98d4f463a5443296c0fafd01302fba.jpg").convert("RGB")
multi.resize((1200, 1200), Image.Resampling.LANCZOS).save(OUT / "02.png")

# 03: exact source crops for the rolled edge and printed scale details.
detail_source = Image.open(SRC / "6d98d4f463a5443296c0fafd01302fba.jpg").convert("RGB")
detail = Image.new("RGB", (1200, 1200), (248, 246, 242))
top = detail_source.crop((20, 300, 590, 900))
bottom = detail_source.crop((610, 150, 1170, 630))
detail.paste(fit(top, (1160, 540), (248, 246, 242)), (20, 30))
detail.paste(fit(bottom, (1160, 540), (248, 246, 242)), (20, 630))
detail.save(OUT / "03.png")

# 04: only the non-conflicting 15 cm width is stated.
dimensions = Image.new("RGBA", (1200, 1200), (246, 241, 233, 255))
paste_product(dimensions, (980, 720), 170)
draw = ImageDraw.Draw(dimensions)
font = ImageFont.truetype(str(font_path), 52)
line_y = 965
draw.line((175, line_y, 1025, line_y), fill=(52, 52, 52), width=4)
draw.polygon([(175, line_y), (195, line_y - 12), (195, line_y + 12)], fill=(52, 52, 52))
draw.polygon([(1025, line_y), (1005, line_y - 12), (1005, line_y + 12)], fill=(52, 52, 52))
label = "Ancho: 15 cm"
box = draw.textbbox((0, 0), label, font=font)
draw.text(((1200 - (box[2] - box[0])) / 2, 1010), label, font=font, fill=(52, 52, 52))
dimensions.convert("RGB").save(OUT / "04.png")

# 05: original source photography with a clean Spanish quantity band.
scene = Image.open(SRC / "394d748f611b481b8043442ccae5101e.jpg").convert("RGB")
scene = scene.resize((1200, 1200), Image.Resampling.LANCZOS)
draw = ImageDraw.Draw(scene)
font = ImageFont.truetype(str(font_bold_path), 48)
draw.rectangle((0, 0, 1200, 235), fill=(250, 246, 239))
draw.rounded_rectangle((60, 70, 540, 160), radius=36, fill=(255, 252, 247), outline=(152, 82, 55), width=3)
draw.text((92, 88), "Contenido: 1 pieza", font=font, fill=(110, 48, 35))
scene.save(OUT / "05.png")

# 06: original Spanish function graphic.
Image.open(SRC / "6d98d4f463a5443296c0fafd01302fba.jpg").convert("RGB").resize(
    (1200, 1200), Image.Resampling.LANCZOS
).save(OUT / "06.png")

# 07: original Spanish bakery scene.
Image.open(SRC / "394d748f611b481b8043442ccae5101e.jpg").convert("RGB").resize(
    (1200, 1200), Image.Resampling.LANCZOS
).save(OUT / "07.png")

print(OUT)
