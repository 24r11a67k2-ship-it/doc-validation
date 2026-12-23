import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent

load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-only-docuvalidate-secret-key-change-in-production")
DEBUG = os.getenv("DJANGO_DEBUG", "true").lower() in ("1", "true", "yes")
ALLOWED_HOSTS = [
    h.strip() for h in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",") if h.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "users",
    "schemas",
    "documents",
    "audit",
    "analytics",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOWED_ORIGINS = [
    o.strip() for o in os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()
]
CORS_ALLOW_CREDENTIALS = True
X_FRAME_OPTIONS = "SAMEORIGIN"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "users.auth.TokenOrSessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
        "rest_framework.parsers.FormParser",
    ],
    "URL_FORMAT_OVERRIDE": None,
}

# Storage configuration: local (SQLite + private disk) or aws (DynamoDB + S3)
STORAGE_MODE = os.getenv("STORAGE_MODE", "local").strip().lower()
LOCAL_STORAGE_DIR = Path(os.getenv("LOCAL_STORAGE_DIR", str(BASE_DIR / "private_storage")))
if not LOCAL_STORAGE_DIR.is_absolute():
    LOCAL_STORAGE_DIR = BASE_DIR / LOCAL_STORAGE_DIR
LOCAL_STORAGE_DIR.mkdir(parents=True, exist_ok=True)

MAX_UPLOAD_SIZE_MB = int(os.getenv("MAX_UPLOAD_SIZE_MB", "20"))
ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".docx", ".txt", ".csv"}

# Configurable institution / country defaults
DEFAULT_COUNTRY = os.getenv("DEFAULT_COUNTRY", "IN").strip().upper()
DEFAULT_COUNTRY_CODE = os.getenv("DEFAULT_COUNTRY_CODE", "+91").strip()
DEFAULT_MOBILE_PATTERN = os.getenv("DEFAULT_MOBILE_PATTERN", r"^[6-9][0-9]{9}$").strip()
DEFAULT_DUPLICATE_SCOPE = os.getenv("DEFAULT_DUPLICATE_SCOPE", "category_and_schema").strip()
ALLOW_DEMO_DATA = os.getenv("ALLOW_DEMO_DATA", "true").lower() in ("1", "true", "yes")

# OCR settings
TESSERACT_CMD = os.getenv("TESSERACT_CMD", "").strip()
OCR_DPI = int(os.getenv("OCR_DPI", "250"))
OCR_LOW_CONFIDENCE_THRESHOLD = float(os.getenv("OCR_LOW_CONFIDENCE_THRESHOLD", "70"))

# AWS Settings (credentials read via standard boto3 provider chain, never exposed to frontend)
AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")
AWS_S3_BUCKET = os.getenv("AWS_S3_BUCKET", "").strip()
AWS_S3_SSE = os.getenv("AWS_S3_SSE", "AES256").strip()
AWS_S3_PRESIGNED_EXPIRY_SECONDS = int(os.getenv("AWS_S3_PRESIGNED_EXPIRY_SECONDS", "300"))
DYNAMODB_DOCUMENTS_TABLE = os.getenv("DYNAMODB_DOCUMENTS_TABLE", "docuvalidate_documents")
DYNAMODB_SCHEMAS_TABLE = os.getenv("DYNAMODB_SCHEMAS_TABLE", "docuvalidate_schemas")
DYNAMODB_AUDIT_TABLE = os.getenv("DYNAMODB_AUDIT_TABLE", "docuvalidate_audit_history")
DYNAMODB_ITEM_SIZE_THRESHOLD_BYTES = int(os.getenv("DYNAMODB_ITEM_SIZE_THRESHOLD_BYTES", "300000"))
DYNAMODB_ENDPOINT_URL = os.getenv("DYNAMODB_ENDPOINT_URL", "").strip() or None

# Project paths
SAMPLE_DOCUMENTS_DIR = PROJECT_ROOT / "sample_documents"
EVALUATION_DATASET_DIR = PROJECT_ROOT / "evaluation_dataset"

# Logging (avoid sensitive document content in logs)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {"class": "logging.StreamHandler"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
}
