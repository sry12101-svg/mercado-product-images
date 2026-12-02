from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill


OUTPUT = Path(r"E:\墨西哥电商商品作图\标题文案\2026-12-01.xlsx")

COMMON_BEFORE_BUYING = (
    "Antes de comprar:\n"
    "Elige la cantidad de 1, 6 o 10 piezas. El color se envía al azar y no se "
    "puede garantizar un color específico. Los platos, cubiertos y demás "
    "accesorios mostrados en imágenes de ambiente no están incluidos."
)

ROWS = [
    (
        "12381",
        "Mantel Individual a Rayas 45x30 cm Color Aleatorio",
        "Descripción principal:\n"
        "Mantel individual rectangular de 45 × 30 cm con franjas verticales "
        "cerca de ambos lados. Disponible en enlace de 1, 6 o 10 piezas; el "
        "color se envía al azar.\n\n"
        "Puntos destacados:\n"
        "• Medida visible: 45 × 30 cm.\n"
        "• Diseño rectangular con franjas verticales laterales.\n"
        "• Cantidad seleccionable: 1, 6 o 10 piezas.\n"
        "• Color aleatorio; no es posible elegir un color específico.\n\n"
        + COMMON_BEFORE_BUYING,
    ),
    (
        "12384",
        "Mantel Individual Rayado 45x30 cm Color Aleatorio",
        "Descripción principal:\n"
        "Mantel individual rectangular de 45 × 30 cm con diseño de rayas "
        "blancas. Disponible en enlace de 1, 6 o 10 piezas; el color se envía "
        "al azar.\n\n"
        "Puntos destacados:\n"
        "• Medida visible: 45 × 30 cm.\n"
        "• Diseño rectangular con rayas blancas.\n"
        "• Cantidad seleccionable: 1, 6 o 10 piezas.\n"
        "• Color aleatorio; no es posible elegir un color específico.\n\n"
        + COMMON_BEFORE_BUYING,
    ),
    (
        "12387",
        "Mantel Individual Rombos 45x30 cm Color Aleatorio",
        "Descripción principal:\n"
        "Mantel individual rectangular de 45 × 30 cm con patrón visible de "
        "rombos. Disponible en enlace de 1, 6 o 10 piezas; el color se envía "
        "al azar.\n\n"
        "Puntos destacados:\n"
        "• Medida visible: 45 × 30 cm.\n"
        "• Diseño rectangular con patrón de rombos.\n"
        "• Cantidad seleccionable: 1, 6 o 10 piezas.\n"
        "• Color aleatorio; no es posible elegir un color específico.\n\n"
        + COMMON_BEFORE_BUYING,
    ),
    (
        "12391",
        "Mantel Individual Espiga 45x30 cm Color Aleatorio",
        "Descripción principal:\n"
        "Mantel individual rectangular de 45 × 30 cm con patrón visible en "
        "espiga y dos franjas doradas. Disponible en enlace de 1, 6 o 10 "
        "piezas; el color se envía al azar.\n\n"
        "Puntos destacados:\n"
        "• Medida visible: 45 × 30 cm.\n"
        "• Diseño en espiga con dos franjas doradas.\n"
        "• Cantidad seleccionable: 1, 6 o 10 piezas.\n"
        "• Color aleatorio; no es posible elegir un color específico.\n\n"
        + COMMON_BEFORE_BUYING,
    ),
]


def main() -> None:
    if OUTPUT.exists():
        raise FileExistsError(f"No se sobrescribirá el archivo existente: {OUTPUT}")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Mercado"
    sheet.append(["sku", "商品标题", "商品描述"])

    for sku, title, description in ROWS:
        if len(title) > 60:
            raise ValueError(f"Title exceeds 60 characters ({len(title)}): {title}")
        sheet.append([sku, title, description])

    header_fill = PatternFill("solid", fgColor="233B50")
    for cell in sheet[1]:
        cell.font = Font(name="Arial", size=11, color="FFFFFF", bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.font = Font(name="Arial", size=10)
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    sheet.column_dimensions["A"].width = 16
    sheet.column_dimensions["B"].width = 58
    sheet.column_dimensions["C"].width = 105
    sheet.row_dimensions[1].height = 24
    for index in range(2, len(ROWS) + 2):
        sheet.row_dimensions[index].height = 180
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:C{len(ROWS) + 1}"
    sheet.sheet_view.showGridLines = False
    workbook.save(OUTPUT)

    check = load_workbook(OUTPUT, read_only=False, data_only=False)
    ws = check["Mercado"]
    assert ws.max_row == 5 and ws.max_column == 3
    assert [ws.cell(1, col).value for col in range(1, 4)] == [
        "sku",
        "商品标题",
        "商品描述",
    ]
    for row in range(2, 6):
        assert len(ws.cell(row, 2).value) <= 60
        text = ws.cell(row, 3).value
        assert "1, 6 o 10 piezas" in text
        assert "color se envía al azar" in text.lower()
    check.close()
    print(OUTPUT)
    for _, title, _ in ROWS:
        print(len(title), title)


if __name__ == "__main__":
    main()
