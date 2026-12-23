"""Stateless checks shared by the simulator and the polling worker."""
import re
from collections.abc import Iterable
from email.utils import getaddresses

from mailer import CHAIN_HEADERS, Mail, valid_address

_PRECEDENCE = {"bulk", "junk", "list", "auto_reply", "auto-reply"}
_SYSTEM = re.compile(
    r"(?:no[._-]?reply|do[._-]?not[._-]?reply|mailer[._-]?daemon|postmaster|"
    r"auto[._-]?(?:reply|response)|bounces?)(?:$|[+._-])"
)
_UNSUBSCRIBE = re.compile(r"unsubscribe|退订|退訂|取消订阅|取消訂閱", re.IGNORECASE)


def block_reason(
    mail: Mail, own_addresses: Iterable[str], whitelist: Iterable[str], policy: str = "",
) -> str:
    """Sender exceptions never bypass loop protection, a block or the sending limits."""
    sender = mail.sender_email.casefold()
    if not valid_address(mail.sender_email):
        return "发件人地址缺失、无效或不唯一"
    own = {addr.strip().casefold() for addr in own_addresses}
    if sender in own:
        return "来自自身邮箱"

    marketing = False
    for name, value in mail.headers.items():
        key = name.casefold()
        # IMAP combines duplicate headers with commas. Inspect *every* value.
        if key == "auto-submitted" and any(v.strip().casefold() != "no" for v in value.split(",")):
            return "Auto-Submitted 标记为自动发送"
        if key == "x-auto-response-suppress":
            return "存在 X-Auto-Response-Suppress 邮件头"
        if key in {"x-autoreply", "x-autorespond"}:
            return "邮件头标记为自动回复"
        if key == "precedence" and _PRECEDENCE.intersection(re.split(r"[\s,;()]+", value.casefold())):
            return "Precedence 标记为群发或自动回复"
        if key == "return-path" and "<>" in value:
            return "Return-Path 为空，可能为退信"
        if key == "x-mailrelay-chain" and any(v.strip().casefold() in own for v in value.split(",")):
            return "转发链已包含本机账号"
        if key in {"list-unsubscribe", "list-unsubscribe-post", "list-id"}:
            marketing = True

    if policy == "block":
        return "发件人命中黑名单"
    if policy == "allow" or sender in {addr.strip().casefold() for addr in whitelist}:
        return ""
    if _SYSTEM.match(sender.partition("@")[0]):
        return "发件人为系统或无回复地址"
    if marketing or _UNSUBSCRIBE.search(mail.subject) or _UNSUBSCRIBE.search(mail.body):
        return "检测到邮件列表或退订特征"
    return ""


def forward_block_reason(mail: Mail, own_address: str, target: str) -> str:
    """An invalid or looping destination blocks forwarding independently of replies."""
    if not valid_address(target):
        return "转发目标地址无效"
    address = target.casefold()
    if address == own_address.casefold():
        return "转发目标为当前账号"
    if address == mail.sender_email.casefold():
        return "转发目标为原发件人"
    if any(address == recipient.casefold() for recipient in mail.recipients):
        return "转发目标已在原收件人中"
    for name, value in mail.headers.items():
        if name.casefold() not in CHAIN_HEADERS:
            continue
        if len(value) > 8192:
            return "转发链过长，无法安全检查"
        # Forwarding traces may contain bare space-separated addresses, while
        # Resent-* headers may carry RFC display names and angle brackets.
        if address in re.split(r'[\s<>,;:()"]+', value.casefold()):
            return "转发目标已在转发链中"
        if any(address == addr.casefold() for _, addr in getaddresses([value])):
            return "转发目标已在转发链中"
    return ""
