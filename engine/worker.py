"""One scheduler, one scan at a time. Blocking IMAP/SMTP runs off the ASGI loop."""
import asyncio
import logging
import time
from dataclasses import replace
from threading import Event

from config import Settings
from config.secrets import Vault
from engine.processor import Processor
from mailer import MailError, imap_client
from storage import NotFound, Store


class Worker:
    def __init__(self, store: Store, vault: Vault, settings: Settings):
        self.store = store
        self.vault = vault
        self.settings = settings
        self.processor = Processor(store, settings)
        self.paused = False
        self.scanning = False
        self.last_scan: float | None = None
        self._stop = Event()
        self._wake = asyncio.Event()
        self._manual = False
        self._cursor: dict[int, tuple[str, int]] = {}

    def set_dry_run(self, enabled: bool) -> None:
        """Switch the desktop policy for subsequent messages, keeping one snapshot per message."""
        settings = replace(self.settings, dry_run=enabled)
        self.processor.settings = settings
        self.settings = settings

    def request_scan(self) -> bool:
        if self.scanning or self._manual:
            return False
        self._manual = True
        self._wake.set()
        return True

    def pause(self, value: bool) -> None:
        self.paused = value
        self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    async def run(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            manual, self._manual = self._manual, False
            if manual or not self.paused:
                self.scanning = True
                try:
                    await asyncio.to_thread(self.scan, manual)
                    self.last_scan = time.time()
                except Exception as exc:
                    logging.error("Scan interrupted (%s), will reconnect next poll", type(exc).__name__)
                finally:
                    self.scanning = False
            try:
                await asyncio.wait_for(self._wake.wait(), self.settings.poll_interval)
            except TimeoutError:
                continue

    def scan(self, manual: bool = False) -> None:
        accounts = self.store.accounts()
        self._cursor = {a["id"]: self._cursor[a["id"]] for a in accounts if a["id"] in self._cursor}
        for account in accounts:
            if self._stop.is_set() or (self.paused and not manual):
                break
            if not account["enabled"]:
                continue
            try:
                self._scan_account(account, manual)
            except NotFound:
                logging.info("Account removed during scan")
            except Exception as exc:
                logging.warning("Account %d scan failed (%s)", account["id"], type(exc).__name__)
                reason = str(exc) if isinstance(exc, MailError) else "巡检异常，请检查配置与密钥"
                self.store.set_status(account["id"], "error", reason)
                self.store.add_log(account["id"], account["email"], "", "", "", "failed", reason, time.time())

    def _scan_account(self, account: dict, manual: bool) -> None:
        cfg = self.settings
        ident = account["id"]
        credentials = {**account, "password": self.vault.decrypt(account["password_encrypted"])}
        errors = 0
        with imap_client.inbox(credentials, cfg.timeout) as box:
            uids = box.unseen()
            seen = self.store.already_seen(ident, box.uidvalidity, uids)
            pending = [uid for uid in uids if uid not in seen]
            # If the front of a full batch keeps failing, give later mail a
            # turn and wrap back around. The cursor is only a scheduling hint.
            validity, cursor = self._cursor.get(ident, ("", 0))
            if validity == box.uidvalidity and len(pending) > cfg.batch_size:
                pending = [uid for uid in pending if uid > cursor] + [uid for uid in pending if uid <= cursor]
            for uid in pending[:cfg.batch_size]:
                if self._stop.is_set() or (self.paused and not manual):
                    return
                self._cursor[ident] = (box.uidvalidity, uid)
                mail = None
                try:
                    mail = box.fetch(uid, cfg.max_bytes)
                    # Detect disabling/editing while blocked in network I/O.
                    if self._stop.is_set() or (self.paused and not manual) or self.store.account(ident) != account:
                        return
                    if not self.store.claim(ident, box.uidvalidity, uid):
                        continue
                    result = self.processor.process(credentials, mail)
                    errors += any(o["action"] == "failed" for o in result["outcomes"])
                except (imap_client.TooLarge, imap_client.InvalidMessage) as exc:
                    if self.store.claim(ident, box.uidvalidity, uid):
                        action = "skipped" if isinstance(exc, imap_client.TooLarge) else "failed"
                        errors += action == "failed"
                        self.store.add_log(ident, account["email"], "", f"UID {uid}", "", action, str(exc), time.time())
                except NotFound:
                    raise
                except Exception as exc:
                    # A failed fetch is unclaimed and eligible for a later poll. Once
                    # claimed, retrying after a crash could resend an accepted message.
                    errors += 1
                    logging.warning("Account %d UID %d failed (%s)", ident, uid, type(exc).__name__)
                    reason = str(exc) if isinstance(exc, MailError) else "单封邮件处理失败"
                    self.store.add_log(
                        ident, account["email"], mail.sender_email if mail else "",
                        mail.subject if mail else f"UID {uid}", "", "failed", reason, time.time(),
                    )
        if self.store.account(ident) == account:
            self.store.set_status(
                ident, "error" if errors else "ok",
                f"{errors} 封处理失败，见执行日志" if errors else "IMAP 巡检成功",
            )
