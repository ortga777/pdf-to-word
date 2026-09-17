"""V2.4 platform entrypoint.

This module is intentionally separate so the existing production converter remains stable
until the final V2.4 integration is reviewed and merged as one release.
"""
from app.platform import platform_status
from app.intelligence import analyze_document

PLATFORM_VERSION = "2.4.0"
FEATURES = {
    "performance_stability": True,
    "advanced_pdf_engine": True,
    "ocr_pro": True,
    "document_intelligence": True,
    "workspace": True,
    "cloud_foundation": True,
    "rest_api": True,
    "enterprise_foundation": True,
}

def platform_manifest():
    return {"version": PLATFORM_VERSION, "features": FEATURES, "status": platform_status()}
