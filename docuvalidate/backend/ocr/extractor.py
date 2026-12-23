import csv
import io
import os
import shutil
from pathlib import Path
from typing import Any

import docx
import pymupdf
import pytesseract
from django.conf import settings
from PIL import Image

from .preprocess import preprocess_image


class TesseractNotInstalledError(RuntimeError):
    """Raised when OCR is required and Tesseract is unavailable."""


def find_tesseract_cmd() -> str | None:
    configured = getattr(settings, "TESSERACT_CMD", "").strip()
    if configured and Path(configured).is_file():
        return configured

    env_cmd = os.getenv("TESSERACT_CMD", "").strip()
    if env_cmd and Path(env_cmd).is_file():
        return env_cmd

    which_cmd = shutil.which("tesseract")
    if which_cmd:
        return which_cmd

    candidates = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
        "/usr/bin/tesseract",
        "/usr/local/bin/tesseract",
        "/opt/homebrew/bin/tesseract",
    ]
    for path in candidates:
        if path and Path(path).is_file():
            return path
    return None


def _configure_pytesseract() -> str:
    cmd = find_tesseract_cmd()
    if not cmd:
        raise TesseractNotInstalledError(
            "Tesseract OCR is not installed or not found on PATH. "
            "Install Tesseract locally or set TESSERACT_CMD in backend/.env."
        )
    pytesseract.pytesseract.tesseract_cmd = cmd
    return cmd


def get_ocr_status() -> dict[str, Any]:
    cmd = find_tesseract_cmd()
    if not cmd:
        return {
            "available": False,
            "cmd": None,
            "version": None,
            "message": "Tesseract OCR is not installed. Digital PDF, DOCX, TXT, and CSV work without it.",
        }
    try:
        pytesseract.pytesseract.tesseract_cmd = cmd
        version = str(pytesseract.get_tesseract_version())
        return {
            "available": True,
            "cmd": cmd,
            "version": version,
            "message": f"Tesseract OCR {version} is ready.",
        }
    except Exception as exc:
        return {"available": False, "cmd": cmd, "version": None, "message": f"Tesseract error: {exc}"}


def _ocr_pil_image(image: Image.Image, page_number: int) -> dict[str, Any]:
    _configure_pytesseract()
    low_conf_threshold = float(getattr(settings, "OCR_LOW_CONFIDENCE_THRESHOLD", 70))
    processed_img, steps = preprocess_image(image)
    config = "--oem 3 --psm 6"

    data = pytesseract.image_to_data(processed_img, output_type=pytesseract.Output.DICT, config=config)
    raw_text = pytesseract.image_to_string(processed_img, config=config)

    confidences: list[float] = []
    low_conf_words: list[dict[str, Any]] = []
    n_boxes = len(data.get("text", []))
    for i in range(n_boxes):
        word = (data["text"][i] or "").strip()
        try:
            conf = float(data["conf"][i])
        except (ValueError, TypeError):
            conf = -1.0
        if not word or conf < 0:
            continue
        confidences.append(conf)
        if conf < low_conf_threshold:
            low_conf_words.append({"text": word, "confidence": round(conf, 2), "page": page_number})

    avg_conf = round(sum(confidences) / len(confidences), 2) if confidences else None
    return {
        "page_number": page_number,
        "method": "tesseract_ocr",
        "text": raw_text.strip(),
        "ocr_confidence": avg_conf,
        "low_confidence_words": low_conf_words,
        "preprocessing_applied": steps,
    }


def _extract_txt(file_path: Path) -> dict[str, Any]:
    raw_bytes = file_path.read_bytes()
    text = ""
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    return {
        "full_text": text.strip(),
        "extraction_method": "text_direct",
        "ocr_used": False,
        "ocr_confidence": None,
        "low_confidence_words": [],
        "pages": [{"page_number": 1, "method": "text_direct", "text": text.strip(), "ocr_confidence": None}],
    }


def _extract_csv(file_path: Path) -> dict[str, Any]:
    raw_bytes = file_path.read_bytes()
    content = ""
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            content = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    reader = list(csv.reader(io.StringIO(content)))
    lines: list[str] = []
    if len(reader) >= 2:
        headers = [h.strip() for h in reader[0]]
        # Handle vertical key,value CSVs or horizontal header+row CSVs
        if len(headers) == 2 and any(k in headers[0].lower() for k in ("field", "key", "attribute", "name")):
            for row in reader[1:]:
                if len(row) >= 2:
                    lines.append(f"{row[0].strip()}: {row[1].strip()}")
        else:
            row = reader[1]
            for h, v in zip(headers, row):
                lines.append(f"{h}: {v.strip()}")
    else:
        for row in reader:
            if len(row) == 2:
                lines.append(f"{row[0].strip()}: {row[1].strip()}")
            elif row:
                lines.append(", ".join(c.strip() for c in row))

    full_text = "\n".join(lines).strip()
    return {
        "full_text": full_text,
        "extraction_method": "csv_parser",
        "ocr_used": False,
        "ocr_confidence": None,
        "low_confidence_words": [],
        "pages": [{"page_number": 1, "method": "csv_parser", "text": full_text, "ocr_confidence": None}],
    }


def _extract_docx(file_path: Path) -> dict[str, Any]:
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    document = docx.Document(str(file_path))
    lines: list[str] = []
    for child in document.element.body.iterchildren():
        if isinstance(child, CT_P):
            p = Paragraph(child, document)
            if p.text.strip():
                lines.append(p.text.strip())
        elif isinstance(child, CT_Tbl):
            t = Table(child, document)
            for row in t.rows:
                cells = [c.text.strip().replace("\n", " ") for c in row.cells if c.text.strip()]
                if len(cells) == 2:
                    lines.append(f"{cells[0]}: {cells[1]}")
                elif cells:
                    lines.append(" | ".join(cells))

    full_text = "\n".join(lines).strip()
    return {
        "full_text": full_text,
        "extraction_method": "docx_parser",
        "ocr_used": False,
        "ocr_confidence": None,
        "low_confidence_words": [],
        "pages": [{"page_number": 1, "method": "docx_parser", "text": full_text, "ocr_confidence": None}],
    }


def _extract_pdf(file_path: Path) -> dict[str, Any]:
    dpi = int(getattr(settings, "OCR_DPI", 250))
    pages: list[dict[str, Any]] = []
    low_conf: list[dict[str, Any]] = []
    conf_vals: list[float] = []
    ocr_used = False
    digital_used = False

    with pymupdf.open(str(file_path)) as doc:
        for idx, page in enumerate(doc, start=1):
            digital_text = (page.get_text("text") or "").strip()
            images = page.get_images(full=True)
            needs_ocr = (len(digital_text) < 35) or (len(images) > 0 and len(digital_text) < 70)
            if not needs_ocr:
                digital_used = True
                pages.append({"page_number": idx, "method": "pymupdf_digital", "text": digital_text, "ocr_confidence": None})
            else:
                ocr_used = True
                pix = page.get_pixmap(dpi=dpi, alpha=False)
                pil_img = Image.open(io.BytesIO(pix.tobytes("png")))
                ocr_page = _ocr_pil_image(pil_img, page_number=idx)
                pages.append(ocr_page)
                if ocr_page["ocr_confidence"] is not None:
                    conf_vals.append(ocr_page["ocr_confidence"])
                low_conf.extend(ocr_page["low_confidence_words"])

    full_text = "\n\n".join(
        f"--- Page {p['page_number']} ---\n{p['text']}" if len(pages) > 1 else p["text"]
        for p in pages
        if p["text"]
    ).strip()

    method = "hybrid_pdf_ocr" if (ocr_used and digital_used) else ("tesseract_ocr" if ocr_used else "pymupdf_digital")
    return {
        "full_text": full_text,
        "extraction_method": method,
        "ocr_used": ocr_used,
        "ocr_confidence": round(sum(conf_vals) / len(conf_vals), 2) if conf_vals else None,
        "low_confidence_words": low_conf,
        "pages": pages,
    }


def _extract_image(file_path: Path) -> dict[str, Any]:
    with Image.open(file_path) as img:
        page_out = _ocr_pil_image(img, page_number=1)
    return {
        "full_text": page_out["text"],
        "extraction_method": "tesseract_ocr",
        "ocr_used": True,
        "ocr_confidence": page_out["ocr_confidence"],
        "low_confidence_words": page_out["low_confidence_words"],
        "pages": [page_out],
    }


def extract_document_text(file_path: str | Path, original_filename: str | None = None) -> dict[str, Any]:
    path = Path(file_path)
    ext = Path(original_filename or path.name).suffix.lower()
    if ext == ".txt":
        return _extract_txt(path)
    if ext == ".csv":
        return _extract_csv(path)
    if ext == ".docx":
        return _extract_docx(path)
    if ext == ".pdf":
        return _extract_pdf(path)
    if ext in {".png", ".jpg", ".jpeg"}:
        return _extract_image(path)
    raise ValueError(f"Unsupported file format: {ext or 'unknown'}")
