from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill


ROOT = Path(r"E:\墨西哥电商商品作图")
OUTPUT = ROOT / "标题文案" / "2026-11-28.xlsx"

ROWS = [
    (
        "MH-77308 Envio aleatorio de colores",
        "Esponjas de Cocina 2 Piezas Colores Surtidos",
        "Descripción principal: Juego de 2 esponjas rectangulares de red abierta para la limpieza diaria de platos, ollas y superficies de cocina.\n\n"
        "Puntos destacados:\n• Contenido: 2 piezas.\n• Medidas por pieza: 12 × 7.5 × 3 cm.\n• Diseño rectangular con superficie de red abierta.\n• Colores surtidos.\n\n"
        "Antes de comprar: Los colores se envían al azar y no es posible garantizar una combinación específica. Los platos, ollas, fregadero, jabón y demás accesorios mostrados en las imágenes no están incluidos.",
    ),
    (
        "MH-77317",
        "Esponjas con Ranuras para Platos 2 Piezas",
        "Descripción principal: Juego de 2 esponjas de cocina con cuerpo amarillo, superficie verde y ranuras laterales de agarre para lavar platos.\n\n"
        "Puntos destacados:\n• Contenido: 2 piezas.\n• Diseño rectangular con superficie verde en un lado.\n• Ranuras laterales visibles para sujetar la esponja.\n• Uso confirmado para lavar platos.\n\n"
        "Antes de comprar: Las medidas no se indican porque las fuentes disponibles muestran datos distintos. Los platos, fregadero, espuma, jabón y demás accesorios mostrados en las imágenes no están incluidos.",
    ),
    (
        "MH-77318",
        "Fibra Verde para Cocina 10 Piezas 15 x 10 cm",
        "Descripción principal: Paquete de 10 fibras verdes rectangulares y delgadas para tallar ollas, sartenes y platos en la cocina.\n\n"
        "Puntos destacados:\n• Contenido: 10 piezas.\n• Medidas por pieza: 15 × 10 × 0.6 cm.\n• Formato rectangular, plano y de color verde.\n• Superficie visible de textura fibrosa uniforme.\n\n"
        "Antes de comprar: Las ollas, sartenes, platos, fregadero, espuma, jabón y demás accesorios mostrados en las imágenes no están incluidos.",
    ),
    (
        "MH-77321 Envio aleatorio de colores",
        "Esponjas Tejidas Cocina 4 Piezas Colores Surtidos",
        "Descripción principal: Paquete de 4 esponjas rectangulares para lavar platos y ollas, con superficie de apariencia tejida con destellos y bordes del mismo color.\n\n"
        "Puntos destacados:\n• Contenido: 4 piezas.\n• Medidas por pieza: 12.5 × 8 × 1.5 cm.\n• Diseño acolchado rectangular con borde de color.\n• Colores surtidos.\n\n"
        "Antes de comprar: Los colores se envían al azar y no es posible garantizar tonos específicos. Los platos, ollas, fregadero, espuma, jabón y demás accesorios mostrados en las imágenes no están incluidos.",
    ),
    (
        "MH-77322 Envio aleatorio de colores",
        "Esponjas Tejidas Cocina 5 Piezas Colores Surtidos",
        "Descripción principal: Paquete de 5 esponjas rectangulares para lavar ollas, con superficie de apariencia tejida con puntos brillantes y bordes del mismo color.\n\n"
        "Puntos destacados:\n• Contenido: 5 piezas.\n• Diseño acolchado rectangular con borde de color.\n• Superficie visible de textura tejida con puntos brillantes.\n• Colores surtidos.\n\n"
        "Antes de comprar: Los colores se envían al azar y no es posible garantizar tonos específicos. Las medidas no se indican porque las fuentes disponibles muestran anchos distintos. Las ollas, fregadero, espuma, jabón y demás accesorios mostrados en las imágenes no están incluidos.",
    ),
]


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    if OUTPUT.exists():
        raise FileExistsError(f"El archivo ya existe: {OUTPUT}")

    for sku, title, description in ROWS:
        assert len(title) <= 60, (sku, len(title), title)
        assert description.startswith("Descripción principal:")
        assert "Puntos destacados:" in description
        assert "Antes de comprar:" in description

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Mercado"
    sheet.append(["sku", "商品标题", "商品描述"])
    for row in ROWS:
        sheet.append(row)

    header_fill = PatternFill("solid", fgColor="1F4E78")
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")

    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:C{sheet.max_row}"
    sheet.column_dimensions["A"].width = 42
    sheet.column_dimensions["B"].width = 62
    sheet.column_dimensions["C"].width = 110
    for row in sheet.iter_rows(min_row=2, max_row=sheet.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        sheet.row_dimensions[row[0].row].height = 150

    workbook.save(OUTPUT)
    workbook.close()

    check = load_workbook(OUTPUT, read_only=False, data_only=False)
    saved = check["Mercado"]
    assert [saved.cell(1, col).value for col in range(1, 4)] == ["sku", "商品标题", "商品描述"]
    assert saved.max_row == 6 and saved.max_column == 3
    for row_index in range(2, 7):
        title = saved.cell(row_index, 2).value
        assert isinstance(title, str) and len(title) <= 60
    check.close()
    print(OUTPUT)
    for sku, title, _ in ROWS:
        print(f"{sku}: {len(title)} - {title}")


if __name__ == "__main__":
    main()
