from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from openpyxl import load_workbook


WORKBOOK = Path(r"E:\墨西哥电商商品作图\标题文案\2026-11-28.xlsx")
TARGET_SKU = "MH-77318"
NEW_TITLE = "Fibra Verde para Cocina 10 Piezas 15 x 10 cm"
NEW_DESCRIPTION = (
    "Descripción principal: Paquete de 10 fibras verdes rectangulares y delgadas "
    "para tallar ollas, sartenes y platos en la cocina.\n\n"
    "Puntos destacados:\n"
    "• Contenido: 10 piezas.\n"
    "• Medidas por pieza: 15 × 10 × 0.6 cm.\n"
    "• Formato rectangular, plano y de color verde.\n"
    "• Superficie visible de textura fibrosa uniforme.\n\n"
    "Antes de comprar: Las ollas, sartenes, platos, fregadero, espuma, jabón y "
    "demás accesorios mostrados en las imágenes no están incluidos."
)


def main() -> None:
    workbook = load_workbook(WORKBOOK)
    worksheet = workbook.active
    headers = {
        str(cell.value).strip().lower(): cell.column
        for cell in worksheet[1]
        if cell.value is not None
    }
    title_key = "商品标题" if "商品标题" in headers else "título"
    description_key = "商品描述" if "商品描述" in headers else "descripción"
    required = {"sku", title_key, description_key}
    missing = required - headers.keys()
    if missing:
        raise RuntimeError(f"缺少列: {sorted(missing)}")

    before = [
        [deepcopy(worksheet.cell(row=row, column=col).value) for col in range(1, worksheet.max_column + 1)]
        for row in range(1, worksheet.max_row + 1)
    ]
    target_rows = [
        row
        for row in range(2, worksheet.max_row + 1)
        if str(worksheet.cell(row=row, column=headers["sku"]).value).strip() == TARGET_SKU
    ]
    if len(target_rows) != 1:
        raise RuntimeError(f"{TARGET_SKU} 匹配行数异常: {len(target_rows)}")

    row = target_rows[0]
    worksheet.cell(row=row, column=headers[title_key]).value = NEW_TITLE
    worksheet.cell(row=row, column=headers[description_key]).value = NEW_DESCRIPTION
    if len(NEW_TITLE) > 60:
        raise RuntimeError("标题超过60字符")

    for check_row in range(1, worksheet.max_row + 1):
        if check_row == row:
            continue
        current = [worksheet.cell(row=check_row, column=col).value for col in range(1, worksheet.max_column + 1)]
        if current != before[check_row - 1]:
            raise RuntimeError(f"非目标行被改动: {check_row}")

    workbook.save(WORKBOOK)

    verified = load_workbook(WORKBOOK, read_only=True, data_only=False)
    sheet = verified.active
    if sheet.cell(row=row, column=headers[title_key]).value != NEW_TITLE:
        raise RuntimeError("标题回读验证失败")
    if sheet.cell(row=row, column=headers[description_key]).value != NEW_DESCRIPTION:
        raise RuntimeError("描述回读验证失败")
    print(f"已修正 {TARGET_SKU}: title_length={len(NEW_TITLE)}, rows={sheet.max_row - 1}")


if __name__ == "__main__":
    main()
