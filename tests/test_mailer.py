"""Offline MIME round trips and protocol-level tests with no external deliveries."""
import imaplib
import smtplib
import ssl
import unittest
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from unittest.mock import Mock, call, patch

from mailer import Attachment, Mail, MailError, imap_client, smtp_client, valid_address


ACCOUNT = {
    "email": "team@example.org", "password": "fake-secret",
    "imap_host": "imap.example.org", "imap_port": 1993, "imap_security": "ssl",
    "smtp_host": "smtp.example.org", "smtp_port": 1465, "smtp_security": "ssl",
}
SENDER = "me+inbox@example.com"
TARGET = "other@example.net"


class MimeTests(unittest.TestCase):
    def test_plain_preferred_and_attachment_extracted(self) -> None:
        msg = EmailMessage()
        msg["From"] = f"张三 <{SENDER}>"
        msg["To"] = ACCOUNT["email"]
        msg["Cc"] = TARGET
        msg["Subject"] = "订单已签收"
        msg["Date"] = "Wed, 16 Dec 2026 08:30:00 +0800"
        msg.set_content("正文")
        msg.add_alternative("<p>HTML 替代内容</p>", subtype="html")
        msg.add_attachment(b"pdf", maintype="application", subtype="pdf", filename="../合同.pdf")
        for encoding in (policy.SMTP, policy.SMTPUTF8):
            mail = imap_client.parse_message(msg.as_bytes(policy=encoding))
            self.assertEqual((mail.sender_name, mail.sender_email), ("张三", SENDER))
            self.assertEqual(mail.subject, "订单已签收")
            self.assertEqual(mail.body, "正文")
            self.assertEqual(mail.received_at, "2026-12-16T08:30:00+08:00")
            self.assertEqual(mail.recipients, (ACCOUNT["email"], TARGET))
            self.assertEqual(mail.attachments, (Attachment("合同.pdf", "application/pdf", b"pdf"),))
            self.assertEqual(mail.attachments[0].size, 3)

    def test_html_fallback_does_not_show_scripts_or_named_text_attachment(self) -> None:
        msg = EmailMessage()
        msg.set_content(" ")
        msg.add_alternative(
            "<head><title>T</title></head><style>CSS</style><p>订单 &amp; 发票<br>已收悉</p>"
            "<script>hidden()</script>", subtype="html",
        )
        msg.add_attachment("secret", filename="note.txt")
        mail = imap_client.parse_message(msg.as_bytes())
        self.assertEqual(mail.body, "订单 & 发票\n已收悉")
        self.assertEqual(mail.attachments[0].filename, "note.txt")

    def test_attachments_do_not_supply_sender_or_body(self) -> None:
        msg = EmailMessage()
        nested = EmailMessage()
        nested["From"] = SENDER
        nested.set_content("this is private")
        msg.add_attachment(nested, filename="email.eml")
        mail = imap_client.parse_message(msg.as_bytes())
        self.assertEqual((mail.sender_email, mail.body), ("", ""))
        self.assertEqual(mail.attachments[0].content_type, "message/rfc822")

    def test_headers_preserve_duplicate_and_empty_values(self) -> None:
        raw = (
            b"From: alice@example.com\r\nAuto-Submitted: no\r\nauto-submitted: auto-replied\r\n"
            b"X-Auto-Response-Suppress:\r\nList-Unsubscribe: <https://example.org/>\r\n"
            b"Precedence: normal\r\nPrecedence: bulk\r\n"
            b"X-Forwarded-For: a@example.org,\r\n b@example.org\r\n"
            b"Content-Type: text/plain; charset=unknown-encoding\r\n\r\nhello"
        )
        mail = imap_client.parse_message(raw)
        self.assertEqual(mail.body, "hello")
        self.assertEqual(mail.headers["auto-submitted"], "no, auto-replied")
        self.assertEqual(mail.headers["precedence"], "normal, bulk")
        self.assertIn("list-unsubscribe", mail.headers)
        self.assertIn("x-auto-response-suppress", mail.headers)
        self.assertEqual(mail.headers["x-forwarded-for"], "a@example.org, b@example.org")

    def test_ambiguous_senders_and_invalid_addresses_rejected(self) -> None:
        for raw in (
            b"From: user@example.org, other@example.org\n\ntext",
            b"From: user@example.org\nFROM: other@example.org\n\ntext",
            b"From: <>\r\n\r\nbounce",
        ):
            self.assertEqual(imap_client.parse_message(raw).sender_email, "")
        for address in ("a@b.com,c@d.com", "a@b.com\r\nBcc: a@example.org",
                        "a..b@domain.com", "a@bad..domain", "very@-bad.domain"):
            self.assertFalse(valid_address(address))
        with self.assertRaises(imap_client.InvalidMessage):
            imap_client.parse_message(b"Subject: " + b"x" * 5000 + b"\r\n " + b"x" * 4000)

    def test_reply_thread_roundtrip(self) -> None:
        mail = imap_client.parse_message(
            b"From: friend@example.org\r\nReply-To: other@example.org\r\nSubject: Re: topic\r\n"
            b"Message-ID: <original@example.org>\r\nIn-Reply-To: <root@example.org>\r\n"
            b"References: <root@example.org> <prev@example.org>\r\n\r\nHi"
        )
        msg = smtp_client.build_reply(ACCOUNT, mail, "已收到")
        reply = imap_client.parse_message(msg.as_bytes())
        self.assertEqual(reply.recipients, ("friend@example.org",))
        self.assertEqual(reply.body, "已收到")
        self.assertEqual(reply.subject, "Re: topic")
        self.assertEqual(reply.headers["in-reply-to"], "<original@example.org>")
        self.assertEqual(reply.headers["references"],
                         "<root@example.org> <prev@example.org> <original@example.org>")
        self.assertEqual(reply.headers["auto-submitted"], "auto-replied")
        self.assertEqual(reply.headers["x-auto-response-suppress"], "All")

    def test_reply_sanitizes_subject_and_no_fabricated_parent(self) -> None:
        msg = smtp_client.build_reply(ACCOUNT, Mail(SENDER, subject="Order\r\nBcc: x@example.org"), "ok")
        self.assertEqual(msg["Subject"], "Re: Order Bcc: x@example.org")
        self.assertIsNone(msg["Bcc"])
        self.assertIsNone(msg["In-Reply-To"])

    def test_long_message_id_stays_literal_on_wire(self) -> None:
        parent = "<" + "x" * 90 + "@example.org>"
        original = Mail(SENDER, headers={"message-id": parent, "in-reply-to": "<root@example.org>"})
        wire = smtp_client.build_reply(ACCOUNT, original, "ok").as_bytes()
        self.assertIn(f"In-Reply-To: {parent}".encode(), wire)
        self.assertIn(f"References: <root@example.org> {parent}".encode(), wire)

    def test_forward_combinations_and_chain(self) -> None:
        mail = Mail(
            SENDER, subject="主题", body="原文",
            headers={"x-forwarded-for": "prior@example.net", "x-mailrelay-chain": "first@example.org"},
            attachments=(Attachment("附件.pdf", "application/pdf", b"binary data"),),
        )
        for body, attachments in ((True, True), (True, False), (False, True), (False, False)):
            msg = smtp_client.build_forward(ACCOUNT, mail, TARGET, body, attachments)
            sent = imap_client.parse_message(msg.as_bytes())
            self.assertEqual(sent.subject, "Fwd: 主题")
            self.assertIn(SENDER, sent.body)
            self.assertEqual("原文" in sent.body, body)
            self.assertEqual(sent.attachments, mail.attachments if attachments else ())
            self.assertEqual(sent.headers["auto-submitted"], "auto-generated")
            for key in ("x-mailrelay-chain", "x-forwarded-for"):
                for address in ("prior@example.net", "first@example.org", SENDER, ACCOUNT["email"]):
                    self.assertIn(address, sent.headers[key])
        for target in (ACCOUNT["email"], "FIRST@example.org", "prior@example.net", SENDER):
            with self.assertRaises(MailError):
                smtp_client.build_forward(ACCOUNT, mail, target, False, False)


class TransportTests(unittest.TestCase):
    @patch("mailer.imap_client.imaplib.IMAP4_SSL")
    def test_readonly_unseen_sorted_and_peek(self, imap: Mock) -> None:
        server = imap.return_value
        server.capabilities = ("IMAP4REV1", "ID")
        server.select.return_value = ("OK", [b"3"])
        server.response.return_value = ("UIDVALIDITY", [b"88"])
        raw = b"From: me@example.com\r\n\r\nok"
        metadata = f"2 (UID 19 RFC822.SIZE {len(raw)} BODY[]<0>".encode()
        server.uid.side_effect = [("OK", [b"32 19 32"]), ("OK", [(metadata, raw), b")"])]
        with imap_client.inbox(ACCOUNT, 4) as inbox:
            self.assertEqual(inbox.uidvalidity, "88")
            self.assertEqual(inbox.unseen(), [19, 32])
            self.assertEqual(inbox.fetch(19, 300).body, "ok")
        self.assertEqual(imap.call_args.args, (ACCOUNT["imap_host"], ACCOUNT["imap_port"]))
        self.assertEqual(imap.call_args.kwargs["timeout"], 4)
        self.assertTrue(imap.call_args.kwargs["ssl_context"].check_hostname)
        server.xatom.assert_called_once_with("ID", '("name" "MailRelay")')
        server.select.assert_called_once_with("INBOX", readonly=True)
        self.assertEqual(server.uid.call_args_list, [
            call("SEARCH", None, "UNSEEN"),
            call("FETCH", "19", "(RFC822.SIZE BODY.PEEK[]<0.301>)"),
        ])
        server.logout.assert_called_once()

    def test_oversize_and_truncated_messages(self) -> None:
        server = Mock()
        inbox = imap_client.Inbox(server, "11")
        server.uid.return_value = ("OK", [(b"1 (BODY[]<0>", b"A" * 11)])
        with self.assertRaises(imap_client.TooLarge):
            inbox.fetch(1, 10)
        server.uid.return_value = ("OK", [(b"1 (RFC822.SIZE 30", b"A")])
        with self.assertRaises(MailError):
            inbox.fetch(1, 100)

    def test_starttls_precedes_password_and_probes_send_nothing(self) -> None:
        account = dict(ACCOUNT, imap_security="starttls", smtp_security="starttls")
        with patch("mailer.imap_client.imaplib.IMAP4") as imap:
            server = imap.return_value
            server.select.return_value = ("OK", [b"0"])
            server.response.return_value = ("UIDVALIDITY", [b"88"])
            imap_client.test_connection(account, 3)
            self.assertEqual([op[0] for op in server.method_calls][:2], ["starttls", "login"])
            self.assertTrue(server.starttls.call_args.kwargs["ssl_context"].check_hostname)
            server.uid.assert_not_called()
        with patch("mailer.smtp_client.smtplib.SMTP") as smtp:
            server = smtp.return_value
            smtp_client.test_connection(account, 3)
            self.assertEqual([op[0] for op in server.method_calls], ["starttls", "login", "quit"])
            self.assertTrue(server.starttls.call_args.kwargs["context"].check_hostname)
            server.send_message.assert_not_called()

    @patch("mailer.smtp_client.smtplib.SMTP_SSL")
    def test_send_uses_one_recipient_and_authenticated_ssl(self, smtp: Mock) -> None:
        client = smtp.return_value
        client.send_message.return_value = {}
        smtp_client.send_reply(ACCOUNT, Mail(SENDER), "ok", 3)
        smtp_client.send_forward(ACCOUNT, Mail(SENDER), TARGET, True, False, 3)
        self.assertEqual(smtp.call_args.args, (ACCOUNT["smtp_host"], ACCOUNT["smtp_port"]))
        self.assertEqual(smtp.call_args.kwargs["timeout"], 3)
        self.assertTrue(smtp.call_args.kwargs["context"].check_hostname)
        self.assertEqual(client.login.call_count, 2)
        self.assertEqual(client.send_message.call_count, 2)
        for request, recipient in zip(client.send_message.call_args_list, [SENDER, TARGET]):
            self.assertEqual(request.kwargs, {"from_addr": ACCOUNT["email"], "to_addrs": [recipient]})
            msg = BytesParser(policy=policy.default).parsebytes(request.args[0].as_bytes())
            self.assertEqual(msg["To"], recipient)

    def test_no_insecure_fallback_or_secret_in_error(self) -> None:
        with patch("mailer.smtp_client.smtplib.SMTP") as smtp:
            server = smtp.return_value
            server.starttls.side_effect = ssl.SSLError(ACCOUNT["password"])
            with self.assertRaises(MailError) as error:
                smtp_client.test_connection(dict(ACCOUNT, smtp_security="starttls"), 5)
            server.login.assert_not_called()
            self.assertNotIn(ACCOUNT["password"], str(error.exception))
        with patch("mailer.imap_client.imaplib.IMAP4_SSL") as imap:
            imap.return_value.login.side_effect = imaplib.IMAP4.error(ACCOUNT["password"])
            with self.assertRaises(MailError) as error:
                imap_client.test_connection(ACCOUNT, 5)
            self.assertNotIn(ACCOUNT["password"], str(error.exception))
        with patch("mailer.smtp_client.smtplib.SMTP_SSL") as smtp:
            smtp.return_value.login.side_effect = smtplib.SMTPAuthenticationError(535, b"fake-secret")
            with self.assertRaises(MailError) as error:
                smtp_client.test_connection(ACCOUNT, 5)
            self.assertNotIn(ACCOUNT["password"], str(error.exception))

    @patch("mailer.smtp_client.smtplib.SMTP_SSL")
    def test_disconnect_during_quit_does_not_mark_accepted_mail_failed(self, smtp: Mock) -> None:
        client = smtp.return_value
        client.send_message.return_value = {}
        client.quit.side_effect = smtplib.SMTPServerDisconnected()
        with self.assertLogs(level="WARNING"):
            smtp_client.send_reply(ACCOUNT, Mail(SENDER), "accepted", 5)
        client.send_message.assert_called_once()
        client.close.assert_called_once()
