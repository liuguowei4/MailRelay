import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from storage import Conflict, NotFound, Store

ACCOUNT = {
    "email": "admin@example.org", "password_encrypted": "ciphertext",
    "imap_host": "imap.example.org", "imap_port": 993, "imap_security": "ssl",
    "smtp_host": "smtp.example.org", "smtp_port": 587, "smtp_security": "starttls",
    "enabled": True,
}


class StorageTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "data" / "mail.sqlite"
        self.store = Store(self.path)
        self.aid = self.store.create_account(ACCOUNT)["id"]

    def test_account_constraints_and_edits(self) -> None:
        with self.assertRaises(Conflict):
            self.store.create_account({**ACCOUNT, "email": ACCOUNT["email"].upper()})
        with self.assertRaises(ValueError):
            self.store.update_account(self.aid, {"password": "never-store-this"})
        with self.assertRaises(Conflict):
            self.store.update_account(self.aid, {"smtp_security": "plaintext"})
        self.store.set_status(self.aid, "ok", "已连接")
        saved = self.store.update_account(self.aid, {"enabled": False})
        self.assertIs(saved["enabled"], False)
        self.assertEqual(saved["status"], "ok")
        self.assertGreater(saved["last_checked_at"], 0)
        self.assertEqual(saved["password_encrypted"], "ciphertext")
        changed = self.store.update_account(self.aid, {"smtp_port": 2525})
        self.assertEqual(changed["status"], "unknown")
        self.assertIsNone(changed["last_checked_at"])
        self.assertEqual(Store(self.path).accounts(), [changed])
        with self.assertRaises(NotFound):
            self.store.update_account(self.aid + 1, {"enabled": True})

    def test_rule_ordering_and_scope(self) -> None:
        first = self.store.create_rule({"name": "all"})
        second = self.store.create_rule({"name": "scoped", "account_id": self.aid, "priority": 1})
        third = self.store.create_rule({"name": "same priority"})
        self.assertEqual(self.store.rules(), [second, first, third])
        self.assertIs(first["dry_run"], True)
        self.store.update_rule(first["id"], {"enabled": False})
        self.assertIs(self.store.rule(first["id"])["enabled"], False)
        self.store.delete_rule(third["id"])
        self.store.delete_account(self.aid)
        self.assertEqual([item["name"] for item in self.store.rules()], ["all"])
        with self.assertRaises(NotFound):
            self.store.account(self.aid)
        with self.assertRaises(NotFound):
            self.store.rule(second["id"])
        with self.assertRaises(Conflict):
            self.store.update_rule(first["id"], {"account_id": self.aid})

    def test_legacy_accounts_keep_history_and_deduplication(self) -> None:
        legacy = self.path.with_name("legacy-accounts.sqlite")
        with closing(sqlite3.connect(legacy)) as db, db:
            db.executescript("""
                CREATE TABLE accounts(
                    id INTEGER PRIMARY KEY, email TEXT, password_encrypted TEXT, imap_host TEXT,
                    imap_port INTEGER, imap_security TEXT, smtp_host TEXT, smtp_port INTEGER,
                    smtp_security TEXT, enabled INTEGER, status TEXT, detail TEXT, last_checked_at REAL
                );
                INSERT INTO accounts VALUES (
                    7, 'team@example.org', 'encrypted', 'imap.example.org', 993, 'ssl',
                    'smtp.example.org', 465, 'ssl', 1, 'ok', '', 123
                );
                CREATE TABLE processed_messages (
                    account_id INTEGER, uidvalidity TEXT, uid INTEGER,
                    PRIMARY KEY(account_id, uidvalidity, uid)
                );
                INSERT INTO processed_messages VALUES(7, '101', 11);
            """)
        store = Store(legacy)
        self.assertIs(store.account(7)["new_only"], False)
        self.assertIs(store.account(7)["include_read"], False)
        self.assertEqual(store.pending_summary(), (0, 1))
        self.assertEqual(store.begin_scan(7, 0, "101", [11, 12], None), [12])
        self.assertEqual(Store(legacy).pending_summary(), (1, 0))

    def test_competing_scans_cannot_move_a_boundary_or_claim_after_an_edit(self) -> None:
        account = self.store.update_account(self.aid, {"new_only": True})
        version = account["scan_generation"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(
                lambda uid: self.store.begin_scan(self.aid, version, "A", [20], uid),
                (10, 11),
            ))
        self.assertCountEqual(results, [None, [20]])
        generation = version + 1
        self.assertFalse(self.store.claim(self.aid, "A", 5, generation=generation))
        self.assertFalse(self.store.claim(self.aid, "B", 20, generation=generation))
        self.store.update_account(self.aid, {"enabled": False})
        self.store.update_account(self.aid, {"enabled": True})
        self.assertFalse(self.store.claim(self.aid, "A", 20, generation=generation))
        self.assertFalse(self.store.set_status(self.aid, "ok", "stale", generation=generation))
        self.assertEqual(self.store.already_seen(self.aid, "A", [5, 20]), set())

    def test_legacy_reply_migration_preserves_text_and_delivery_settings(self) -> None:
        legacy = self.path.with_name("legacy.sqlite")
        body = "旧模板 <b>原样显示</b>\n{{sender_name}}"
        with closing(sqlite3.connect(legacy)) as db, db:
            db.execute(
                "CREATE TABLE rules(id INTEGER PRIMARY KEY, name TEXT, reply_template TEXT, "
                "reply_enabled INTEGER, dry_run INTEGER, enabled INTEGER)"
            )
            db.execute("INSERT INTO rules VALUES (7, '测试', ?, 1, 0, 1)", (body,))
        store = Store(legacy)
        old = store.rule(7)
        self.assertEqual(old, {
            "id": 7, "name": "测试", "reply_template": body, "reply_enabled": True, "dry_run": False,
            "enabled": True, "reply_subject": "", "reply_format": "text", "cooldown_minutes": None,
            "date_start": "", "date_end": "", "weekdays": [],
        })
        edited = store.update_rule(7, {"reply_subject": "通知", "reply_format": "html", "cooldown_minutes": 90})
        self.assertEqual(Store(legacy).rule(7), edited)
        with self.assertRaises(Conflict):
            store.update_rule(7, {"reply_format": "invalid"})
        with self.assertRaises(Conflict):
            store.update_rule(7, {"cooldown_minutes": 0})

    def test_cooldown_overrides_persist_and_reset_independently(self) -> None:
        self.assertIsNone(self.store.default_cooldown_minutes())
        rule = self.store.create_rule({"name": "default"})
        self.assertIsNone(rule["cooldown_minutes"])
        self.store.set_default_cooldown_minutes(1)
        self.store.update_rule(rule["id"], {"cooldown_minutes": 525600})
        restarted = Store(self.path)
        self.assertEqual(restarted.default_cooldown_minutes(), 1)
        self.assertEqual(restarted.rules(summary=True)[0]["cooldown_minutes"], 525600)
        for invalid in (0, -1, 525601, 1.5):
            with self.subTest(invalid=invalid):
                with self.assertRaises(Conflict):
                    restarted.set_default_cooldown_minutes(invalid)
                with self.assertRaises(Conflict):
                    restarted.update_rule(rule["id"], {"cooldown_minutes": invalid})
        self.assertEqual(restarted.default_cooldown_minutes(), 1)
        self.assertEqual(restarted.rule(rule["id"])["cooldown_minutes"], 525600)
        restarted.set_default_cooldown_minutes(525600)
        restarted.update_rule(rule["id"], {"cooldown_minutes": None})
        self.assertIsNone(self.store.rule(rule["id"])["cooldown_minutes"])
        self.assertEqual(self.store.default_cooldown_minutes(), 525600)
        restarted.set_default_cooldown_minutes(None)
        self.assertIsNone(Store(self.path).default_cooldown_minutes())

    def test_cooldown_remaining_rounds_up_without_changing_last_reply(self) -> None:
        def check(now: float, minutes: int, reserve: bool = False) -> str:
            return self.store.check_limits(
                self.aid, "user@example.org", "replied", now, minutes * 60, 10, 20, reserve,
            )

        self.assertFalse(check(100, 185, reserve=True))
        self.store.set_default_cooldown_minutes(185)
        self.store = Store(self.path)
        self.assertIn("约剩 3 小时 5 分钟", check(100.5, 185))
        self.assertIn("约剩 3 小时", check(400, 185, reserve=True))
        self.assertIn("约剩 1 分钟", check(11199.99, 185))
        self.assertFalse(check(11200, 185))
        self.store.set_default_cooldown_minutes(None)
        self.assertIn("约剩 1 分钟", check(11200, 186))

    def test_rule_summary_omits_only_template_and_keeps_priority(self) -> None:
        plain = self.store.create_rule({"name": "默认"})
        rich = self.store.create_rule({
            "name": "通知", "priority": 1, "account_id": self.aid, "reply_enabled": True,
            "reply_subject": "回执 · {{subject}}", "reply_format": "html",
            "reply_template": "<b>{{sender_name}}</b>",
        })
        self.assertEqual((plain["reply_format"], plain["reply_subject"]), ("text", ""))
        self.assertEqual(self.store.rules(summary=True), [
            {k: v for k, v in row.items() if k != "reply_template"} for row in [rich, plain]
        ])
        self.assertEqual(Store(self.path).rules(), [rich, plain])
        with self.assertRaises(Conflict):
            self.store.update_rule(rich["id"], {"reply_format": "invalid"})

    def test_claims_survive_restart_and_isolate_mailboxes(self) -> None:
        self.assertTrue(self.store.claim(self.aid, "inbox", 1001))
        restarted = Store(self.path)
        self.assertFalse(restarted.claim(self.aid, "inbox", 1001))
        self.assertTrue(restarted.claim(self.aid, "different", 1001))
        other = restarted.create_account({**ACCOUNT, "email": "other@example.org"})["id"]
        self.assertTrue(restarted.claim(other, "inbox", 1001))
        self.assertTrue(restarted.claim(other, "inbox", 2))
        self.assertEqual(restarted.already_seen(self.aid, "inbox", list(range(1500))), {1001})
        self.assertEqual(restarted.already_seen(self.aid, "inbox", []), set())

    def test_reservations_and_claims_are_atomic(self) -> None:
        def reserve(idx: int) -> str:
            return self.store.check_limits(
                self.aid, f"{idx}@example.org", "forwarded", 5000, 86400, 2, 5, True,
            )

        with ThreadPoolExecutor(max_workers=6) as pool:
            claims = list(pool.map(lambda _: self.store.claim(self.aid, "inbox", 12), range(10)))
            results = list(pool.map(reserve, range(10)))
        self.assertEqual(sum(claims), 1)
        self.assertEqual(results.count(""), 2)

    def test_reply_cooldown_is_case_insensitive_and_per_account(self) -> None:
        check = self.store.check_limits
        other = self.store.create_account({**ACCOUNT, "email": "other@example.org"})["id"]
        sender = "Alice@example.org"
        self.assertFalse(check(self.aid, sender, "replied", 1, 86400, 10, 20, True))
        self.assertFalse(check(other, sender, "replied", 1, 86400, 10, 20, True))
        self.assertFalse(check(self.aid, sender, "forwarded", 2, 86400, 10, 20, True))
        self.assertIn("冷却", check(self.aid, sender.lower(), "replied", 86400, 86400, 10, 20, True))
        self.assertFalse(check(self.aid, sender, "replied", 86401, 86400, 10, 20, True))

    def test_shared_sliding_limits_and_read_only_projection(self) -> None:
        def check(action: str, now: float, reserve: bool = True, projected: int = 0) -> str:
            return self.store.check_limits(
                self.aid, "a@example.org", action, now, 86400, 1, 2, reserve, projected,
            )

        self.assertFalse(check("replied", 0, reserve=False))
        self.assertIn("分钟", check("forwarded", 0, reserve=False, projected=1))
        self.assertFalse(check("replied", 0))
        self.assertIn("分钟", check("forwarded", 59.99))
        self.assertFalse(check("forwarded", 60))
        self.assertIn("小时", check("forwarded", 3599.99, reserve=False))
        self.assertFalse(check("forwarded", 3600))

    def test_log_filters_and_counts_only_successes(self) -> None:
        for index, action in enumerate(["replied", "replied", "dry_run", "failed", "forwarded"]):
            self.store.add_log(self.aid, ACCOUNT["email"], "Sam", f"{index}%", "测试", action, "", index)
        self.assertEqual(self.store.counts(1), {"replied": 1, "forwarded": 1})
        self.assertEqual(self.store.counts(100), {"replied": 0, "forwarded": 0})
        page = self.store.logs(action="replied", account_id=self.aid, search="sam", limit=1, offset=1)
        self.assertEqual(page[0]["subject"], "0%")
        self.assertEqual(len(self.store.logs(search="1%")), 1)
        self.assertEqual(self.store.logs(search="' OR 1=1 --"), [])
        self.store.delete_account(self.aid)
        self.assertFalse(self.store.logs(account_id=self.aid))
        self.assertEqual(self.store.logs()[0]["account_email"], ACCOUNT["email"])
