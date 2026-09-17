"""Production entrypoint for PDF to Word Professional Platform V2.5.1."""
import os

os.environ.setdefault("APP_VERSION", "2.5.1")

from app.main_v24 import app

__all__ = ["app"]
