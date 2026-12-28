"""Read-only views of the log. Query, export and chart links use the same predicates."""
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

if TYPE_CHECKING:
    from .store import Store

ACTIONS = ("replied", "forwarded", "dry_run", "skipped", "failed")
DAY = timedelta(days=1)


def midnight(day: date, timezone: ZoneInfo) -> float:
    # A calendar day may have 23 or 25 hours. Never add 86400 to a Unix timestamp.
    return datetime.combine(day, time.min, tzinfo=timezone).timestamp()


def reason_group(reason: str) -> str:
    """Collapse changing countdowns/thresholds, preserving details on individual records."""
    if reason.startswith("自动回复已拦截 · 该发件人仍在自动回复冷却期内"):
        return "自动回复冷却期"
    if reason.startswith(("自动回复已拦截 · 已达到账号每", "转发已拦截 · 已达到账号每")):
        return "账号发信频率限制"
    return reason if 0 < len(reason) <= 300 else "其他原因"


@dataclass(frozen=True)
class Filters:
    action: str = ""
    account_id: int | None = None
    search: str = ""
    since: float | None = None
    until: float | None = None
    rule_name: str = ""
    sender: str = ""
    account_email: str = ""
    reason_group: str = ""

    def where(self) -> tuple[str, list]:
        terms, values = [], []
        for expression, value in (
            ("action = ?", self.action), ("account_id = ?", self.account_id),
            ("created_at >= ?", self.since), ("created_at < ?", self.until),
            ("rule_name = ?", self.rule_name), ("sender = ? COLLATE NOCASE", self.sender),
            ("account_email = ? COLLATE NOCASE", self.account_email),
        ):
            if value is not None and value != "":
                terms.append(expression)
                values.append(value)
        if self.reason_group:
            terms.append("action IN ('skipped','failed') AND reason_group(reason) = ?")
            values.append(self.reason_group)
        if self.search:
            fields = ("account_email", "sender", "subject", "rule_name", "reason")
            terms.append("(" + " OR ".join(f"instr(lower({field}), lower(?))" for field in fields) + ")")
            values.extend([self.search] * len(fields))
        return (" WHERE " + " AND ".join(terms) if terms else ""), values


@contextmanager
def snapshot(store: "Store") -> Iterator[sqlite3.Connection]:
    with store._connect() as db:
        db.create_function("reason_group", 1, reason_group, deterministic=True)
        # Keep totals, rankings and entries consistent during a poll or a cleanup.
        db.execute("BEGIN")
        yield db


def rows(
    db: sqlite3.Connection, filters: Filters, limit: int, offset: int = 0, *, private: bool = False,
) -> sqlite3.Cursor:
    where, args = filters.where()
    columns = "created_at, action, account_email, sender, rule_name" if private else "*"
    return db.execute(
        f"SELECT {columns} FROM message_logs{where} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
        (*args, limit, offset),
    )


def page(store: "Store", filters: Filters, limit: int, offset: int, *, count: bool = True) -> dict:
    with snapshot(store) as db:
        result: dict = {"entries": [dict(row) for row in rows(db, filters, limit, offset)]}
        if count:
            where, args = filters.where()
            result["total"] = db.execute("SELECT count(*) FROM message_logs" + where, args).fetchone()[0]
        return result


def activity(store: "Store", today: date, timezone: ZoneInfo) -> dict:
    """Use wall-clock buckets, including both occurrences of a repeated local hour."""
    series = {"replied": [0] * 24, "forwarded": [0] * 24}
    start, end = midnight(today, timezone), midnight(today + DAY, timezone)
    with snapshot(store) as db:
        db.create_function("local_hour", 1, lambda ts: datetime.fromtimestamp(ts, timezone).hour)
        for action, hour, count in db.execute(
            "SELECT action, local_hour(created_at), COUNT(*) FROM message_logs "
            "WHERE created_at >= ? AND created_at < ? AND action IN ('replied','forwarded') GROUP BY 1, 2",
            (start, end),
        ):
            series[action][hour] = count
    return {"hourly": series, **{action: sum(points) for action, points in series.items()}}


def report(store: "Store", first: date, last: date, timezone: ZoneInfo, account_id: int | None) -> dict:
    total = dict.fromkeys(ACTIONS, 0)
    days = []
    where, args = Filters(
        account_id=account_id, since=midnight(first, timezone), until=midnight(last + DAY, timezone),
    ).where()
    result: dict = {"date_start": first.isoformat(), "date_end": last.isoformat(), "timezone": str(timezone)}
    with snapshot(store) as db:
        # Each range uses the date or account/date index. Empty days still appear.
        current = first
        while current <= last:
            window, bounds = Filters(
                account_id=account_id, since=midnight(current, timezone), until=midnight(current + DAY, timezone),
            ).where()
            bucket = dict.fromkeys(ACTIONS, 0)
            for action, count in db.execute(
                "SELECT action, count(*) FROM message_logs" + window + " GROUP BY action", bounds,
            ):
                total[action] += count
                bucket[action] = count
            days.append({"date": current.isoformat(), **bucket, "total": sum(bucket.values())})
            current += DAY
        # User-supplied content never becomes a SQL identifier. Address/name
        # snapshots remain useful even after a mailbox or rule is deleted.
        for key, column, condition in (
            ("rules", "rule_name", "rule_name <> ''"),
            ("senders", "sender COLLATE NOCASE", "sender <> ''"),
            ("accounts", "account_email COLLATE NOCASE", "account_email <> ''"),
            ("skipped", "reason_group(reason)", "action = 'skipped'"),
            ("failed", "reason_group(reason)", "action = 'failed'"),
        ):
            result[key] = [dict(row) for row in db.execute(
                f"SELECT {column} AS name, COUNT(*) AS count FROM message_logs{where} AND {condition} "
                "GROUP BY 1 ORDER BY count DESC, name ASC LIMIT 5", args,
            )]
    return {**result, "daily": days, "totals": {**total, "total": sum(total.values())}}
