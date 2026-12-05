"""Configuration centralisee de l'application (variables d'environnement / .env)."""
import os

from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def _list(name: str, default: str) -> list[str]:
    raw = os.getenv(name, default)
    return [x.strip() for x in raw.split(",") if x.strip()]


# --- NoSQL / MongoDB (Partie Mariem) ---
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "smartwaste_db")
MONGO_WRITE_CONCERN = os.getenv("MONGO_WRITE_CONCERN", "majority")
MONGO_READ_CONCERN = os.getenv("MONGO_READ_CONCERN", "local")

# --- SQL / PostgreSQL (frontiere desactivee) ---
SQL_ENABLED = _bool("SQL_ENABLED", False)

# --- Modele YOLO ---
MODEL_PATH = os.getenv("MODEL_PATH", "ai/models/best.pt")
MODEL_VERSION = os.getenv("MODEL_VERSION", "YOLO_v1")
USE_MOCK_MODEL = _bool("USE_MOCK_MODEL", True)
MODEL_CONF_THRESHOLD = float(os.getenv("MODEL_CONF_THRESHOLD", "0.25"))

# 5 classes issues du regroupement des 60 categories TACO (CDC Section 5.3)
CLASSES = _list("WASTE_CLASSES", "plastic,glass,metal,paper,other")

# --- Regles d'alerte (CDC Section 11.2) ---
ALERT_TARGET_CLASSES = _list("ALERT_TARGET_CLASSES", "plastic")
ALERT_MIN_CONFIDENCE = float(os.getenv("ALERT_MIN_CONFIDENCE", "0.80"))
ALERT_VIDEO_MIN_FRAMES = int(os.getenv("ALERT_VIDEO_MIN_FRAMES", "3"))
ALERT_DENSITY_THRESHOLD = int(os.getenv("ALERT_DENSITY_THRESHOLD", "5"))
ALERT_LOW_CONFIDENCE = float(os.getenv("ALERT_LOW_CONFIDENCE", "0.40"))
ALERT_HAZARD_CLASSES = _list("ALERT_HAZARD_CLASSES", "")

# --- Application ---
API_URL = os.getenv("API_URL", "http://localhost:8000")
CORS_ORIGINS = _list("CORS_ORIGINS", "*")
BACKUP_DIR = os.getenv("BACKUP_DIR", "backups")
LOG_FILE = os.getenv("LOG_FILE", "logs/app.log")
SEED_DEMO_ON_START = _bool("SEED_DEMO_ON_START", False)

# --- Authentification Admin ---
AUTH_REQUIRED = _bool("AUTH_REQUIRED", True)
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
ADMIN_PASSWORD_HASH = os.getenv("ADMIN_PASSWORD_HASH", "")
AUTH_SECRET_KEY = os.getenv("AUTH_SECRET_KEY", "")
AUTH_TOKEN_EXPIRE_MINUTES = int(os.getenv("AUTH_TOKEN_EXPIRE_MINUTES", "480"))
AUTH_MAX_FAILED_ATTEMPTS = int(os.getenv("AUTH_MAX_FAILED_ATTEMPTS", "5"))
AUTH_LOCKOUT_SECONDS = int(os.getenv("AUTH_LOCKOUT_SECONDS", "60"))
