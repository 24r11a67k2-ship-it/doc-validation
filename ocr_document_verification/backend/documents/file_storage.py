import mimetypes
import uuid
from pathlib import Path
from django.conf import settings


def sanitize_filename(filename: str) -> str:
    name = Path(filename).name
    return name.replace("..", "_").strip() or "document"


def validate_uploaded_file(uploaded_file) -> str:
    ext = Path(uploaded_file.name).suffix.lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(settings.ALLOWED_EXTENSIONS))
        raise ValueError(f"Unsupported file format '{ext}'. Allowed formats: {allowed}.")
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if uploaded_file.size > max_bytes:
        raise ValueError(f"File '{uploaded_file.name}' exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB} MB.")
    return ext


def save_private_file(comp_id: str, side: str, uploaded_file) -> tuple[str, str, int]:
    ext = validate_uploaded_file(uploaded_file)
    safe_name = sanitize_filename(uploaded_file.name)
    folder = settings.PRIVATE_UPLOAD_DIR / str(comp_id)
    folder.mkdir(parents=True, exist_ok=True)
    storage_filename = f"{side}_{uuid.uuid4().hex[:8]}{ext}"
    full_path = folder / storage_filename

    with full_path.open("wb") as dest:
        for chunk in uploaded_file.chunks():
            dest.write(chunk)

    mime_type, _ = mimetypes.guess_type(safe_name)
    if not mime_type:
        mime_type = getattr(uploaded_file, "content_type", None) or "application/octet-stream"
    return f"{comp_id}/{storage_filename}", mime_type, uploaded_file.size


def save_private_bytes(comp_id: str, side: str, original_filename: str, content: bytes) -> tuple[str, str, int]:
    ext = Path(original_filename).suffix.lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file format '{ext}'.")
    safe_name = sanitize_filename(original_filename)
    folder = settings.PRIVATE_UPLOAD_DIR / str(comp_id)
    folder.mkdir(parents=True, exist_ok=True)
    storage_filename = f"{side}_{uuid.uuid4().hex[:8]}{ext}"
    full_path = folder / storage_filename
    full_path.write_bytes(content)
    mime_type, _ = mimetypes.guess_type(safe_name)
    return f"{comp_id}/{storage_filename}", mime_type or "application/octet-stream", len(content)


def resolve_private_path(storage_key: str) -> Path:
    base = settings.PRIVATE_UPLOAD_DIR.resolve()
    target = (base / storage_key).resolve()
    if base not in target.parents:
        raise PermissionError("Invalid storage key path.")
    return target
