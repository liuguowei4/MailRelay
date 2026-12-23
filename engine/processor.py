"""A single decision path for the simulator, dry runs and live delivery."""
import logging
from dataclasses import asdict, dataclass
from datetime import datetime

from config import Settings
from engine import loop_guard, rule_engine
from engine.replies import Reply, prepare_reply
from mailer import AuthenticationError, Mail, MailError, smtp_client
from storage import Store, automation


@dataclass(frozen=True)
class Outcome:
    action: str
    reason: str
    kind: str = ""


class Processor:
    def __init__(self, store: Store, settings: Settings):
        self.store = store
        self.settings = settings

    def process(
        self, account: dict | None, mail: Mail, *, simulate: bool = False, simulated_at: datetime | None = None,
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
        auth_failed = False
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
                if not reason and account_id is not None:
                    reason = self.store.check_limits(
                        account_id, mail.sender_email, action, datetime.now().timestamp(),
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

                # Never retry an ambiguous SMTP result. A server can accept the message
                # and disconnect before the client receives its final acknowledgement.
                try:
                    if reply:
                        smtp_client.send_reply(
                            account, mail, prepared.plain, cfg.timeout,
                            subject=prepared.subject, rich=prepared.rich,
                        )
                    else:
                        smtp_client.send_forward(
                            account, mail, target, rule["include_body"],
                            rule["include_attachments"], cfg.timeout,
                        )
                except Exception as exc:
                    auth_failed |= isinstance(exc, AuthenticationError)
                    logging.warning("SMTP %s failed (%s)", kind, type(exc).__name__)
                    msg = str(exc) if isinstance(exc, MailError) else "SMTP 发送失败，请检查账号配置"
                    record("failed", ("自动回复" if reply else "转发") + " · " + msg, kind)
                else:
                    record(action, "已自动回复 · " + prepared.subject if reply else "已转发至 " + target, kind)

        return {
            "rule": rule["name"] if rule else None,
            "blocked": blocked,
            "sender_policy": policy,
            "outcomes": [asdict(item) for item in results],
            **({"auth_failed": True} if auth_failed else {}),
            **(rendered or Reply("", "")).preview(),
            "forward": forward,
            "include_body": bool(rule and rule["include_body"]),
            "include_attachments": bool(rule and rule["include_attachments"]),
        }
