from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from fastapi import APIRouter, HTTPException

from api.models import Account, RecordID, Toggle
from config.secrets import Vault
from engine.health import HealthAlerts
from mailer import MailError, imap_client, smtp_client
from storage import Store


def public(account: dict) -> dict:
    private = {"password_encrypted", "baseline_uidvalidity", "baseline_uidnext", "scan_generation"}
    result = {k: v for k, v in account.items() if k not in private}
    result["baseline_ready"] = bool(account["new_only"] and account["baseline_uidnext"] is not None)
    return result


def probe(connect: Callable[[dict, float], None], credentials: dict, timeout: float) -> dict:
    try:
        connect(credentials, timeout)
        return {"ok": True, "detail": "连接成功"}
    except MailError as exc:
        return {"ok": False, "detail": str(exc)}
    except Exception:
        return {"ok": False, "detail": "连接失败，请检查服务器与授权码"}


def routes(store: Store, vault: Vault, timeout: float, health: HealthAlerts | None = None) -> APIRouter:
    router = APIRouter(prefix="/accounts")

    def data_for(payload: Account, existing: dict | None = None) -> dict:
        data = payload.model_dump(exclude={"password"})
        if existing:
            # Older clients may omit either preference. Preserve it unless
            # switching to historical unread, which always excludes read mail.
            for key in ("new_only", "include_read"):
                if key not in payload.model_fields_set:
                    del data[key]
            if data.get("include_read") and not data.get("new_only", existing["new_only"]):
                raise HTTPException(422, "包含已读邮件时必须仅处理新邮件")
        secret = payload.password.get_secret_value()
        if secret:
            data["password_encrypted"] = vault.encrypt(secret)
        elif existing is None:
            raise HTTPException(422, "请填写密码或授权码")
        elif any(existing[k] != v for k, v in data.items() if k not in {"enabled", "new_only", "include_read"}):
            # A stored credential must never be tried against a new endpoint.
            raise HTTPException(422, "修改邮箱或服务器配置后，需重新输入密码或授权码")
        else:
            data["password_encrypted"] = existing["password_encrypted"]
        return data

    @router.get("")
    def accounts() -> list[dict]:
        return [public(a) for a in store.accounts()]

    @router.post("", status_code=201)
    def create(payload: Account) -> dict:
        return public(store.create_account(data_for(payload)))

    @router.post("/test")
    def test(payload: Account, account_id: RecordID | None = None) -> dict:
        existing = store.account(account_id) if account_id else None
        data = data_for(payload, existing)
        credentials = {**data, "password": vault.decrypt(data["password_encrypted"])}
        with ThreadPoolExecutor(max_workers=2) as pool:
            imap = pool.submit(probe, imap_client.test_connection, credentials, timeout)
            smtp = pool.submit(probe, smtp_client.test_connection, credentials, timeout)
            result = {"imap": imap.result(), "smtp": smtp.result()}
        if existing and all(existing[k] == v for k, v in data.items()):
            failed = [v["detail"] for v in result.values() if not v["ok"]]
            current = store.set_status(
                account_id, "error" if failed else "ok", " · ".join(failed) or "IMAP 和 SMTP 连接成功",
                generation=existing["scan_generation"],
            )
            if current and not failed and health:
                health.record(account_id, "ok")
                health.record(account_id, "smtp_ok")
        return result

    @router.get("/{account_id}")
    def read(account_id: RecordID) -> dict:
        return public(store.account(account_id))

    @router.put("/{account_id}")
    def update(account_id: RecordID, payload: Account) -> dict:
        existing = store.account(account_id)
        data = data_for(payload, existing)
        updated = store.update_account(account_id, data)
        if health and updated["email"].casefold() != existing["email"].casefold():
            health.forget(account_id)
        return public(updated)

    @router.patch("/{account_id}")
    def toggle(account_id: RecordID, payload: Toggle) -> dict:
        return public(store.update_account(account_id, payload.model_dump()))

    @router.delete("/{account_id}", status_code=204)
    def delete(account_id: RecordID) -> None:
        store.delete_account(account_id)
        if health:
            health.forget(account_id)

    return router
