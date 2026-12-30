"""The release checker only reads bounded public metadata. No external network required."""
import asyncio
import json
import unittest
from unittest.mock import Mock, patch

import httpx
from fastapi import FastAPI

from api import updates

PAYLOAD = {
    "tag_name": "v1.10.0", "prerelease": False, "draft": False,
    "body": "## 简体中文\r\n\r\n- **中文** 更新\r\n## English\r\n\r\n- **English** notes",
    "assets": [{"name": "MailRelay-Windows-x64.exe", "state": "uploaded",
                "browser_download_url": "https://untrusted.invalid/custom.exe"}],
}


def connection(status: int = 200, body: bytes = b"") -> Mock:
    client = Mock()
    response = client.getresponse.return_value
    response.status = status
    response.read.return_value = body
    return client


class UpdateTests(unittest.TestCase):
    @patch.object(updates, "VERSION", "1.4.0")
    def test_known_host_and_bilingual_plain_text(self) -> None:
        client = connection(body=json.dumps(PAYLOAD).encode())
        with patch.object(updates, "HTTPSConnection", return_value=client) as secure:
            result = updates._check()
        secure.assert_called_once_with("api.github.com", timeout=6)
        client.request.assert_called_once_with("GET", "/repos/liuguowei4/MailRelay/releases/latest",
                                               headers={"Accept": "application/vnd.github+json",
                                                        "User-Agent": "MailRelay"})
        client.close.assert_called_once()
        self.assertTrue(result["available"])
        self.assertTrue(result["windows"])
        self.assertEqual(result["notes"], {"zh-CN": "• 中文 更新", "en": "• English notes"})
        self.assertNotIn("untrusted", str(result))

    @patch.object(updates, "VERSION", "1.10.0")
    def test_stable_versions_compare_numerically_and_invalid_metadata_is_rejected(self) -> None:
        for tag in ("v1.9.99", "v1.10.0"):
            with patch.object(updates, "_latest", return_value={**PAYLOAD, "tag_name": tag}):
                self.assertFalse(updates._check()["available"])
        for change in ({"tag_name": "../latest"}, {"tag_name": "v2.0.0-rc1"}, {"tag_name": None},
                       {"draft": True}, {"prerelease": True}):
            with patch.object(updates, "_latest", return_value={**PAYLOAD, **change}):
                with self.assertRaises(ValueError):
                    updates._check()

    def test_bounded_download_no_redirects_and_rate_limit_fallback(self) -> None:
        for client in (connection(status=301), connection(body=b" " * (updates._LIMIT + 1)),
                       connection(body=b"[]")):
            with patch.object(updates, "HTTPSConnection", return_value=client) as secure:
                with self.assertRaises(ValueError):
                    updates._check()
                self.assertEqual(secure.call_count, 1)
            client.close.assert_called_once()
        fallback = connection(status=302)
        response = fallback.getresponse.return_value
        for url in ("https://other.invalid/", "https://github.com/liuguowei4/MailRelay/releases/tag/v2.0.0"):
            response.getheader.return_value = url
            with patch.object(updates, "HTTPSConnection", side_effect=[connection(status=403), fallback]) as secure:
                if "invalid" in url:
                    with self.assertRaises(ValueError):
                        updates._check()
                else:
                    result = updates._check()
                    self.assertEqual(result["latest"], "2.0.0")
                    self.assertFalse(result["windows"])
                self.assertEqual(secure.call_count, 2)


class UpdateApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_manual_checks_share_cache_and_temporary_failure_backs_off(self) -> None:
        app = FastAPI()
        with patch.object(updates, "_latest", side_effect=[PAYLOAD, OSError("private"), PAYLOAD]) as read:
            app.include_router(updates.routes())
            self.assertFalse(read.called)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test") as client:
                path = "/updates/check"
                self.assertEqual((await client.get(path)).status_code, 405)
                results = await asyncio.gather(client.post(path), client.post(path))
                self.assertEqual([r.status_code for r in results], [200, 200])
                self.assertEqual(read.call_count, 1)
                with patch.object(updates, "time", monotonic=lambda: 10**11):
                    for _ in range(2):
                        result = await client.post(path)
                        self.assertEqual(result.status_code, 503)
                        self.assertNotIn("private", result.text)
                    self.assertEqual(read.call_count, 2)
                with patch.object(updates, "time", monotonic=lambda: 10**11 + 601, time=lambda: 20):
                    self.assertEqual((await client.post(path)).status_code, 200)
                self.assertEqual(read.call_count, 3)
