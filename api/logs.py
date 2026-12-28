"""Calendar-based activity, log searches and bounded spreadsheet exports."""
import codecs
import csv
import io
import unicodedata
from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from api.models import RecordID
from storage import Store, logs

MAX_ROWS = 50_000
MAX_BYTES = 32 * 1024**2
Action = Literal["", "replied", "forwarded", "skipped", "dry_run", "failed"]
_HEADERS = {
    "zh-CN": ["时间", "执行结果", "收件邮箱", "发件人", "规则", "主题", "详情"],
    "en": ["Time", "Result", "Mailbox", "Sender", "Rule", "Subject", "Details"],
}
_ACTIONS = {
    "zh-CN": dict(zip(logs.ACTIONS, ["已回复", "已转发", "演练", "已跳过", "失败"], strict=True)),
    "en": dict(zip(logs.ACTIONS, ["Replied", "Forwarded", "Dry run", "Skipped", "Failed"], strict=True)),
}


def _dates(start: str, end: str) -> tuple[date | None, date | None]:
    try:
        first = date.fromisoformat(start) if start else None
        last = date.fromisoformat(end) if end else None
        if (first and first.isoformat() != start) or (last and (last.isoformat() != end or last == date.max)):
            raise ValueError
    except ValueError:
        raise HTTPException(422, "请填写有效日期，格式为 YYYY-MM-DD") from None
    if first and last and first > last:
        raise HTTPException(422, "开始日期不能晚于结束日期")
    return first, last


def _cell(value: str) -> str:
    # Quoting protects delimiters, but alone does not stop spreadsheet formulas.
    value = value.replace("\0", "")
    for char in value:
        if char.isspace() or unicodedata.category(char) in {"Cf", "Cc"}:
            continue
        if char in "=+-@＝＋－＠":
            return "'" + value
        break
    return value


def _export(store: Store, filters: logs.Filters, timezone: ZoneInfo, lang: str, private: bool) -> bytes:
    # Bound the whole file before sending headers so an over-limit export is
    # an explicit error and never a silently truncated download.
    output = io.BytesIO()
    output.write(codecs.BOM_UTF8)
    line = io.StringIO(newline="")
    writer = csv.writer(line, quoting=csv.QUOTE_ALL)
    aliases: dict[str, dict[str, int]] = {"M": {}, "S": {}, "R": {}}

    def cell(prefix: str, value: str) -> str:
        if not private or not value:
            return _cell(value)
        lookup = aliases[prefix]
        key = value if prefix == "R" else value.lower()
        return f"{prefix}{lookup.setdefault(key, len(lookup) + 1)}"

    def write(fields: list[str]) -> None:
        line.seek(0)
        line.truncate()
        writer.writerow(fields)
        encoded = line.getvalue().encode("utf-8")
        if output.tell() + len(encoded) > MAX_BYTES:
            raise HTTPException(413, "导出文件超过 32 MiB，请缩小筛选范围")
        output.write(encoded)

    write(_HEADERS[lang][:5] if private else _HEADERS[lang])
    with logs.snapshot(store) as db:
        for index, row in enumerate(logs.rows(db, filters, MAX_ROWS + 1, private=private)):
            if index == MAX_ROWS:
                raise HTTPException(413, "导出超过 50000 条记录，请缩小筛选范围")
            fields = [
                datetime.fromtimestamp(row["created_at"], timezone).isoformat(timespec="seconds"),
                _ACTIONS[lang][row["action"]], cell("M", row["account_email"]),
                cell("S", row["sender"]), cell("R", row["rule_name"]),
            ]
            if not private:
                fields.extend((_cell(row["subject"]), _cell(row["reason"])))
            write(fields)
    return output.getvalue()


def routes(store: Store, timezone: ZoneInfo) -> APIRouter:
    router = APIRouter()

    def filters(
        action: Action = "", account_id: RecordID | None = None,
        search: str = Query("", max_length=200), sender: str = Query("", max_length=254),
        account_email: str = Query("", max_length=254), rule_name: str = Query("", max_length=100),
        date_start: str = "", date_end: str = "", reason_group: str = Query("", max_length=300),
    ) -> logs.Filters:
        first, last = _dates(date_start, date_end)
        return logs.Filters(
            action=action, account_id=account_id, search=search.strip(),
            sender=sender.strip(), rule_name=rule_name, account_email=account_email.strip(),
            reason_group=reason_group, since=logs.midnight(first, timezone) if first else None,
            until=logs.midnight(last + logs.DAY, timezone) if last else None,
        )

    @router.get("/logs")
    def history(
        selected: logs.Filters = Depends(filters),
        limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0, le=10_000_000),
    ) -> list[dict]:
        """Compatibility endpoint for clients that expect an array."""
        return logs.page(store, selected, limit, offset, count=False)["entries"]

    @router.get("/logs/page")
    def page(
        selected: logs.Filters = Depends(filters),
        limit: int = Query(25, ge=1, le=200), offset: int = Query(0, ge=0, le=10_000_000),
    ) -> dict:
        return logs.page(store, selected, limit, offset)

    @router.get("/logs/export", response_class=Response,
                responses={200: {"content": {"text/csv": {"schema": {"type": "string"}}}}})
    def export(
        selected: logs.Filters = Depends(filters),
        mode: Literal["private", "full"] = "private", lang: Literal["zh-CN", "en"] = "zh-CN",
    ) -> Response:
        data = _export(store, selected, timezone, lang, private=mode == "private")
        date_stamp = datetime.now(timezone).date()
        return Response(data, media_type="text/csv", headers={
            "Content-Disposition": f'attachment; filename="MailRelay-{date_stamp}-{mode}.csv"',
        })

    @router.get("/reports")
    def report(
        days: int = Query(7, ge=1, le=90), account_id: RecordID | None = None,
        date_start: str = "", date_end: str = "",
    ) -> dict:
        first, last = _dates(date_start, date_end)
        if first is None and last is None:
            last = datetime.now(timezone).date()
            first = last - (days - 1) * logs.DAY
        if first is None or last is None or (last - first).days >= 90:
            raise HTTPException(422, "统计须同时填写起止日期，范围最多 90 天")
        return logs.report(store, first, last, timezone, account_id)

    return router
