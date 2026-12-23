"""Endpoints for reusable replies, sender filters and single-sender cooldowns."""
from typing import Literal, Self

from fastapi import APIRouter, Query
from pydantic import Field, field_validator, model_validator

from api.models import Input, RecordID, ReplyTemplate, email_address
from config import Settings
from mailer import valid_address
from storage import Store, automation


class SavedTemplate(ReplyTemplate):
    name: str = Field(max_length=100)

    @model_validator(mode="after")
    def check(self) -> Self:
        self.name = self.name.strip()
        if not self.name or any(ord(c) < 32 or ord(c) == 127 for c in self.name):
            raise ValueError("请输入有效的模板名称")
        if not self.reply_template.strip():
            raise ValueError("请输入回复正文或插入图片")
        return self


class SenderEntry(Input):
    kind: Literal["block", "allow"]
    pattern: str = Field(max_length=254)

    @field_validator("pattern")
    @classmethod
    def normalize(cls, value: str) -> str:
        value = value.strip()
        address = "x" + value if value.startswith("@") else value
        if not valid_address(address):
            raise ValueError("请填写完整邮箱地址或以 @ 开头的域名")
        return value.lower()


class ClearCooldown(Input):
    account_id: RecordID
    sender: str
    last_reply_at: float = Field(strict=True, ge=0, allow_inf_nan=False)

    _validate_email = field_validator("sender")(email_address)


def routes(store: Store, cfg: Settings) -> APIRouter:
    router = APIRouter()

    @router.get("/templates")
    def templates(summary: bool = False) -> list[dict]:
        return automation.templates(store, summary)

    @router.get("/templates/{template_id}")
    def template(template_id: RecordID) -> dict:
        return automation.template(store, template_id)

    @router.post("/templates", status_code=201)
    def create(payload: SavedTemplate) -> dict:
        return automation.save_template(store, payload.model_dump())

    @router.put("/templates/{template_id}")
    def update(template_id: RecordID, payload: SavedTemplate) -> dict:
        return automation.save_template(store, payload.model_dump(), template_id)

    @router.delete("/templates/{template_id}", status_code=204)
    def delete_template(template_id: RecordID) -> None:
        automation.delete_template(store, template_id)

    @router.get("/senders")
    def senders() -> dict:
        return {"entries": automation.senders(store), "environment": cfg.whitelist}

    @router.post("/senders", status_code=201)
    def add_sender(payload: SenderEntry) -> dict:
        return automation.add_sender(store, payload.kind, payload.pattern)

    @router.delete("/senders/{entry_id}", status_code=204)
    def delete_sender(entry_id: RecordID) -> None:
        automation.delete_sender(store, entry_id)

    @router.get("/cooldowns")
    def cooldowns(
        account_id: RecordID | None = None, rule_id: RecordID | None = None,
        search: str = Query("", max_length=254), limit: int = Query(20, ge=1, le=200),
        offset: int = Query(0, ge=0, le=10_000_000),
    ) -> dict:
        return automation.cooldowns(store, cfg.cooldown_hours * 60, account_id, rule_id, search, limit, offset)

    @router.post("/cooldowns/clear", status_code=204)
    def clear(payload: ClearCooldown) -> None:
        automation.clear_cooldown(store, payload.account_id, payload.sender, payload.last_reply_at)

    return router
