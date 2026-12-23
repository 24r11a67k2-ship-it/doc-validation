import io
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from docx import Document
from PIL import Image, ImageDraw
from reportlab.pdfgen import canvas
from rest_framework.test import APIClient

from audit.models import AuditEvent
from comparison import compare_documents
from extraction import extract_fields_from_text
from normalization import normalize_document_fields, parse_date, parse_monetary_amount
from ocr import extract_document_text
from ocr.preprocess import preprocess_image
from reports import generate_csv_report, generate_json_report, generate_pdf_report
from schemas.defaults import BUILTIN_SCHEMAS
from validation import validate_document


def _get_schema(slug: str) -> dict:
    return next(s for s in BUILTIN_SCHEMAS if s["slug"] == slug)


class NormalizationTests(TestCase):
    def test_currency_and_amount_normalization(self):
        res1 = parse_monetary_amount("₹1,500.00")
        self.assertEqual(res1["amount"], 1500.00)
        self.assertEqual(res1["currency"], "INR")
        self.assertFalse(res1["invalid"])

        res2 = parse_monetary_amount("1500.00")
        self.assertEqual(res2["amount"], 1500.00)
        self.assertIsNone(res2["currency"])

        neg = parse_monetary_amount("-$250.50")
        self.assertEqual(neg["amount"], -250.50)
        self.assertEqual(neg["currency"], "USD")

    def test_unambiguous_and_ambiguous_dates(self):
        self.assertEqual(parse_date("22/12/2026")["normalized"], "2026-12-22")
        self.assertEqual(parse_date("12/22/2026")["normalized"], "2026-12-22")
        self.assertEqual(parse_date("2026-12-22")["normalized"], "2026-12-22")
        self.assertEqual(parse_date("22 Dec 2026")["normalized"], "2026-12-22")

        ambig = parse_date("03/04/2026")
        self.assertTrue(ambig["ambiguous"])
        self.assertIsNone(ambig["normalized"])

        invalid = parse_date("32/13/2026")
        self.assertTrue(invalid["invalid"])
        self.assertIsNone(invalid["normalized"])

    def test_different_formatting_no_false_mismatch(self):
        schema = _get_schema("invoice")
        text_a = "Invoice No:  INV-1001 \nCustomer Name:  JOHN SMITH \nBill Date: 22/12/2026\nGrand Total: ₹1,500.00\n"
        text_b = "Inv No: inv-1001\nClient Name: john smith\nInvoice Date: 2026-12-22\nTotal Amount: 1500.00\nCurrency: INR\n"

        ext_a = extract_fields_from_text(text_a, schema["fields"])["fields"]
        ext_b = extract_fields_from_text(text_b, schema["fields"])["fields"]
        norm_a, meta_a = normalize_document_fields(schema["fields"], ext_a)
        norm_b, meta_b = normalize_document_fields(schema["fields"], ext_b)

        self.assertEqual(norm_a["invoice_id"], "INV-1001")
        self.assertEqual(norm_a["customer_name"], "john smith")
        self.assertEqual(norm_a["invoice_date"], "2026-12-22")
        self.assertEqual(norm_a["total_amount"], 1500.00)
        self.assertEqual(norm_a["currency"], "INR")

        val_a = validate_document("A", schema, ext_a, norm_a, meta_a)
        val_b = validate_document("B", schema, ext_b, norm_b, meta_b)
        result = compare_documents(schema, ext_a, ext_b, norm_a, norm_b, meta_a, meta_b, val_a, val_b)

        self.assertEqual(result["summary"]["overall_status"], "VERIFIED")
        self.assertEqual(result["summary"]["match_percentage"], 100.0)


class ExtractionAndOCRTests(TestCase):
    def test_txt_docx_pdf_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            # TXT
            txt_file = tmp_path / "sample.txt"
            txt_file.write_text("Invoice Number: INV-101\nTotal Amount: 500.00\n", encoding="utf-8")
            txt_res = extract_document_text(txt_file)
            self.assertFalse(txt_res["ocr_used"])
            self.assertIn("INV-101", txt_res["full_text"])

            # DOCX
            docx_file = tmp_path / "sample.docx"
            d = Document()
            t = d.add_table(rows=2, cols=2)
            t.cell(0, 0).text = "Invoice No"
            t.cell(0, 1).text = "INV-202"
            t.cell(1, 0).text = "Customer Name"
            t.cell(1, 1).text = "Jane Doe"
            d.save(str(docx_file))
            docx_res = extract_document_text(docx_file)
            self.assertIn("INV-202", docx_res["full_text"])
            self.assertIn("Jane Doe", docx_res["full_text"])

            # Digital PDF
            pdf_file = tmp_path / "sample.pdf"
            c = canvas.Canvas(str(pdf_file))
            c.drawString(72, 720, "Invoice Number: INV-303 Customer Name: Alice Brown Total Amount: 990.00 Currency: USD")
            c.save()
            pdf_res = extract_document_text(pdf_file)
            self.assertFalse(pdf_res["ocr_used"])
            self.assertIn("INV-303", pdf_res["full_text"])

    def test_image_preprocessing_pipeline(self):
        img = Image.new("RGB", (500, 300), "white")
        draw = ImageDraw.Draw(img)
        draw.text((20, 40), "Invoice Number: INV-999", fill="black")
        processed, steps = preprocess_image(img)
        self.assertIn("grayscale", steps)
        self.assertIn("noise_reduction", steps)
        self.assertIn("adaptive_threshold", steps)
        self.assertGreater(processed.width, 0)

    def test_ocr_called_for_image_with_mocked_tesseract(self):
        with tempfile.TemporaryDirectory() as tmp:
            img_path = Path(tmp) / "scan.png"
            img = Image.new("RGB", (800, 400), "white")
            img.save(img_path)

            fake_data = {"text": ["Invoice", "INV-777"], "conf": ["95", "62"], "line_num": [1, 1]}
            with patch("ocr.extractor.find_tesseract_cmd", return_value="tesseract"), \
                 patch("ocr.extractor.pytesseract.image_to_data", return_value=fake_data), \
                 patch("ocr.extractor.pytesseract.image_to_string", return_value="Invoice No: INV-777"):
                res = extract_document_text(img_path)
                self.assertTrue(res["ocr_used"])
                self.assertEqual(res["ocr_confidence"], 78.5)
                self.assertEqual(len(res["low_confidence_words"]), 1)
                self.assertEqual(res["low_confidence_words"][0]["text"], "INV-777")


class ValidationAndComparisonTests(TestCase):
    def test_validation_catches_invalid_date_negative_amount_and_missing(self):
        schema = _get_schema("invoice")
        text = "Customer Name: Bob\nInvoice Date: 32/13/2026\nTotal Amount: -100.00\nCurrency: ZZZ\n"
        ext = extract_fields_from_text(text, schema["fields"])["fields"]
        norm, meta = normalize_document_fields(schema["fields"], ext)
        val = validate_document("B", schema, ext, norm, meta)

        self.assertFalse(val["is_valid"])
        error_types = {e["error_type"] for e in val["errors"]}
        self.assertIn("MISSING_MANDATORY_FIELD", error_types)
        self.assertIn("INVALID_DATE", error_types)
        self.assertIn("NEGATIVE_MONETARY_VALUE", error_types)
        self.assertIn("INVALID_CURRENCY", error_types)

    def test_missing_in_both_not_counted_as_match_and_match_percentage_formula(self):
        schema = _get_schema("invoice")
        text_a = "Invoice Number: INV-500\nCustomer Name: John Smith\nInvoice Date: 2026-12-22\nTotal Amount: 1500.00\nCurrency: INR\n"
        text_b = "Invoice Number: INV-500\nCustomer Name: John Smith\nInvoice Date: 2026-12-22\nTotal Amount: 1800.00\nCurrency: INR\n"
        ext_a = extract_fields_from_text(text_a, schema["fields"])["fields"]
        ext_b = extract_fields_from_text(text_b, schema["fields"])["fields"]
        norm_a, meta_a = normalize_document_fields(schema["fields"], ext_a)
        norm_b, meta_b = normalize_document_fields(schema["fields"], ext_b)
        val_a = validate_document("A", schema, ext_a, norm_a, meta_a)
        val_b = validate_document("B", schema, ext_b, norm_b, meta_b)
        res = compare_documents(schema, ext_a, ext_b, norm_a, norm_b, meta_a, meta_b, val_a, val_b)

        summary = res["summary"]
        # 5 applicable fields (invoice_id, customer_name, invoice_date, total_amount, currency); 4 match -> 80.0%
        self.assertEqual(summary["total_fields_checked"], 5)
        self.assertEqual(summary["matched_fields"], 4)
        self.assertEqual(summary["mismatched_fields"], 1)
        self.assertEqual(summary["match_percentage"], 80.0)
        self.assertEqual(summary["overall_status"], "DISCREPANCIES FOUND")

        # Verify optional missing-in-both fields are NOT MATCH
        for row in res["rows"]:
            if row["field_name"] == "vendor_name":
                self.assertEqual(row["status"], "MISSING_IN_BOTH")

    def test_fuzzy_name_match_requires_manual_review(self):
        schema = _get_schema("invoice")
        text_a = "Invoice Number: INV-600\nCustomer Name: Johnathon Smith\nInvoice Date: 2026-12-22\nTotal Amount: 100.00\nCurrency: USD\n"
        text_b = "Invoice Number: INV-600\nCustomer Name: Jonathan Smith\nInvoice Date: 2026-12-22\nTotal Amount: 100.00\nCurrency: USD\n"
        ext_a = extract_fields_from_text(text_a, schema["fields"])["fields"]
        ext_b = extract_fields_from_text(text_b, schema["fields"])["fields"]
        norm_a, meta_a = normalize_document_fields(schema["fields"], ext_a)
        norm_b, meta_b = normalize_document_fields(schema["fields"], ext_b)
        val_a = validate_document("A", schema, ext_a, norm_a, meta_a)
        val_b = validate_document("B", schema, ext_b, norm_b, meta_b)
        res = compare_documents(schema, ext_a, ext_b, norm_a, norm_b, meta_a, meta_b, val_a, val_b, fuzzy_threshold=85)

        cust_row = next(r for r in res["rows"] if r["field_name"] == "customer_name")
        self.assertEqual(cust_row["status"], "REVIEW_REQUIRED")
        self.assertIsNotNone(cust_row["similarity_score"])
        self.assertEqual(res["summary"]["overall_status"], "MANUAL REVIEW REQUIRED")


class FullAPIEndToEndTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_full_comparison_review_reports_and_append_only_audit(self):
        doc_a = SimpleUploadedFile(
            "ref_inv.txt",
            b"Invoice No: INV-900\nCustomer Name: Alice\nBill Date: 22/12/2026\nGrand Total: \xe2\x82\xb91,500.00\n",
            content_type="text/plain",
        )
        doc_b = SimpleUploadedFile(
            "ver_inv.txt",
            b"Inv No: INV-900\nClient Name: Alice\nInvoice Date: 2026-12-22\nTotal Amount: 1800.00\nCurrency: INR\n",
            content_type="text/plain",
        )

        # Upload
        up = self.client.post(
            "/api/comparisons/upload/",
            {"document_a": doc_a, "document_b": doc_b, "schema_slug": "invoice"},
            format="multipart",
        )
        self.assertEqual(up.status_code, 201)
        comp_id = up.data["id"]

        # Extract
        ex = self.client.post(f"/api/comparisons/{comp_id}/extract/")
        self.assertEqual(ex.status_code, 200)
        self.assertEqual(ex.data["status"], "EXTRACTED")

        # Validate
        va = self.client.post(f"/api/comparisons/{comp_id}/validate/")
        self.assertEqual(va.status_code, 200)
        self.assertEqual(va.data["status"], "VALIDATED")

        # Compare
        co = self.client.post(f"/api/comparisons/{comp_id}/compare/")
        self.assertEqual(co.status_code, 200)
        self.assertEqual(co.data["verification_status"], "DISCREPANCIES FOUND")
        self.assertEqual(co.data["match_percentage"], 80.0)

        # Results
        res = self.client.get(f"/api/comparisons/{comp_id}/results/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data["rows"]), 9)

        # Manual Review: correct total_amount in Doc B from 1800.00 to 1500.00 and approve
        rev = self.client.post(
            f"/api/comparisons/{comp_id}/review/",
            {
                "action": "approve",
                "reviewer_id": "qa_lead",
                "reason": "Verified against signed PO; corrected OCR amount.",
                "corrections": [{"document": "B", "field_name": "total_amount", "updated_value": "1500.00"}],
            },
            format="json",
        )
        self.assertEqual(rev.status_code, 200)
        self.assertEqual(rev.data["verification_status"], "VERIFIED")
        self.assertEqual(rev.data["match_percentage"], 100.0)
        self.assertEqual(rev.data["review_status"], "APPROVED")
        # Original OCR preserved
        self.assertEqual(rev.data["doc_b_original_extracted_fields"]["total_amount"]["raw_value"], "1800.00")

        # Reports (PDF, CSV, JSON)
        for fmt, ctype in (("pdf", "application/pdf"), ("csv", "text/csv"), ("json", "application/json")):
            rep = self.client.get(f"/api/comparisons/{comp_id}/report/?format={fmt}")
            self.assertEqual(rep.status_code, 200)
            self.assertIn(ctype, rep["Content-Type"])
            self.assertGreater(len(rep.content), 100)

        # JSON report content verification
        rep_json = json.loads(self.client.get(f"/api/comparisons/{comp_id}/report/?format=json").content)
        self.assertEqual(rep_json["overall_status"], "VERIFIED")
        self.assertEqual(len(rep_json["manual_corrections"]), 1)

        # Audit log contains all expected append-only events
        aud = self.client.get(f"/api/comparisons/{comp_id}/audit/")
        self.assertEqual(aud.status_code, 200)
        event_types = {e["event_type"] for e in aud.data["events"]}
        self.assertTrue({
            "DOCUMENTS_UPLOADED",
            "OCR_EXTRACTION_COMPLETED",
            "VALIDATION_COMPLETED",
            "COMPARISON_COMPLETED",
            "MANUAL_CORRECTION",
            "REVIEW_APPROVED",
        }.issubset(event_types))

        # Audit immutability enforced at model layer
        ev = AuditEvent.objects.first()
        ev.summary = "tampered"
        with self.assertRaises(PermissionError):
            ev.save()
        with self.assertRaises(PermissionError):
            ev.delete()

        # Analytics endpoint
        an = self.client.get("/api/analytics/")
        self.assertEqual(an.status_code, 200)
        self.assertEqual(an.data["total_comparisons"], 1)

    def test_custom_schema_creation_endpoint(self):
        resp = self.client.post(
            "/api/schemas/",
            {
                "name": "Delivery Challan",
                "version": "1.0.0",
                "fields": [
                    {"name": "challan_no", "label": "Challan Number", "type": "identifier", "required": True, "aliases": ["DC No"]},
                    {"name": "receiver_name", "label": "Receiver Name", "type": "text", "required": True, "fuzzy": True},
                ],
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        listed = self.client.get("/api/schemas/")
        self.assertTrue(any(s["name"] == "Delivery Challan" for s in listed.data["schemas"]))

    def test_report_generators_direct(self):
        record = {
            "id": "test-1234",
            "doc_a_filename": "a.pdf",
            "doc_b_filename": "b.pdf",
            "schema_name": "Invoice",
            "schema_version": "1.0.0",
            "match_percentage": 100.0,
            "verification_status": "VERIFIED",
            "comparison_result": {"summary": {"overall_reasons": ["All good."]}, "rows": []},
            "doc_a_validation": {"errors": []},
            "doc_b_validation": {"errors": []},
        }
        self.assertTrue(generate_pdf_report(record).startswith(b"%PDF"))
        self.assertIn(b"test-1234", generate_csv_report(record))
        self.assertIn(b"test-1234", generate_json_report(record))
