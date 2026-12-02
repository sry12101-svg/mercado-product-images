from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill


OUTPUT = Path(r"E:\墨西哥电商商品作图\标题文案\2026-11-24.xlsx")

ROWS = [
    (
        "ME-92117",
        "Plancha Circular para Asar 36 cm con Dos Asas",
        "Descripción principal:\n"
        "Plancha circular de 36 cm con dos asas para preparar alimentos sobre la estufa. Su acabado negro moteado facilita identificar la pieza mostrada.\n\n"
        "Puntos destacados:\n"
        "• Diámetro confirmado: 36 cm.\n"
        "• Diseño circular con dos asas laterales.\n"
        "• Color negro con apariencia moteada.\n"
        "• Contenido por pedido: 1 plancha; no incluye tapa ni accesorios.\n\n"
        "Antes de comprar:\n"
        "Verifica el diámetro antes de comprar. El pedido incluye una sola pieza. Los alimentos, utensilios y demás objetos de ambientación mostrados en las imágenes no forman parte del pedido.",
    ),
    (
        "ME-92118-1",
        "Sartén Mini Azul 16 cm sin Tapa",
        "Descripción principal:\n"
        "Sartén mini azul con mango largo para preparar porciones pequeñas sobre la estufa.\n\n"
        "Puntos destacados:\n"
        "• Diámetro confirmado: 16 cm.\n"
        "• Largo total confirmado: 30 cm.\n"
        "• Color azul claro con interior beige moteado.\n"
        "• Contenido por pedido: 1 sartén; no incluye tapa.\n\n"
        "Antes de comprar:\n"
        "Verifica las medidas antes de comprar. El pedido incluye una sola pieza. Los alimentos, utensilios y demás objetos de ambientación mostrados en las imágenes no forman parte del pedido.",
    ),
    (
        "ME-92118-2",
        "Sartén Mini Rosa 16 cm sin Tapa",
        "Descripción principal:\n"
        "Sartén mini rosa con mango largo para preparar porciones pequeñas sobre la estufa.\n\n"
        "Puntos destacados:\n"
        "• Diámetro confirmado: 16 cm.\n"
        "• Largo total confirmado: 30 cm.\n"
        "• Color rosa con interior beige moteado.\n"
        "• Contenido por pedido: 1 sartén; no incluye tapa.\n\n"
        "Antes de comprar:\n"
        "Verifica las medidas antes de comprar. El pedido incluye una sola pieza. Los alimentos, utensilios y demás objetos de ambientación mostrados en las imágenes no forman parte del pedido.",
    ),
    (
        "ME-92120",
        "Sartén Rojo 24 cm sin Tapa",
        "Descripción principal:\n"
        "Sartén rojo de 24 cm con mango largo para preparar alimentos sobre la estufa.\n\n"
        "Puntos destacados:\n"
        "• Diámetro confirmado: 24 cm.\n"
        "• Largo total confirmado: 41.5 cm.\n"
        "• Exterior rojo, interior negro y diseño central de estrellas doradas.\n"
        "• Contenido por pedido: 1 sartén; no incluye tapa ni accesorios.\n\n"
        "Antes de comprar:\n"
        "Verifica las medidas antes de comprar. El pedido incluye una sola pieza. Los alimentos, utensilios, tapa, estufa y demás objetos de ambientación mostrados en las imágenes no forman parte del pedido.",
    ),
    (
        "ME-93130",
        "Termómetro para Horno 50–300 °C y 100–600 °F",
        "Descripción principal:\n"
        "Termómetro analógico para horno con carátula de doble escala para consultar la temperatura en grados Celsius y Fahrenheit.\n\n"
        "Puntos destacados:\n"
        "• Escala visible: 50–300 °C y 100–600 °F.\n"
        "• Tamaño confirmado: 6.2 cm de ancho × 8 cm de alto.\n"
        "• Diseño con soporte inferior y colgador superior integrados.\n"
        "• Contenido por pedido: 1 termómetro para horno.\n\n"
        "Antes de comprar:\n"
        "Este producto está destinado al uso en horno y no es un dispositivo médico. El pedido incluye una sola pieza; los demás objetos mostrados en las imágenes son ambientación y no forman parte del pedido.",
    ),
]


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Mercado"
    sheet.append(["sku", "商品标题", "商品描述"])
    for row in ROWS:
        if len(row[1]) > 60:
            raise ValueError(f"Title exceeds 60 characters: {row[1]}")
        sheet.append(row)

    header_fill = PatternFill("solid", fgColor="1F4E78")
    for cell in sheet[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    sheet.column_dimensions["A"].width = 28
    sheet.column_dimensions["B"].width = 55
    sheet.column_dimensions["C"].width = 105
    sheet.row_dimensions[1].height = 24
    for index in range(2, len(ROWS) + 2):
        sheet.row_dimensions[index].height = 180
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:C{len(ROWS) + 1}"
    workbook.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    main()
