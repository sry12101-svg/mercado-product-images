from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.table import Table, TableStyleInfo


ROOT = Path(r"E:\墨西哥电商商品作图")
OUTPUT = ROOT / "标题文案" / "2026-11-22.xlsx"


def description(aroma: str, label: str, props: str = "objetos decorativos") -> str:
    return (
        "Descripción principal:\n"
        f"Difusor de aroma {aroma} de 30 ml para ambientar espacios interiores "
        "y complementar la decoración del hogar.\n\n"
        "Puntos destacados:\n"
        f"• Aroma indicado en la etiqueta: {label}.\n"
        "• Capacidad: 30 ml.\n"
        "• Tamaño confirmado: 3.7 × 3.7 × 17.5 cm; la medida de altura no incluye las varillas.\n"
        "• Contenido por pedido: 1 difusor con 6 varillas.\n\n"
        "Antes de comprar:\n"
        "El pedido incluye una sola pieza. "
        f"Los {props} mostrados en las imágenes son ambientación y no forman parte del pedido."
    )


rows = [
    ["sku", "商品标题", "商品描述"],
    [
        "MH-5716-2 Rosa",
        "Difusor de Aroma Rosa 30 ml con Varillas",
        description("Rosa", "ROSA", "muebles, flores y demás objetos decorativos"),
    ],
    [
        "MH-5716-3 Lavanda",
        "Difusor de Aroma Lavanda 30 ml con Varillas",
        description("Lavanda", "LAVANDA", "muebles, flores y demás objetos decorativos"),
    ],
    [
        "MH-5716-4 bambu",
        "Difusor de Aroma Bambú 30 ml con Varillas",
        description("Bambú", "BAMBU", "muebles, plantas y demás objetos decorativos"),
    ],
    [
        "MH-5716-5 toalla",
        "Difusor de Aroma Ropa Limpia 30 ml con Varillas",
        description("Ropa Limpia", "ROPA LIMPIO", "muebles, textiles y demás objetos decorativos"),
    ],
]


wb = Workbook()
ws = wb.active
ws.title = "Mercado"
ws.sheet_view.showGridLines = False
ws.sheet_properties.tabColor = "1F4E78"

for row in rows:
    ws.append(row)

header_fill = PatternFill("solid", fgColor="1F4E78")
header_font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
body_font = Font(name="Arial", size=10, color="1F2937")
line = Side(style="thin", color="D9E2F3")

for cell in ws[1]:
    cell.fill = header_fill
    cell.font = header_font
    cell.alignment = Alignment(horizontal="center", vertical="center")

for row in ws.iter_rows(min_row=2, max_row=ws.max_row, min_col=1, max_col=3):
    for cell in row:
        cell.font = body_font
        cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=cell.column >= 2)
        cell.border = Border(bottom=line)

ws.column_dimensions["A"].width = 23
ws.column_dimensions["B"].width = 50
ws.column_dimensions["C"].width = 100
ws.row_dimensions[1].height = 24
for row_index in range(2, ws.max_row + 1):
    ws.row_dimensions[row_index].height = 126

ws.freeze_panes = "A2"
table = Table(displayName="MercadoListingTable", ref=f"A1:C{ws.max_row}")
table.tableStyleInfo = TableStyleInfo(
    name="TableStyleMedium2",
    showFirstColumn=False,
    showLastColumn=False,
    showRowStripes=True,
    showColumnStripes=False,
)
ws.add_table(table)

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
wb.save(OUTPUT)

# Reopen the exported workbook to verify its structure and key constraints.
check = load_workbook(OUTPUT, data_only=False)
sheet = check["Mercado"]
assert sheet.max_row == 5 and sheet.max_column == 3
assert [sheet.cell(1, col).value for col in range(1, 4)] == rows[0]
for row_index in range(2, 6):
    title = sheet.cell(row_index, 2).value
    description_text = sheet.cell(row_index, 3).value
    assert len(title) <= 60
    assert "30 ml" in title and "30 ml" in description_text
    assert "1 difusor con 6 varillas" in description_text
print(OUTPUT)
print([len(sheet.cell(row, 2).value) for row in range(2, 6)])
