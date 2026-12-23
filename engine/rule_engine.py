"""Side-effect-free rule matching and one-pass, plain-text template rendering."""
import re
from datetime import date, datetime, timedelta

import regex

from mailer import Mail

_HHMM = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")
_PLACEHOLDER = re.compile(r"{{\s*(sender_name|sender_email|subject|received_at)\s*}}")
_REGEX_TIMEOUT = 0.05  # seconds per search on untrusted mail


def validate_rule(rule: dict) -> None:
    """Validate the condition fields on write, before the worker sees the rule."""
    first, last = rule.get("date_start", ""), rule.get("date_end", "")
    for value in (first, last):
        if value == "":
            continue
        try:
            # fromisoformat alone also accepts compact and week-based dates.
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError("请填写有效日期，格式为 YYYY-MM-DD") from None
    if first and last and first > last:
        raise ValueError("开始日期不能晚于结束日期")
    start, end = rule.get("time_start", ""), rule.get("time_end", "")
    if start or end:
        if not (_HHMM.fullmatch(start) and _HHMM.fullmatch(end)):
            raise ValueError("请同时填写开始和结束时间，格式为 HH:MM")
        if start == end:
            raise ValueError("开始和结束时间不能相同，全天生效请留空")
    for key, label in (("sender_regex", "发件人"), ("subject_regex", "主题")):
        if pattern := rule.get(key):
            try:
                regex.compile(pattern, regex.IGNORECASE)
            except (regex.error, OverflowError, RecursionError) as exc:
                raise ValueError(f"{label}正则表达式无效") from exc


def _on_schedule(rule: dict, now: datetime) -> bool:
    """The entire overnight window belongs to the local date on which it began."""
    day = now.date()
    start, end = rule.get("time_start", ""), rule.get("time_end", "")
    if start or end:
        clock = now.strftime("%H:%M")
        if start > end:
            if clock < end:
                if day == date.min:
                    return False
                day -= timedelta(days=1)
            elif clock < start:
                return False
        elif not start <= clock < end:
            return False

    weekdays = rule.get("weekdays")
    if weekdays and day.isoweekday() not in weekdays:
        return False
    first, last = rule.get("date_start", ""), rule.get("date_end", "")
    return (not first or first <= day.isoformat()) and (not last or day.isoformat() <= last)


def _matches(rule: dict, mail: Mail, now: datetime) -> bool:
    if not _on_schedule(rule, now):
        return False
    for key, text in (("sender", mail.sender_email), ("subject", mail.subject)):
        contains = rule.get(key + "_contains", "")
        if contains and contains.casefold() not in text.casefold():
            return False
        if pattern := rule.get(key + "_regex"):
            try:
                if not regex.search(pattern, text, regex.IGNORECASE, timeout=_REGEX_TIMEOUT):
                    return False
            except TimeoutError as exc:
                # A timed-out restriction must not fall through to a catch-all rule.
                raise ValueError("正则匹配超时，已停止处理此邮件") from exc
    words = [s.strip().casefold() for s in rule.get("body_contains", "").splitlines() if s.strip()]
    if words:
        body = mail.body.casefold()
        return any(word in body for word in words)
    return True


def find_rule(rules: list[dict], account_id: int | None, mail: Mail, now: datetime) -> dict | None:
    """Use the supplied local clock for both simulation and real processing."""
    for rule in sorted(rules, key=lambda r: (r.get("priority", 0), r.get("id", 0))):
        if not rule.get("enabled", True) or rule.get("account_id") not in (None, account_id):
            continue
        if _matches(rule, mail, now):
            return rule
    return None


def render(template: str, mail: Mail) -> str:
    """Never re-interpret placeholders or backreferences from a message."""
    return _PLACEHOLDER.sub(lambda match: getattr(mail, match.group(1)), template)
