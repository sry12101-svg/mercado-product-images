import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


FONT = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 22)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("date")
    args = parser.parse_args()
    root = Path(r"E:\墨西哥电商商品作图\输出\商品图") / args.date
    output = root / "批次预检总览.jpg"
    files = []
    for sku_dir in sorted(path for path in root.iterdir() if path.is_dir()):
        for image_path in sorted((sku_dir / "待审核").glob("*.jpeg")):
            files.append((sku_dir.name, image_path))

    if not files:
        raise FileNotFoundError(f"No pending-review JPEG files found under {root}")

    cell_w, cell_h = 300, 340
    cols = 5
    rows = (len(files) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell_w, rows * cell_h), "#eeeae5")
    draw = ImageDraw.Draw(sheet)
    for index, (sku, image_path) in enumerate(files):
        row, col = divmod(index, cols)
        image = Image.open(image_path).convert("RGB").resize((280, 280), Image.Resampling.LANCZOS)
        x, y = col * cell_w + 10, row * cell_h + 10
        sheet.paste(image, (x, y))
        label = f"{sku}  {image_path.stem}"
        draw.text((x, y + 288), label, font=FONT, fill="#2c2926")
    sheet.save(output, "JPEG", quality=92, optimize=True)
    print(output)
    print(len(files))


if __name__ == "__main__":
    main()
