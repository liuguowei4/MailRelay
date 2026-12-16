"""Prepare a reply once for the editor, simulator, log and SMTP submission."""
from dataclasses import dataclass

from engine.rule_engine import render
from mailer import Mail
from mailer.rich_text import RichText, prepare_html
from mailer.smtp_client import reply_subject


@dataclass(frozen=True)
class Reply:
    subject: str
    plain: str
    rich: RichText | None = None

    def preview(self) -> dict[str, str]:
        return {
            "reply_subject": self.subject,
            "reply": self.plain,
            "reply_html": self.rich.html if self.rich else "",
        }

    def log_text(self) -> str:
        images = f" · 内嵌图片 {len(self.rich.images)} 张" if self.rich and self.rich.images else ""
        return f"将回复 · {self.subject}{images}\n{self.plain}"


def prepare_reply(rule: dict, mail: Mail) -> Reply:
    subject = reply_subject(mail, render(rule.get("reply_subject", ""), mail))
    template = rule["reply_template"]
    if rule.get("reply_format") == "html":
        rich = prepare_html(template, lambda text: render(text, mail))
        return Reply(subject, rich.plain, rich)
    return Reply(subject, render(template, mail))
