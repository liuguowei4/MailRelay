"""Transport-neutral messages shared by the inbox, rules, and SMTP sender."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from email.errors import MessageError
from email.headerregistry import Address


CHAIN_HEADERS = frozenset({
    "x-mailrelay-chain", "x-forwarded-for", "x-forwarded-to", "x-forwarded-by",
    "x-original-to", "delivered-to", "envelope-to", "x-envelope-to", "return-path",
    "resent-to", "resent-cc", "resent-bcc", "resent-from", "resent-sender",
    "original-recipient", "final-recipient",
})


class MailError(RuntimeError):
    """Safe to display: never include credentials or remote response text."""


class NotSent(MailError):
    """SMTP submission never began or was explicitly refused."""


class AuthenticationError(NotSent):
    """The IMAP or SMTP server rejected the supplied credentials."""


@dataclass(frozen=True)
class Attachment:
    filename: str
    content_type: str
    data: bytes = field(repr=False)

    @property
    def size(self) -> int:
        return len(self.data)


@dataclass(frozen=True)
class Mail:
    sender_email: str
    sender_name: str = ""
    subject: str = ""
    body: str = field(default="", repr=False)
    received_at: str = ""
    recipients: tuple[str, ...] = ()
    headers: dict[str, str] = field(default_factory=dict)
    attachments: tuple[Attachment, ...] = ()
    raw_digest: str = field(default="", repr=False, compare=False)


def valid_address(value: str) -> bool:
    """Only allow a single bare ASCII mailbox, without display names or comments."""
    if not value or len(value) > 254 or not value.isascii():
        return False
    if not re.fullmatch(r"[^\s\x00-\x1f\x7f@\"]{1,64}@[A-Za-z0-9.-]+", value):
        return False
    try:
        address = Address(addr_spec=value)
    except (MessageError, ValueError, IndexError):
        return False
    return address.addr_spec == value and all(
        label and len(label) <= 63 and not label.startswith("-") and not label.endswith("-")
        for label in address.domain.split(".")
    )


def one_line(value: str) -> str:
    """Never let MIME header content introduce a new outgoing header."""
    # HeaderRegistry may expose a raw UTF-8 display name as surrogate escapes.
    value = value.encode("utf-8", "surrogateescape").decode("utf-8", "replace")
    return " ".join(value.replace("\x00", "").split())
