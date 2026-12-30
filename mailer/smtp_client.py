"""Build safe, threaded MIME messages, then submit over authenticated TLS."""
from __future__ import annotations

import logging
import re
import smtplib
import ssl
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from email import policy
from email.headerregistry import HeaderRegistry, UnstructuredHeader
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import format_datetime, make_msgid

from . import AuthenticationError, Mail, MailError, NotSent, one_line, valid_address
from .rich_text import RichText

_MESSAGE_ID = re.compile(r"<[^\s<>@]+@[^\s<>@]+>", re.ASCII)


class _ThreadHeader(UnstructuredHeader):
    # The default 78-column policy rewrites long IDs as RFC 2047 encoded words.
    # Threading fields must carry literal IDs, folded only between tokens.
    def fold(self, *, policy: policy.EmailPolicy) -> str:
        return super().fold(policy=policy.clone(max_line_length=998))


_registry = HeaderRegistry()
for _header in ("In-Reply-To", "References"):
    _registry.map_to_type(_header, _ThreadHeader)
_SMTP_POLICY = policy.SMTP.clone(header_factory=_registry)


def _new(account: dict, target: str, subject: str, kind: str) -> EmailMessage:
    source = account["email"]
    if not valid_address(source) or not valid_address(target) or source.casefold() == target.casefold():
        raise MailError("发件或收件地址无效，或目标为当前账号")
    msg = EmailMessage(policy=_SMTP_POLICY)
    msg["From"] = source
    msg["To"] = target
    msg["Date"] = format_datetime(datetime.now(timezone.utc))
    msg["Message-ID"] = make_msgid(domain=source.partition("@")[2])
    msg["Subject"] = one_line(subject)[:998]
    msg["Auto-Submitted"] = kind
    msg["X-Auto-Response-Suppress"] = "All"
    return msg


def _ids(value: str) -> list[str]:
    return [item for item in _MESSAGE_ID.findall(value)
            if item.isascii() and item.isprintable() and len(item) <= 250]


def reply_subject(mail: Mail, custom: str = "") -> str:
    """Apply Re: only on the default path. A rendered title must be one header."""
    default = mail.subject if re.match(r"^\s*re\s*:", mail.subject, re.I) else "Re: " + mail.subject
    return (one_line(custom) or one_line(default))[:998]


def build_reply(
    account: dict, mail: Mail, body: str, *, subject: str = "", rich: RichText | None = None,
) -> EmailMessage:
    msg = _new(account, mail.sender_email, reply_subject(mail, subject), "auto-replied")
    parents = _ids(mail.headers.get("message-id", ""))
    if len(parents) == 1:
        parent = parents[0]
        msg["In-Reply-To"] = parent
        refs = _ids(mail.headers.get("references", "")) or _ids(mail.headers.get("in-reply-to", ""))
        thread = list(dict.fromkeys(ref for ref in refs if ref != parent))
        # Bound the thread header while preserving the root and most recent IDs.
        if len(thread) > 20:
            thread = [thread[0], *thread[-19:]]
        msg["References"] = " ".join([*thread, parent])
    msg.set_content(body, cte="base64")
    if rich is not None:
        # multipart/alternative: text first, HTML and its inline resources together.
        msg.add_alternative(rich.cid_html, subtype="html", charset="utf-8", cte="base64")
        html_part = msg.get_payload()[-1]
        for image in rich.images:
            html_part.add_related(
                image.data, maintype="image", subtype=image.subtype, cid=f"<{image.cid}>",
                disposition="inline",
            )
    return msg


def _chain(mail: Mail, account_email: str) -> list[str]:
    previous: list[str] = []
    for name in ("x-mailrelay-chain", "x-forwarded-for"):
        for value in re.split(r'[\s<>,;:()"]+', mail.headers.get(name, "")):
            if value and valid_address(value):
                previous.append(value)
    return list(dict.fromkeys([*previous, mail.sender_email, account_email]))


def build_forward(
    account: dict, mail: Mail, target: str, include_body: bool, include_attachments: bool
) -> EmailMessage:
    chain = _chain(mail, account["email"])
    if not valid_address(mail.sender_email) or target.casefold() in {x.casefold() for x in chain}:
        raise MailError("转发链无效或已包含转发目标")
    msg = _new(account, target, "Fwd: " + mail.subject, "auto-generated")
    msg["X-MailRelay-Chain"] = msg["X-Forwarded-For"] = ", ".join(chain)
    summary = (
        "---------- 转发邮件 ----------\n"
        f"发件人：{one_line(mail.sender_name)} <{mail.sender_email}>\n"
        f"日期：{mail.received_at}\n"
        f"主题：{one_line(mail.subject)}\n"
        f"收件人：{', '.join(mail.recipients)}"
    )
    msg.set_content(summary + ("\n\n" + mail.body if include_body else ""), cte="base64")
    if include_attachments:
        for item in mail.attachments:
            filename = one_line(item.filename)
            if item.content_type == "message/rfc822":
                nested = BytesParser(policy=policy.default).parsebytes(item.data)
                msg.add_attachment(nested, filename=filename)
            else:
                major, minor = item.content_type.split("/", 1)
                msg.add_attachment(item.data, maintype=major, subtype=minor, filename=filename)
    return msg


@contextmanager
def _connection(account: dict, timeout: float) -> Iterator[smtplib.SMTP]:
    host, port = account["smtp_host"], account["smtp_port"]
    mode = account["smtp_security"]
    context = ssl.create_default_context()
    client = None
    # Before login completes no message bytes can have reached the server.
    # Once send_message starts, a disconnect can also mean a lost final ACK.
    failure = NotSent
    try:
        if mode == "ssl":
            client = smtplib.SMTP_SSL(host, port, context=context, timeout=timeout)
        elif mode == "starttls":
            client = smtplib.SMTP(host, port, timeout=timeout)
            client.starttls(context=context)
        else:
            raise NotSent("SMTP 必须启用 SSL 或 STARTTLS")
        client.login(account["email"], account["password"])
        failure = MailError
        yield client
    except smtplib.SMTPAuthenticationError:
        raise AuthenticationError("SMTP 登录失败，请检查授权码及 SMTP 服务开关") from None
    except smtplib.SMTPRecipientsRefused:
        raise NotSent("SMTP 服务器拒绝收件地址") from None
    except smtplib.SMTPSenderRefused:
        raise NotSent("SMTP 服务器拒绝发件地址") from None
    except smtplib.SMTPDataError as exc:
        if 400 <= exc.smtp_code < 600:
            raise NotSent("SMTP 服务器拒绝邮件内容") from None
        raise MailError("SMTP 发送失败，请检查账号配置") from None
    except smtplib.SMTPNotSupportedError:
        raise NotSent("SMTP 服务器不支持所需的加密或认证方式") from None
    except ssl.SSLError:
        raise failure("SMTP TLS 握手或证书校验失败") from None
    except TimeoutError:
        raise failure("SMTP 连接或发送超时") from None
    except (OSError, UnicodeError):
        raise failure("SMTP 操作失败，请检查主机、端口与邮箱设置") from None
    finally:
        if client is not None:
            # A failed QUIT after a successful DATA must not look like a failed send.
            try:
                client.quit()
            except OSError:
                logging.warning("SMTP 退出会话时连接中断")
                client.close()


def test_connection(account: dict, timeout: float) -> None:
    with _connection(account, timeout):
        return


def _send(account: dict, msg: EmailMessage, timeout: float) -> None:
    with _connection(account, timeout) as client:
        refused = client.send_message(msg, from_addr=account["email"], to_addrs=[str(msg["To"])])
        if refused:
            raise NotSent("SMTP 服务器拒绝收件地址")


def send_reply(
    account: dict, mail: Mail, body: str, timeout: float, *, subject: str = "", rich: RichText | None = None,
) -> None:
    _send(account, build_reply(account, mail, body, subject=subject, rich=rich), timeout)


def send_forward(
    account: dict, mail: Mail, target: str, include_body: bool, include_attachments: bool, timeout: float
) -> None:
    _send(account, build_forward(account, mail, target, include_body, include_attachments), timeout)
