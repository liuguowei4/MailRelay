"""SQLite storage for MailRelay."""

from .store import Conflict, NotFound, Store

__all__ = ["Conflict", "NotFound", "Store"]
