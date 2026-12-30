"""Short transactions, one SQLite connection per operation. Times are Unix seconds."""

import math
import sqlite3
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager, nullcontext
from pathlib import Path
from typing import Any, Literal

from .logs import Filters, page

Record = dict[str, Any]
Table = Literal["accounts", "rules"]
_FIELDS = {
    "accounts": {
        "email", "password_encrypted", "imap_host", "imap_port", "imap_security",
        "smtp_host", "smtp_port", "smtp_security", "enabled", "new_only", "include_read",
    },
    "rules": {
        "name", "account_id", "priority", "sender_contains", "sender_regex",
        "subject_contains", "subject_regex", "body_contains", "time_start", "time_end",
        "date_start", "date_end", "weekdays",
        "reply_enabled", "reply_template", "reply_subject", "reply_format", "cooldown_minutes",
        "forward_enabled", "forward_to",
        "include_body", "include_attachments", "dry_run", "enabled",
    },
}
_FLAGS = {
    "enabled", "new_only", "include_read", "reply_enabled", "forward_enabled",
    "include_body", "include_attachments", "dry_run",
}
_RULE_SUMMARY = "id, " + ", ".join(sorted(_FIELDS["rules"] - {"reply_template"}))


class NotFound(LookupError):
    """A requested account or rule no longer exists."""


class Conflict(ValueError):
    """A write would violate a storage constraint."""


def _record(row: sqlite3.Row | None) -> Record:
    if row is None:
        raise NotFound("邮箱账号或规则不存在")
    data = dict(row)
    for field in _FLAGS.intersection(data):
        data[field] = bool(data[field])
    if "weekdays" in data:
        data["weekdays"] = [i + 1 for i in range(7) if data["weekdays"] & (1 << i)]
    return data


def _rule_values(data: Record) -> Record:
    """Encode validated ISO weekdays as seven bits. Zero keeps legacy rules active every day."""
    if "weekdays" not in data:
        return data
    return {**data, "weekdays": sum(1 << (day - 1) for day in data["weekdays"])}


def _remaining_time(seconds: float) -> str:
    hours, minutes = divmod(max(1, math.ceil(seconds / 60)), 60)
    if not hours:
        return f"{minutes} 分钟"
    return f"{hours} 小时" + (f" {minutes} 分钟" if minutes else "")


class Store:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
            # Check and add the columns under the same lock, even on concurrent
            # startup. Existing templates must remain literal plain text.
            db.execute("BEGIN IMMEDIATE")
            account_columns = {row["name"] for row in db.execute("PRAGMA table_info(accounts)")}
            for field, definition in {
                "new_only": "INTEGER NOT NULL DEFAULT 0 CHECK(new_only IN (0, 1))",
                "include_read": ("INTEGER NOT NULL DEFAULT 0 "
                                 "CHECK(include_read = 0 OR (include_read = 1 AND new_only = 1))"),
                "baseline_uidvalidity": "TEXT",
                "baseline_uidnext": "INTEGER CHECK(baseline_uidnext BETWEEN 1 AND 4294967296)",
                "pending_unread": "INTEGER CHECK(pending_unread >= 0)",
                "scan_generation": "INTEGER NOT NULL DEFAULT 0",
            }.items():
                if field not in account_columns:
                    db.execute(f"ALTER TABLE accounts ADD COLUMN {field} {definition}")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(rules)")}
            if "date_start" not in columns:
                db.execute("ALTER TABLE rules ADD COLUMN date_start TEXT NOT NULL DEFAULT ''")
            if "date_end" not in columns:
                db.execute(
                    "ALTER TABLE rules ADD COLUMN date_end TEXT NOT NULL DEFAULT '' "
                    "CONSTRAINT valid_date_range CHECK(date_end = '' OR date_start <= date_end)"
                )
            if "weekdays" not in columns:
                db.execute(
                    "ALTER TABLE rules ADD COLUMN weekdays INTEGER NOT NULL DEFAULT 0 "
                    "CHECK(typeof(weekdays) = 'integer' AND weekdays BETWEEN 0 AND 127)"
                )
            if "reply_subject" not in columns:
                db.execute("ALTER TABLE rules ADD COLUMN reply_subject TEXT NOT NULL DEFAULT ''")
            if "reply_format" not in columns:
                db.execute(
                    "ALTER TABLE rules ADD COLUMN reply_format TEXT NOT NULL DEFAULT 'text' "
                    "CHECK(reply_format IN ('text', 'html'))"
                )
            if "cooldown_minutes" not in columns:
                db.execute(
                    "ALTER TABLE rules ADD COLUMN cooldown_minutes INTEGER "
                    "CHECK(cooldown_minutes IS NULL OR "
                    "(typeof(cooldown_minutes) = 'integer' AND cooldown_minutes BETWEEN 1 AND 525600))"
                )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            try:
                with db:
                    yield db
            except sqlite3.IntegrityError as exc:
                if exc.sqlite_errorname == "SQLITE_CONSTRAINT_CHECK" and "valid_date_range" in str(exc):
                    raise Conflict("开始日期不能晚于结束日期") from exc
                if exc.sqlite_errorname == "SQLITE_CONSTRAINT_UNIQUE":
                    if "templates.name" in str(exc):
                        raise Conflict("模板名称已存在") from exc
                    if "senders.pattern" in str(exc):
                        raise Conflict("该地址或域名已在名单中") from exc
                    raise Conflict("该邮箱账号已存在") from exc
                if exc.sqlite_errorname == "SQLITE_CONSTRAINT_FOREIGNKEY":
                    raise Conflict("关联的邮箱账号不存在") from exc
                raise Conflict("数据不符合存储约束") from exc

    def _save(self, table: Table, data: Record, row_id: int | None = None) -> Record:
        # Identifiers cannot be bound in SQLite. Only allow known writable fields.
        if data.keys() - _FIELDS[table]:
            raise ValueError("包含不可写入的字段")
        if table == "rules":
            data = _rule_values(data)
        with self._connect() as db:
            if row_id is None:
                if not data:
                    raise ValueError("缺少必填字段")
                fields = ", ".join(data)
                marks = ", ".join("?" for _ in data)
                row_id = db.execute(
                    f"INSERT INTO {table} ({fields}) VALUES ({marks})", tuple(data.values())
                ).lastrowid
            elif data:
                if table == "accounts":
                    db.execute("BEGIN IMMEDIATE")
                    old = _record(db.execute("SELECT * FROM accounts WHERE id = ?", (row_id,)).fetchone())
                    if data.get("new_only") == 0 and "include_read" not in data:
                        data = {**data, "include_read": False}
                    changed = {k for k, value in data.items() if old[k] != value}
                    if changed:
                        data = {**data, "scan_generation": old["scan_generation"] + 1}
                    # UIDs belong to a specific server mailbox. An identically
                    # numbered message in a different mailbox is unrelated.
                    if any(k in changed and data[k].casefold() != old[k].casefold()
                           for k in ("email", "imap_host")):
                        db.execute("DELETE FROM processed_messages WHERE account_id = ?", (row_id,))
                    endpoint = changed & {"email", "imap_host", "imap_port", "imap_security"}
                    # Never replay older read messages when widening the scope.
                    if endpoint or "new_only" in changed or ("include_read" in changed and data["include_read"]):
                        data.update(baseline_uidvalidity=None, baseline_uidnext=None)
                    if endpoint or "enabled" in changed:
                        data["pending_unread"] = None
                assignments = ", ".join(f"{key} = ?" for key in data)
                db.execute(f"UPDATE {table} SET {assignments} WHERE id = ?", (*data.values(), row_id))
            return _record(db.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone())

    def _delete(self, table: Table, row_id: int) -> None:
        with self._connect() as db:
            if not db.execute(f"DELETE FROM {table} WHERE id = ?", (row_id,)).rowcount:
                raise NotFound("邮箱账号或规则不存在")

    def accounts(self) -> list[Record]:
        with self._connect() as db:
            return [_record(row) for row in db.execute("SELECT * FROM accounts ORDER BY id")]

    def account(self, account_id: int) -> Record:
        with self._connect() as db:
            return _record(db.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone())

    def create_account(self, data: Record) -> Record:
        return self._save("accounts", data)

    def update_account(self, account_id: int, data: Record) -> Record:
        return self._save("accounts", data, account_id)

    def delete_account(self, account_id: int) -> None:
        self._delete("accounts", account_id)

    def set_status(
        self, account_id: int, status: str, detail: str, *,
        generation: int | None = None, unknown_pending: bool = False,
    ) -> bool:
        with self._connect() as db:
            return db.execute(
                "UPDATE accounts SET status = ?, detail = ?, last_checked_at = ?, "
                "pending_unread = CASE WHEN ? THEN NULL ELSE pending_unread END "
                "WHERE id = ? AND (? IS NULL OR scan_generation = ?)",
                (status, detail, time.time(), unknown_pending, account_id, generation, generation),
            ).rowcount == 1

    def reset_new_only(self, enabled: bool) -> None:
        """Apply a desktop live-mode choice even to accounts currently disabled."""
        with self._connect() as db:
            db.execute(
                "UPDATE accounts SET new_only = ?, include_read = CASE WHEN ? THEN include_read ELSE 0 END, "
                "baseline_uidvalidity = NULL, baseline_uidnext = NULL, scan_generation = scan_generation + 1",
                (enabled, enabled),
            )

    def pending_summary(self) -> tuple[int, int]:
        with self._connect() as db:
            total, unknown = db.execute(
                "SELECT COALESCE(SUM(pending_unread), 0), COUNT(*) - COUNT(pending_unread) "
                "FROM accounts WHERE enabled"
            ).fetchone()
            return total, unknown

    def rules(self, summary: bool = False) -> list[Record]:
        """Omit potentially large inline images from list views on request."""
        columns = _RULE_SUMMARY if summary else "*"
        with self._connect() as db:
            return [_record(row) for row in db.execute(f"SELECT {columns} FROM rules ORDER BY priority, id")]

    def rule(self, rule_id: int) -> Record:
        with self._connect() as db:
            return _record(db.execute("SELECT * FROM rules WHERE id = ?", (rule_id,)).fetchone())

    def create_rule(self, data: Record) -> Record:
        return self._save("rules", data)

    def update_rule(self, rule_id: int, data: Record) -> Record:
        return self._save("rules", data, rule_id)

    def delete_rule(self, rule_id: int) -> None:
        self._delete("rules", rule_id)

    def default_cooldown_minutes(self) -> int | None:
        """Return the saved override, or None to use the configured environment default."""
        with self._connect() as db:
            row = db.execute("SELECT cooldown_minutes FROM settings WHERE id = 1").fetchone()
            return row[0] if row else None

    def set_default_cooldown_minutes(self, value: int | None) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT INTO settings(id, cooldown_minutes) VALUES (1, ?) "
                "ON CONFLICT(id) DO UPDATE SET cooldown_minutes = excluded.cooldown_minutes",
                (value,),
            )

    def already_seen(self, account_id: int, uidvalidity: str, uids: list[int]) -> set[int]:
        with self._connect() as db:
            return self._already_seen(db, account_id, uidvalidity, uids)

    @staticmethod
    def _already_seen(
        db: sqlite3.Connection, account_id: int, uidvalidity: str, uids: list[int],
    ) -> set[int]:
        seen = set()
        # Stay below SQLite's parameter limit even on older system libraries.
        for start in range(0, len(uids), 500):
            batch = uids[start:start + 500]
            marks = ", ".join("?" for _ in batch)
            seen.update(row[0] for row in db.execute(
                "SELECT uid FROM processed_messages WHERE account_id = ? AND uidvalidity = ? "
                f"AND uid IN ({marks})", (account_id, uidvalidity, *batch),
            ))
        return seen

    def begin_scan(
        self, account_id: int, generation: int, uidvalidity: str, uids: list[int], baseline: int | None,
        *, unread: set[int] | None = None,
    ) -> list[int] | None:
        """Publish a read-only snapshot only if no edit or competing scan won the race."""
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            changed = db.execute(
                "UPDATE accounts SET baseline_uidvalidity = ?, baseline_uidnext = ?, "
                "scan_generation = scan_generation + 1 "
                "WHERE id = ? AND scan_generation = ? AND enabled AND new_only = ?",
                (uidvalidity if baseline is not None else None, baseline,
                 account_id, generation, baseline is not None),
            )
            if not changed.rowcount:
                return None
            candidates = uids if unread is None else list(unread.union(uids))
            seen = self._already_seen(db, account_id, uidvalidity, candidates)
            pending = [uid for uid in uids if uid not in seen and (baseline is None or uid >= baseline)]
            if unread is not None and baseline is not None and uids:
                # Bound the next all-arrivals search. Never advance over a failed
                # fetch, a cancelled batch or any other still unclaimed UID.
                first = min(pending) if pending else max(uids) + 1
                db.execute(
                    "UPDATE accounts SET baseline_uidnext = max(baseline_uidnext, ?) WHERE id = ? AND include_read",
                    (first, account_id),
                )
            # Include unclaimed historical mail: a later explicit switch to
            # processing history would make these messages eligible too.
            count = len(uids) - len(seen) if unread is None else len(unread - seen)
            db.execute("UPDATE accounts SET pending_unread = ? WHERE id = ?", (count, account_id))
            return pending

    def claim(
        self, account_id: int, uidvalidity: str, uid: int, *, generation: int | None = None, unread: bool = True,
    ) -> bool:
        """Commit before sending. A crash must never cause an automatic second attempt."""
        with self._connect() as db:
            result = db.execute(
                "INSERT INTO processed_messages(account_id, uidvalidity, uid) "
                "SELECT id, ?, ? FROM accounts WHERE id = ? "
                "AND (? IS NULL OR (scan_generation = ? AND enabled)) "
                "AND (NOT new_only OR (baseline_uidvalidity = ? AND baseline_uidnext <= ?)) "
                "ON CONFLICT DO NOTHING",
                (uidvalidity, uid, account_id, generation, generation, uidvalidity, uid),
            )
            if not result.rowcount:
                return False
            if generation is not None and unread:
                db.execute(
                    "UPDATE accounts SET pending_unread = max(0, pending_unread - 1) WHERE id = ?", (account_id,),
                )
            return True

    def add_log(
        self, account_id: int | None, account_email: str, sender: str, subject: str,
        rule_name: str, action: str, reason: str, now: float, *, transaction: sqlite3.Connection | None = None,
    ) -> int:
        with (nullcontext(transaction) if transaction is not None else self._connect()) as db:
            result = db.execute(
                """INSERT INTO message_logs
                   (account_id, account_email, sender, subject, rule_name, action, reason, created_at)
                   VALUES ((SELECT id FROM accounts WHERE id = ?), ?, ?, ?, ?, ?, ?, ?)""",
                (account_id, account_email, sender, subject, rule_name, action, reason, now),
            )
            assert result.lastrowid is not None
            return result.lastrowid

    def logs(
        self, action: str = "", account_id: int | None = None, search: str = "",
        limit: int = 50, offset: int = 0,
    ) -> list[Record]:
        return page(self, Filters(action, account_id, search), limit, offset, count=False)["entries"]

    def counts(self, since: float) -> dict[str, int]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT action, count(*) FROM message_logs WHERE created_at >= ? "
                "AND action IN ('replied', 'forwarded') GROUP BY action", (since,),
            )
            return {"replied": 0, "forwarded": 0, **dict(rows)}

    def check_limits(
        self, account_id: int, sender: str, action: str, now: float, cooldown_seconds: int,
        per_minute: int, per_hour: int, reserve: bool, projected: int = 0,
        *, transaction: sqlite3.Connection | None = None, retry_at: float | None = None,
    ) -> str:
        """Inspect or atomically reserve one attempt. Never refund ambiguous SMTP failures."""
        if action not in ("replied", "forwarded"):
            raise ValueError("仅支持回复或转发")
        sender = sender.strip().casefold()
        with (nullcontext(transaction) if transaction is not None else self._connect()) as db:
            # Serialize writers *before* checking either limit; previews only read.
            if transaction is None:
                db.execute("BEGIN IMMEDIATE" if reserve else "BEGIN")
            if action == "replied":
                last = db.execute(
                    "SELECT last_reply_at FROM reply_cooldowns WHERE account_id = ? AND sender = ?",
                    (account_id, sender),
                ).fetchone()
                # A retry can replace only its own provably unsent reservation.
                if last and last[0] != retry_at and (remaining := last[0] + cooldown_seconds - now) > 0:
                    return f"该发件人仍在自动回复冷却期内，约剩 {_remaining_time(remaining)}"
            minute, hour = db.execute(
                "SELECT count(CASE WHEN reserved_at > ? THEN 1 END), count(*) "
                "FROM send_reservations WHERE account_id = ? AND reserved_at > ?",
                (now - 60, account_id, now - 3600),
            ).fetchone()
            # A preview with multiple actions models earlier sends without writing.
            if minute + projected >= per_minute:
                return f"已达到账号每分钟发信上限（{per_minute} 封），暂停发送"
            if hour + projected >= per_hour:
                return f"已达到账号每小时发信上限（{per_hour} 封），暂停发送"
            if reserve:
                db.execute(
                    "DELETE FROM send_reservations WHERE account_id = ? AND reserved_at <= ?",
                    (account_id, now - 3600),
                )
                db.execute(
                    "INSERT INTO send_reservations(account_id, reserved_at) VALUES (?, ?)",
                    (account_id, now),
                )
                if action == "replied":
                    db.execute(
                        "INSERT INTO reply_cooldowns(account_id, sender, last_reply_at) VALUES (?, ?, ?) "
                        "ON CONFLICT(account_id, sender) DO UPDATE SET last_reply_at = excluded.last_reply_at",
                        (account_id, sender, now),
                    )
        return ""
