# OCR Document Verification & Comparison System

A full-stack web application that extracts text from two uploaded documents (**Document A: Reference** and **Document B: Verification**), extracts and normalizes key-value fields, validates each document independently against a schema, compares fields side by side, flags discrepancies/missing/ambiguous/invalid values, supports manual review with preserved original OCR outputs, generates downloadable PDF/CSV/JSON reports, and records an append-only audit trail.

---

## Features

- **Real Local Text Extraction & OCR** (no paid OCR APIs):
  - Digital PDFs via **PyMuPDF (`fitz`)** with automatic detection of scanned pages requiring OCR
  - Scanned PDFs & images (`PNG`, `JPG`, `JPEG`) via **Tesseract OCR (`pytesseract`)** with **OpenCV** preprocessing (resize/upscale, grayscale, bilateral noise reduction, skew estimation/deskewing, adaptive thresholding)
  - Word documents (`DOCX`) via **python-docx** (paragraphs and tables)
  - Plain text (`TXT`) direct reading
- **Field Extraction & Normalization**:
  - Schema-driven regex & alias matching (e.g., `Invoice No` / `Inv No` → `invoice_id`, `Bill Date` → `invoice_date`, `Grand Total` → `total_amount`)
  - Unambiguous dates normalized to `YYYY-MM-DD`; **ambiguous dates** (e.g. `03/04/2026`) flagged for manual review instead of guessing
  - Currency symbols mapped to ISO codes (`₹` → `INR`, `$` → `USD`, `€` → `EUR`, `£` → `GBP`, etc.)
  - Original raw extracted values preserved alongside normalized values
- **Independent Schema Validation**:
  - Checks mandatory fields, missing values, data types, date/email/phone formats, negative monetary values, allowed ISO currency codes, numeric ranges, and domain business rules (e.g. `tax_amount <= total_amount`, `subtotal + tax_amount ≈ total_amount`, `due_date >= invoice_date`)
- **Comparison Engine**:
  - Exact matching for identifiers, dates, and numeric amounts
  - Optional **RapidFuzz** fuzzy similarity scoring for names/descriptive text with configurable threshold (approximate matches flagged as `REVIEW_REQUIRED`)
  - Statuses: `MATCH`, `MISMATCH`, `MISSING_IN_A`, `MISSING_IN_B`, `MISSING_IN_BOTH`, `INVALID`, `REVIEW_REQUIRED`
  - Match Percentage = `(Matched / Total Applicable Fields Checked) × 100` (missing-in-both excluded from matches; `N/A` if zero applicable fields)
- **Manual Review & Immutable Audit Trail**:
  - Side-by-side previews, field override corrections (original OCR output preserved), revalidate/re-compare, approve/reject with required reason
  - Append-only audit events (`DOCUMENTS_UPLOADED`, `OCR_EXTRACTION_COMPLETED`, `VALIDATION_COMPLETED`, `COMPARISON_COMPLETED`, `MANUAL_CORRECTION`, `REVIEW_APPROVED`, `REVIEW_REJECTED`) — no update/delete endpoints; DynamoDB uses `ConditionExpression="attribute_not_exists(event_id)"`
- **Reports**: PDF (ReportLab), CSV, and JSON downloads generated from live database records
- **7 Dashboard Pages**: Dashboard, Document Comparison, Comparison History, Schema Management, Manual Review, Analytics (Recharts), and Audit History

---

## Project Structure

```text
ocr_document_verification/
    frontend/
        src/
            components/
            pages/
            services/
            styles/
        package.json
    backend/
        manage.py
        config/
        documents/
        ocr/
        extraction/
        normalization/
        validation/
        comparison/
        schemas/
        reports/
        audit/
        storage/
        tests/
        requirements.txt
        .env.example
    sample_documents/
    README.md
    .gitignore
```

---

## Windows Command Prompt Setup Instructions

### 1. Prerequisites

- **Python 3.12+** (recommended; Python 3.12 has prebuilt wheels for OpenCV, PyMuPDF, RapidFuzz, and Pillow)
- **Node.js 18+** and **npm**
- **Tesseract OCR** (required for scanned PDFs and PNG/JPG/JPEG OCR)

### 2. Install Tesseract OCR on Windows

Download and run the Windows installer from UB Mannheim:

- <https://github.com/UB-Mannheim/tesseract/wiki>

During installation, use the default path:

```text
C:\Program Files\Tesseract-OCR
```

Add `C:\Program Files\Tesseract-OCR` to your Windows **PATH**, or set `TESSERACT_CMD` in `backend\.env`:

```env
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
```

Verify in Command Prompt:

```cmd
tesseract --version
```

> **Note:** Digital PDF, DOCX, and TXT extraction work even without Tesseract installed. Scanned PDFs and image files require Tesseract OCR; the app explicitly reports Tesseract status instead of fabricating OCR results.

### 3. Backend Setup & Run (Windows Command Prompt)

```cmd
cd ocr_document_verification\backend
py -3.12 -m venv .venv
.venv\Scripts\activate
copy .env.example .env
pip install -r requirements.txt
python manage.py migrate
python generate_samples.py
python manage.py runserver 8080
```

The API will be available at `http://127.0.0.1:8080/api/`.

### 4. Frontend Setup & Run (New Command Prompt Window)

```cmd
cd ocr_document_verification\frontend
npm install
npm run dev
```

Open the dashboard at `http://localhost:5173`. Vite proxies `/api` requests to `http://127.0.0.1:8080`.

---

## AWS DynamoDB Cloud Mode (Optional)

By default, local development uses SQLite (`STORAGE_BACKEND=sqlite`). To switch to DynamoDB, edit `backend\.env` (never expose AWS credentials to the frontend):

```env
STORAGE_BACKEND=dynamodb
AWS_REGION=ap-south-1
AWS_ACCESS_KEY_ID=your-key-id
AWS_SECRET_ACCESS_KEY=your-secret-key
DYNAMODB_COMPARISONS_TABLE=ocr_doc_comparisons
DYNAMODB_SCHEMAS_TABLE=ocr_doc_schemas
DYNAMODB_AUDIT_TABLE=ocr_doc_audit_events
# Optional DynamoDB Local endpoint:
# DYNAMODB_ENDPOINT_URL=http://localhost:8000
```

Required DynamoDB table partition keys:

| Table | Partition Key |
|---|---|
| `ocr_doc_comparisons` | `id` (String) |
| `ocr_doc_schemas` | `slug` (String) |
| `ocr_doc_audit_events` | `event_id` (String) |

---

## REST API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health/` | Health check, OCR availability, storage backend |
| `POST` | `/api/comparisons/upload/` | Upload Document A & Document B |
| `POST` | `/api/comparisons/{id}/extract/` | Extract text & key-value fields |
| `POST` | `/api/comparisons/{id}/validate/` | Normalize & validate both documents |
| `POST` | `/api/comparisons/{id}/compare/` | Run field-by-field comparison |
| `GET` | `/api/comparisons/` | List comparisons (searchable/filterable) |
| `GET` | `/api/comparisons/{id}/` | Get full comparison record |
| `GET` | `/api/comparisons/{id}/results/` | Get comparison summary, rows, & validation errors |
| `POST` | `/api/comparisons/{id}/review/` | Submit field corrections, revalidate, approve/reject |
| `GET` | `/api/comparisons/{id}/audit/` | Get append-only audit trail for a comparison |
| `GET` | `/api/comparisons/{id}/report/?format=pdf\|csv\|json` | Download report |
| `GET` | `/api/comparisons/{id}/document/{a\|b}/` | Controlled private file preview |
| `GET` / `POST` | `/api/schemas/` | List built-in & custom schemas / create custom schema |
| `GET` | `/api/analytics/` | Aggregated verification analytics |
| `GET` | `/api/audit/` | Global append-only audit history |
| `GET` / `POST` | `/api/samples/` & `/api/samples/load/` | List & load sample document pairs |

---

## Sample Documents

Eight real sample document pairs are generated under `sample_documents/` (accessible directly via the **Load Sample Documents** button):

1. `01_identical_invoices` — Identical PDF invoices (`VERIFIED`, 100%)
2. `02_different_total_amounts` — PDF invoices differing in total amount (`DISCREPANCIES FOUND`)
3. `03_different_customer_names` — DOCX invoices with slightly different customer names (fuzzy review)
4. `04_missing_mandatory_fields` — TXT pair missing Invoice ID & Tax Amount in Doc B
5. `05_invalid_date` — TXT pair with invalid calendar date (`32/13/2026`)
6. `06_different_field_names_same_values` — Aliases & formatting (`₹1,500.00` vs `1500.00 INR`, `22/12/2026` vs `2026-12-22`)
7. `07_employee_different_email` — Employee registration DOCX pair with mismatched email
8. `08_scanned_ocr_pair` — Raster PNG invoices requiring Tesseract OCR

---

## Running Automated Tests

```cmd
cd ocr_document_verification\backend
.venv\Scripts\activate
python manage.py test tests --verbosity=2
```
