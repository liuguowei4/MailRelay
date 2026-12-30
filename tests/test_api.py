"""Offline API tests. ASGITransport does not start the polling lifespan."""
import os
import unittest
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from cryptography.fernet import Fernet

from config import Settings
from mailer import imap_client, smtp_client
from main import create_app

ORIGIN = "http://127.0.0.1:8080"
ACCOUNT = {
    "email": "support@example.org", "password": "private-test-secret",
    "imap_host": "imap.example.org", "smtp_host": "smtp.example.org",
}
RULE = {
    "name": "询价", "subject_contains": "报价", "reply_enabled": True,
    "reply_template": "{{sender_name}}，已收到《{{subject}}》",
    "forward_enabled": True, "forward_to": "sales@example.org", "dry_run": False,
}
MAIL = {"sender_email": "buyer@example.net", "sender_name": "李明", "subject": "产品报价"}


class ApiTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.enterContext(patch.dict(os.environ))
        os.environ.pop("PUBLISHED_HOST", None)
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.cfg = Settings(data_dir=self.folder, master_key=Fernet.generate_key().decode(), dry_run=False)
        self.app = create_app(self.cfg)
        self.store = self.app.state.worker.store
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url=ORIGIN)
        self.addAsyncCleanup(self.client.aclose)

    async def add_account(self) -> int:
        response = await self.client.post("/api/accounts", json=ACCOUNT)
        self.assertEqual(response.status_code, 201)
        self.assertNotIn("password", response.text)
        self.assertNotIn(ACCOUNT["password"], response.text)
        return response.json()["id"]

    async def test_out_of_range_ids_rejected_before_sqlite(self) -> None:
        for path in ("accounts/0", "rules/9223372036854775808", "logs?account_id=9223372036854775808"):
            self.assertEqual((await self.client.get("/api/" + path)).status_code, 422)

    async def test_account_crud_and_key_restart(self) -> None:
        aid = await self.add_account()
        url = f"/api/accounts/{aid}"
        ciphertext = self.store.account(aid)["password_encrypted"]
        self.assertNotIn(ACCOUNT["password"].encode(), self.store.path.read_bytes())
        self.assertFalse((self.folder / "master.key").exists())
        restarted = create_app(self.cfg).state.worker
        self.assertEqual(restarted.vault.decrypt(ciphertext), ACCOUNT["password"])
        for key in ("", Fernet.generate_key().decode()):
            with self.assertRaises(RuntimeError):
                create_app(replace(self.cfg, master_key=key))
        self.assertEqual((await self.client.post("/api/accounts", json=ACCOUNT)).status_code, 409)
        self.assertFalse((await self.client.patch(url, json={"enabled": False})).json()["enabled"])
        update = {**ACCOUNT, "password": "", "enabled": True}
        self.assertTrue((await self.client.put(url, json=update)).json()["enabled"])
        self.assertEqual(self.store.account(aid)["password_encrypted"], ciphertext)
        for path in (url, "/api/accounts"):
            response = await self.client.get(path)
            self.assertEqual(response.status_code, 200)
            for secret in ("password", ciphertext, ACCOUNT["password"]):
                self.assertNotIn(secret, response.text)
        self.assertEqual((await self.client.delete(url)).status_code, 204)
        self.assertEqual((await self.client.get(url)).status_code, 404)

    async def test_new_only_api_default_and_legacy_edits(self) -> None:
        aid = await self.add_account()
        url = f"/api/accounts/{aid}"
        created = (await self.client.get(url)).json()
        self.assertIs(created["new_only"], True)
        self.assertIs(created["baseline_ready"], False)
        self.assertIsNone(created["pending_unread"])
        for field in ("baseline_uidvalidity", "baseline_uidnext", "scan_generation"):
            self.assertNotIn(field, created)
        saved = {**ACCOUNT, "password": ""}
        with patch.object(imap_client, "test_connection"), patch.object(smtp_client, "test_connection"):
            await self.client.post(f"/api/accounts/test?account_id={aid}", json=saved)
        self.assertIsNone(self.store.account(aid)["baseline_uidnext"])
        changed = (await self.client.put(url, json={**saved, "new_only": False})).json()
        self.assertIs(changed["new_only"], False)
        self.assertIs((await self.client.put(url, json=saved)).json()["new_only"], False)
        self.assertEqual((await self.client.put(url, json={**saved, "new_only": "no"})).status_code, 422)
        history = await self.client.post("/api/accounts", json={
            **ACCOUNT, "email": "old@example.org", "new_only": False,
        })
        self.assertIs(history.json()["new_only"], False)

    async def test_validation_and_connection_probes_do_not_leak_or_redirect_credentials(self) -> None:
        for invalid in ({"imap_port": 0}, {"password": ACCOUNT["password"] + "\r\n"}, {"extra": True}):
            response = await self.client.post("/api/accounts", json={**ACCOUNT, **invalid})
            self.assertEqual(response.status_code, 422)
            self.assertNotIn(ACCOUNT["password"], response.text)
        aid = await self.add_account()
        saved = {**ACCOUNT, "password": ""}
        probe = f"/api/accounts/test?account_id={aid}"
        with patch.object(imap_client, "test_connection") as imap, patch.object(smtp_client, "test_connection") as smtp:
            for change in ({"email": "new@example.org"}, {"smtp_host": "new.example.org"}, {"imap_port": 143}):
                data = {**saved, **change}
                self.assertEqual((await self.client.put(f"/api/accounts/{aid}", json=data)).status_code, 422)
                self.assertEqual((await self.client.post(probe, json=data)).status_code, 422)
            imap.assert_not_called()
            smtp.assert_not_called()
            smtp.side_effect = OSError(ACCOUNT["password"])
            response = await self.client.post(probe, json=saved)
            self.assertTrue(response.json()["imap"]["ok"])
            self.assertFalse(response.json()["smtp"]["ok"])
            self.assertEqual(imap.call_args.args[0]["password"], ACCOUNT["password"])
            self.assertNotIn(ACCOUNT["password"], response.text + self.store.account(aid)["detail"])
            self.assertEqual(self.store.account(aid)["status"], "error")
            smtp.side_effect = None
            await self.client.post(probe, json=saved)
            self.assertEqual(self.store.account(aid)["status"], "ok")

    async def test_account_read_scope_is_opt_in_and_preserved_on_legacy_edits(self) -> None:
        aid = await self.add_account()
        self.assertFalse(self.store.account(aid)["include_read"])
        url = f"/api/accounts/{aid}"
        saved = {**ACCOUNT, "password": ""}
        for fields in ({"include_read": True, "new_only": False}, {"include_read": 1}):
            self.assertEqual((await self.client.put(url, json={**saved, **fields})).status_code, 422)
        enabled = await self.client.put(url, json={**saved, "include_read": True})
        self.assertTrue(enabled.json()["include_read"])
        self.assertTrue((await self.client.put(url, json=saved)).json()["include_read"])
        old = await self.client.put(url, json={**saved, "new_only": False})
        self.assertFalse(old.json()["include_read"])
        self.assertEqual((await self.client.put(url, json={**saved, "include_read": True})).status_code, 422)

    async def test_saved_connection_probe_and_account_edits_update_alerts(self) -> None:
        aid = await self.add_account()
        alerts = self.app.state.worker.health
        alerts.record(aid, "auth")
        alerts.record(aid, "smtp_auth")
        probe = f"/api/accounts/test?account_id={aid}"
        with patch.object(imap_client, "test_connection"), patch.object(smtp_client, "test_connection"):
            await self.client.post(probe, json={**ACCOUNT, "smtp_host": "other.example.org"})
            self.assertEqual(len(alerts.snapshot()["active"]), 2)
            await self.client.post(probe, json={**ACCOUNT, "password": ""})
            self.assertEqual(alerts.snapshot()["active"], [])
            alerts.record(aid, "send")
            await self.client.post(probe, json={**ACCOUNT, "password": ""})
            self.assertEqual(alerts.snapshot()["active"][0]["event"], "send")
        await self.client.put(f"/api/accounts/{aid}", json={**ACCOUNT, "email": "new@example.org"})
        self.assertEqual(alerts.snapshot(), {"active": [], "recovered": []})
        alerts.record(aid, "auth")
        await self.client.delete(f"/api/accounts/{aid}")
        self.assertEqual(alerts.snapshot(), {"active": [], "recovered": []})

    async def test_rule_crud_and_read_only_simulation_with_live_settings(self) -> None:
        aid = await self.add_account()
        rule = {**RULE, "account_id": aid}
        for invalid in ({"subject_regex": "["}, {"time_start": "25:00"}, {"forward_to": "bad"}):
            response = await self.client.post("/api/rules", json={**rule, **invalid})
            self.assertEqual(response.status_code, 422)
        created = await self.client.post("/api/rules", json=rule)
        self.assertEqual(created.status_code, 201)
        url = f"/api/rules/{created.json()['id']}"
        self.assertEqual((await self.client.get("/api/rules")).json(), [created.json()])
        self.assertEqual((await self.client.get(url)).json(), created.json())
        self.assertFalse((await self.client.patch(url, json={"enabled": False})).json()["enabled"])
        simulate = "/api/rules/simulate"
        msg = {**MAIL, "account_id": aid}
        self.assertIsNone((await self.client.post(simulate, json=msg)).json()["rule"])
        self.assertTrue((await self.client.put(url, json=rule)).json()["enabled"])
        with patch.object(smtp_client, "send_reply") as reply, patch.object(smtp_client, "send_forward") as forward:
            preview = (await self.client.post(simulate, json=msg)).json()
            self.assertEqual(preview["rule"], RULE["name"])
            self.assertEqual(preview["reply"], "李明，已收到《产品报价》")
            self.assertEqual(preview["forward"], RULE["forward_to"])
            self.assertEqual([o["action"] for o in preview["outcomes"]], ["dry_run", "dry_run"])
            headers = {"Auto-Submitted": "auto-replied", "auto-submitted": "no"}
            blocked = (await self.client.post(simulate, json={**msg, "headers": headers})).json()
            self.assertIn("Auto-Submitted", blocked["blocked"])
            self.assertEqual(blocked["outcomes"][0]["action"], "skipped")
            chain = {"X-Forwarded-For": RULE["forward_to"]}
            guarded = (await self.client.post(simulate, json={**msg, "headers": chain})).json()
            self.assertEqual(guarded["reply"], preview["reply"])
            self.assertEqual(guarded["forward"], "")
            reply.assert_not_called()
            forward.assert_not_called()
        self.assertEqual((await self.client.get("/api/logs")).json(), [])
        self.assertEqual((await self.client.delete(url)).status_code, 204)
        self.assertEqual((await self.client.get(url)).status_code, 404)

    async def test_default_cooldown_override_survives_restart_and_resets_to_environment(self) -> None:
        url = "/api/settings/cooldown"
        settings = (await self.client.get("/api/overview")).json()
        self.assertEqual(settings["env_cooldown_minutes"], 1440)
        self.assertEqual(settings["cooldown_minutes"], 1440)
        self.assertIsNone(settings["cooldown_override_minutes"])
        for minutes in (525600, 1, 15):
            result = await self.client.put(url, json={"cooldown_minutes": minutes})
            self.assertEqual(result.status_code, 200)
            settings = (await self.client.get("/api/overview")).json()
            self.assertEqual(settings["cooldown_minutes"], minutes)
            self.assertEqual(settings["cooldown_override_minutes"], minutes)

        restarted = create_app(replace(self.cfg, cooldown_hours=3))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=restarted), base_url=ORIGIN) as client:
            settings = (await client.get("/api/overview")).json()
            self.assertEqual(settings["env_cooldown_minutes"], 180)
            self.assertEqual(settings["cooldown_minutes"], 15)
            self.assertEqual((await client.put(url, json={"cooldown_minutes": None})).status_code, 200)
            settings = (await client.get("/api/overview")).json()
            self.assertIsNone(settings["cooldown_override_minutes"])
            self.assertEqual(settings["cooldown_minutes"], 180)

    async def test_custom_rule_cooldown_round_trip_and_validation(self) -> None:
        url = "/api/settings/cooldown"
        self.assertEqual((await self.client.put(url, json={})).status_code, 422)
        for minutes in (0, -1, 525601, 1.5, True, "10"):
            with self.subTest(minutes=minutes):
                invalid = {"cooldown_minutes": minutes}
                self.assertEqual((await self.client.put(url, json=invalid)).status_code, 422)
                self.assertEqual((await self.client.post("/api/rules", json={**RULE, **invalid})).status_code, 422)
        created = (await self.client.post("/api/rules", json=RULE)).json()
        self.assertIsNone(created["cooldown_minutes"])
        path = f"/api/rules/{created['id']}"
        for minutes in (1, 525600, None):
            result = await self.client.put(path, json={**RULE, "cooldown_minutes": minutes})
            self.assertEqual(result.status_code, 200)
            self.assertEqual((await self.client.get(path)).json()["cooldown_minutes"], minutes)
            summary = (await self.client.get("/api/rules?summary=true")).json()
            self.assertEqual(summary[0]["cooldown_minutes"], minutes)

    async def test_log_filters_overview_and_worker_commands(self) -> None:
        aid = await self.add_account()
        noon = datetime(2026, 5, 19, 12, tzinfo=self.cfg.timezone)
        self.enterContext(patch("api.routes.datetime")).now.return_value = noon
        for action in ("dry_run", "skipped", "replied", "forwarded", "failed"):
            self.store.add_log(
                aid, ACCOUNT["email"], MAIL["sender_email"], MAIL["subject"],
                RULE["name"], action, "测试", noon.timestamp(),
            )
        data = (await self.client.get("/api/overview")).json()
        self.assertEqual((data["replied"], data["forwarded"]), (1, 1))
        self.assertEqual(data["hourly"]["replied"][12], 1)
        self.assertTrue(data["presets"])
        query = {"action": "skipped", "account_id": aid, "search": "报价"}
        logs = (await self.client.get("/api/logs", params=query)).json()
        self.assertEqual([row["action"] for row in logs], ["skipped"])
        self.assertEqual((await self.client.get("/api/logs?limit=0")).status_code, 422)
        for cmd in ("pause", "resume"):
            await self.client.post(f"/api/worker/{cmd}")
            self.assertEqual((await self.client.get("/api/overview")).json()["paused"], cmd == "pause")
        self.assertEqual((await self.client.post("/api/worker/scan")).status_code, 200)
        self.assertEqual((await self.client.post("/api/worker/scan")).status_code, 409)

    async def test_host_origin_and_bearer_authentication(self) -> None:
        self.assertEqual((await self.client.get("/")).status_code, 200)
        self.assertEqual((await self.client.get("http://other.example.org/api/accounts")).status_code, 403)
        for headers in ({"Origin": "https://other.example.org"}, {"Sec-Fetch-Site": "cross-site"}):
            response = await self.client.post("/api/accounts", headers=headers, json=ACCOUNT)
            self.assertEqual(response.status_code, 403)
        self.assertEqual(self.store.accounts(), [])
        remote = replace(self.cfg, host="0.0.0.0")
        with self.assertRaises(RuntimeError):
            create_app(remote)
        token = "test-only-token"
        app = create_app(replace(remote, admin_token=token))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN) as client:
            for value in ("", "Bearer incorrect"):
                unauth = await client.get("/api/overview", headers={"Authorization": value})
                self.assertEqual(unauth.status_code, 401)
            ok = await client.get("/api/overview", headers={"Authorization": f"Bearer {token}"})
            self.assertEqual(ok.status_code, 200)
            self.assertNotIn(token, ok.text)
            self.assertNotIn(self.cfg.master_key, ok.text)

    def test_local_key_generation_and_reuse(self) -> None:
        local = replace(self.cfg, master_key="")
        with self.assertLogs(level="WARNING"):
            vault = create_app(local).state.worker.vault
        self.assertTrue((self.folder / "master.key").exists())
        encrypted = vault.encrypt(ACCOUNT["password"])
        self.assertEqual(create_app(local).state.worker.vault.decrypt(encrypted), ACCOUNT["password"])

    def test_env_settings_and_limits(self) -> None:
        with patch("config.load_dotenv"), patch.dict(os.environ, {}, clear=True):
            defaults = Settings.load()
            self.assertEqual((defaults.host, defaults.port, defaults.poll_interval), ("127.0.0.1", 8080, 30))
            self.assertTrue(defaults.dry_run)
            os.environ.update(DRY_RUN="false", POLL_INTERVAL="90", SENDER_WHITELIST=" A@example.org, ")
            configured = Settings.load()
            self.assertFalse(configured.dry_run)
            self.assertEqual(configured.poll_interval, 90)
            self.assertEqual(configured.whitelist, ("a@example.org",))
            for field, value in (("MAX_PER_MINUTE", "0"), ("DRY_RUN", "invalid"), ("PORT", "65536")):
                with patch.dict(os.environ, {field: value}), self.assertRaises(ValueError):
                    Settings.load()
