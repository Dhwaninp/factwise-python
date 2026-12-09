"""Minimal Django settings. No SQL database is used: data lives in JSON files under ``db/``."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-not-for-production")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = ["planner"]
MIDDLEWARE = []
ROOT_URLCONF = "config.urls"
DATABASES = {}
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Persistence / export locations (override with env vars if needed).
DB_DIR = Path(os.environ.get("PLANNER_DB_DIR", BASE_DIR / "db"))
OUT_DIR = Path(os.environ.get("PLANNER_OUT_DIR", BASE_DIR / "out"))
