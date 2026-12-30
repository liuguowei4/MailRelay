"""One scan at a time, with bounded concurrency across independent mailboxes."""
import asyncio
import logging
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event, Lock

from config import Settings
from config.secrets import Vault
from engine.health import HealthAlerts
from engine.processor import Processor
from mailer import AuthenticationError, MailError, imap_client
from storage import NotFound, Store, retention


class Worker:
    def __init__(self, store: Store, vault: Vault, settings: Settings):
        self.store = store
        self.vault = vault
        self.settings = settings
        self.processor = Processor(store, settings)
        self.health = HealthAlerts()
        self.on_health: Callable[[int, str], None] | None = None
        self._policy_lock = Lock()
        self.paused = False
        self.scanning = False
        self.last_scan: float | None = None
        self._stop = Event()
        self._wake = asyncio.Event()
        self._manual = False
        self._cursor: dict[int, tuple[str, int]] = {}

    def set_dry_run(
        self, enabled: bool, *, new_only: bool | None = None, persist: Callable[[], None] | None = None,
    ) -> None:
        """Switch policy atomically with respect to claims, without waiting for network I/O."""
        with self._policy_lock:
            switching = enabled != self.settings.dry_run
            settings = replace(self.settings, dry_run=enabled)
            processor = Processor(self.store, settings)
            if switching and not enabled and new_only is not None:
                self.store.reset_new_only(new_only)
            # Commit the account protections before publishing the mode file.
            # A failed replace leaves the old processor and mode in effect.
            if persist is not None:
                persist()
            if not switching:
                return
            # A scan that already claimed a message keeps the *old* processor.
            # Never mutate its settings and turn an in-flight preview into a send.
            self.processor = processor
            self.settings = settings

    def pending_summary(self) -> tuple[int, int]:
        """Return unclaimed unread mail and the number of enabled accounts with no count."""
        return self.store.pending_summary()

    def _cancelled(self, processor: Processor, manual: bool) -> bool:
        return processor is not self.processor or self._stop.is_set() or (self.paused and not manual)

    def _notify(self, ident: int, health: str) -> None:
        callback = self.on_health
        if callback is not None:
            try:
                callback(ident, health)
            except Exception as exc:
                logging.warning("Account %d health callback failed (%s)", ident, type(exc).__name__)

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
        try:
            retention.run_due(self.store, self.settings.timezone)
        except Exception as exc:
            # Maintenance must not stop mailbox checks. A later scan retries the cleanup.
            logging.warning("Log retention failed (%s)", type(exc).__name__)
        with self._policy_lock:
            processor = self.processor
        accounts = [a for a in self.store.accounts() if a["enabled"]]
        self._cursor = {a["id"]: self._cursor[a["id"]] for a in accounts if a["id"] in self._cursor}
        if not accounts:
            return

        def poll(account: dict) -> str | None:
            if self._cancelled(processor, manual):
                return None
            try:
                return self._scan_account(account, manual, processor)
            except NotFound:
                logging.info("Account removed during scan")
                return None
            except Exception as exc:
                if self._cancelled(processor, manual):
                    return None
                logging.warning("Account %d scan failed (%s)", account["id"], type(exc).__name__)
                reason = str(exc) if isinstance(exc, MailError) else "巡检异常，请检查配置与密钥"
                if not self.store.set_status(
                    account["id"], "error", reason, generation=account["scan_generation"], unknown_pending=True,
                ):
                    return None
                self.store.add_log(account["id"], account["email"], "", "", "", "failed", reason, time.time())
                health = "auth" if isinstance(exc, AuthenticationError) else "error"
                self.health.record(account["id"], health)
                return health

        # Only the compatibility callback runs in account order. IMAP and
        # SMTP alerts are emitted immediately on the individual polling thread.
        slots = min(len(accounts), processor.settings.scan_workers)
        if slots == 1:
            for account in accounts:
                if state := poll(account):
                    self._notify(account["id"], state)
            return
        with ThreadPoolExecutor(max_workers=slots, thread_name_prefix="mailbox") as pool:
            for account, state in zip(accounts, pool.map(poll, accounts)):
                if state:
                    self._notify(account["id"], state)

    def _scan_account(self, account: dict, manual: bool, processor: Processor) -> str | None:
        cfg = processor.settings
        ident = account["id"]
        credentials = {**account, "password": self.vault.decrypt(account["password_encrypted"])}
        errors = 0
        auth_failed = False
        fetch_failed = False
        sent = smtp_failed = False
        with imap_client.inbox(credentials, cfg.timeout) as box:
            baseline = None
            if account["new_only"]:
                if account["baseline_uidvalidity"] == box.uidvalidity and account["baseline_uidnext"] is not None:
                    baseline = account["baseline_uidnext"]
                else:
                    baseline = box.uidnext
                    self._cursor.pop(ident, None)
            uids = box.unseen()
            unread = None
            if account["include_read"] and baseline is not None:
                # Keep the desktop live-mode estimate strictly about unread
                # backlog. The delivery candidates include read mail as well.
                unread = set(uids)
                uids = box.arrivals(baseline)
            if self._cancelled(processor, manual):
                return None
            pending = self.store.begin_scan(
                ident, account["scan_generation"], box.uidvalidity, uids, baseline, unread=unread,
            )
            if pending is None:
                return None
            account["scan_generation"] += 1
            # If the front of a full batch keeps failing, give later mail a
            # turn and wrap back around. The cursor is only a scheduling hint.
            validity, cursor = self._cursor.get(ident, ("", 0))
            if validity == box.uidvalidity and len(pending) > cfg.batch_size:
                pending = [uid for uid in pending if uid > cursor] + [uid for uid in pending if uid <= cursor]
            for uid in pending[:cfg.batch_size]:
                if self._cancelled(processor, manual):
                    return None
                self._cursor[ident] = (box.uidvalidity, uid)
                mail = None
                try:
                    malformed = None
                    try:
                        mail = box.fetch(uid, cfg.max_bytes)
                    except (imap_client.TooLarge, imap_client.InvalidMessage) as exc:
                        malformed = exc
                    # Check mode, configuration generation, boundary and UID before
                    # committing a claim. No network operation runs under this lock.
                    with self._policy_lock:
                        if self._cancelled(processor, manual) or not self.store.claim(
                            ident, box.uidvalidity, uid, generation=account["scan_generation"],
                            unread=unread is None or uid in unread,
                        ):
                            return None
                    if malformed:
                        action = "skipped" if isinstance(malformed, imap_client.TooLarge) else "failed"
                        errors += action == "failed"
                        self.store.add_log(
                            ident, account["email"], "", f"UID {uid}", "", action, str(malformed), time.time(),
                        )
                        continue
                    result = processor.process(credentials, mail, (box.uidvalidity, uid))
                    errors += any(o["action"] == "failed" for o in result["outcomes"])
                    auth_failed |= result.get("auth_failed", False)
                    if result.get("smtp_failed"):
                        smtp_failed = True
                        self.health.record(ident, "smtp_auth" if result.get("auth_failed") else "send")
                    sent |= any(o["action"] in {"replied", "forwarded"} for o in result["outcomes"])
                except NotFound:
                    raise
                except Exception as exc:
                    # A failed fetch is unclaimed and eligible for a later poll. Once
                    # claimed, retrying after a crash could resend an accepted message.
                    errors += 1
                    fetch_failed |= mail is None
                    auth_failed |= isinstance(exc, AuthenticationError)
                    logging.warning("Account %d UID %d failed (%s)", ident, uid, type(exc).__name__)
                    reason = str(exc) if isinstance(exc, MailError) else "单封邮件处理失败"
                    self.store.add_log(
                        ident, account["email"], mail.sender_email if mail else "",
                        mail.subject if mail else f"UID {uid}", "", "failed", reason, time.time(),
                    )
        if processor is not self.processor:
            return None
        status = "error" if errors else "ok"
        if self.store.set_status(
            ident, status, f"{errors} 封处理失败，见执行日志" if errors else "IMAP 巡检成功",
            generation=account["scan_generation"],
        ):
            self.health.record(ident, "error" if fetch_failed else "ok")
            # A second successful action in a mixed batch is not a recovery.
            if sent and not smtp_failed:
                self.health.record(ident, "sent")
            return "auth" if auth_failed else status
        return None
