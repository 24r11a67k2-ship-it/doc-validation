"""
Generate all 8 required real sample document pairs under sample_documents/.
Produces genuine PDF, DOCX, TXT, and scanned PNG files for demonstration and testing.
"""
from pathlib import Path
from docx import Document
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent.parent / "sample_documents"


def write_txt(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_pdf(path: Path, title: str, rows: list[tuple[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setFont("Helvetica-Bold", 18)
    c.drawString(54, h - 64, title)
    c.setLineWidth(1)
    c.line(54, h - 76, w - 54, h - 76)
    y = h - 110
    for k, v in rows:
        c.setFont("Helvetica-Bold", 11)
        c.drawString(54, y, f"{k}:")
        c.setFont("Helvetica", 11)
        c.drawString(210, y, str(v))
        y -= 26
    c.save()


def write_docx(path: Path, title: str, rows: list[tuple[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = Document()
    doc.add_heading(title, level=1)
    table = doc.add_table(rows=len(rows), cols=2)
    for idx, (k, v) in enumerate(rows):
        table.cell(idx, 0).text = k
        table.cell(idx, 1).text = str(v)
    doc.save(str(path))


def write_scanned_png(path: Path, title: str, rows: list[tuple[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (1400, 1000), color=(252, 252, 250))
    draw = ImageDraw.Draw(img)
    font_paths = [
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\calibrib.ttf",
        r"C:\Windows\Fonts\calibri.ttf",
    ]
    bold_font = None
    regular_font = None
    for fp in font_paths:
        if Path(fp).is_file():
            if bold_font is None and ("bd" in fp.lower() or "calibrib" in fp.lower()):
                bold_font = ImageFont.truetype(fp, 34)
            elif regular_font is None:
                regular_font = ImageFont.truetype(fp, 28)
    title_font = bold_font or ImageFont.load_default()
    body_font = regular_font or ImageFont.load_default()

    draw.rectangle([40, 40, 1360, 960], outline=(30, 41, 59), width=3)
    draw.text((80, 80), title, fill=(15, 23, 42), font=title_font)
    draw.line([(80, 140), (1320, 140)], fill=(15, 23, 42), width=2)
    y = 190
    for k, v in rows:
        draw.text((80, y), f"{k}: {v}", fill=(15, 23, 42), font=body_font)
        y += 72
    img.save(str(path), format="PNG")


def generate_all() -> None:
    # 1. Identical invoices
    inv1 = [
        ("Invoice Number", "INV-1001"),
        ("Vendor Name", "Acme Solutions Pvt Ltd"),
        ("Customer Name", "John Smith"),
        ("Invoice Date", "2026-12-22"),
        ("Due Date", "2027-01-21"),
        ("Subtotal", "1230.00"),
        ("Tax Amount", "270.00"),
        ("Total Amount", "1500.00"),
        ("Currency", "INR"),
    ]
    write_pdf(ROOT / "01_identical_invoices/doc_a_invoice.pdf", "TAX INVOICE - REFERENCE", inv1)
    write_pdf(ROOT / "01_identical_invoices/doc_b_invoice.pdf", "TAX INVOICE - VERIFICATION", inv1)

    # 2. Invoices with different total amounts
    inv2_b = [
        ("Invoice Number", "INV-1002"),
        ("Vendor Name", "Acme Solutions Pvt Ltd"),
        ("Customer Name", "John Smith"),
        ("Invoice Date", "2026-12-22"),
        ("Subtotal", "1530.00"),
        ("Tax Amount", "270.00"),
        ("Total Amount", "1800.00"),
        ("Currency", "INR"),
    ]
    inv2_a = [
        ("Invoice Number", "INV-1002"),
        ("Vendor Name", "Acme Solutions Pvt Ltd"),
        ("Customer Name", "John Smith"),
        ("Invoice Date", "2026-12-22"),
        ("Subtotal", "1230.00"),
        ("Tax Amount", "270.00"),
        ("Total Amount", "1500.00"),
        ("Currency", "INR"),
    ]
    write_pdf(ROOT / "02_different_total_amounts/doc_a_invoice.pdf", "INVOICE (REFERENCE)", inv2_a)
    write_pdf(ROOT / "02_different_total_amounts/doc_b_invoice.pdf", "INVOICE (VERIFICATION)", inv2_b)

    # 3. Different customer names (DOCX)
    inv3_a = [
        ("Invoice No", "INV-1003"),
        ("Vendor Name", "Global Tech Supplies"),
        ("Customer Name", "Johnathon Smith"),
        ("Invoice Date", "2026-12-20"),
        ("Tax Amount", "180.00"),
        ("Total Amount", "1180.00"),
        ("Currency", "USD"),
    ]
    inv3_b = [
        ("Invoice No", "INV-1003"),
        ("Vendor Name", "Global Tech Supplies"),
        ("Customer Name", "Jonathan Smith"),
        ("Invoice Date", "2026-12-20"),
        ("Tax Amount", "180.00"),
        ("Total Amount", "1180.00"),
        ("Currency", "USD"),
    ]
    write_docx(ROOT / "03_different_customer_names/doc_a_invoice.docx", "Invoice Reference", inv3_a)
    write_docx(ROOT / "03_different_customer_names/doc_b_invoice.docx", "Invoice Verification", inv3_b)

    # 4. Missing mandatory fields (TXT)
    write_txt(ROOT / "04_missing_mandatory_fields/doc_a_invoice.txt", [
        "Invoice Number: INV-1004",
        "Customer Name: Priya Sharma",
        "Invoice Date: 2026-12-18",
        "Tax Amount: 270.00",
        "Total Amount: 1500.00",
        "Currency: INR",
    ])
    write_txt(ROOT / "04_missing_mandatory_fields/doc_b_invoice.txt", [
        "Customer Name: Priya Sharma",
        "Invoice Date: 2026-12-18",
        "Total Amount: 1500.00",
        "Currency: INR",
    ])

    # 5. Invalid date (TXT)
    write_txt(ROOT / "05_invalid_date/doc_a_invoice.txt", [
        "Invoice Number: INV-1005",
        "Customer Name: Elena Rostova",
        "Invoice Date: 2026-12-22",
        "Total Amount: 2500.00",
        "Currency: USD",
    ])
    write_txt(ROOT / "05_invalid_date/doc_b_invoice.txt", [
        "Invoice Number: INV-1005",
        "Customer Name: Elena Rostova",
        "Invoice Date: 32/13/2026",
        "Total Amount: 2500.00",
        "Currency: USD",
    ])

    # 6. Different field names & formatting, identical normalized values
    write_txt(ROOT / "06_different_field_names_same_values/doc_a_invoice.txt", [
        "Invoice No:  INV-1006  ",
        "Client Name:  JOHN SMITH  ",
        "Bill Date: 22/12/2026",
        "Grand Total: ₹1,500.00",
    ])
    write_txt(ROOT / "06_different_field_names_same_values/doc_b_invoice.txt", [
        "Inv No: inv-1006",
        "Customer Name: john smith",
        "Invoice Date: 2026-12-22",
        "Total Amount: 1500.00",
        "Currency: INR",
    ])

    # 7. Employee registration forms with different emails (DOCX)
    emp_a = [
        ("Employee ID", "EMP-2045"),
        ("Full Name", "Ananya Rao"),
        ("Email", "ananya.rao@company.com"),
        ("Phone Number", "+91 98765 43210"),
        ("Department", "Engineering"),
        ("Joining Date", "2026-11-15"),
        ("Designation", "Software Engineer"),
    ]
    emp_b = [
        ("Emp ID", "EMP-2045"),
        ("Employee Name", "Ananya Rao"),
        ("Work Email", "a.rao@otherdomain.com"),
        ("Mobile", "919876543210"),
        ("Dept", "Engineering"),
        ("Date of Joining", "15/11/2026"),
        ("Role", "Software Engineer"),
    ]
    write_docx(ROOT / "07_employee_different_email/doc_a_employee.docx", "Employee Registration Form (Ref)", emp_a)
    write_docx(ROOT / "07_employee_different_email/doc_b_employee.docx", "Employee Registration Form (Verify)", emp_b)

    # 8. Scanned PNG invoice pair requiring OCR
    scan_a = [
        ("Invoice Number", "INV-8001"),
        ("Vendor Name", "Horizon Digital Services"),
        ("Customer Name", "Vikram Nair"),
        ("Invoice Date", "22/12/2026"),
        ("Tax Amount", "360.00"),
        ("Total Amount", "2360.00"),
        ("Currency", "INR"),
    ]
    scan_b = [
        ("Invoice Number", "INV-8001"),
        ("Vendor Name", "Horizon Digital Services"),
        ("Customer Name", "Vikram Nair"),
        ("Invoice Date", "2026-12-22"),
        ("Tax Amount", "360.00"),
        ("Total Amount", "2500.00"),
        ("Currency", "INR"),
    ]
    write_scanned_png(ROOT / "08_scanned_ocr_pair/doc_a_scanned_invoice.png", "SCANNED INVOICE - REFERENCE", scan_a)
    write_scanned_png(ROOT / "08_scanned_ocr_pair/doc_b_scanned_invoice.png", "SCANNED INVOICE - VERIFICATION", scan_b)

    print(f"Generated 8 sample document pairs in {ROOT}")


if __name__ == "__main__":
    generate_all()
