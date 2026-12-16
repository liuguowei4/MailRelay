"""Offline rich reply validation, rendering and CID substitution."""
import base64
import unittest

from engine.rule_engine import render
from mailer import Mail
from mailer.rich_text import normalize_html, prepare_html

_PIXEL = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFAAH/yA9iFgAAAABJRU5ErkJggg=="
_SRC = f"data:image/png;base64,{_PIXEL}"


def _image(data: bytes, subtype: str = "png") -> str:
    payload = base64.b64encode(data).decode()
    return f'<img src="data:image/{subtype};base64,{payload}">'


class RichReplyTests(unittest.TestCase):
    def test_markup_and_fallback_keep_useful_content(self) -> None:
        raw = (
            '<DIV id="bad"><span style="display:none">Hello </span>'
            '<b onclick="bad()">Taylor</b><br/>A &amp; B</DIV>'
            '<p><font color="#0D19FF" face="bad">说明</font></p>'
            '<ul><li><a href="https://example.org/?x=1&amp;y=2" ping="bad">文档</a></li>'
            '<li><a href="mailto:team@example.org">team@example.org</a></li></ul>'
        )
        cleaned = normalize_html(raw)
        self.assertEqual(normalize_html(cleaned), cleaned)
        self.assertIn('<div>Hello <b>Taylor</b><br>A &amp; B</div>', cleaned)
        self.assertIn('<font color="#0d19ff">说明</font>', cleaned)
        self.assertNotIn("bad", cleaned)
        result = prepare_html(cleaned, lambda s: s)
        self.assertEqual(result.cid_html, cleaned)
        self.assertEqual(result.images, ())
        self.assertEqual(result.plain, "Hello Taylor\nA & B\n说明\n• 文档 <https://example.org/?x=1&y=2>\n• team@example.org")

    def test_divider_is_sanitized_and_stands_alone_in_plain_text(self) -> None:
        for tag in ("<hr>", "<hr/>", '<HR style="color:red" onclick="bad()" />'):
            with self.subTest(tag=tag):
                template = f"正文{tag}<b>签名</b>"
                result = prepare_html(template, str)
                self.assertEqual(result.html, "正文<hr><b>签名</b>")
                self.assertEqual(result.cid_html, result.html)
                self.assertEqual(normalize_html(result.html), result.html)
                self.assertEqual(result.plain.splitlines(), ["正文", "-" * 24, "签名"])

    def test_blank_markup_and_malformed_tags(self) -> None:
        for value in (
            "", "   ", "<br>", "<p>&nbsp;</p>", "<div>\u200b<br></div>", "<!--empty-->",
            "<hr>", "<div><hr/><br></div>", "<ul><li><br></li></ul>", '<a href="https://example.org/"></a>',
        ):
            with self.subTest(value=value):
                self.assertEqual(normalize_html(value), "")
        self.assertEqual(normalize_html("<b>one<i>two</b></div>"), "<b>one<i>two</i></b>")
        self.assertEqual(normalize_html("x < y"), "x &lt; y")
        with self.assertRaises(ValueError):
            normalize_html("<i>" * 65 + "text")

    def test_substitution_cannot_inject_tags_or_modify_attributes(self) -> None:
        mail = Mail("sender@example.org", sender_name='A <img src="x">', subject="</b>&{{sender_name}}")
        template = f'<b>{{{{subject}}}}</b><br>{{{{sender_name}}}}<img alt="{{{{subject}}}}" src="{_SRC}">'
        output = prepare_html(template, lambda text: render(text, mail))
        self.assertIn('<b>&lt;/b&gt;&amp;{{sender_name}}</b>', output.html)
        self.assertIn('A &lt;img src=&quot;x&quot;&gt;', output.html)
        self.assertIn('alt="{{subject}}"', output.html)
        self.assertEqual(output.html.count("<img "), 1)
        self.assertEqual(output.plain, mail.subject + "\n" + mail.sender_name + "[{{subject}}]")

    def test_image_only_messages_and_unique_content_ids(self) -> None:
        fragment = f'<img src="{_SRC}" width="120" alt="公司 &amp; 服务" onerror="bad()">'
        cleaned = normalize_html(fragment * 2)
        self.assertNotIn("onerror", cleaned)
        self.assertIn('width="120"', cleaned)
        self.assertEqual(normalize_html(cleaned), cleaned)
        result = prepare_html(cleaned, lambda text: text)
        self.assertEqual(result.html, cleaned)
        self.assertEqual(result.html.count(_SRC), 2)
        self.assertNotIn("data:", result.cid_html)
        self.assertEqual(result.plain, "[公司 & 服务]" * 2)
        self.assertEqual(len({image.cid for image in result.images}), 2)
        for image in result.images:
            self.assertEqual(image.data, base64.b64decode(_PIXEL))
            self.assertEqual(image.subtype, "png")
            self.assertRegex(image.cid, r"^[^<>\s@]+@[^<>\s@]+$")
            self.assertIn(f'src="cid:{image.cid}"', result.cid_html)

    def test_unsupported_or_invalid_sources(self) -> None:
        for value in (
            "<script>alert(1)</script>", '<iframe src="https://example.org/"></iframe>',
            '<a href="java&#x73;cript:alert(1)">link</a>',
            '<a href="data:text/html,evil">link</a>', '<a href="//example.org/">link</a>',
            '<a href="https://{{subject}}">link</a>',
            '<img>', '<img src="file:///foo">', '<img src="https://example.org/a.png">',
            '<img src="data:image/svg+xml;base64,PHN2Zz4=">',
            '<img src="data:image/png;base64,@@@@">', '<img src="data:image/png;base64,a">',
            _image(b"plain"), _image(b"<svg></svg>", "jpeg"), f'<img src="{_SRC}" width="641">',
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize_html(value)

    def test_mislabeled_images_keep_bytes_and_use_canonical_mime_type(self) -> None:
        gif = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw==")
        for data, label, actual in (
            (b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01", "png", "jpeg"),
            (base64.b64decode(_PIXEL), "gif", "png"),
            (gif, "jpeg", "gif"),
            (gif, "jpg", "gif"),
        ):
            with self.subTest(label=label, actual=actual):
                source = _image(data, label)
                canonical = normalize_html(source)
                self.assertIn(f"data:image/{actual};base64,", canonical)
                self.assertEqual(normalize_html(canonical), canonical)
                result = prepare_html(source, str)
                self.assertEqual(result.images[0].subtype, actual)
                self.assertEqual(result.images[0].data, data)
                self.assertEqual(result.html, canonical)

    def test_image_and_body_limits(self) -> None:
        for subtype, magic in (("jpeg", b"\xff\xd8\xff"), ("gif", b"GIF87a"), ("gif", b"GIF89a")):
            result = prepare_html(_image(magic, subtype), lambda text: text)
            self.assertEqual(result.images[0].subtype, subtype)
        data = base64.b64decode(_PIXEL)
        maximum = data.ljust(2 * 1024**2, b"\0")
        self.assertEqual(len(prepare_html(_image(maximum) * 2, str).images), 2)
        for value, reason in (
            (_image(maximum + b"\0"), "2 MiB"),
            (_image(maximum) * 2 + _image(data), "4 MiB"),
            (_image(data) * 9, "8 张"),
            ("文" * 22_000, "64 KiB"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                normalize_html(value)
