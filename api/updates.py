"""Opt-in GitHub release metadata checks. Never accept a caller's URL or fetch an executable."""
import json
import re
import time
from http.client import HTTPException as HTTPError, HTTPSConnection
from threading import Lock

from fastapi import APIRouter, HTTPException

from config import VERSION

_REPO = "/liuguowei4/MailRelay"
_FILE = "MailRelay-Windows-x64.exe"
_TAG = re.compile(r"v(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")
_LIMIT = 256 * 1024
_UNAVAILABLE = (OSError, HTTPError, ValueError, RecursionError)


def _version(tag: str) -> tuple[int, ...]:
    match = _TAG.fullmatch(tag)
    if not match:
        raise ValueError("Expected a stable release tag")
    return tuple(map(int, match.groups()))


def _notes(body: str) -> dict[str, str]:
    """Use the two language sections in RELEASE_NOTES.md, falling back to plain text."""
    parts = re.split(r"^## +(简体中文|English) *\r?$", body, flags=re.MULTILINE)
    sections = dict(zip(parts[1::2], parts[2::2]))
    result = {}
    for key, title in (("zh-CN", "简体中文"), ("en", "English")):
        text = sections.get(title, body).strip()[:2048]
        # Prefer the first bullet list over introductory copy and upgrade instructions.
        items = [line[2:] for line in text.splitlines() if line.startswith("- ")]
        text = "\n".join("• " + item for item in items[:4]) if items else text
        text = re.sub(r"\[([^\]\n]{1,160})\]\([^)\n]*\)", r"\1", text)
        text = text.replace("**", "").replace(chr(96), "")
        text = text.encode("utf-8", errors="replace").decode()
        result[key] = text[:500].rstrip() + ("…" if len(text) > 500 else "")
    return result


def _public_tag() -> str:
    # An anonymous API quota can be exhausted on shared networks. Read the tag
    # from the official repository's redirect without ever following the URL.
    client = HTTPSConnection("github.com", timeout=6)
    try:
        client.request("HEAD", _REPO + "/releases/latest", headers={"User-Agent": "MailRelay"})
        response = client.getresponse()
        prefix = "https://github.com" + _REPO + "/releases/tag/"
        location = response.getheader("Location", "")
        if response.status not in (301, 302, 303, 307, 308) or not location.startswith(prefix):
            raise ValueError("No public release")
        return location[len(prefix):]
    finally:
        client.close()


def _latest() -> dict:
    client = HTTPSConnection("api.github.com", timeout=6)
    try:
        client.request("GET", "/repos" + _REPO + "/releases/latest", headers={
            "Accept": "application/vnd.github+json", "User-Agent": "MailRelay",
        })
        response = client.getresponse()
        if response.status in (403, 429):
            return {"tag_name": _public_tag(), "draft": False, "prerelease": False}
        if response.status != 200:
            raise ValueError("Release metadata unavailable")
        raw = response.read(_LIMIT + 1)
        if len(raw) > _LIMIT:
            raise ValueError("Release metadata too large")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("Invalid release metadata")
        return data
    finally:
        client.close()


def _check() -> dict:
    data = _latest()
    tag = data.get("tag_name")
    if data.get("draft") is not False or data.get("prerelease") is not False or not isinstance(tag, str):
        raise ValueError("Expected a published stable release")
    available = _version(tag) > _version("v" + VERSION)
    assets = data.get("assets")
    has_windows = isinstance(assets, list) and any(
        isinstance(asset, dict) and asset.get("name") == _FILE and asset.get("state") == "uploaded"
        for asset in assets
    )
    body = data.get("body")
    return {
        "current": VERSION, "latest": tag[1:], "available": available, "windows": has_windows,
        "notes": _notes(body if isinstance(body, str) else ""), "checked_at": time.time(),
    }


def routes() -> APIRouter:
    router = APIRouter()
    lock = Lock()
    expires = 0.0
    cached = None

    @router.post("/updates/check")
    def check() -> dict:
        nonlocal cached, expires
        # Reuse one request across simultaneous dashboards and also back off on failure.
        with lock:
            if time.monotonic() >= expires:
                try:
                    cached = _check()
                except _UNAVAILABLE:
                    cached = None
                expires = time.monotonic() + (3600 if cached else 600)
            if cached is None:
                raise HTTPException(503, "暂时无法检查更新，请稍后再试")
            return cached

    return router
