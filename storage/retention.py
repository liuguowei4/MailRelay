"""Explicit log deletion and optional daily retention, independent of mail delivery."""
import sqlite3
from collections.abc import Callable
from datetime import datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from .store import Conflict, Record, Store

Mode = Literal["once", "automatic"]
STALE = "日志或保留设置已变更，请重新预览"


def _cutoff(days: int, timezone: ZoneInfo) -> datetime:
    # Include today as day one. A local day need not contain exactly 24 hours.
    if type(days) is not int or not 7 <= days <= 3650:
        raise ValueError("Invalid retention interval")
    start = datetime.now(timezone).date() - timedelta(days=days - 1)
    return datetime.combine(start, time.min, tzinfo=timezone)


def _policy(db: sqlite3.Connection) -> Record:
    return dict(db.execute("SELECT days, revision FROM log_retention WHERE id=1").fetchone())


def policy(store: Store) -> Record:
    with store._connect() as db:
        return _policy(db)


def _snapshot(db: sqlite3.Connection, mode: Mode, days: int, cutoff: datetime) -> Record:
    active = _policy(db)
    count = db.execute("SELECT COUNT(*) FROM message_logs WHERE created_at < ?", (cutoff.timestamp(),)).fetchone()[0]
    return {
        "mode": mode, "days": days, "active_days": active["days"], "revision": active["revision"],
        "cutoff_date": cutoff.date().isoformat(), "timezone": str(cutoff.tzinfo), "count": count,
    }


def preview(store: Store, timezone: ZoneInfo, mode: Mode, days: int) -> Record:
    with store._connect() as db:
        db.execute("BEGIN")
        return _snapshot(db, mode, days, _cutoff(days, timezone))


def _delete(db: sqlite3.Connection, cutoff: float) -> int:
    return db.execute("DELETE FROM message_logs WHERE created_at < ?", (cutoff,)).rowcount


def apply(
    store: Store, timezone: ZoneInfo, mode: Mode, days: int, confirmed: Callable[[Record], bool],
) -> Record:
    """Verify the original preview again with a write lock before touching any logs."""
    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        cutoff = _cutoff(days, timezone)
        snapshot = _snapshot(db, mode, days, cutoff)
        if not confirmed(snapshot):
            raise Conflict(STALE)
        deleted = _delete(db, cutoff.timestamp())
        if deleted != snapshot["count"]:
            raise Conflict(STALE)
        if mode == "automatic":
            db.execute(
                "UPDATE log_retention SET days=?, last_cutoff=?, revision=revision+1 WHERE id=1",
                (days, cutoff.timestamp()),
            )
        else:
            # Invalidate the preview even for an empty cleanup, without changing the schedule.
            db.execute("UPDATE log_retention SET revision=revision+1 WHERE id=1")
        return {**_policy(db), "deleted": deleted}


def disable(store: Store, revision: int) -> Record:
    with store._connect() as db:
        if not db.execute(
            "UPDATE log_retention SET days=NULL, last_cutoff=NULL, revision=revision+1 WHERE id=1 AND revision=?",
            (revision,),
        ).rowcount:
            raise Conflict(STALE)
        return _policy(db)


def _due(db: sqlite3.Connection, timezone: ZoneInfo) -> float | None:
    days, last = db.execute("SELECT days, last_cutoff FROM log_retention WHERE id=1").fetchone()
    if days is None:
        return None
    cutoff = _cutoff(days, timezone).timestamp()
    return cutoff if last is None or last < cutoff else None


def run_due(store: Store, timezone: ZoneInfo) -> int:
    """Prune once per local day on the first scan, including after a restart."""
    with store._connect() as db:
        if _due(db, timezone) is None:
            return 0
        # A competing scan or a disable request may have won while we waited.
        db.execute("BEGIN IMMEDIATE")
        cutoff = _due(db, timezone)
        if cutoff is None:
            return 0
        deleted = _delete(db, cutoff)
        db.execute("UPDATE log_retention SET last_cutoff=?, revision=revision+1 WHERE id=1", (cutoff,))
        return deleted
