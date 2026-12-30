"""Backup API integration tests with isolated stores and no lifespan or network."""
import asyncio
import json
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from cryptography.fernet import Fernet

from api import backups
from config import Settings
from engine.worker import Worker
from main import create_app
from tests.test_rich_text import _SRC

EXPORT = "/api/settings/backup/export"
IMPORT = "/api/settings/backup/import"
PHRASE = "本地测试 Backup 2026 🔒"
ACCOUNT = {
    "email": "support@example.org", "password": "mock-app-password",
    "imap_host": "imap.example.org", "imap_port": 143, "imap_security": "starttls",
    "smtp_host": "smtp.example.org", "smtp_port": 587, "smtp_security": "starttls",
    "new_only": False, "enabled": True,
}
RULE = {
    "name": "询价", "priority": 42, "subject_regex": "报价|price", "reply_enabled": True,
    "reply_format": "html", "reply_subject": "答复 · {{subject}}",
    "reply_template": '<p>收到 {{sender_name}}</p><hr>' + f'<img src="{_SRC}" alt="logo">',
    "forward_enabled": True, "forward_to": "sales@example.org", "include_attachments": True,
    "cooldown_minutes": 17, "dry_run": False,
}
TEMPLATE = {
    "name": "Support 回执", "reply_subject": RULE["reply_subject"], "reply_format": "html",
    "reply_template": RULE["reply_template"],
}
SENDERS = [
    {"kind": "block", "pattern": "@blocked.example.org"},
    {"kind": "allow", "pattern": "noreply@example.net"},
]
SCHEDULE = {
    "date_start": "2026-12-21", "date_end": "2027-01-04", "weekdays": [1, 5, 7],
    "time_start": "21:00", "time_end": "06:00",
}


class BackupTests(unittest.IsolatedAsyncioTestCase):
    def instance(self, **settings) -> tuple[httpx.AsyncClient, Worker]:
        folder = Path(self.enterContext(TemporaryDirectory()))
        app = create_app(Settings(
            data_dir=folder, master_key=Fernet.generate_key().decode(), desktop=True,
            dry_run=False, **settings,
        ))
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1")
        self.addAsyncCleanup(client.aclose)
        return client, app.state.worker

    def setUp(self) -> None:
        self.source, self.original = self.instance(cooldown_hours=3, whitelist=("source-env@example.net",))
        self.target, self.restored = self.instance(whitelist=("target-env@example.net",))

    async def populate(self) -> None:
        account = await self.source.post("/api/accounts", json=ACCOUNT)
        self.assertEqual(account.status_code, 201)
        aid = account.json()["id"]
        self.original.store.set_status(aid, "error", "local detail")
        self.original.store.add_log(aid, ACCOUNT["email"], "", "local subject", "", "failed", "local log", 1)
        for rule in ({**RULE, "account_id": aid}, {**RULE, "name": "共享", "enabled": False}):
            response = await self.source.post("/api/rules", json=rule)
            self.assertEqual(response.status_code, 201)

    async def export(self) -> str:
        response = await self.source.post(EXPORT, json={"passphrase": PHRASE})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/octet-stream")
        self.assertIn("attachment", response.headers["content-disposition"])
        self.assertEqual(response.headers["cache-control"], "no-store")
        return response.content.decode("ascii")

    async def restore(self, file: str, phrase: str = PHRASE) -> httpx.Response:
        return await self.target.post(IMPORT, json={"passphrase": phrase, "backup": file})

    async def test_complete_v110_payload_keeps_scope_without_new_restrictions(self) -> None:
        # Freeze the complete v1.1.0 snapshot shape independently of the current exporter.
        rule = {
            **RULE, "account_id": 73, "sender_contains": "", "sender_regex": "",
            "subject_contains": "", "body_contains": "", "time_start": "19:00", "time_end": "08:00",
            "include_body": True, "enabled": True,
        }
        payload = {"accounts": [{**ACCOUNT, "id": 73}], "rules": [rule], "cooldown_minutes": 75}
        file = await asyncio.to_thread(backups._seal, json.dumps(payload, ensure_ascii=False).encode(), PHRASE)
        response = await self.restore(file.decode("ascii"))
        self.assertEqual(response.json(), {"accounts": 1, "rules": 1})
        store = self.restored.store
        account, = store.accounts()
        saved, = store.rules()
        self.assertEqual(saved, {
            **rule, "id": saved["id"], "account_id": account["id"], "dry_run": True,
            "date_start": "", "date_end": "", "weekdays": [],
        })
        self.assertNotEqual(account["id"], 73)
        self.assertFalse(account["enabled"])
        self.assertTrue(account["new_only"])
        self.assertEqual(store.default_cooldown_minutes(), 75)
        self.assertEqual((await self.target.get("/api/templates")).json(), [])
        self.assertEqual((await self.target.get("/api/senders")).json()["entries"], [])

    async def test_v120_portable_settings_exclude_environment_and_delivery_state(self) -> None:
        account = (await self.source.post("/api/accounts", json=ACCOUNT)).json()
        aid = account["id"]
        rule = {**RULE, **SCHEDULE, "account_id": aid}
        self.assertEqual((await self.source.post("/api/rules", json=rule)).status_code, 201)
        self.assertEqual((await self.source.post("/api/templates", json=TEMPLATE)).status_code, 201)
        for entry in SENDERS:
            self.assertEqual((await self.source.post("/api/senders", json=entry)).status_code, 201)

        store = self.original.store
        self.assertTrue(store.claim(aid, "source-uidvalidity", 42))
        now = time.time()
        for sender in ("active@example.net", "cleared@example.net"):
            self.assertEqual(store.check_limits(aid, sender, "replied", now, 3600, 5, 50, reserve=True), "")
        clear = {"account_id": aid, "sender": "cleared@example.net", "last_reply_at": now}
        self.assertEqual((await self.source.post("/api/cooldowns/clear", json=clear)).status_code, 204)
        self.assertEqual((await self.source.get("/api/cooldowns")).json()["total"], 1)

        archive = await self.export()
        payload = await asyncio.to_thread(backups._open, archive, PHRASE)
        for local in (b"source-env@", b"active@", b"cleared@", b"source-uidvalidity", b"last_reply_at"):
            self.assertNotIn(local, payload)
        data = json.loads(payload)
        self.assertEqual(set(data), {"accounts", "rules", "templates", "senders", "cooldown_minutes"})
        self.assertEqual(data["templates"], [TEMPLATE])
        self.assertEqual(data["senders"], SENDERS)
        self.assertEqual(data["rules"][0]["weekdays"], SCHEDULE["weekdays"])

        response = await self.restore(archive)
        self.assertEqual(response.json(), {"accounts": 1, "rules": 1, "templates": 1, "senders": 2})
        restored, = self.restored.store.rules()
        for key, value in SCHEDULE.items():
            self.assertEqual(restored[key], value)
        self.assertTrue(restored["dry_run"])
        template, = (await self.target.get("/api/templates")).json()
        self.assertEqual(template, {**TEMPLATE, "id": template["id"]})
        senders = (await self.target.get("/api/senders")).json()
        self.assertEqual(senders["environment"], ["target-env@example.net"])
        self.assertCountEqual([(s["kind"], s["pattern"]) for s in senders["entries"]],
                              [(s["kind"], s["pattern"]) for s in SENDERS])
        with self.restored.store._connect() as db:
            for table in ("reply_cooldowns", "send_reservations", "processed_messages"):
                self.assertEqual(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)

    async def test_include_read_survives_restore_without_importing_an_old_starting_point(self) -> None:
        saved = await self.source.post("/api/accounts", json={**ACCOUNT, "new_only": True, "include_read": True})
        self.assertEqual(saved.status_code, 201)
        self.original.store.begin_scan(saved.json()["id"], 0, "15", [99], 100)
        archive = await self.export()
        self.assertEqual((await self.restore(archive)).status_code, 200)
        restored, = self.restored.store.accounts()
        self.assertTrue(restored["include_read"])
        self.assertFalse(restored["enabled"])
        self.assertIsNone(restored["baseline_uidnext"])
        old = json.loads(await asyncio.to_thread(backups._open, archive, PHRASE))
        del old["accounts"][0]["include_read"]
        self.assertFalse(backups._validate(old).accounts[0].include_read)

    async def test_template_or_sender_alone_prevents_restore_and_late_failure_rolls_back(self) -> None:
        await self.populate()
        await self.source.post("/api/templates", json=TEMPLATE)
        await self.source.post("/api/senders", json=SENDERS[0])
        archive = await self.export()
        store = self.restored.store
        store.set_default_cooldown_minutes(45)
        for path, payload in (("/api/templates", {**TEMPLATE, "name": "local"}), ("/api/senders", SENDERS[1])):
            existing = (await self.target.post(path, json=payload)).json()
            before = (await self.target.get(path)).json()
            self.assertEqual((await self.restore(archive)).status_code, 409)
            self.assertEqual((await self.target.get(path)).json(), before)
            self.assertFalse(store.accounts())
            self.assertFalse(store.rules())
            self.assertEqual((await self.target.delete(f"{path}/{existing['id']}")).status_code, 204)

        with store._connect() as db:
            db.execute("CREATE TRIGGER reject_sender BEFORE INSERT ON senders BEGIN SELECT RAISE(ABORT, 'test'); END")
        self.assertEqual((await self.restore(archive)).status_code, 500)
        self.assertFalse(store.accounts())
        self.assertFalse(store.rules())
        self.assertEqual((await self.target.get("/api/templates")).json(), [])
        self.assertEqual((await self.target.get("/api/senders")).json()["entries"], [])
        self.assertEqual(store.default_cooldown_minutes(), 45)

    async def test_incomplete_or_ambiguous_v120_configuration_rejected_atomically(self) -> None:
        await self.populate()
        data = json.loads(await asyncio.to_thread(backups._open, await self.export(), PHRASE))
        rule = {**data["rules"][0], **SCHEDULE}
        data.update(rules=[rule], templates=[TEMPLATE], senders=SENDERS)
        for invalid in [
            {k: v for k, v in data.items() if k != "senders"},
            {k: v for k, v in data.items() if k != "templates"},
            {k: v for k, v in data.items() if k not in {"templates", "senders"}},
            *({**data, "rules": [{k: v for k, v in rule.items() if k != missing}]}
              for missing in ("date_start", "date_end", "weekdays")),
            {**data, "rules": [{**rule, "weekdays": [True, 5]}]},
            {**data, "rules": [{**rule, "date_end": "2026-12-20"}]},
            {**data, "templates": [{k: v for k, v in TEMPLATE.items() if k != "reply_format"}]},
            {**data, "templates": [TEMPLATE, {**TEMPLATE, "name": TEMPLATE["name"].upper()}]},
            {**data, "senders": [{"pattern": "@example.org"}]},
            {**data, "senders": [*SENDERS, {"kind": "allow", "pattern": SENDERS[0]["pattern"].upper()}]},
            {**data, "environment": ["source-env@example.net"]},
            {**data, "reply_cooldowns": []},
        ]:
            with patch.object(backups, "_open", return_value=json.dumps(invalid).encode()):
                response = await self.restore("test")
            self.assertEqual(response.status_code, 422)
            self.assertNotIn(ACCOUNT["password"], response.text)
            self.assertNotIn(SENDERS[0]["pattern"], response.text)
        self.assertFalse(self.restored.store.accounts())
        self.assertFalse(self.restored.store.rules())
        self.assertIsNone(self.restored.store.default_cooldown_minutes())
        self.assertEqual((await self.target.get("/api/templates")).json(), [])
        self.assertEqual((await self.target.get("/api/senders")).json()["entries"], [])

    async def test_cross_key_restore_remaps_scope_and_enforces_safe_defaults(self) -> None:
        await self.populate()
        self.original.store.set_default_cooldown_minutes(97)
        archive = await self.export()
        self.assertNotEqual(archive, await self.export())
        original = self.original.store.accounts()[0]
        for secret in (ACCOUNT["password"], ACCOUNT["email"], original["password_encrypted"], _SRC):
            self.assertNotIn(secret, archive)
        payload = (await asyncio.to_thread(backups._open, archive, PHRASE)).decode("utf-8")
        for private in ("local subject", "local log", "local detail", self.original.settings.master_key,
                        "password_encrypted", "baseline_uidnext", "scan_generation"):
            self.assertNotIn(private, payload)

        # A fresh configuration can still have nonzero SQLite sequences.
        removed = await self.target.post("/api/accounts", json=ACCOUNT)
        self.restored.store.delete_account(removed.json()["id"])
        response = await self.restore(archive)
        self.assertEqual(response.json(), {"accounts": 1, "rules": 2})
        store = self.restored.store
        account, = store.accounts()
        self.assertNotEqual(account["id"], original["id"])
        self.assertFalse(account["enabled"])
        self.assertTrue(account["new_only"])
        self.assertIsNone(account["baseline_uidnext"])
        self.assertEqual(account["status"], "unknown")
        for field in ("email", "imap_host", "imap_port", "imap_security", "smtp_host", "smtp_port", "smtp_security"):
            self.assertEqual(account[field], ACCOUNT[field])
        self.assertEqual(self.restored.vault.decrypt(account["password_encrypted"]), ACCOUNT["password"])
        self.assertNotEqual(account["password_encrypted"], original["password_encrypted"])
        self.assertNotIn(ACCOUNT["password"].encode(), store.path.read_bytes())
        self.assertNotIn("password", (await self.target.get("/api/accounts")).text)
        self.assertEqual(store.default_cooldown_minutes(), 97)
        self.assertEqual(store.logs(), [])
        scoped, shared = store.rules()
        self.assertEqual(scoped["account_id"], account["id"])
        self.assertIsNone(shared["account_id"])
        self.assertFalse(shared["enabled"])
        self.assertTrue(scoped["dry_run"] and shared["dry_run"])
        for key, value in RULE.items():
            if key != "dry_run":
                self.assertEqual(scoped[key], value)

    async def test_wrong_key_tampering_and_strict_file_format(self) -> None:
        archive = await self.export()
        index = len(archive) // 2
        modified = archive[:index] + ("B" if archive[index] == "A" else "A") + archive[index + 1:]
        for file, phrase in [
            (archive, "wrong test phrase"), (modified, PHRASE),
            (archive.replace("MailRelay:1:", "MailRelay:2:"), PHRASE),
            (archive[:-1], PHRASE), (archive + "\n", PHRASE), ("非备份", PHRASE),
        ]:
            response = await self.restore(file, phrase)
            self.assertEqual(response.status_code, 422)
            self.assertNotIn(phrase, response.text)
            self.assertNotIn(file, response.text)
        self.assertIsNone(self.restored.store.default_cooldown_minutes())
        self.assertEqual((await self.restore(archive)).status_code, 200)
        self.assertEqual(self.restored.store.default_cooldown_minutes(), 180)

    async def test_authenticated_but_invalid_records_are_rejected_without_leaks(self) -> None:
        await self.populate()
        data = json.loads(await asyncio.to_thread(backups._open, await self.export(), PHRASE))
        account, = data["accounts"]
        rule = data["rules"][0]
        for invalid in [
            {**data, "admin_token": "forbidden"},
            {**data, "accounts": [account, account]},
            {**data, "accounts": [{**account, "password": ""}]},
            {**data, "accounts": [{**account, "imap_port": "993"}]},
            {**data, "accounts": [{**account, "baseline_uidnext": 1}]},
            {**data, "rules": [{**rule, "account_id": 999}]},
            {**data, "rules": [{k: v for k, v in rule.items() if k != "account_id"}]},
            {**data, "rules": [{**rule, "reply_template": "<script>bad()</script>"}]},
            {**data, "rules": [{**rule, "subject_regex": "["}]},
            {**data, "cooldown_minutes": 0},
        ]:
            # Skip key derivation here to isolate post-authentication validation.
            with patch.object(backups, "_open", return_value=json.dumps(invalid).encode()):
                response = await self.restore("test")
            self.assertEqual(response.status_code, 422)
            self.assertNotIn(ACCOUNT["password"], response.text)
            self.assertNotIn(ACCOUNT["email"], response.text)
        self.assertFalse(self.restored.store.accounts())
        self.assertFalse(self.restored.store.rules())

    async def test_rejects_nonempty_destination_and_rolls_back_partial_writes(self) -> None:
        await self.populate()
        archive = await self.export()
        store = self.restored.store
        store.set_default_cooldown_minutes(7)
        added = await self.target.post("/api/accounts", json=ACCOUNT)
        self.assertEqual((await self.restore(archive)).status_code, 409)
        store.delete_account(added.json()["id"])
        added = await self.target.post("/api/rules", json=RULE)
        self.assertEqual((await self.restore(archive)).status_code, 409)
        store.delete_rule(added.json()["id"])
        # Simulate a late database failure after the account insert.
        with store._connect() as db:
            db.execute("CREATE TRIGGER reject_backup BEFORE INSERT ON rules BEGIN SELECT RAISE(ABORT, 'test'); END")
        self.assertEqual((await self.restore(archive)).status_code, 500)
        self.assertFalse(store.accounts())
        self.assertFalse(store.rules())
        self.assertEqual(store.default_cooldown_minutes(), 7)

    async def test_concurrent_restores_do_not_merge_and_failed_exports_do_not_disclose_secrets(self) -> None:
        await self.populate()
        archive = await self.export()
        responses = await asyncio.gather(self.restore(archive), self.restore(archive))
        self.assertEqual(sorted(r.status_code for r in responses), [200, 409])
        self.assertEqual(len(self.restored.store.accounts()), 1)
        self.assertEqual(len(self.restored.store.rules()), 2)
        with patch.object(self.original.vault, "decrypt", side_effect=RuntimeError(ACCOUNT["password"])):
            response = await self.source.post(EXPORT, json={"passphrase": PHRASE})
            self.assertEqual(response.status_code, 500)
            self.assertNotIn(ACCOUNT["password"], response.text)
        with patch.object(backups.backup, "MAX_RECORDS", 1):
            self.assertEqual((await self.source.post(EXPORT, json={"passphrase": PHRASE})).status_code, 413)
            self.assertEqual((await self.restore(archive)).status_code, 413)

    async def test_access_controls_passphrases_and_limits(self) -> None:
        private, _ = self.instance(admin_token="mock-token")
        for endpoint in (EXPORT, IMPORT):
            self.assertEqual((await private.post(endpoint, json={})).status_code, 401)
            for headers in ({"Origin": "https://other.example.org"}, {"Sec-Fetch-Site": "cross-site"}):
                self.assertEqual((await self.source.post(endpoint, headers=headers, json={})).status_code, 403)
            self.assertEqual((await self.source.post(endpoint, data={"passphrase": PHRASE})).status_code, 415)
        for value in ("        short", "a" * 257, PHRASE + "\n", PHRASE + "\0", None):
            self.assertEqual((await self.source.post(EXPORT, json={"passphrase": value})).status_code, 422)
        for raw in (b'{"passphrase": "abc", "passphrase": "xyz"}', b'{', b'{"extra": 1}',
                    b'{"passphrase": "mock-test-phrase-\\ud800"}'):
            response = await self.source.post(EXPORT, content=raw, headers={"Content-Type": "application/json"})
            self.assertEqual(response.status_code, 422)
        with patch.object(backups, "MAX_FILE", 64):
            self.assertEqual((await self.restore("x" * 65)).status_code, 413)
            self.assertEqual((await self.restore("x" * 9000)).status_code, 413)
            self.assertEqual((await self.source.post(EXPORT, json={"passphrase": PHRASE})).status_code, 413)
