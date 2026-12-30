from django.http import HttpResponse
from fpdf import FPDF
from openpyxl import Workbook


def excel(page, headers, rows):
    book = Workbook()
    sheet = book.active
    sheet.append(headers)
    for row in rows:
        sheet.append(list(row))
        for cell in sheet[sheet.max_row]:
            if cell.data_type == "f":
                cell.data_type = "s"
    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = f'attachment; filename="{page}.xlsx"'
    book.save(response)
    return response


def invoice(doc):
    pdf = FPDF()
    pdf.add_page()

    def line(text, size=11):
        pdf.set_font("Helvetica", size=size)
        pdf.multi_cell(
            0,
            8,
            str(text).encode("latin1", "replace").decode("latin1"),
            new_x="LMARGIN",
            new_y="NEXT",
        )

    line(doc.branch, 18)
    line(f"{doc} | {doc.created:%Y-%m-%d} | {doc.user.email if doc.user else 'Legacy'}")
    line(doc.party or "Walk-in")
    for item in doc.lines.all():
        line(
            f"{item.description} x {item.quantity}  UGX {item.amount:,}  {item.serials}"
        )
    line(f"Total UGX {doc.total:,}", 15)
    if doc.returned:
        line("Returned")
    elif doc.kind in ("sale", "purchase"):
        line(
            f"Paid {doc.total - doc.balance:,}  Balance {doc.balance:,}  {doc.method} {doc.payment_reference}"
        )
        if doc.due:
            line(f"Due {doc.due}")
    elif doc.kind == "return":
        line(f"Refunded {doc.paid:,}  {doc.method}")
    return HttpResponse(
        bytes(pdf.output()),
        content_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="terekaonline-{doc.pk}.pdf"'
        },
    )
