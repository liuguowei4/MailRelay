"""A signed preview binds consent to one log cutoff, policy and row count."""
import hmac
import json
import secrets

from fastapi import APIRouter
from pydantic import Field, field_validator

from api.models import Input
from config import Settings
from storage import Store, retention


class Plan(Input):
    mode: retention.Mode
    days: int = Field(strict=True, ge=7, le=3650)


class Approval(Plan):
    token: str = Field(pattern=r"^[0-9a-f]{64}$")
    confirm: bool = Field(strict=True)

    @field_validator("confirm")
    @classmethod
    def confirmed(cls, value: bool) -> bool:
        if not value:
            raise ValueError("请确认日志清理范围")
        return value


class Disable(Input):
    revision: int = Field(strict=True, ge=0, le=2**63 - 1)


def routes(store: Store, cfg: Settings) -> APIRouter:
    router = APIRouter(prefix="/logs/retention")
    # No pending requests to store. A service restart invalidates outstanding previews.
    key = secrets.token_bytes(32)

    def sign(snapshot: dict) -> str:
        data = json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()
        return hmac.digest(key, data, "sha256").hex()

    @router.get("")
    def current() -> dict:
        return retention.policy(store)

    @router.post("/preview")
    def preview(payload: Plan) -> dict:
        snapshot = retention.preview(store, cfg.timezone, payload.mode, payload.days)
        return {**snapshot, "token": sign(snapshot)}

    @router.post("/apply")
    def apply(payload: Approval) -> dict:
        return retention.apply(
            store, cfg.timezone, payload.mode, payload.days,
            lambda current: hmac.compare_digest(payload.token, sign(current)),
        )

    @router.post("/disable")
    def disable(payload: Disable) -> dict:
        return retention.disable(store, payload.revision)

    return router
