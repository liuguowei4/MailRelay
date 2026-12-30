"""Portable settings only. No mail, logs, local keys or operational state."""
import base64
import json
import os
import sqlite3
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from fastapi import APIRouter, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from api.automation import SavedTemplate, SenderEntry
from api.models import Account, CooldownMinutes, Input, RecordID, Rule
from engine.worker import Worker
from storage import backup

_MAGIC = b"MailRelay:1:"
_SALT = 16
_NONCE = 12
_TAG = 16
MAX_FILE = 16 * 1024**2
_BAD_REQUEST = "请使用有效的 JSON 请求"
_BAD_PASSWORD = "备份口令去除首尾空白后至少 12 个字符，总长不超过 256 个字符，不能包含换行或空字符"
_BAD_FILE = "备份口令错误，或文件已损坏、格式不受支持"
_TOO_LARGE = "备份文件不能超过 16 MiB"
_TOO_MANY = "备份中的邮箱、规则、模板和名单每类最多 5000 条"


class _Account(Account):
    id: RecordID


class _Configuration(Input):
    accounts: list[_Account]
    rules: list[Rule]
    templates: list[SavedTemplate]
    senders: list[SenderEntry]
    cooldown_minutes: CooldownMinutes


def _validate(data: Any) -> _Configuration:
    # Backups contain complete records. A missing account_id must never
    # silently turn an account-specific rule into a global one.
    if not isinstance(data, dict):
        raise ValueError
    # Upgrade only complete v1.1 archives. Missing restrictions in a v1.2
    # archive must fail validation, never silently expand a rule's scope.
    legacy = data.keys() == {"accounts", "rules", "cooldown_minutes"}
    if legacy:
        data = {**data, "templates": [], "senders": []}
    for key, model in (("accounts", _Account), ("rules", Rule), ("templates", SavedTemplate), ("senders", SenderEntry)):
        rows = data.get(key)
        if not isinstance(rows, list):
            raise ValueError
        if len(rows) > backup.MAX_RECORDS:
            raise backup.TooManyRecords
        expected = model.model_fields.keys()
        # v1.1 through v1.3 stored unread-only accounts. The model supplies
        # include_read=False only for the complete earlier account shape.
        if key == "accounts" and all(isinstance(row, dict) and "include_read" not in row for row in rows):
            expected = expected - {"include_read"}
        if legacy and key == "rules":
            expected = expected - {"date_start", "date_end", "weekdays"}
        if any(not isinstance(row, dict) or row.keys() != expected for row in rows):
            raise ValueError
    config = _Configuration.model_validate(data, strict=True)
    ids: set[int] = set()
    emails: set[str] = set()
    for account in config.accounts:
        email = account.email.casefold()
        if not account.password.get_secret_value() or email in emails or account.id in ids:
            raise ValueError
        ids.add(account.id)
        emails.add(email)
    if any(rule.account_id is not None and rule.account_id not in ids for rule in config.rules):
        raise ValueError
    if len({entry.pattern for entry in config.senders}) != len(config.senders):
        raise ValueError
    # SQLite NOCASE only folds ASCII letters, including in multilingual names.
    lower = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
    if len({item.name.translate(lower) for item in config.templates}) != len(config.templates):
        raise ValueError
    return config


def _cipher(passphrase: str, salt: bytes) -> AESGCM:
    # KDF parameters are fixed by the format version, never supplied by a file.
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=600_000)
    return AESGCM(kdf.derive(passphrase.encode("utf-8")))


def _seal(plaintext: bytes, passphrase: str) -> bytes:
    if len(plaintext) + _SALT + _NONCE + _TAG > (MAX_FILE - len(_MAGIC)) // 4 * 3:
        raise backup.ArchiveTooLarge
    salt, nonce = os.urandom(_SALT), os.urandom(_NONCE)
    ciphertext = _cipher(passphrase, salt).encrypt(nonce, plaintext, _MAGIC + salt)
    return _MAGIC + base64.urlsafe_b64encode(salt + nonce + ciphertext)


def _open(file: str, passphrase: str) -> bytes:
    if not file.isascii() or not file.startswith(_MAGIC.decode("ascii")):
        raise ValueError
    encoded = file[len(_MAGIC):].encode("ascii")
    raw = base64.b64decode(encoded, altchars=b"-_", validate=True)
    if len(raw) <= _SALT + _NONCE + _TAG or base64.urlsafe_b64encode(raw) != encoded:
        raise ValueError
    salt, nonce = raw[:_SALT], raw[_SALT:_SALT + _NONCE]
    return _cipher(passphrase, salt).decrypt(nonce, raw[_SALT + _NONCE:], _MAGIC + salt)


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError
    return data


async def _request(request: Request, *, importing: bool) -> tuple[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(415, _BAD_REQUEST)
    # Bound the wire payload before decoding JSON, including chunked requests.
    limit = (MAX_FILE if importing else 0) + 8192
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > limit:
            raise HTTPException(413, _TOO_LARGE if importing else _BAD_REQUEST)
        body.extend(chunk)
    return await run_in_threadpool(_parse_request, body, importing)


def _parse_request(body: bytearray, importing: bool) -> tuple[str, str]:
    try:
        data = json.loads(body.decode("utf-8"), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise HTTPException(422, _BAD_REQUEST) from None
    fields = {"passphrase", "backup"} if importing else {"passphrase"}
    if not isinstance(data, dict) or data.keys() != fields or not all(isinstance(v, str) for v in data.values()):
        raise HTTPException(422, _BAD_REQUEST)
    phrase = data["passphrase"]
    if len(phrase) > 256 or len(phrase.strip()) < 12 or any(c in phrase for c in "\r\n\0"):
        raise HTTPException(422, _BAD_PASSWORD)
    try:
        phrase.encode("utf-8")
    except UnicodeEncodeError:
        raise HTTPException(422, _BAD_PASSWORD) from None
    file = data.get("backup", "")
    if len(file) > MAX_FILE:
        raise HTTPException(413, _TOO_LARGE)
    return phrase, file


def _export(worker: Worker, passphrase: str) -> bytes:
    try:
        data = backup.snapshot(worker.store, worker.settings.cooldown_hours * 60, MAX_FILE)
        for account in data["accounts"]:
            account["password"] = worker.vault.decrypt(account.pop("password_encrypted"))
        _validate(data)
        plaintext = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return _seal(plaintext, passphrase)
    except backup.ArchiveTooLarge:
        raise HTTPException(413, _TOO_LARGE) from None
    except backup.TooManyRecords:
        raise HTTPException(413, _TOO_MANY) from None
    except (ValueError, RuntimeError, sqlite3.Error):
        raise HTTPException(500, "无法导出备份，请检查配置与主密钥") from None


def _restore(worker: Worker, passphrase: str, file: str) -> dict[str, int]:
    try:
        plaintext = _open(file, passphrase)
        config = _validate(json.loads(plaintext.decode("utf-8"), object_pairs_hook=_unique))
    except backup.TooManyRecords:
        raise HTTPException(413, _TOO_MANY) from None
    except (InvalidTag, ValueError, RecursionError):
        # Never return model validation details containing decrypted values.
        raise HTTPException(422, _BAD_FILE) from None

    accounts = []
    for account in config.accounts:
        row = account.model_dump(exclude={"password"})
        row["password_encrypted"] = worker.vault.encrypt(account.password.get_secret_value())
        accounts.append(row)
    rules = [rule.model_dump() for rule in config.rules]
    templates = [item.model_dump() for item in config.templates]
    senders = [entry.model_dump() for entry in config.senders]
    try:
        backup.restore(worker.store, accounts, rules, config.cooldown_minutes, templates, senders)
    except backup.DestinationNotEmpty:
        raise HTTPException(409, "仅可在没有邮箱、规则、自定义模板和名单条目时恢复备份") from None
    except (ValueError, sqlite3.Error):
        raise HTTPException(500, "无法恢复备份，请检查本地数据目录") from None
    result = {"accounts": len(accounts), "rules": len(rules)}
    if templates or senders:
        result.update(templates=len(templates), senders=len(senders))
    return result


def _request_schema(*, importing: bool) -> dict:
    # Manual streaming limits bypass FastAPI's automatic request-body schema.
    fields = {"passphrase": {"type": "string", "format": "password", "minLength": 12, "maxLength": 256}}
    if importing:
        fields["backup"] = {"type": "string", "maxLength": MAX_FILE}
    schema = {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}
    return {"requestBody": {"required": True, "content": {"application/json": {"schema": schema}}}}


def routes(worker: Worker) -> APIRouter:
    router = APIRouter(prefix="/settings/backup")

    @router.post(
        "/export", response_class=Response, openapi_extra=_request_schema(importing=False),
        responses={200: {"content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}},
    )
    async def export_backup(request: Request) -> Response:
        phrase, _ = await _request(request, importing=False)
        archive = await run_in_threadpool(_export, worker, phrase)
        return Response(archive, media_type="application/octet-stream", headers={
            "Content-Disposition": 'attachment; filename="mailrelay-backup.mrb"',
            "Cache-Control": "no-store",
        })

    @router.post("/import", openapi_extra=_request_schema(importing=True))
    async def import_backup(request: Request) -> dict[str, int]:
        phrase, file = await _request(request, importing=True)
        return await run_in_threadpool(_restore, worker, phrase, file)

    return router
