"""Delivery receipts live exactly as long as their parent log entries."""
import secrets
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Literal

from .store import Conflict, Record, Store

State = Literal["", "unsent", "unknown", "retried", "other"]
STALE = "该记录无法重试，请刷新失败处理中心"
_SCHEMA = """
    CREATE TABLE IF NOT EXISTS delivery_failures (
        log_id INTEGER PRIMARY KEY REFERENCES message_logs(id) ON DELETE CASCADE,
        token TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('unsent', 'unknown', 'retried')),
        kind TEXT NOT NULL CHECK(kind IN ('reply', 'forward')),
        target TEXT NOT NULL,
        uidvalidity TEXT NOT NULL,
        uid INTEGER NOT NULL,
        mail_digest TEXT NOT NULL,
        rule_digest TEXT NOT NULL,
        received_at TEXT NOT NULL,
        reserved_at REAL NOT NULL,
        cooldown_seconds INTEGER NOT NULL
    )
"""


def initialize(store: Store) -> None:
    with store._connect() as db:
        db.execute(_SCHEMA)


def _advice(reason: str, state: str) -> str:
    if state == "unknown":
        return "verify"
    if state == "retried":
        return "history"
    if "登录失败" in reason or "授权码" in reason:
        return "auth"
    if "拒绝收件地址" in reason:
        return "recipient"
    if "规则" in reason or "模板" in reason:
        return "rule"
    if reason.startswith(("自动回复 · ", "转发 · ")) and state == "other":
        return "verify"
    if "连接" in reason or "TLS" in reason or "IMAP" in reason or "主机" in reason:
        return "connection"
    return "inspect"


def page(store: Store, account_id: int | None, state: State, limit: int, offset: int) -> dict:
    join = (" FROM message_logs l LEFT JOIN delivery_failures f ON f.log_id=l.id"
            " WHERE l.action='failed'")
    params: list[int | str] = []
    if account_id is not None:
        join += " AND l.account_id=?"
        params.append(account_id)
    if state:
        join += " AND COALESCE(f.state,'other')=?"
        params.append(state)
    with store._connect() as db:
        db.execute("BEGIN")
        total = db.execute("SELECT count(*)" + join, params).fetchone()[0]
        rows = db.execute(
            "SELECT l.*, COALESCE(f.state,'other') AS state, COALESCE(f.kind,'') AS kind, "
            "COALESCE(f.target,'') AS target, "
            "CASE WHEN f.state='unsent' AND l.account_id IS NOT NULL THEN f.token END AS retry_token"
            + join + " ORDER BY l.created_at DESC,l.id DESC LIMIT ? OFFSET ?", (*params, limit, offset),
        )
        entries = [dict(row, advice=_advice(row["reason"], row["state"])) for row in rows]
    return {"entries": entries, "total": total}


def lookup(store: Store, log_id: int, token: str) -> Record:
    with store._connect() as db:
        row = db.execute(
            "SELECT f.*, l.account_id, l.account_email FROM delivery_failures f "
            "JOIN message_logs l ON l.id=f.log_id WHERE f.log_id=? AND f.token=? "
            "AND f.state='unsent' AND l.account_id IS NOT NULL", (log_id, token),
        ).fetchone()
    if row is None:
        raise Conflict(STALE)
    return dict(row)


@contextmanager
def claim(store: Store, failure: Record) -> Iterator[sqlite3.Connection]:
    """Commit unknown before SMTP. A crash or lost ACK can never unlock another attempt."""
    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute(
            "UPDATE delivery_failures SET state='unknown' WHERE log_id=? AND token=? AND state='unsent'",
            (failure["log_id"], failure["token"]),
        ).rowcount:
            raise Conflict(STALE)
        # Any preflight failure rolls back both the claim and sending reservation.
        yield db


def record(
    store: Store, account_id: int, address: str, sender: str, subject: str, rule_name: str,
    action: str, reason: str, now: float, previous: Record | None, details: Record | None,
) -> None:
    with store._connect() as db:
        if previous:
            # Log IDs can be reused after retention. Always match the receipt token too.
            db.execute(
                "UPDATE delivery_failures SET state='retried' WHERE log_id=? AND token=?",
                (previous["log_id"], previous["token"]),
            )
        log_id = store.add_log(account_id, address, sender, subject, rule_name, action, reason, now, transaction=db)
        if details:
            # A standalone Worker may be used without the HTTP router.
            db.execute(_SCHEMA)
            db.execute(
                "INSERT INTO delivery_failures (log_id,token,state,kind,target,uidvalidity,uid,"
                "mail_digest,rule_digest,received_at,reserved_at,cooldown_seconds) VALUES "
                "(:log_id,:token,:state,:kind,:target,:uidvalidity,:uid,:mail_digest,:rule_digest,:received_at,"
                ":reserved_at,:cooldown_seconds)",
                {**details, "log_id": log_id, "token": secrets.token_hex(16)},
            )
