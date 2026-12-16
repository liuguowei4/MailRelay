import unittest
from dataclasses import replace
from datetime import datetime
from unittest.mock import patch

from engine.loop_guard import block_reason, forward_block_reason
from engine.rule_engine import find_rule, render, validate_rule
from mailer import Mail

NOW = datetime(2026, 1, 2, 19, 30)
MAIL = Mail(
    sender_email="Amy@Example.org", sender_name="艾米", subject="RE: Ticket #24",
    body="Please follow up", received_at="2026-01-02T10:30:00+08:00",
)


class GuardTests(unittest.TestCase):
    def test_auto_headers_take_precedence_over_whitelist(self) -> None:
        for header, value in (
            ("Auto-Submitted", "auto-generated"),
            ("AUTO-SUBMITTED", "no, auto-replied"),
            ("auto-submitted", ""),
            ("X-Auto-Response-Suppress", ""),
            ("x-auto-response-suppress", "All"),
            ("Precedence", "normal, BULK"),
            ("Precedence", "junk"), ("Precedence", "list"), ("Precedence", "auto_reply"),
            ("Return-Path", "<>"),
        ):
            with self.subTest(header=header, value=value):
                mail = replace(MAIL, headers={header: value})
                self.assertTrue(block_reason(mail, [], [mail.sender_email]))
        regular = replace(MAIL, headers={"Auto-Submitted": " No ", "Precedence": "normal"})
        self.assertEqual("", block_reason(regular, [], []))

    def test_own_and_invalid_senders_always_blocked(self) -> None:
        self.assertTrue(block_reason(MAIL, ["amy@example.org"], [MAIL.sender_email]))
        for invalid in ("", "a@example.org, b@example.org", "a@example.org\nBcc: x@y"):
            self.assertTrue(block_reason(replace(MAIL, sender_email=invalid), [], [invalid]))

    def test_whitelist_exempts_only_exact_system_or_marketing_addresses(self) -> None:
        for local in ("noreply", "NO-REPLY", "no_reply+digest", "mailer-daemon", "Postmaster", "bounce"):
            mail = replace(MAIL, sender_email=f"{local}@example.org")
            with self.subTest(local=local):
                self.assertTrue(block_reason(mail, [], ["example.org"]))
                self.assertEqual("", block_reason(mail, [], [mail.sender_email.lower()]))
        for mail in (
            replace(MAIL, headers={"List-Unsubscribe": ""}),
            replace(MAIL, headers={"List-Id": "newsletter"}),
            replace(MAIL, subject="点击退订"), replace(MAIL, body="Unsubscribe here"),
        ):
            with self.subTest(mail=mail):
                self.assertTrue(block_reason(mail, [], []))
                self.assertEqual("", block_reason(mail, [], ["amy@example.org"]))

    def test_forward_loop_checks(self) -> None:
        own = "me@company.com"
        mail = replace(MAIL, recipients=("staff@company.com",))
        for dest in (own.upper(), "amy@example.org", "Staff@company.com", "invalid", "a@a.org,b@b.org"):
            with self.subTest(dest=dest):
                self.assertTrue(forward_block_reason(mail, own, dest))
        for key, value in (
            ("X-MailRelay-Chain", "a@example.org, bob@example.org"),
            ("X-Forwarded-For", "Bob@Example.org user@example.org"),
            ("Resent-To", '"Bob, Li" <bob@example.org>'),
            ("Delivered-To", "bob@example.org"),
            ("X-Original-To", "BOB@example.org"),
        ):
            with self.subTest(header=key):
                forwarded = replace(mail, headers={key: value})
                self.assertTrue(forward_block_reason(forwarded, own, "bob@example.org"))
                self.assertEqual("", forward_block_reason(forwarded, own, "ob@example.org"))
        returned = replace(mail, headers={"X-MailRelay-Chain": own.upper()})
        self.assertTrue(block_reason(returned, [own], [mail.sender_email]))


class RuleTests(unittest.TestCase):
    def test_priority_account_and_enabled(self) -> None:
        rules = [
            {"id": 4, "priority": 20},
            {"id": 3, "priority": 10, "account_id": 1},
            {"id": 1, "priority": 1, "enabled": False},
            {"id": 2, "priority": 10, "account_id": 1},
        ]
        self.assertEqual(rules[3], find_rule(rules, 1, MAIL, NOW))
        self.assertEqual(rules[0], find_rule(rules, 2, MAIL, NOW))
        self.assertEqual(rules[0], find_rule(rules, None, MAIL, NOW))

    def test_every_field_required_and_any_body_keyword(self) -> None:
        rule = {
            "sender_contains": "AMY@", "sender_regex": r"@example\.org$",
            "subject_contains": "ticket", "subject_regex": r"#\d+$",
            "body_contains": " \nurgent\nFOLLOW UP\n",
        }
        validate_rule(rule)
        self.assertEqual(rule, find_rule([rule], 1, MAIL, NOW))
        for field in rule:
            with self.subTest(field=field):
                self.assertIsNone(find_rule([{**rule, field: "no-match"}], 1, MAIL, NOW))

    def test_half_open_local_windows(self) -> None:
        for start, end, hours in (
            ("09:00", "18:00", [9, 17]),
            ("18:00", "09:00", [0, 8, 18, 23]),
        ):
            rule = {"time_start": start, "time_end": end}
            validate_rule(rule)
            for hour in [0, 8, 9, 17, 18, 23]:
                with self.subTest(start=start, hour=hour):
                    now = NOW.replace(hour=hour, minute=0)
                    self.assertEqual(hour in hours, find_rule([rule], 1, MAIL, now) is not None)

    def test_invalid_rules(self) -> None:
        for rule in (
            {"sender_regex": "["}, {"subject_regex": "(?"},
            {"time_start": "10:30"}, {"time_end": "09:00"},
            {"time_start": "24:00", "time_end": "08:00"},
            {"time_start": "08:00", "time_end": "08:00"},
        ):
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                validate_rule(rule)

    def test_regex_timeout_does_not_trigger_catch_all(self) -> None:
        with patch("engine.rule_engine.regex.search", side_effect=TimeoutError) as search:
            with self.assertRaisesRegex(ValueError, "超时"):
                find_rule([{"subject_regex": ".*"}, {"priority": 1}], 1, MAIL, NOW)
            self.assertGreater(search.call_args.kwargs["timeout"], 0)

    def test_template_replacements_are_literal_and_single_pass(self) -> None:
        mail = replace(MAIL, subject=r"\1 {{sender_name}}")
        template = "{{ sender_name }} <{{sender_email}}> {{subject}} {{received_at}} {{other}}"
        expected = "艾米 <Amy@Example.org> " + mail.subject + " " + mail.received_at + " {{other}}"
        self.assertEqual(expected, render(template, mail))
