from app.platform import platform_status
from app.intelligence import analyze_document

INTEGRATION_READY = True


def manifest():
    return {
        "version": "2.4.0",
        "integration_ready": INTEGRATION_READY,
        "services": ["conversion", "ocr", "intelligence", "workspace", "api", "cloud", "enterprise"],
        "platform": platform_status(),
    }
