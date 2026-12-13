import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

APP_NAME = os.getenv("APP_NAME", "TalentIQ")
APP_VERSION = os.getenv("APP_VERSION", "1.0.0")

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "talentiq_db"),
}

UPLOAD_FOLDER = BASE_DIR / os.getenv("UPLOAD_FOLDER", "uploads")
MAX_FILE_SIZE_MB = int(os.getenv("MAX_FILE_SIZE_MB", "10"))
ALLOWED_EXTENSIONS = {".pdf", ".docx"}

# Flask API
API_HOST = os.getenv("API_HOST", "127.0.0.1")
API_PORT = int(os.getenv("API_PORT", "5000"))

UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)

# Candidate scoring
SHORTLIST_THRESHOLD = float(os.getenv("SHORTLIST_THRESHOLD", "60"))

SCORE_WEIGHTS = {
    "skills": 0.50,
    "keywords": 0.20,
    "semantic": 0.10,
    "experience": 0.12,
    "education": 0.08,
}