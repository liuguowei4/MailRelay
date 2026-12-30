"""Read a consistent configuration snapshot and restore it in a single write."""
import sqlite3

from .store import Record, Store, _record, _rule_values

# Keep the format independent of the live tables. Never copy IMAP cursors,
# connection details, logs, cooldown history or credentials in plaintext here.
_ACCOUNTS = (
    "email", "password_encrypted", "imap_host", "imap_port", "imap_security",
    "smtp_host", "smtp_port", "smtp_security", "new_only", "include_read", "enabled",
)
_RULES = (
    "name", "account_id", "priority", "sender_contains", "sender_regex",
    "subject_contains", "subject_regex", "body_contains", "time_start", "time_end",
    "date_start", "date_end", "weekdays",
    "reply_enabled", "reply_template", "reply_subject", "reply_format", "cooldown_minutes",
    "forward_enabled", "forward_to", "include_body", "include_attachments", "dry_run", "enabled",
)
_TEMPLATES = ("name", "reply_subject", "reply_format", "reply_template")
_SENDERS = ("kind", "pattern")
MAX_RECORDS = 5000


class TooManyRecords(ValueError):
    """The archive would contain too many entries in a collection."""


class ArchiveTooLarge(ValueError):
    """The archive exceeds the configured size limit."""


class DestinationNotEmpty(ValueError):
    """A restore would overwrite or combine configurations."""


def snapshot(store: Store, fallback_minutes: int, max_bytes: int) -> Record:
    with store._connect() as db:
        db.execute("BEGIN")
        row = db.execute("SELECT cooldown_minutes FROM settings WHERE id = 1").fetchone()
        result: Record = {"cooldown_minutes": (row and row[0]) or fallback_minutes}
        for table, columns in (
            ("accounts", ("id", *_ACCOUNTS)), ("rules", _RULES),
            ("templates", _TEMPLATES), ("senders", _SENDERS),
        ):
            # Only static column names reach SQL. Read one template at a time
            # so a large collection of inline images cannot exhaust memory.
            records: list[Record] = []
            for row in db.execute(f"SELECT {', '.join(columns)} FROM {table} ORDER BY id"):
                if len(records) >= MAX_RECORDS:
                    raise TooManyRecords
                max_bytes -= sum(len(v.encode()) for v in row if isinstance(v, str))
                if max_bytes < 0:
                    raise ArchiveTooLarge
                records.append(_record(row))
            result[table] = records
        return result


def _insert(db: sqlite3.Connection, table: str, columns: tuple[str, ...], data: Record) -> int:
    names = ", ".join(columns)
    values = ", ".join(":" + name for name in columns)
    cursor = db.execute(f"INSERT INTO {table} ({names}) VALUES ({values})", data)
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def restore(
    store: Store, accounts: list[Record], rules: list[Record], cooldown_minutes: int,
    templates: list[Record], senders: list[Record],
) -> None:
    with store._connect() as db:
        # Check emptiness under the write lock. A concurrent restore or account
        # creation must not be able to slip between the check and the writes.
        db.execute("BEGIN IMMEDIATE")
        if db.execute(
            "SELECT 1 FROM accounts UNION ALL SELECT 1 FROM rules UNION ALL "
            "SELECT 1 FROM templates UNION ALL SELECT 1 FROM senders LIMIT 1"
        ).fetchone():
            raise DestinationNotEmpty
        ids: dict[int, int] = {}
        for account in accounts:
            safe = {**account, "enabled": False, "new_only": True}
            ids[account["id"]] = _insert(db, "accounts", _ACCOUNTS, safe)
        for rule in rules:
            source = rule["account_id"]
            target = ids[source] if source is not None else None
            _insert(db, "rules", _RULES, {**_rule_values(rule), "account_id": target, "dry_run": True})
        for template in templates:
            _insert(db, "templates", _TEMPLATES, template)
        for sender in senders:
            _insert(db, "senders", _SENDERS, sender)
        db.execute(
            "INSERT INTO settings(id, cooldown_minutes) VALUES (1, ?) "
            "ON CONFLICT(id) DO UPDATE SET cooldown_minutes = excluded.cooldown_minutes",
            (cooldown_minutes,),
        )
