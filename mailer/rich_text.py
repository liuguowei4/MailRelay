"""Build a restricted HTML fragment, its text fallback and inline MIME resources."""
import base64
import binascii
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlsplit
from uuid import uuid4

from mailer import valid_address

_BLOCKS = {"div", "p", "ul", "ol", "li", "blockquote"}
_ALLOWED = _BLOCKS | {"b", "strong", "i", "em", "u", "s", "strike", "a", "font"}
_MAGIC = {"png": (b"\x89PNG\r\n\x1a\n",), "jpeg": (b"\xff\xd8\xff",), "gif": (b"GIF87a", b"GIF89a")}
_DATA = re.compile(r"data:image/(?:png|jpe?g|gif);base64,([A-Za-z0-9+/]+={0,2})", re.I | re.ASCII)
_MAX_IMAGE = 2 * 1024**2
_MAX_MARKUP = 64 * 1024


@dataclass(frozen=True)
class InlineImage:
    cid: str
    data: bytes = field(repr=False)
    subtype: str


@dataclass(frozen=True)
class RichText:
    html: str = field(repr=False)
    plain: str
    cid_html: str
    images: tuple[InlineImage, ...]


def _href(value: str) -> str:
    error = "链接须使用有效的 HTTPS、HTTP 或 mailto 地址"
    if re.search(r'[\s\x00-\x1f\x7f\\<>"{}]', value):
        raise ValueError(error)
    try:
        url = urlsplit(value)
    except ValueError:
        raise ValueError(error) from None
    if url.scheme in {"http", "https"} and url.hostname:
        return value
    if url.scheme == "mailto" and not url.netloc and valid_address(url.path) and not url.query:
        return value
    raise ValueError(error)


class _ReplyParser(HTMLParser):
    def __init__(self, render_text: Callable[[str], str]) -> None:
        super().__init__(convert_charrefs=True)
        self.render_text = render_text
        self.stack: list[tuple[str, str]] = []
        self.text: list[str] = []
        self.has_visible_text = False
        self.html: list[str] = []
        self.cid_html: list[str] = []
        self.images: list[InlineImage] = []
        self.sources: dict[str, re.Match[str]] = {}

    def compact(self, match: re.Match[str]) -> str:
        # Keep large base64 strings out of HTMLParser's attribute regexes.
        if len(self.sources) >= 8:
            raise ValueError("回复模板最多插入 8 张图片")
        key = uuid4().hex
        self.sources[key] = match
        return key

    def _emit(self, html: str) -> None:
        self.html.append(html)
        self.cid_html.append(html)

    def _image(self, attrs: dict[str, str]) -> None:
        match = self.sources.pop(attrs.get("src", ""), None)
        if not match:
            raise ValueError("请插入本地 PNG、JPEG 或 GIF 图片，不支持外链或无效图片")
        encoded = match[1]
        try:
            data = base64.b64decode(encoded, validate=True)
        except binascii.Error:
            raise ValueError("图片的 Base64 编码无效，请重新插入") from None
        # The browser can derive MIME from the filename, especially for pasted
        # screenshots. Keep the original bytes and correct both preview and CID.
        subtype = next((kind for kind, magic in _MAGIC.items() if data.startswith(magic)), None)
        if subtype is None:
            raise ValueError("无法识别图片内容，请使用 PNG、JPEG 或 GIF 格式的图片")
        if len(data) > _MAX_IMAGE:
            raise ValueError("单张图片不能超过 2 MiB")
        if sum(len(item.data) for item in self.images) + len(data) > 2 * _MAX_IMAGE:
            raise ValueError("回复模板中的图片总大小不能超过 4 MiB")
        alt = attrs.get("alt", "").strip()
        suffix = f' alt="{escape(alt)}"'
        width = attrs.get("width", "")
        if width:
            if not re.fullmatch("[0-9]{1,4}", width) or not 1 <= int(width) <= 640:
                raise ValueError("图片宽度应在 1 到 640 像素之间")
            suffix += f' width="{int(width)}"'
        cid = uuid4().hex + "@mailrelay.local"
        self.images.append(InlineImage(cid, data, subtype))
        self.html.append(f'<img src="data:image/{subtype};base64,{encoded}"{suffix}>')
        self.cid_html.append(f'<img src="cid:{cid}"{suffix}>')
        self.text.append(f"[{alt or '图片'}]")

    def _newline(self) -> None:
        if self.text and not self.text[-1].endswith("\n"):
            self.text.append("\n")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # Construct every tag from scratch. Never copy raw tags, styles or handlers.
        values = {name: value or "" for name, value in attrs}
        if tag == "br":
            self._emit("<br>")
            self.text.append("\n")
            return
        if tag == "hr":
            self._emit("<hr>")
            self._newline()
            self.text.append("-" * 24 + "\n")
            return
        if tag == "img":
            self._image(values)
            return
        if tag in {"script", "style", "svg", "math", "iframe", "object", "template", "head"}:
            raise ValueError("回复模板中包含不支持的脚本或嵌入内容，请移除后重试")
        if tag not in _ALLOWED:
            return
        if len(self.stack) >= 64:
            raise ValueError("回复模板的嵌套层级过深")
        extra = link = ""
        if tag == "a":
            link = _href(values.get("href", ""))
            extra = f' href="{escape(link)}"'
        elif tag == "font":
            color = values.get("color", "")
            if re.fullmatch("#[a-fA-F0-9]{6}", color):
                extra = f' color="{color.lower()}"'
        if tag in _BLOCKS:
            self._newline()
        if tag == "li":
            self.text.append("• ")
        self._emit(f"<{tag}{extra}>")
        self.stack.append((tag, link))

    def _close_tag(self) -> None:
        tag, link = self.stack.pop()
        self._emit(f"</{tag}>")
        if tag in _BLOCKS:
            self._newline()
        if link and (not self.text or self.text[-1] not in (link, link.removeprefix("mailto:"))):
            self.text.append(f" <{link}>")

    def handle_endtag(self, tag: str) -> None:
        if any(name == tag for name, _ in self.stack):
            while self.stack[-1][0] != tag:
                self._close_tag()
            self._close_tag()

    def handle_data(self, data: str) -> None:
        # Interpolate only text nodes, then escape incoming sender names and subjects.
        rendered = self.render_text(data)
        if rendered:
            if rendered.strip(" \xa0\n\r\t\u200b\ufeff"):
                self.has_visible_text = True
            self._emit(escape(rendered))
            self.text.append(rendered)

    def parse(self, value: str) -> RichText:
        if len(value) > 6 * 1024**2:
            raise ValueError("回复模板过大，请减少图片或正文")
        markup = _DATA.sub(self.compact, value)
        if len(markup.encode()) > _MAX_MARKUP:
            raise ValueError("图片以外的回复模板内容不能超过 64 KiB")
        try:
            self.feed(markup)
            self.close()
        except (AssertionError, OverflowError) as exc:
            raise ValueError("回复模板的 HTML 格式无效") from exc
        if self.sources:
            raise ValueError("图片数据只能用于图片的 src 属性")
        if not self.images and not self.has_visible_text:
            return RichText("", "", "", ())
        while self.stack:
            self._close_tag()
        plain = "".join(self.text).replace("\xa0", " ").strip()
        return RichText("".join(self.html), plain, "".join(self.cid_html), tuple(self.images))


def normalize_html(value: str) -> str:
    """Validate a template before storage and ensure canonical markup fits on re-open."""
    result = prepare_html(value, lambda text: text)
    if len(result.cid_html.encode()) > _MAX_MARKUP:
        raise ValueError("图片以外的回复模板内容不能超过 64 KiB")
    return result.html


def prepare_html(value: str, render_text: Callable[[str], str]) -> RichText:
    """Share a single render pass between the browser, fallback and SMTP HTML parts."""
    return _ReplyParser(render_text).parse(value)
