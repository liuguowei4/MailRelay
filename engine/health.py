"""One alert per incident and channel, shared by the dashboard and desktop."""
import logging
import time
from collections import deque
from collections.abc import Callable
from threading import Lock


class HealthAlerts:
    """Keep only current issues and the latest recoveries for this process.

    A successful IMAP check says nothing about a failed SMTP submission.
    Neither addresses nor message content are necessary to signal a transition.
    """

    def __init__(self, emit: Callable[[str], None] | None = None) -> None:
        self.emit = emit
        self._lock = Lock()
        self._failures: dict[int, int] = {}
        self._current: dict[tuple[int, str], dict] = {}
        self._resolved: deque[dict] = deque(maxlen=20)

    def record(self, account_id: int, event: str) -> None:
        channel = "smtp" if event in {"send", "smtp_auth", "sent", "smtp_ok"} else "imap"
        key = (account_id, channel)
        with self._lock:
            previous = self._current.get(key)
            if event in {"ok", "sent", "smtp_ok"}:
                if channel == "imap":
                    self._failures.pop(account_id, None)
                # A sign-in probe cannot prove that message submission works.
                if not previous or (event == "smtp_ok" and previous["event"] != "smtp_auth"):
                    return
                del self._current[key]
                self._resolved.appendleft({**previous, "recovered_at": time.time()})
                notice = "smtp_recovered" if channel == "smtp" else "recovered"
            else:
                if event == "error":
                    count = self._failures.get(account_id, 0) + 1
                    self._failures[account_id] = count
                    if count < 3:
                        return
                if previous and (previous["event"] == event or event in {"error", "send"}):
                    return
                self._current[key] = {
                    "account_id": account_id, "event": event, "started_at": time.time(),
                }
                notice = event
        if self.emit:
            try:
                self.emit(notice)
            except Exception as exc:
                logging.warning("Desktop notification failed (%s)", type(exc).__name__)

    def forget(self, account_id: int) -> None:
        with self._lock:
            self._failures.pop(account_id, None)
            for channel in ("imap", "smtp"):
                self._current.pop((account_id, channel), None)
            self._resolved = deque(
                (row for row in self._resolved if row["account_id"] != account_id), maxlen=20,
            )

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "active": sorted(self._current.values(), key=lambda x: x["started_at"], reverse=True),
                "recovered": list(self._resolved),
            }
