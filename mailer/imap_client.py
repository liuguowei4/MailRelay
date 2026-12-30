"""One read-only IMAP session per poll. UID identity is scoped by UIDVALIDITY."""
from __future__ import annotations

import imaplib
import logging
import re
import ssl
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cached_property

from . import AuthenticationError, Mail, MailError, valid_address
from .mime import InvalidMessage, parse_message

__all__ = ["Inbox", "InvalidMessage", "TooLarge", "inbox", "parse_message", "test_connection"]


class TooLarge(MailError):
    """The message exceeds the configured per-message download limit."""


def _valid_uid(token: bytes | None) -> bool:
    return (isinstance(token, bytes) and token.isdigit() and len(token) <= 10
            and not token.startswith(b"0") and int(token) <= 0xFFFFFFFF)


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except ssl.SSLError:
        raise MailError("IMAP TLS 握手或证书校验失败") from None
    except TimeoutError:
        raise MailError("IMAP 连接或读取超时") from None
    except (OSError, imaplib.IMAP4.abort):
        raise MailError("IMAP 连接中断，请检查主机、端口与加密方式") from None
    except imaplib.IMAP4.error:
        raise MailError("IMAP 命令执行失败，请检查邮箱设置") from None


@dataclass
class Inbox:
    client: imaplib.IMAP4
    uidvalidity: str
    exists: int | None = None

    @cached_property
    def uidnext(self) -> int:
        """Read the EXAMINE boundary once, falling back to *all* message UIDs."""
        with _errors():
            _, values = self.client.response("UIDNEXT")
        error = "IMAP 无法确定新邮件起点，已停止本次扫描"
        if not values or values == [None]:
            # A read message could later become unread. UNSEEN alone cannot
            # identify the end of the mailbox at the initial synchronization.
            all_uids = self._search("ALL", error)
            if self.exists is not None and len(all_uids) < self.exists:
                # Incomplete responses and concurrent expunges are both safer
                # to retry on the next poll than to risk an early boundary.
                raise MailError(error)
            return max(all_uids, default=0) + 1
        if len(values) != 1 or not _valid_uid(values[0]):
            raise MailError(error)
        next_uid = int(values[0])
        if self.exists is not None and next_uid <= self.exists:
            raise MailError(error)
        return next_uid

    def _search(self, criterion: str, error: str) -> list[int]:
        with _errors():
            status, result = self.client.uid("SEARCH", None, criterion)
        if status != "OK" or not result or len(result) != 1 or not isinstance(result[0], bytes):
            raise MailError(error)
        tokens = result[0].split()
        if any(not _valid_uid(value) for value in tokens):
            raise MailError("IMAP 返回无效的邮件 UID")
        return sorted({int(value) for value in tokens})

    def unseen(self) -> list[int]:
        return self._search("UNSEEN", "无法查询未读邮件")

    def arrivals(self, first_uid: int) -> list[int]:
        """Find all new messages, independent of the current Seen flag."""
        if first_uid > 0xFFFFFFFF:
            return []  # The UID namespace is exhausted until UIDVALIDITY changes.
        # A range ending at * also matches the last message when first_uid
        # is larger than the greatest UID. Never return that older message.
        candidates = self._search(f"UID {first_uid}:*", "无法查询新邮件")
        return [uid for uid in candidates if uid >= first_uid]

    def fetch(self, uid: int, max_bytes: int) -> Mail:
        # PEEK avoids changing \Seen. A partial FETCH reads at most one extra byte,
        # so oversized messages are never parsed or forwarded in truncated form.
        with _errors():
            status, parts = self.client.uid(
                "FETCH", str(uid), f"(RFC822.SIZE BODY.PEEK[]<0.{max_bytes + 1}>)"
            )
        if status == "OK":
            for part in parts:
                if not isinstance(part, tuple):
                    continue
                metadata, raw = part
                size = re.search(rb"\bRFC822\.SIZE\s+(\d+)", metadata, re.I)
                if len(raw) > max_bytes or (size and int(size[1]) > max_bytes):
                    raise TooLarge("邮件超过大小限制，已跳过")
                if not raw or (size and int(size[1]) != len(raw)):
                    raise MailError("IMAP 返回的邮件不完整")
                return parse_message(raw)
        raise MailError("无法拉取邮件，邮件可能已被移除")


@contextmanager
def inbox(account: dict, timeout: float) -> Iterator[Inbox]:
    if not valid_address(account["email"]) or any(c in account["password"] for c in "\r\n\0"):
        raise MailError("请检查邮箱地址与授权码")
    mode = account["imap_security"]
    host, port = account["imap_host"], account["imap_port"]
    context = ssl.create_default_context()
    with _errors():
        if mode == "ssl":
            client = imaplib.IMAP4_SSL(host, port, ssl_context=context, timeout=timeout)
        elif mode == "starttls":
            client = imaplib.IMAP4(host, port, timeout=timeout)
        else:
            raise MailError("IMAP 必须启用 SSL 或 STARTTLS")
    try:
        with _errors():
            if mode == "starttls":
                client.starttls(ssl_context=context)
            try:
                client.login(account["email"], account["password"])
            except imaplib.IMAP4.abort:
                raise
            except (imaplib.IMAP4.error, UnicodeError):
                raise AuthenticationError("IMAP 登录失败，请检查授权码及 IMAP 服务开关") from None
            # Some providers require an RFC 2971 client ID before EXAMINE.
            # Send only the application name, never device or user information.
            if "ID" in client.capabilities:
                client.xatom("ID", '("name" "MailRelay")')
            status, counts = client.select("INBOX", readonly=True)
            if status != "OK":
                raise MailError("IMAP 无法以只读方式打开收件箱")
            exists = int(counts[0]) if counts and isinstance(counts[0], bytes) and counts[0].isdigit() else None
            _, values = client.response("UIDVALIDITY")
            if not values or len(values) != 1 or not _valid_uid(values[0]):
                raise MailError("IMAP 缺少有效的 UIDVALIDITY，已停止本次扫描")
            validity = values[0].decode("ascii")
        yield Inbox(client, validity, exists)
    finally:
        try:
            client.logout()
        except (OSError, imaplib.IMAP4.error):
            logging.warning("IMAP 退出会话时连接中断")
            try:
                client.shutdown()
            except OSError:
                logging.debug("IMAP 连接已关闭")


def test_connection(account: dict, timeout: float) -> None:
    with inbox(account, timeout):
        return
