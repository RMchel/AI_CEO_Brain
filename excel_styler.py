import os

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False


def export_styled_xlsx(rows, xlsx_path, sheet_title="Каталог WB -> Kaspi"):
    if not HAS_OPENPYXL:
        print("⚠️ Библиотека openpyxl не установлена. Выполните: pip install openpyxl")
        return False

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_title

    columns = (
        ("kaspi_sku", "Артикул Kaspi", 16),
        ("sku_wb", "Артикул WB", 14),
        ("brand", "Бренд", 18),
        ("kaspi_title", "Название для Kaspi (очищено)", 44),
        ("color", "Цвет / Оттенок", 20),
        ("price_rub", "Цена WB (₽)", 14),
        ("price_kzt_kaspi", "Цена Kaspi (₸ +15%)", 18),
        ("stock_qty", "Остаток (шт)", 14),
        ("status", "Статус наличия", 16),
        ("rating", "Рейтинг", 10),
        ("reviews", "Отзывы", 11),
        ("image_url", "Ссылка на фото HD", 28),
        ("wb_url", "Карточка на WB", 26),
    )

    header_fill = PatternFill(start_color="1B5E20", end_color="1B5E20", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    zebra_fill = PatternFill(start_color="F1F8E9", end_color="F1F8E9", fill_type="solid")
    white_fill = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")
    link_font = Font(name="Calibri", size=10, color="0563C1", underline="single")
    body_font = Font(name="Calibri", size=10, color="111111")

    thin_side = Side(border_style="thin", color="C8E6C9")
    cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    ws.row_dimensions[1].height = 28
    for col_idx, (_, title_ru, width) in enumerate(columns, start=1):
        cell = ws.cell(row=1, column=col_idx, value=title_ru)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = cell_border
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    for row_idx, item in enumerate(rows, start=2):
        ws.row_dimensions[row_idx].height = 22
        row_fill = zebra_fill if row_idx % 2 == 0 else white_fill

        for col_idx, (key, _, _) in enumerate(columns, start=1):
            val = item.get(key, "")
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.fill = row_fill
            cell.border = cell_border

            if key in ("image_url", "wb_url") and str(val).startswith("http"):
                cell.hyperlink = str(val)
                cell.font = link_font
                cell.alignment = Alignment(horizontal="left", vertical="center")
            elif key in ("price_rub", "price_kzt_kaspi", "stock_qty", "rating", "reviews"):
                cell.font = body_font
                cell.alignment = Alignment(horizontal="right", vertical="center")
                if key == "price_rub":
                    cell.number_format = "#,##0.00"
                elif key in ("price_kzt_kaspi", "stock_qty", "reviews"):
                    cell.number_format = "#,##0"
            elif key in ("kaspi_sku", "sku_wb", "status"):
                cell.font = body_font
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.font = body_font
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

    ws.freeze_panes = "A2"
    last_col_letter = get_column_letter(len(columns))
    ws.auto_filter.ref = f"A1:{last_col_letter}{len(rows) + 1}"

    wb.save(xlsx_path)
    return True
