"""End-to-end template checks with temporary SQLite and an in-memory SMTP connection."""
import base64
from email import policy
from email.parser import BytesParser
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx
from cryptography.fernet import Fernet

from config import Settings
from engine.replies import prepare_reply
from mailer import Mail, smtp_client
from main import create_app


PIXEL = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
         "+A8AAQUBAScY42YAAAAASUVORK5CYII=")
RICH = {
    "reply_template": '<p>您好，<b>{{sender_name}}</b>！</p><hr/><p>{{subject}}</p>'
                      f'<img src="data:image/png;base64,{PIXEL}" width="72" alt="标志">',
    "reply_subject": "【通知】{{subject}} · {{sender_name}}",
    "reply_format": "html",
}
MESSAGE = Mail("client@example.org", "Alex", "合作咨询", headers={"message-id": "<parent@example.org>"})


class ReplyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        cfg = Settings(
            data_dir=Path(self.enterContext(TemporaryDirectory())),
            dry_run=False, master_key=Fernet.generate_key().decode(),
        )
        app = create_app(cfg)
        self.worker = app.state.worker
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost/api/")
        self.addAsyncCleanup(self.client.aclose)
        fake = self.enterContext(patch.object(smtp_client, "_connection"))
        self.smtp = fake
        self.send = fake.return_value.__enter__.return_value.send_message
        self.send.return_value = {}

    async def test_draft_and_simulation_are_safe_and_match(self) -> None:
        draft = await self.client.post("rules/preview", json=RICH)
        self.assertEqual(draft.status_code, 200, draft.text[:200])
        self.assertEqual(draft.json()["reply_subject"], "【通知】合作咨询 · Alex")
        self.assertIn("Alex", draft.json()["reply_html"])
        self.assertIn("</p><hr><p>合作咨询</p>", draft.json()["reply_html"])
        self.assertIn("-" * 24, draft.json()["reply"].splitlines())
        self.assertIn(PIXEL, draft.json()["reply_html"])
        self.assertEqual((await self.client.get("rules")).json(), [])
        rule = {"name": "公告", "reply_enabled": True, **RICH}
        added = await self.client.post("rules", json=rule)
        self.assertEqual(added.status_code, 201, added.text[:200])
        summary = (await self.client.get("rules?summary=true")).json()[0]
        self.assertNotIn("reply_template", summary)
        self.assertEqual(summary["reply_subject"], RICH["reply_subject"])
        saved = (await self.client.get(f"rules/{summary['id']}")).json()
        self.assertIn(PIXEL, saved["reply_template"])
        simulation = await self.client.post("rules/simulate", json={
            "sender_name": "Alex", "sender_email": "alex@example.org", "subject": "合作咨询",
        })
        for field, expected in draft.json().items():
            self.assertEqual(simulation.json()[field], expected)
        bad = await self.client.post("rules/simulate", json={
            "sender_email": "alex@example.org", "subject": '<script>alert("x")</script>',
            "sender_name": "Joe\r\nBcc: other@example.org",
        })
        self.assertNotIn("<script>", bad.json()["reply_html"])
        self.assertIn("&lt;script&gt;", bad.json()["reply_html"])
        self.assertNotIn("\n", bad.json()["reply_subject"])
        self.assertEqual(self.worker.store.logs(), [])
        self.smtp.assert_not_called()

    async def test_preview_language_only_changes_the_sample(self) -> None:
        draft = await self.client.post("rules/preview?lang=en", json=RICH)
        self.assertEqual(draft.json()["reply_subject"], "【通知】Product inquiry · Alex")
        self.assertIn("您好，<b>Alex</b>", draft.json()["reply_html"])
        self.assertIn("Product inquiry", draft.json()["reply_html"])
        self.assertEqual((await self.client.post("rules/preview?lang=fr", json=RICH)).status_code, 422)
        self.assertEqual(self.worker.store.logs(), [])
        self.smtp.assert_not_called()

    async def test_mislabeled_png_is_normalized_from_draft_through_mime(self) -> None:
        template = RICH["reply_template"].replace("data:image/png", "data:image/jpeg")
        payload = {**RICH, "reply_template": template}
        preview = await self.client.post("rules/preview", json=payload)
        self.assertEqual(preview.status_code, 200, preview.text[:200])
        self.assertIn(f'data:image/png;base64,{PIXEL}', preview.json()["reply_html"])
        created = await self.client.post("rules", json={"name": "标志", "reply_enabled": True, **payload})
        self.assertEqual(created.status_code, 201, created.text[:200])
        saved = (await self.client.get(f"rules/{created.json()['id']}")).json()
        self.assertIn(f'data:image/png;base64,{PIXEL}', saved["reply_template"])
        reply = prepare_reply(saved, MESSAGE)
        wire = smtp_client.build_reply(
            {"email": "me@example.org"}, MESSAGE, reply.plain, subject=reply.subject, rich=reply.rich,
        ).as_bytes()
        msg = BytesParser(policy=policy.default).parsebytes(wire)
        self.assertEqual(msg["In-Reply-To"], MESSAGE.headers["message-id"])
        image, = (part for part in msg.walk() if part.get_content_maintype() == "image")
        self.assertEqual(image.get_content_type(), "image/png")
        self.assertEqual(image.get_content_disposition(), "inline")
        self.assertEqual(image.get_payload(decode=True), base64.b64decode(PIXEL))
        self.assertIn("cid:" + image["Content-ID"].strip("<>"), msg.get_body(("html",)).get_content())
        self.smtp.assert_not_called()

    async def test_bad_subject_and_unsafe_or_empty_images_are_rejected(self) -> None:
        for change in (
            {"reply_subject": "标题\r\nBcc: bad@example.org"},
            {"reply_subject": "a" * 301},
            {"reply_template": "<div><br></div>"},
            {"reply_template": "<hr/>"},
            {"reply_template": '<img src="https://example.org/track.png">'},
            {"reply_template": '<img src="data:image/png;base64,dGVzdA==">'},
            {"reply_format": "xml"},
        ):
            response = await self.client.post("rules", json={
                "name": "invalid", "reply_enabled": True, **RICH, **change,
            })
            self.assertEqual(response.status_code, 422, response.text[:200])
        self.assertEqual(self.worker.store.rules(), [])

    async def test_mime_image_fallback_subject_and_thread_round_trip(self) -> None:
        created = await self.client.post("rules", json={
            "name": "富文本", "reply_enabled": True, "dry_run": False, **RICH,
        })
        self.assertEqual(created.status_code, 201)
        response = await self.client.post("accounts", json={
            "email": "me@example.org", "password": "mock", "imap_host": "localhost", "smtp_host": "localhost",
        })
        account = response.json()
        self.worker.processor.process(account, MESSAGE)
        self.send.assert_called_once()
        msg = BytesParser(policy=policy.default).parsebytes(self.send.call_args.args[0].as_bytes())
        self.assertEqual(msg["Subject"], "【通知】合作咨询 · Alex")
        self.assertEqual(msg["In-Reply-To"], "<parent@example.org>")
        self.assertEqual(msg["References"], "<parent@example.org>")
        self.assertEqual(msg["Auto-Submitted"], "auto-replied")
        self.assertEqual(msg.get_content_type(), "multipart/alternative")
        plain, related = list(msg.iter_parts())
        self.assertEqual(plain.get_content_type(), "text/plain")
        self.assertIn("Alex", plain.get_content())
        self.assertEqual(plain.get_content().splitlines()[:3], ["您好，Alex！", "-" * 24, "合作咨询"])
        self.assertNotIn(PIXEL, plain.get_content())
        self.assertEqual(related.get_content_type(), "multipart/related")
        html, image = list(related.iter_parts())
        self.assertEqual(html.get_content_type(), "text/html")
        self.assertIn("</p><hr><p>合作咨询</p>", html.get_content())
        self.assertIn("cid:" + image["Content-ID"].strip("<>"), html.get_content())
        self.assertNotIn("data:image", html.get_content())
        self.assertEqual(image.get_payload(decode=True), base64.b64decode(PIXEL))
        self.assertEqual(image.get_content_disposition(), "inline")
        self.assertEqual(image.get_content_type(), "image/png")
        self.assertIn(msg["Subject"], self.worker.store.logs()[0]["reason"])

    async def test_dry_run_log_includes_subject_and_no_image_data(self) -> None:
        await self.client.post("rules", json={"name": "预演", "reply_enabled": True, **RICH})
        await self.client.post("accounts", json={
            "email": "me@example.org", "password": "mock", "imap_host": "localhost", "smtp_host": "localhost",
        })
        account = self.worker.store.accounts()[0]
        self.worker.processor.process(account, MESSAGE)
        row = self.worker.store.logs()[0]
        self.assertEqual(row["action"], "dry_run")
        self.assertIn("【通知】合作咨询", row["reason"])
        self.assertIn("内嵌图片 1 张", row["reason"])
        self.assertNotIn(PIXEL, row["reason"])
        self.smtp.assert_not_called()

    def test_plain_text_legacy_subject_and_header_injection(self) -> None:
        legacy = {"reply_template": "<b>{{subject}}</b>"}
        body = prepare_reply(legacy, MESSAGE)
        self.assertIsNone(body.rich)
        self.assertEqual(body.plain, "<b>合作咨询</b>")
        self.assertEqual(body.subject, "Re: 合作咨询")
        self.assertEqual(prepare_reply(legacy, Mail("x@example.org", subject="RE: 你好")).subject, "RE: 你好")
        self.assertEqual(prepare_reply(dict(legacy, reply_subject="邮箱已停用"), MESSAGE).subject, "邮箱已停用")
        attack = Mail("x@example.org", sender_name="Bob\r\nBcc: bad@example.org")
        subject = prepare_reply(dict(legacy, reply_subject="{{sender_name}}"), attack).subject
        sent = smtp_client.build_reply({"email": "me@example.org"}, attack, "ok", subject=subject)
        self.assertNotIn("Bcc", BytesParser(policy=policy.default).parsebytes(sent.as_bytes()))
