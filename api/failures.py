"""A manual retry must identify a single, confirmed, unsent delivery."""
from fastapi import APIRouter, Query
from pydantic import Field, field_validator

from api.models import Input, RecordID
from engine.retry import retry
from engine.worker import Worker
from storage import failures


class Approval(Input):
    token: str = Field(pattern=r"^[0-9a-f]{32}$")
    confirm: bool = Field(strict=True)

    @field_validator("confirm")
    @classmethod
    def confirmed(cls, value: bool) -> bool:
        if not value:
            raise ValueError("请确认仅重试本次失败的动作")
        return value


def routes(worker: Worker) -> APIRouter:
    router = APIRouter(prefix="/failures")
    failures.initialize(worker.store)

    @router.get("")
    def page(
        account_id: RecordID | None = None, state: failures.State = "",
        limit: int = Query(25, ge=1, le=200), offset: int = Query(0, ge=0, le=10_000_000),
    ) -> dict:
        return failures.page(worker.store, account_id, state, limit, offset)

    @router.post("/{log_id}/retry")
    def submit(log_id: RecordID, payload: Approval) -> dict:
        return retry(worker, log_id, payload.token)

    return router
