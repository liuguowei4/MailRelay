"""A single decision path for the simulator, dry runs and live delivery."""
import hashlib
import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime

from config import Settings
from engine import loop_guard, rule_engine
from engine.replies import Reply, prepare_reply
from mailer import AuthenticationError, Mail, MailError, NotSent, smtp_client
from storage import Store, automation, failures


@dataclass(frozen=True)
class Outcome:
    action: str
    reason: str
    kind: str = ""


def fingerprint(account: dict, mail: Mail, rule: dict) -> tuple[str, str]:
    """Bind the action to one mailbox, message and rule without saving any payload."""
    identity = (account["id"], account["email"], account["imap_host"].casefold())
    # Raw IMAP bytes include attachments and all headers. Tests and integrations
    # supplying a Mail directly use the decoded representation instead.
    def digest(data: object) -> str:
        encoded = json.dumps(data, sort_keys=True, ensure_ascii=False,
                             default=lambda blob: hashlib.sha256(blob).hexdigest())
        return hashlib.sha256(encoded.encode()).hexdigest()

    return digest((identity, mail.raw_digest or asdict(mail))), digest(rule)


class Processor:
    def __init__(self, store: Store, settings: Settings):
        self.store = store
        self.settings = settings

    def deliver(
        self, account: dict, mail: Mail, rule: dict, prepared: Reply | None, source: tuple[str, int] | None,
        reserved_at: float, cooldown_seconds: int, previous: dict | None = None,
    ) -> tuple[Outcome, bool]:
        """One SMTP action, after all policy checks and a durable reservation."""
        kind = "reply" if prepared else "forward"
        target = mail.sender_email if prepared else rule["forward_to"]
        details = None
        auth_failed = False
        try:
            if prepared:
                smtp_client.send_reply(
                    account, mail, prepared.plain, self.settings.timeout,
                    subject=prepared.subject, rich=prepared.rich,
                )
            else:
                smtp_client.send_forward(
                    account, mail, target, rule["include_body"], rule["include_attachments"], self.settings.timeout,
                )
        except Exception as exc:
            auth_failed = isinstance(exc, AuthenticationError)
            logging.warning("SMTP %s failed (%s)", kind, type(exc).__name__)
            msg = str(exc) if isinstance(exc, MailError) else "SMTP 发送失败，请检查账号配置"
            result = Outcome("failed", ("自动回复" if prepared else "转发") + " · " + msg, kind)
            if source:
                mail_digest, rule_digest = fingerprint(account, mail, rule)
                details = {
                    "state": "unsent" if isinstance(exc, NotSent) else "unknown",
                    "kind": kind, "target": target, "uidvalidity": source[0], "uid": source[1],
                    "mail_digest": mail_digest, "rule_digest": rule_digest, "received_at": mail.received_at,
                    "reserved_at": reserved_at, "cooldown_seconds": cooldown_seconds,
                }
        else:
            result = (Outcome("replied", "已自动回复 · " + prepared.subject, kind)
                      if prepared else Outcome("forwarded", "已转发至 " + target, kind))
        failures.record(
            self.store, account["id"], account["email"], mail.sender_email, mail.subject, rule["name"],
            result.action, result.reason, datetime.now().timestamp(), previous, details,
        )
        return result, auth_failed

    def process(
        self, account: dict | None, mail: Mail, source: tuple[str, int] | None = None,
        *, simulate: bool = False, simulated_at: datetime | None = None,
    ) -> dict:
        cfg = self.settings
        # Simulate the rule clock only. Cooldowns and send limits always use real time.
        now = simulated_at if simulate and simulated_at is not None else datetime.now(cfg.timezone)
        account_id = account["id"] if account else None
        address = account["email"] if account else ""
        if not simulate and not account:
            raise ValueError("缺少收件账号")

        accounts = self.store.accounts()
        policy = automation.sender_policy(self.store, mail.sender_email)
        blocked = loop_guard.block_reason(mail, [a["email"] for a in accounts], cfg.whitelist, policy)
        rule = None
        results: list[Outcome] = []

        def record(action: str, reason: str, kind: str = "") -> None:
            results.append(Outcome(action, reason, kind))
            if simulate:
                return
            self.store.add_log(
                account_id, address, mail.sender_email, mail.subject, rule["name"] if rule else "",
                action, reason, datetime.now().timestamp(),
            )

        if blocked:
            record("skipped", blocked)
        else:
            try:
                # Avoid decoding every rule's embedded images on every incoming mail.
                rule = rule_engine.find_rule(self.store.rules(summary=True), account_id, mail, now)
            except ValueError:
                record("failed", "规则匹配失败或正则超时，已停止处理此邮件")
            else:
                if not rule:
                    record("skipped", "没有匹配的启用规则")

        rendered: Reply | None = None
        forward = ""
        auth_failed = smtp_failed = False
        if rule:
            dry = simulate or cfg.dry_run or rule["dry_run"]
            # Durations belong to rules, but the last reply is always shared
            # across subjects and rules for this account and sender.
            minutes = rule["cooldown_minutes"]
            if minutes is None:
                minutes = self.store.default_cooldown_minutes() or cfg.cooldown_hours * 60
            projected = 0
            for kind in ("reply", "forward"):
                if not rule[f"{kind}_enabled"]:
                    continue
                reply = kind == "reply"
                action = "replied" if reply else "forwarded"
                target = rule["forward_to"]
                prepared = None
                current = rule
                if reply:
                    current = self.store.rule(rule["id"])
                    if any(current[k] != v for k, v in rule.items()):
                        record("skipped", "处理期间规则有变更，已停止执行")
                        break
                    try:
                        prepared = prepare_reply(current, mail)
                    except ValueError:
                        record("failed", "回复模板无法渲染，请检查正文和图片", kind)
                        continue
                reason = "" if reply else loop_guard.forward_block_reason(mail, address, target)
                reserved_at = datetime.now().timestamp()
                if not reason and account_id is not None:
                    reason = self.store.check_limits(
                        account_id, mail.sender_email, action, reserved_at,
                        minutes * 60, cfg.per_minute, cfg.per_hour,
                        reserve=not dry, projected=projected,
                    )
                elif not reason and projected >= min(cfg.per_hour, cfg.per_minute):
                    reason = "已达到发送频率上限"
                if reason:
                    record("skipped", ("自动回复" if reply else "转发") + "已拦截 · " + reason, kind)
                    continue
                if reply:
                    rendered = prepared
                else:
                    forward = target
                if dry:
                    projected += 1
                    record("dry_run", prepared.log_text() if reply else "将转发至 " + target, kind)
                    continue

                assert account is not None
                outcome, auth_error = self.deliver(account, mail, current, prepared, source, reserved_at, minutes * 60)
                smtp_failed |= outcome.action == "failed"
                auth_failed |= auth_error
                results.append(outcome)

        return {
            "rule": rule["name"] if rule else None,
            "blocked": blocked,
            "sender_policy": policy,
            "outcomes": [asdict(item) for item in results],
            **({"smtp_failed": True} if smtp_failed else {}),
            **({"auth_failed": True} if auth_failed else {}),
            **(rendered or Reply("", "")).preview(),
            "forward": forward,
            "include_body": bool(rule and rule["include_body"]),
            "include_attachments": bool(rule and rule["include_attachments"]),
        }
