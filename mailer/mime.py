"""Decode an RFC 5322 message without writing attachments or loading remote HTML."""
from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator
from datetime import datetime, timezone
from email import policy
from email.errors import MessageError, MissingHeaderBodySeparatorDefect, UndecodableBytesDefect
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser

from . import CHAIN_HEADERS, Attachment, Mail, MailError, one_line, valid_address

_HEADERS = (
    "message-id", "in-reply-to", "references", "auto-submitted",
    "x-auto-response-suppress", "precedence", "list-unsubscribe",
    "list-unsubscribe-post", "list-id", "x-autoreply", "x-autorespond",
    *CHAIN_HEADERS,
)


class InvalidMessage(MailError):
    """A permanent format error. Fetching the same UID again cannot resolve it."""


class _HTMLText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hidden: list[str] = []
        self.fragments: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("head", "script", "style", "template"):
            self.hidden.append(tag)
        elif tag in ("p", "br", "div", "tr", "li", "hr", "h1", "h2", "h3"):
            self.handle_data("\n")

    def handle_endtag(self, tag: str) -> None:
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.fragments.append(data)

    def text(self) -> str:
        lines = "".join(self.fragments).splitlines()
        return "\n".join(line.strip() for line in lines if line.strip())


def _parts(msg: EmailMessage) -> Iterator[EmailMessage]:
    # An attached .eml is a file. Its own text must never drive rule matching.
    if msg.get_content_maintype() == "multipart" and msg.is_multipart():
        for child in msg.iter_parts():
            yield from _parts(child)
    else:
        yield msg


def _decode_text(part: EmailMessage, data: bytes) -> str:
    charset = part.get_content_charset() or "utf-8"
    if charset.lower() in ("gb2312", "gbk"):
        charset = "gb18030"
    try:
        return data.decode(charset, errors="replace")
    except (LookupError, ValueError):
        return data.decode("utf-8", errors="replace")


def _content(msg: EmailMessage) -> tuple[str, tuple[Attachment, ...]]:
    plain = html = ""
    files: list[Attachment] = []
    for part in _parts(msg):
        kind = part.get_content_type()
        name = part.get_filename()
        data = part.get_payload(decode=True) or b""
        if not name and not part.is_attachment() and kind in ("text/plain", "text/html"):
            if kind == "text/plain" and not plain:
                plain = _decode_text(part, data).strip()
            elif kind == "text/html" and not html:
                html = _decode_text(part, data).strip()
            continue
        if part.is_multipart():
            data = b"\r\n".join(child.as_bytes(policy=policy.SMTP) for child in part.iter_parts())
        filename = one_line((name or "").replace("\\", "/").split("/")[-1])
        if filename in ("", ".", ".."):
            filename = "message.eml" if kind == "message/rfc822" else "attachment"
        files.append(Attachment(filename, kind, data))

    if not plain and html:
        parser = _HTMLText()
        parser.feed(html)
        parser.close()
        plain = parser.text()
    return plain, tuple(files)


def _received_at(date: str) -> str:
    try:
        instant = parsedate_to_datetime(date)
        if instant.tzinfo is None:
            instant = instant.replace(tzinfo=timezone.utc)
        return instant.isoformat()
    except (ValueError, TypeError, OverflowError):
        return datetime.now(timezone.utc).isoformat()


def _check_headers(raw: bytes) -> None:
    # Reject oversized fields before decoding them or interpolating a user
    # template. Do not truncate, as this could discard a suppression header.
    limit = 256 * 1024
    headers = re.split(rb"\r?\n\r?\n", raw[:limit + 4], maxsplit=1)[0]
    if len(headers) > limit:
        raise InvalidMessage("邮件头总长度超过限制")
    length = 0
    for line in headers.splitlines():
        length = length + len(line) if line.startswith((b" ", b"\t")) else len(line)
        if length > 8192:
            raise InvalidMessage("单个邮件头长度超过限制")


def parse_message(raw: bytes) -> Mail:
    _check_headers(raw)
    try:
        msg = BytesParser(policy=policy.default).parsebytes(raw)
        if any(isinstance(d, MissingHeaderBodySeparatorDefect) for d in msg.defects):
            raise InvalidMessage("邮件头格式不完整")
        sender = name = ""
        fields = msg.get_all("From", [])
        if (len(fields) == 1 and len(fields[0].addresses) == 1
                and all(isinstance(d, UndecodableBytesDefect) for d in fields[0].defects)):
            address = fields[0].addresses[0]
            if valid_address(address.addr_spec):
                sender, name = address.addr_spec, one_line(address.display_name)
        recipients = tuple(
            address.addr_spec
            for key in ("To", "Cc")
            for field in msg.get_all(key, [])
            for address in field.addresses
            if valid_address(address.addr_spec)
        )
        # Preserve even empty fields and every duplicate. Using just msg.get()
        # would let a second Auto-Submitted or Precedence bypass the loop guard.
        headers = {
            key: ", ".join(one_line(str(v)) for v in msg.get_all(key))
            for key in _HEADERS if key in msg
        }
        body, attachments = _content(msg)
        return Mail(
            sender_email=sender, sender_name=name,
            subject=one_line(str(msg.get("Subject", ""))),
            body=body, received_at=_received_at(str(msg.get("Date", ""))),
            recipients=recipients, headers=headers, attachments=attachments,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        )
    except (MessageError, ValueError, IndexError, TypeError, RecursionError, AssertionError):
        raise InvalidMessage("无法解析邮件格式") from None
