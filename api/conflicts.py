"""Read-only preflight checks for editing or enabling a rule."""
from fastapi import APIRouter, HTTPException

from api.models import RecordID, Rule
from engine.conflicts import conflicts
from storage import NotFound, Store


def routes(store: Store) -> APIRouter:
    router = APIRouter()

    @router.post("/rules/conflicts")
    def check(payload: Rule | None = None, rule_id: RecordID | None = None) -> dict:
        rows = store.rules(summary=True)
        existing = next((r for r in rows if r["id"] == rule_id), None)
        if rule_id and existing is None:
            raise NotFound("邮箱账号或规则不存在")
        if payload is None:
            if existing is None:
                raise HTTPException(422, "请检查输入字段 rule_id")
            draft = {**existing, "enabled": True}
        else:
            # Mirror the PUT compatibility behavior for older dashboards.
            omitted = {"date_start", "date_end", "weekdays"} - payload.model_fields_set
            draft = {**(existing or {}), **payload.model_dump(exclude=omitted), "id": rule_id}
        return {
            "name": draft["name"], "priority": draft["priority"],
            "conflicts": conflicts(draft, rows),
        }

    return router
