"""A confirmed retry recovers only the failed action from the original INBOX message."""
from dataclasses import replace
from datetime import datetime

from engine import loop_guard, rule_engine
from engine.processor import fingerprint
from engine.replies import prepare_reply
from engine.worker import Worker
from mailer import MailError, imap_client
from storage import Conflict, Store, automation, failures

_ACCOUNT = "邮箱已停用或配置已变更，不能重试"
_MESSAGE = "原邮件不存在或已变更，不能重试"
_RULE = "原规则已变更或当前未命中，不能重试"
_DRY = "当前处于演练模式，不能重试"


def _account(store: Store, item: dict) -> dict:
    account = store.account(item["account_id"])
    if not account["enabled"] or account["email"] != item["account_email"]:
        raise Conflict(_ACCOUNT)
    if not store.already_seen(account["id"], item["uidvalidity"], [item["uid"]]):
        raise Conflict(_MESSAGE)
    return account


def retry(worker: Worker, log_id: int, token: str) -> dict:
    store, processor = worker.store, worker.processor
    cfg = processor.settings
    item = failures.lookup(store, log_id, token)
    if cfg.dry_run:
        raise Conflict(_DRY)
    account = _account(store, item)
    ident = account["id"]
    source = item["uidvalidity"], item["uid"]
    try:
        account["password"] = worker.vault.decrypt(account["password_encrypted"])
        with imap_client.inbox(account, cfg.timeout) as inbox:
            if inbox.uidvalidity != source[0]:
                raise Conflict(_MESSAGE)
            mail = inbox.fetch(source[1], cfg.max_bytes)
    except MailError as exc:
        raise Conflict(str(exc)) from None
    except (RuntimeError, OSError):
        raise Conflict("无法读取原邮件，请检查邮箱连接或邮件是否仍在收件箱") from None

    # A malformed Date header falls back to the parse time. Use the same value
    # as the first attempt, after fetching the exact same raw IMAP content.
    if mail.raw_digest:
        mail = replace(mail, received_at=item["received_at"])
    rules = store.rules(summary=True)
    now = datetime.now(cfg.timezone)
    try:
        rule = rule_engine.find_rule(rules, ident, mail, now)
    except ValueError:
        raise Conflict(_RULE) from None
    if not rule or not rule[item["kind"] + "_enabled"]:
        raise Conflict(_RULE)
    if rule["dry_run"]:
        raise Conflict(_DRY)
    reply = item["kind"] == "reply"
    if reply:
        rule = store.rule(rule["id"])
    target = mail.sender_email if reply else rule["forward_to"]
    mail_digest, rule_digest = fingerprint(account, mail, rule)
    if mail_digest != item["mail_digest"]:
        raise Conflict(_MESSAGE)
    if target != item["target"] or rule_digest != item["rule_digest"]:
        raise Conflict(_RULE)
    try:
        prepared = prepare_reply(rule, mail) if reply else None
    except ValueError:
        raise Conflict("回复模板无法渲染，请检查正文和图片") from None

    # Recheck edits and mode under the same lock as normal claims. No network
    # calls, large template rendering or regex matching under the write lock.
    with worker._policy_lock, failures.claim(store, item) as db:
        if worker._cancelled(processor, manual=True) or worker.settings.dry_run:
            raise Conflict(_DRY)
        current = _account(store, item)
        if any(current[key] != account[key] for key in (
            "password_encrypted", "imap_host", "imap_port", "imap_security", "smtp_host", "smtp_port", "smtp_security"
        )):
            raise Conflict(_ACCOUNT)
        checked_at = datetime.now(cfg.timezone)
        if rules != store.rules(summary=True) or (reply and rule != store.rule(rule["id"])):
            raise Conflict(_RULE)
        # A minute boundary only matters if it changes scheduling eligibility.
        if any(rule_engine._on_schedule(r, checked_at) != rule_engine._on_schedule(r, now) for r in rules):
            raise Conflict(_RULE)
        reason = loop_guard.block_reason(
            mail, [a["email"] for a in store.accounts()], cfg.whitelist, automation.sender_policy(store, mail.sender_email),
        )
        if not reason and not reply:
            reason = loop_guard.forward_block_reason(mail, account["email"], target)
        if reason:
            raise Conflict(reason)
        minutes = rule["cooldown_minutes"] or store.default_cooldown_minutes() or cfg.cooldown_hours * 60
        reserved_at = checked_at.timestamp()
        reason = store.check_limits(
            ident, mail.sender_email, "replied" if reply else "forwarded", reserved_at,
            minutes * 60, cfg.per_minute, cfg.per_hour, reserve=True, transaction=db,
            retry_at=item["reserved_at"] if minutes * 60 == item["cooldown_seconds"] else None,
        )
        if reason:
            raise Conflict(reason)
    outcome, auth_failed = processor.deliver(
        account, mail, rule, prepared, source, reserved_at, minutes * 60, previous=item,
    )
    worker.health.record(ident, "smtp_auth" if auth_failed else "send" if outcome.action == "failed" else "sent")
    return {"action": outcome.action, "reason": outcome.reason}
