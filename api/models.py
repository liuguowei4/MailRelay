import re
from datetime import UTC, datetime
from typing import Annotated, Literal, Self
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from engine.rule_engine import validate_rule
from mailer import valid_address
from mailer.rich_text import normalize_html

Port = Annotated[int, Field(ge=1, le=65535)]
RecordID = Annotated[int, Field(gt=0, le=2**63 - 1)]
Security = Literal["ssl", "starttls"]
Host = Annotated[str, Field(min_length=1, max_length=253, pattern=r"^[a-zA-Z0-9._:-]+$")]
Pattern = Annotated[str, Field(max_length=512)]
CooldownMinutes = Annotated[int, Field(strict=True, ge=1, le=525600)]


def email_address(value: str) -> str:
    """Accept one bare ASCII mailbox only. No display names, comments or address lists."""
    value = value.strip()
    if not valid_address(value):
        raise ValueError("请填写一个完整的邮箱地址")
    return value


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Account(Input):
    email: str
    password: SecretStr = Field(default=SecretStr(""), max_length=2048)
    imap_host: Host
    imap_port: Port = 993
    imap_security: Security = "ssl"
    smtp_host: Host
    smtp_port: Port = 465
    smtp_security: Security = "ssl"
    enabled: bool = True
    new_only: bool = Field(default=True, strict=True)
    include_read: bool = Field(default=False, strict=True)

    _validate_email = field_validator("email")(email_address)

    @model_validator(mode="after")
    def scope(self) -> Self:
        if self.include_read and not self.new_only:
            raise ValueError("包含已读邮件时必须仅处理新邮件")
        return self

    @field_validator("password")
    @classmethod
    def safe_password(cls, value: SecretStr) -> SecretStr:
        if any(c in value.get_secret_value() for c in "\r\n\0"):
            raise ValueError("密码中不能包含换行符或空字符")
        return value


class Toggle(Input):
    enabled: bool


class CooldownSettings(Input):
    # Explicit null reverts to the environment default. Missing values are errors.
    cooldown_minutes: CooldownMinutes | None


class ReplyTemplate(Input):
    reply_subject: str = Field(default="", max_length=300)
    reply_format: Literal["text", "html"] = "text"
    # Up to 4 MiB of image data, base64 expansion and 64 KiB of markup.
    reply_template: str = Field(default="", max_length=6 * 1024**2)

    @field_validator("reply_subject")
    @classmethod
    def single_line(cls, value: str) -> str:
        if any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise ValueError("回复标题不能包含换行或控制字符")
        return value.strip()

    @model_validator(mode="after")
    def normalize(self) -> Self:
        if self.reply_format == "html":
            self.reply_template = normalize_html(self.reply_template)
        elif len(self.reply_template) > 10000:
            raise ValueError("纯文本回复不能超过 10000 个字符")
        return self


class Rule(ReplyTemplate):
    name: str = Field(min_length=1, max_length=100)
    account_id: RecordID | None = None
    priority: int = Field(default=100, ge=0, le=99999)
    sender_contains: Pattern = ""
    sender_regex: Pattern = ""
    subject_contains: Pattern = ""
    subject_regex: Pattern = ""
    body_contains: str = Field(default="", max_length=2000)
    date_start: str = ""
    date_end: str = ""
    weekdays: list[int] = Field(default_factory=list, description="ISO weekdays (Monday=1, Sunday=7), [] for all")
    time_start: str = ""
    time_end: str = ""
    reply_enabled: bool = False
    cooldown_minutes: CooldownMinutes | None = None
    forward_enabled: bool = False
    forward_to: str = ""
    include_body: bool = True
    include_attachments: bool = False
    dry_run: bool = True
    enabled: bool = True

    @field_validator("weekdays", mode="before")
    @classmethod
    def validate_weekdays(cls, value: object) -> list[int]:
        # Reject booleans, floats and strings before integer coercion.
        if (not isinstance(value, list) or len(value) > 7
                or any(type(day) is not int or not 1 <= day <= 7 for day in value)
                or len(set(value)) != len(value)):
            raise ValueError("星期应为 1 到 7 之间不重复的整数")
        return sorted(value)

    @model_validator(mode="after")
    def check(self) -> Self:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("请输入规则名称")
        if not (self.reply_enabled or self.forward_enabled):
            raise ValueError("至少选择一个动作")
        if self.reply_enabled and not self.reply_template.strip():
            raise ValueError("请输入回复模板")
        if self.forward_enabled or self.forward_to.strip():
            self.forward_to = email_address(self.forward_to)
        validate_rule(self.model_dump())
        return self


class Simulation(Input):
    account_id: RecordID | None = None
    simulated_at: str = Field(default="", description="Local YYYY-MM-DDTHH:mm in the server's configured timezone")
    sender_email: str
    sender_name: str = Field(default="", max_length=200)
    subject: str = Field(default="", max_length=1000)
    body: str = Field(default="", max_length=100000)
    headers: dict[Annotated[str, Field(max_length=100)], Annotated[str, Field(max_length=4096)]] = Field(
        default_factory=dict, max_length=30
    )

    _validate_email = field_validator("sender_email")(email_address)

    def local_time(self, timezone: ZoneInfo) -> datetime:
        if not self.simulated_at:
            return datetime.now(timezone)
        try:
            wall = datetime.fromisoformat(self.simulated_at)
            if wall.tzinfo is not None or wall.isoformat(timespec="minutes") != self.simulated_at:
                raise ValueError
            # Choose the first occurrence of a repeated hour. A skipped hour
            # cannot survive the UTC round trip, so reject it explicitly.
            local = wall.replace(tzinfo=timezone, fold=0)
            actual = local.astimezone(UTC).astimezone(timezone)
        except (OverflowError, ValueError):
            raise ValueError("请填写有效的模拟时间，格式为 YYYY-MM-DDTHH:mm") from None
        if actual != local:
            raise ValueError("该模拟时间在当前时区不存在")
        return local

    @field_validator("headers")
    @classmethod
    def normalize_headers(cls, headers: dict[str, str]) -> dict[str, str]:
        result: dict[str, str] = {}
        for name, value in headers.items():
            key = name.strip().lower()
            if not re.fullmatch(r"[a-z0-9-]+", key):
                raise ValueError("邮件头名称无效")
            result[key] = f"{result[key]}, {value}" if key in result else value
        return result
