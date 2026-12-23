"""Shared templates, global sender filters and per-mailbox reply history."""
import math
import time

from .store import Conflict, NotFound, Record, Store


def templates(store: Store, summary: bool) -> list[Record]:
    columns = "id, name, reply_subject, reply_format" if summary else "*"
    with store._connect() as db:
        return [dict(row) for row in db.execute(f"SELECT {columns} FROM templates ORDER BY id DESC")]


def template(store: Store, template_id: int) -> Record:
    with store._connect() as db:
        row = db.execute("SELECT * FROM templates WHERE id = ?", (template_id,)).fetchone()
        if not row:
            raise NotFound("模板不存在")
        return dict(row)


def save_template(store: Store, data: Record, template_id: int | None = None) -> Record:
    with store._connect() as db:
        if template_id is None:
            template_id = db.execute(
                "INSERT INTO templates(name, reply_subject, reply_format, reply_template) "
                "VALUES (:name, :reply_subject, :reply_format, :reply_template)", data,
            ).lastrowid
        elif not db.execute(
            "UPDATE templates SET name=:name, reply_subject=:reply_subject, "
            "reply_format=:reply_format, reply_template=:reply_template WHERE id=:id",
            {**data, "id": template_id},
        ).rowcount:
            raise NotFound("模板不存在")
        return {**data, "id": template_id}


def delete_template(store: Store, template_id: int) -> None:
    with store._connect() as db:
        if not db.execute("DELETE FROM templates WHERE id = ?", (template_id,)).rowcount:
            raise NotFound("模板不存在")


def senders(store: Store) -> list[Record]:
    with store._connect() as db:
        return [dict(row) for row in db.execute("SELECT * FROM senders ORDER BY id DESC")]


def add_sender(store: Store, kind: str, pattern: str) -> Record:
    with store._connect() as db:
        new_id = db.execute("INSERT INTO senders(kind, pattern) VALUES (?, ?)", (kind, pattern)).lastrowid
        return {"id": new_id, "kind": kind, "pattern": pattern}


def delete_sender(store: Store, entry_id: int) -> None:
    with store._connect() as db:
        if not db.execute("DELETE FROM senders WHERE id = ?", (entry_id,)).rowcount:
            raise NotFound("名单条目不存在")


def sender_policy(store: Store, sender: str) -> str:
    # Two indexed exact lookups. A domain never matches its subdomains or suffixes.
    with store._connect() as db:
        match = db.execute(
            "SELECT kind FROM senders WHERE pattern IN (?, ?) ORDER BY kind='block' DESC LIMIT 1",
            (sender, "@" + sender.rpartition("@")[2]),
        ).fetchone()
        return match[0] if match else ""


def cooldowns(
    store: Store, default_minutes: int, account_id: int | None, rule_id: int | None,
    search: str, limit: int, offset: int,
) -> Record:
    """Apply a selected rule's interval to the same records used by check_limits."""
    with store._connect() as db:
        db.execute("BEGIN")
        minutes = None
        if rule_id is not None:
            rule = db.execute(
                "SELECT account_id, cooldown_minutes FROM rules WHERE id=? AND reply_enabled", (rule_id,),
            ).fetchone()
            if not rule:
                raise NotFound("自动回复规则不存在")
            if rule["account_id"] is not None:
                if account_id is not None and account_id != rule["account_id"]:
                    raise Conflict("所选规则不适用于此邮箱")
                account_id = rule["account_id"]
            minutes = rule["cooldown_minutes"]
        if minutes is None:
            setting = db.execute("SELECT cooldown_minutes FROM settings WHERE id=1").fetchone()
            minutes = (setting and setting[0]) or default_minutes
        now = time.time()
        query = " FROM reply_cooldowns c JOIN accounts a ON a.id=c.account_id WHERE c.last_reply_at > ?"
        args = [now - minutes * 60]
        if account_id is not None:
            query += " AND c.account_id=?"
            args.append(account_id)
        if search:
            query += " AND instr(c.sender, ?)"
            args.append(search.strip().casefold())
        total = db.execute("SELECT COUNT(*)" + query, args).fetchone()[0]
        rows = db.execute(
            "SELECT c.*, a.email AS account_email" + query +
            " ORDER BY c.last_reply_at DESC, c.account_id, c.sender LIMIT ? OFFSET ?",
            (*args, limit, offset),
        )
        return {
            "entries": [
                {**dict(row), "remaining_seconds": math.ceil(row["last_reply_at"] + minutes * 60 - now)}
                for row in rows
            ],
            "total": total, "cooldown_minutes": minutes,
        }


def clear_cooldown(store: Store, account_id: int, sender: str, last_reply_at: float) -> None:
    # An open confirmation dialog must not release a more recent reservation.
    with store._connect() as db:
        if not db.execute(
            "DELETE FROM reply_cooldowns WHERE account_id=? AND sender=? AND last_reply_at=?",
            (account_id, sender.casefold(), last_reply_at),
        ).rowcount:
            raise Conflict("冷却记录已变更，请刷新后重试")
