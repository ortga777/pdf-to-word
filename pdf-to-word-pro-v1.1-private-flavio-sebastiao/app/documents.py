"""Compatibility facade for workspace documents.

The platform database owns the canonical documents table. Keeping this small
facade preserves the existing application import surface while preventing a
second documents schema from being created against the same SQLite database.
"""

from app.platform import (
    create_document,
    delete_document,
    get_document,
    list_documents,
    update_document,
)


def init_documents_db():
    """Compatibility no-op; the canonical schema is initialized by platform."""
    return None


__all__ = [
    "create_document",
    "delete_document",
    "get_document",
    "init_documents_db",
    "list_documents",
    "update_document",
]
