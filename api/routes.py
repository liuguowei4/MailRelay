from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from api import accounts, automation, backups
from api.models import CooldownSettings, RecordID, ReplyTemplate, Rule, Simulation, Toggle
from config import VERSION
from config.presets import PRESETS
from engine.replies import prepare_reply
from engine.worker import Worker
from mailer import Mail


def routes(worker: Worker) -> APIRouter:
    router = APIRouter(prefix="/api")
    store = worker.store
    cfg = worker.settings
    router.include_router(accounts.routes(store, worker.vault, cfg.timeout))
    router.include_router(backups.routes(worker))
    router.include_router(automation.routes(store, cfg))

    def cooldown_settings() -> dict:
        override = store.default_cooldown_minutes()
        fallback = cfg.cooldown_hours * 60
        effective = override if override is not None else fallback
        return {
            "cooldown_minutes": effective, "cooldown_hours": effective / 60,
            "env_cooldown_minutes": fallback, "cooldown_override_minutes": override,
        }

    @router.put("/settings/cooldown")
    def update_cooldown(payload: CooldownSettings) -> dict:
        store.set_default_cooldown_minutes(payload.cooldown_minutes)
        return cooldown_settings()

    @router.get("/overview")
    def overview() -> dict:
        midnight = datetime.now(cfg.timezone).replace(hour=0, minute=0, second=0, microsecond=0)
        return {
            "version": VERSION,
            "features": ["templates", "protection", "schedule"],
            **store.counts(midnight.timestamp()),
            "hourly": store.hourly_counts(midnight.timestamp()),
            "scanning": worker.scanning, "paused": worker.paused, "last_scan": worker.last_scan,
            "poll_interval": cfg.poll_interval, "timezone": str(cfg.timezone),
            "dry_run": worker.settings.dry_run, "desktop": cfg.desktop, **cooldown_settings(),
            "per_minute": cfg.per_minute, "per_hour": cfg.per_hour, "presets": PRESETS,
        }

    @router.post("/worker/{command}")
    async def control(command: Literal["pause", "resume", "scan"]) -> dict:
        if command == "scan":
            if not worker.request_scan():
                raise HTTPException(409, "正在检查邮箱，请稍候")
        else:
            worker.pause(command == "pause")
        return {"ok": True}

    @router.get("/rules")
    def rules(summary: bool = False) -> list[dict]:
        return store.rules(summary=summary)

    @router.post("/rules", status_code=201)
    def create(payload: Rule) -> dict:
        return store.create_rule(payload.model_dump())

    @router.post("/rules/preview")
    def preview(payload: ReplyTemplate, lang: Literal["zh-CN", "en"] = "zh-CN") -> dict:
        if not payload.reply_template.strip():
            raise HTTPException(422, "请输入回复正文或插入图片")
        sample = Mail(
            sender_email="alex@example.org", sender_name="Alex",
            subject="Product inquiry" if lang == "en" else "合作咨询",
            received_at=datetime.now(cfg.timezone).isoformat(timespec="seconds"),
        )
        return prepare_reply(payload.model_dump(), sample).preview()

    @router.post("/rules/simulate")
    def simulate(payload: Simulation) -> dict:
        try:
            when = payload.local_time(cfg.timezone)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        account = store.account(payload.account_id) if payload.account_id else None
        mail = Mail(
            **payload.model_dump(exclude={"account_id", "simulated_at"}),
            received_at=when.isoformat(timespec="seconds"),
            recipients=(account["email"],) if account else (),
        )
        return worker.processor.process(account, mail, simulate=True, simulated_at=when)

    @router.get("/rules/{rule_id}")
    def read(rule_id: RecordID) -> dict:
        return store.rule(rule_id)

    @router.put("/rules/{rule_id}")
    def update(rule_id: RecordID, payload: Rule) -> dict:
        # An older dashboard must not accidentally lift new schedule restrictions.
        omitted = {"date_start", "date_end", "weekdays"} - payload.model_fields_set
        return store.update_rule(rule_id, payload.model_dump(exclude=omitted))

    @router.patch("/rules/{rule_id}")
    def toggle(rule_id: RecordID, payload: Toggle) -> dict:
        return store.update_rule(rule_id, payload.model_dump())

    @router.delete("/rules/{rule_id}", status_code=204)
    def delete(rule_id: RecordID) -> None:
        store.delete_rule(rule_id)

    @router.get("/logs")
    def logs(
        action: Literal["", "replied", "forwarded", "skipped", "dry_run", "failed"] = "",
        account_id: RecordID | None = None, search: str = Query("", max_length=200),
        limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0, le=10_000_000),
    ) -> list[dict]:
        return store.logs(action, account_id, search.strip(), limit, offset)

    return router
