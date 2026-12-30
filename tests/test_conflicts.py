"""Read-only rule diagnostics, including the same start-day convention as the worker."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from fastapi import FastAPI

from api.conflicts import routes
from engine.conflicts import conflicts
from storage import Store


def rule(ident: int, **fields) -> dict:
    return {"id": ident, "name": str(ident), "priority": 10, **fields}


class ConflictTests(unittest.TestCase):
    def test_priority_ties_dry_run_and_catch_all(self) -> None:
        draft = {"name": "New", "priority": 10, "subject_contains": "Quote"}
        rules = [rule(1, dry_run=True), rule(2, enabled=False), rule(3, priority=11, subject_contains="Quote #")]
        rows = conflicts(draft, rules)
        self.assertEqual([(row["id"], row["before"], row["full"]) for row in rows],
                         [(1, True, True), (3, False, True)])
        self.assertEqual(conflicts({**draft, "enabled": False}, rules), [])
        self.assertFalse(conflicts(rule(1), [rule(2)])[0]["before"])
        self.assertFalse(conflicts(rule(2, priority=1), [rule(1)])[0]["before"])

    def test_account_scope_name_and_keyword_alternatives(self) -> None:
        draft = rule(4, body_contains="Quick QuoTe\nETA", sender_contains="@test.org")
        earlier = rule(1, body_contains="quote\neta", sender_contains="TEST.ORG")
        self.assertTrue(conflicts(draft, [earlier])[0]["full"])
        for change in ({"body_contains": "quote"}, {"account_id": 1}, {"subject_regex": "abc"}):
            self.assertFalse(conflicts(draft, [{**earlier, **change}])[0]["full"])
        self.assertEqual(conflicts({**draft, "account_id": 2}, [rule(1, account_id=1)]), [])
        self.assertEqual(conflicts(draft, [rule(1, sender_contains="@other.org")]), [])
        self.assertEqual(conflicts(draft, [rule(1, body_contains="else")]), [])
        self.assertEqual(conflicts(draft, [draft]), [])

    def test_overnight_windows_account_for_start_day_and_end_exclusion(self) -> None:
        friday = rule(1, time_start="18:00", time_end="09:00", weekdays=[5],
                      date_start="2028-01-07", date_end="2028-01-07")
        saturday = rule(2, time_start="00:00", time_end="09:00", weekdays=[6],
                        date_start="2028-01-08", date_end="2028-01-08")
        self.assertTrue(conflicts(saturday, [friday])[0]["full"])
        self.assertFalse(conflicts({**saturday, "time_end": "10:00"}, [friday])[0]["full"])
        for change in ({"weekdays": [5]}, {"time_start": "09:00", "time_end": "12:00"},
                       {"date_start": "2028-01-15", "date_end": "2028-01-15"}):
            self.assertEqual(conflicts({**saturday, **change}, [friday]), [])
        self.assertEqual(conflicts(saturday, [{**friday, "time_end": "00:00"}]), [])

    def test_boundary_dates_and_exact_regex(self) -> None:
        draft = rule(2, sender_regex="^a", date_start="9999-12-31", time_start="20:00", time_end="03:00")
        self.assertTrue(conflicts(draft, [rule(1, sender_regex="^a")])[0]["full"])
        self.assertEqual(conflicts(draft, [rule(1, sender_regex="^b")]), [])
        self.assertEqual(conflicts(draft, [rule(1, date_end="0001-01-01")]), [])


class ConflictApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_preflight_never_writes_and_can_preview_a_toggle(self) -> None:
        with TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "test.sqlite3")
            store.create_rule({"name": "Any", "priority": 1, "reply_enabled": True,
                               "reply_template": "secret body"})
            item = store.create_rule({"name": "Later", "enabled": False, "subject_contains": "Quote",
                                      "reply_enabled": True, "reply_template": "secret body"})
            before = store.rules()
            app = FastAPI()
            app.include_router(routes(store))
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test") as client:
                url = "/rules/conflicts"
                toggle = await client.post(url, params={"rule_id": item["id"]})
                self.assertEqual(toggle.status_code, 200)
                self.assertEqual(toggle.json()["conflicts"][0]["name"], "Any")
                self.assertNotIn("secret body", toggle.text)
                draft = {"name": "Quote", "priority": 0, "reply_enabled": True, "reply_template": "test"}
                create = await client.post(url, json=draft)
                self.assertFalse(create.json()["conflicts"][0]["before"])
                edit = await client.post(url, params={"rule_id": 1}, json=draft)
                self.assertEqual(edit.json()["conflicts"], [])
                self.assertEqual((await client.post(url)).status_code, 422)
                self.assertEqual((await client.post(url, json={**draft, "priority": -1})).status_code, 422)
            self.assertEqual(store.rules(), before)
