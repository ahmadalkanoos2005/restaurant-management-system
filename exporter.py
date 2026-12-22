"""تصدير الفاتورة لملف Excel (بيحتاج: pip install openpyxl)."""
PRI, ACC, ZEBRA = "12343B", "E0A526", "F3F6F5"


def export_invoice_xlsx(d, path, restaurant, t=lambda s: s, rtl=True):
    """d = بيانات من services.invoice_export. t = دالة الترجمة. rtl = اتجاه الورقة."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.properties import PageSetupProperties

    syp = d["currency"] == "SYP"
    money = "#,##0"
    cur_fmt = money if syp else "#,##0.00"
    thin = Side(style="thin", color="D9E2E0")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    center = Alignment(horizontal="center", vertical="center")
    start = Alignment(horizontal="right" if rtl else "left", vertical="center")

    wb = Workbook()
    ws = wb.active
    ws.title = f"{t('فاتورة')} {d['id']}"[:31]
    ws.sheet_view.rightToLeft = rtl
    for col, w in zip("ABCD", (30, 10, 18, 18)):
        ws.column_dimensions[col].width = w

    ws.merge_cells("A1:D1")
    ws["A1"] = restaurant
    ws["A1"].font = Font(bold=True, size=20, color=PRI)
    ws["A1"].alignment = center
    ws.row_dimensions[1].height = 34
    ws.merge_cells("A2:D2")
    ws["A2"] = t("فاتورة مبيعات")
    ws["A2"].alignment = center

    r = 4
    kind = d["type"] + (f" - {t('طاولة')} {d['table']}" if d["table"] else "")
    for lbl, val in ((t("رقم الفاتورة"), d["id"]), (t("التاريخ"), d["paid_at"]), (t("النوع"), t(kind))):
        ws.cell(r, 1, lbl).font = Font(bold=True)
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4)
        ws.cell(r, 2, val).alignment = start
        r += 1

    r += 1
    for c, h in enumerate((t("الصنف"), t("الكمية"), t("السعر"), t("المجموع")), start=1):
        cell = ws.cell(r, c, h)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=PRI)
        cell.alignment = center
        cell.border = box
    for i, (name, qty, price, total) in enumerate(d["items"]):
        r += 1
        for c, val in enumerate((t(name), qty, price, total), start=1):
            cell = ws.cell(r, c, val)
            cell.border = box
            cell.alignment = start if c == 1 else center
            if c >= 3:
                cell.number_format = money
            if i % 2:
                cell.fill = PatternFill("solid", fgColor=ZEBRA)

    r += 2
    rows = [(t("المجموع"), d["subtotal"], False)]
    if d["tax_amount"]:
        rows.append((f"{t('الضريبة')} ({d['tax_percent']:g}%)", d["tax_amount"], False))
    if d["delivery_fee"]:
        rows.append((t("أجرة التوصيل"), d["delivery_fee"], False))
    rows.append((t("الإجمالي"), d["total"], True))
    for lbl, val, strong in rows:
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)
        a, b = ws.cell(r, 1, lbl), ws.cell(r, 4, val)
        a.alignment = start
        b.number_format, b.alignment = money, center
        if strong:
            for cell in (a, b):
                cell.font = Font(bold=True, size=14)
                cell.fill = PatternFill("solid", fgColor=ACC)
        r += 1

    r += 1
    pay = [(t("طريقة الدفع"), f"{t(d['method'])} ({d['currency']})", None)]
    if not syp:
        pay.append((t("سعر الصرف"), d["rate_used"], money))
    pay += [(f"{t('المستلم')} ({d['currency']})", d["received"], cur_fmt),
            (f"{t('الباقي')} ({d['currency']})", d["change"], cur_fmt)]
    if d["shamcash_ref"]:
        pay.append((t("رقم عملية شام كاش"), d["shamcash_ref"], None))
    for lbl, val, fmt in pay:
        ws.cell(r, 1, lbl).font = Font(bold=True)
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4)
        cell = ws.cell(r, 2, val)
        cell.alignment = start
        if fmt:
            cell.number_format = fmt
        r += 1

    r += 1
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
    ws.cell(r, 1, t("شكراً لزيارتكم")).font = Font(bold=True, size=13, color=PRI)
    ws.cell(r, 1).alignment = center

    ws.page_setup.orientation = "portrait"
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    wb.save(path)
