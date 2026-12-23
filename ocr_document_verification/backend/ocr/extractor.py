import io
import os
import shutil
from pathlib import Path
from typing import Any

import docx
import pymupdf  # PyMuPDF
import pytesseract
from django.conf import settings
from PIL import Image

from .preprocess import preprocess_image


class TesseractNotInstalledError(RuntimeError):
    """Raised when OCR is required but Tesseract executable cannot be located."""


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
            "Tesseract OCR executable was not found on this machine. "
            "Install Tesseract OCR locally and ensure it is on PATH or set TESSERACT_CMD in backend/.env "
            "(Windows default: C:\\Program Files\\Tesseract-OCR\\tesseract.exe)."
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
            "message": (
                "Tesseract OCR is not installed or not found on PATH. Digital PDF, DOCX, and TXT extraction "
                "work immediately; scanned PDF and image OCR require Tesseract OCR."
            ),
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
        return {
            "available": False,
            "cmd": cmd,
            "version": None,
            "message": f"Tesseract binary found at {cmd} but failed to execute: {exc}",
        }


def _ocr_pil_image(image: Image.Image, page_number: int) -> dict[str, Any]:
    _configure_pytesseract()
    low_conf_threshold = float(getattr(settings, "OCR_LOW_CONFIDENCE_THRESHOLD", 70))

    processed_img, steps = preprocess_image(image)
    config = "--oem 3 --psm 6"

    data = pytesseract.image_to_data(
        processed_img,
        output_type=pytesseract.Output.DICT,
        config=config,
    )
    raw_text = pytesseract.image_to_string(processed_img, config=config)

    confidences: list[float] = []
    low_confidence_words: list[dict[str, Any]] = []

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
            low_confidence_words.append(
                {
                    "text": word,
                    "confidence": round(conf, 2),
                    "page": page_number,
                    "line": int(data.get("line_num", [0] * n_boxes)[i] or 0),
                }
            )

    avg_conf = round(sum(confidences) / len(confidences), 2) if confidences else None
    return {
        "page_number": page_number,
        "method": "tesseract_ocr",
        "needs_ocr": True,
        "text": raw_text.strip(),
        "ocr_confidence": avg_conf,
        "word_count": len(confidences),
        "low_confidence_words": low_confidence_words,
        "preprocessing_applied": steps,
    }


def _extract_txt(file_path: Path) -> dict[str, Any]:
    raw_bytes = file_path.read_bytes()
    text = ""
    encoding_used = "utf-8"
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw_bytes.decode(enc)
            encoding_used = enc
            break
        except UnicodeDecodeError:
            continue

    return {
        "full_text": text.strip(),
        "pages": [
            {
                "page_number": 1,
                "method": "text_direct",
                "needs_ocr": False,
                "text": text.strip(),
                "ocr_confidence": None,
                "word_count": len(text.split()),
                "low_confidence_words": [],
                "preprocessing_applied": [],
                "encoding": encoding_used,
            }
        ],
        "ocr_used": False,
        "ocr_confidence": None,
        "low_confidence_words": [],
        "warnings": [],
        "note": "Text extracted directly from TXT file. OCR was not required.",
    }


def _extract_docx(file_path: Path) -> dict[str, Any]:
    document = docx.Document(str(file_path))
    lines: list[str] = []

    # Preserve document body order across paragraphs and tables
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    for child in document.element.body.iterchildren():
        if isinstance(child, CT_P):
            para = Paragraph(child, document)
            if para.text.strip():
                lines.append(para.text.strip())
        elif isinstance(child, CT_Tbl):
            table = Table(child, document)
            for row in table.rows:
                cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                # Deduplicate adjacent merged cell values
                non_empty = [c for c in cells if c]
                if len(non_empty) == 2:
                    lines.append(f"{non_empty[0]}: {non_empty[1]}")
                elif non_empty:
                    lines.append(" | ".join(non_empty))

    full_text = "\n".join(lines).strip()
    return {
        "full_text": full_text,
        "pages": [
            {
                "page_number": 1,
                "method": "docx_parser",
                "needs_ocr": False,
                "text": full_text,
                "ocr_confidence": None,
                "word_count": len(full_text.split()),
                "low_confidence_words": [],
                "preprocessing_applied": [],
            }
        ],
        "ocr_used": False,
        "ocr_confidence": None,
        "low_confidence_words": [],
        "warnings": [],
        "note": "Text extracted directly from DOCX paragraphs and tables. OCR was not required.",
    }


def _extract_pdf(file_path: Path) -> dict[str, Any]:
    dpi = int(getattr(settings, "OCR_DPI", 250))
    pages_out: list[dict[str, Any]] = []
    warnings: list[str] = []
    all_low_conf: list[dict[str, Any]] = []
    all_conf_values: list[float] = []
    ocr_used = False

    with pymupdf.open(str(file_path)) as doc:
        for idx, page in enumerate(doc, start=1):
            digital_text = (page.get_text("text") or "").strip()
            images = page.get_images(full=True)
            # Detect scanned PDF page: very little digital text, or image-heavy with sparse text
            needs_ocr = (len(digital_text) < 40) or (len(images) > 0 and len(digital_text) < 80)

            if not needs_ocr:
                pages_out.append(
                    {
                        "page_number": idx,
                        "method": "pymupdf_digital",
                        "needs_ocr": False,
                        "text": digital_text,
                        "ocr_confidence": None,
                        "word_count": len(digital_text.split()),
                        "low_confidence_words": [],
                        "preprocessing_applied": [],
                    }
                )
            else:
                ocr_used = True
                pix = page.get_pixmap(dpi=dpi, alpha=False)
                pil_img = Image.open(io.BytesIO(pix.tobytes("png")))
                ocr_page = _ocr_pil_image(pil_img, page_number=idx)
                pages_out.append(ocr_page)
                if ocr_page["ocr_confidence"] is not None:
                    all_conf_values.append(ocr_page["ocr_confidence"])
                all_low_conf.extend(ocr_page["low_confidence_words"])

    full_text = "\n\n".join(
        f"--- Page {p['page_number']} ---\n{p['text']}" if len(pages_out) > 1 else p["text"]
        for p in pages_out
        if p["text"]
    ).strip()

    avg_conf = round(sum(all_conf_values) / len(all_conf_values), 2) if all_conf_values else None
    if all_low_conf:
        warnings.append(
            f"{len(all_low_conf)} OCR word(s) scored below the confidence threshold and may require manual review."
        )

    return {
        "full_text": full_text,
        "pages": pages_out,
        "ocr_used": ocr_used,
        "ocr_confidence": avg_conf,
        "low_confidence_words": all_low_conf,
        "warnings": warnings,
        "note": (
            "OCR confidence reflects text recognition clarity only and does not prove document authenticity."
            if ocr_used
            else "All PDF pages contained embedded digital text extracted via PyMuPDF."
        ),
    }


def _extract_image(file_path: Path) -> dict[str, Any]:
    with Image.open(file_path) as img:
        page_out = _ocr_pil_image(img, page_number=1)

    warnings: list[str] = []
    if page_out["low_confidence_words"]:
        warnings.append(
            f"{len(page_out['low_confidence_words'])} OCR word(s) scored below the confidence threshold and may require manual review."
        )

    return {
        "full_text": page_out["text"],
        "pages": [page_out],
        "ocr_used": True,
        "ocr_confidence": page_out["ocr_confidence"],
        "low_confidence_words": page_out["low_confidence_words"],
        "warnings": warnings,
        "note": "OCR confidence reflects text recognition clarity only and does not prove document authenticity.",
    }


def extract_document_text(file_path: str | Path, original_filename: str | None = None) -> dict[str, Any]:
    path = Path(file_path)
    ext = Path(original_filename or path.name).suffix.lower()

    if ext == ".txt":
        return _extract_txt(path)
    if ext == ".docx":
        return _extract_docx(path)
    if ext == ".pdf":
        return _extract_pdf(path)
    if ext in {".png", ".jpg", ".jpeg"}:
        return _extract_image(path)
    raise ValueError(f"Unsupported file format: {ext or 'unknown'}")
