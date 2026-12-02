from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill


OUTPUT = Path(r"E:\墨西哥电商商品作图\标题文案\2026-11-27.xlsx")

ROWS = [
    (
        "10403",
        "Raspador Cortador de Masa con Regla 15 cm",
        "Descripción principal:\nRaspador y cortador de masa de acabado plateado, con borde recto, agarre superior enrollado y marcas visibles para tareas de repostería.\n\nPuntos destacados:\n• Ancho confirmado de 15 cm; la altura no se publica porque las fuentes muestran medidas distintas.\n• Borde inferior para cortar masa y recoger ingredientes sobre la superficie de trabajo.\n• Una pieza por pedido.\n\nAntes de comprar:\nEl pedido incluye un raspador cortador. La masa, los alimentos, los recipientes y los demás accesorios de las imágenes no están incluidos.",
    ),
    (
        "ME-91095-3",
        "Juego de Utensilios de Cocina 12 Piezas Verde Claro",
        "Descripción principal:\nJuego de utensilios de cocina en color verde claro para diferentes tareas de preparación, servicio y cocción.\n\nPuntos destacados:\n• Juego de 12 piezas, con cucharas, espátulas, batidor, pinzas y cepillo visibles en las imágenes.\n• Mangos de apariencia clara con orificio para colgar.\n• Incluye el recipiente organizador mostrado con el juego.\n\nAntes de comprar:\nEl contenido corresponde al juego de 12 piezas mostrado. Las ollas, los alimentos, las tablas, las plantas y los demás elementos de ambientación no están incluidos.",
    ),
    (
        "ME-91445",
        "Picadora Eléctrica de Alimentos 250 ml Verde",
        "Descripción principal:\nPicadora eléctrica compacta de color verde claro con vaso transparente de 250 ml para picar alimentos en pequeñas porciones.\n\nPuntos destacados:\n• Capacidad confirmada de 250 ml.\n• Vaso transparente, eje central y conjunto de tres cuchillas visibles.\n• Operación mediante presión en la zona circular superior.\n• Una unidad por pedido; en las imágenes del empaque se observan cable USB corto, instructivo y caja.\n\nAntes de comprar:\nEl aspecto del logotipo puede variar según el empaque observado. Los alimentos, las tablas y los demás utensilios de la escena no están incluidos.",
    ),
    (
        "ME-91756-2",
        "Molinillo Manual de Especias 180 ml con Frasco de Vidrio",
        "Descripción principal:\nMolinillo manual de especias con frasco de vidrio transparente y cabezal de acabado plateado para almacenar y moler especias.\n\nPuntos destacados:\n• Capacidad confirmada de 180 ml.\n• Medidas confirmadas: 6.5 × 6.5 × 13 cm.\n• Diseño bajo con aro negro de unión y tapa superior plateada.\n• Una unidad por pedido, con caja de color en inglés según la información de origen.\n\nAntes de comprar:\nNo se confirma un ajuste de grosor ni niveles de molienda. Las especias y los objetos de ambientación no están incluidos.",
    ),
    (
        "ME-92294",
        "Prensa Manual para Hamburguesas con Mango Rojo",
        "Descripción principal:\nPrensa manual para formar hamburguesas, con molde circular, placa de presión y mango rojo de acabado brillante.\n\nPuntos destacados:\n• Base circular con relieves paralelos visibles.\n• Placa superior con mango para presionar la carne dentro del molde.\n• Una prensa por pedido, con caja Burger Press observada en las imágenes de origen.\n\nAntes de comprar:\nLas fuentes muestran medidas distintas, por lo que no se publica un diámetro. La carne, los panes, los vegetales, el papel y los demás accesorios de las escenas no están incluidos.",
    ),
]


def main() -> None:
    if OUTPUT.exists():
        raise FileExistsError(f"No se sobrescribe el archivo generado existente: {OUTPUT}")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Mercado"
    sheet.append(["sku", "商品标题", "商品描述"])
    for sku, title, description in ROWS:
        if len(title) > 60:
            raise ValueError(f"Title exceeds 60 characters ({len(title)}): {title}")
        if not description.startswith("Descripción principal:"):
            raise ValueError(f"Invalid description structure for {sku}")
        for required in ("Puntos destacados:", "Antes de comprar:"):
            if required not in description:
                raise ValueError(f"Missing {required} for {sku}")
        sheet.append((sku, title, description))

    header_fill = PatternFill("solid", fgColor="1F4E78")
    for cell in sheet[1]:
        cell.font = Font(name="Arial", size=10, color="FFFFFF", bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.font = Font(name="Arial", size=10, color="1F2937", bold=cell.column == 1)
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    sheet.column_dimensions["A"].width = 20
    sheet.column_dimensions["B"].width = 52
    sheet.column_dimensions["C"].width = 105
    sheet.row_dimensions[1].height = 24
    for index in range(2, len(ROWS) + 2):
        sheet.row_dimensions[index].height = 150
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:C{len(ROWS) + 1}"
    sheet.sheet_view.showGridLines = False
    workbook.save(OUTPUT)

    check = load_workbook(OUTPUT, read_only=False, data_only=False)
    saved = check["Mercado"]
    assert saved.max_row == len(ROWS) + 1
    assert saved.max_column == 3
    assert [saved.cell(1, c).value for c in range(1, 4)] == ["sku", "商品标题", "商品描述"]
    assert [saved.cell(r, 1).value for r in range(2, saved.max_row + 1)] == [row[0] for row in ROWS]
    assert all(len(saved.cell(r, 2).value) <= 60 for r in range(2, saved.max_row + 1))
    check.close()
    print(OUTPUT)


if __name__ == "__main__":
    main()
