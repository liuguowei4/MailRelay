"""Windows desktop launcher. The executable contains the application, never its profile."""
from __future__ import annotations

import asyncio
import errno
import json
import logging
import os
from pathlib import Path
from queue import SimpleQueue
import socket
import ssl
import sys
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from urllib.request import ProxyHandler, build_opener
import webbrowser

import uvicorn

from config import VERSION, Settings
from desktop_ui import show_launcher
from main import create_app


HOST = "127.0.0.1"
MODE_FILE = "desktop-mode.txt"
OPEN_REQUEST = "open-dashboard.request"


def desktop_dir() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base / "MailRelay"


@contextmanager
def single_instance(folder: Path) -> Iterator[bool]:
    """A process lock survives browser closes and is released by the OS on a crash."""
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (folder / "desktop.lock").open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN):
                raise
            # The first instance opens its own known URL. Never trust a URL read from disk.
            (folder / OPEN_REQUEST).touch()
            yield False
        else:
            yield True


def reserve_socket(port: int) -> socket.socket:
    """Reserve a loopback port before the application can start its polling worker."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name == "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind((HOST, port))
        except OSError as exc:
            if not port or exc.errno not in (errno.EADDRINUSE, errno.EACCES):
                raise
            sock.bind((HOST, 0))
        sock.listen()
        return sock
    except OSError:
        sock.close()
        raise


def is_dry_run(folder: Path) -> bool:
    try:
        return (folder / MODE_FILE).read_bytes().strip() != b"live"
    except FileNotFoundError:
        return True


class LocalService(threading.Thread):
    def __init__(self, folder: Path, port: int = 8080) -> None:
        super().__init__(name="MailRelay", daemon=False)
        self.folder = folder
        self.open_request = folder / OPEN_REQUEST
        self.events: SimpleQueue[str] = SimpleQueue()
        self.loop: asyncio.AbstractEventLoop | None = None
        self.sock = reserve_socket(port)
        try:
            settings = Settings(
                desktop=True, data_dir=folder, host=HOST, port=self.sock.getsockname()[1],
                dry_run=is_dry_run(folder),
            )
            self.url = f"http://{HOST}:{settings.port}/"
            app = create_app(settings)
            self.worker = app.state.worker
            self.worker.health.emit = self.events.put
            self.server = uvicorn.Server(uvicorn.Config(
                app, host=HOST, port=settings.port, log_config=None, access_log=False,
                loop="asyncio", http="h11", ws="none", lifespan="on", workers=1, proxy_headers=False,
            ))
        except Exception:
            self.sock.close()
            raise
        self.error: str | None = None

    def run(self) -> None:
        with self.sock:
            try:
                asyncio.run(self._serve())
            except (Exception, SystemExit) as exc:
                self.error = type(exc).__name__

    async def _serve(self) -> None:
        self.loop = asyncio.get_running_loop()
        await self.server.serve(sockets=[self.sock])

    def pause(self, paused: bool) -> None:
        # asyncio.Event must be woken on the service's event loop, never from Tk.
        if self.loop and self.loop.is_running():
            self.loop.call_soon_threadsafe(self.worker.pause, paused)

    def switch_mode(self, dry_run: bool, *, new_only: bool = True) -> None:
        target = self.folder / MODE_FILE
        temp = target.with_suffix(".tmp")
        temp.write_bytes(b"dry-run\n" if dry_run else b"live\n")
        # Publish the file after installing the boundary, before enabling any dispatch.
        def persist() -> None:
            temp.replace(target)

        self.worker.set_dry_run(dry_run, new_only=new_only, persist=persist)

    def stop(self) -> None:
        # Uvicorn awaits FastAPI lifespan shutdown, which waits for the current delivery.
        self.server.should_exit = True


def smoke_test() -> None:
    """Verify a clean, offline installation without touching a user's profile."""
    tls = ssl.create_default_context()
    if not tls.check_hostname or tls.verify_mode != ssl.CERT_REQUIRED:
        raise RuntimeError("TLS certificate verification is unavailable")
    if getattr(sys, "frozen", False):
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        root.update_idletasks()
        root.destroy()
    with tempfile.TemporaryDirectory() as tmp:
        with single_instance(Path(tmp)):
            service = LocalService(Path(tmp), 0)
            service.start()
            try:
                deadline = time.monotonic() + 20
                while not service.server.started:
                    if not service.is_alive() or time.monotonic() >= deadline:
                        raise RuntimeError("Desktop server startup failed")
                    time.sleep(0.05)
                opener = build_opener(ProxyHandler({}))

                def get(path: str) -> bytes:
                    with opener.open(service.url + path, timeout=5) as response:
                        return response.read()

                assets = (
                    "", "i18n.js", "server-messages.js", "backups.js", "app.js", "app.css",
                    "icons.svg", "editor.js", "cooldown.js", "templates.css", "templates.js",
                    "protection.css", "protection.js", "schedule.js",
                    "logs.css", "logs.js", "reports.css", "reports.js", "retention.js",
                    "failures.css", "failures.js", "conflicts.js", "updates.js",
                )
                if not all(get(path) for path in assets):
                    raise RuntimeError("Missing dashboard assets")
                if any(json.loads(get("api/" + name)) for name in ("accounts", "rules", "templates")):
                    raise RuntimeError("Unexpected desktop profile")
                if json.loads(get("api/senders"))["entries"] or json.loads(get("api/cooldowns"))["total"]:
                    raise RuntimeError("Unexpected sender records")
                if json.loads(get("api/logs/page"))["total"] or json.loads(get("api/reports"))["totals"]["total"]:
                    raise RuntimeError("Unexpected log records")
                if json.loads(get("api/logs/retention"))["days"] is not None:
                    raise RuntimeError("Automatic cleanup must be off by default")
                overview = json.loads(get("api/overview"))
                if overview["health"]["active"] or json.loads(get("api/failures"))["total"]:
                    raise RuntimeError("Unexpected alerts in an empty profile")
                if overview["version"] != VERSION or not overview["dry_run"]:
                    raise RuntimeError("Desktop must start in dry run")
                for paused in (True, False):
                    service.pause(paused)
                    deadline = time.monotonic() + 4
                    while json.loads(get("api/overview"))["paused"] != paused:
                        if time.monotonic() > deadline:
                            raise RuntimeError("Could not change polling from the desktop")
                        time.sleep(0.05)
            finally:
                service.stop()
                service.join()
            if service.error:
                raise RuntimeError("Desktop server shutdown failed")


def main() -> int:
    if sys.argv[1:] == ["--smoke-test"]:
        try:
            smoke_test()
        except Exception:
            # A traceback dialog in a windowed build would block unattended CI.
            if sys.stderr is not None:
                import traceback
                traceback.print_exc()
            return 1
        return 0
    if sys.argv[1:] not in ([], ["--tray"]):
        return 2
    import tkinter as tk
    from tkinter import messagebox

    folder = desktop_dir()
    root = tk.Tk()
    root.withdraw()
    try:
        with single_instance(folder) as first:
            if first:
                service = LocalService(folder)
                service.start()
                try:
                    show_launcher(root, service, start_hidden="--tray" in sys.argv, open_url=webbrowser.open)
                finally:
                    service.stop()
                    service.join()
    except Exception as exc:
        messagebox.showerror(
            "MailRelay",
            f"无法启动，请检查数据目录权限和原密钥 master.key。\n"
            f"Startup failed ({type(exc).__name__}). Check folder permissions and the original master.key.\n{folder}",
            parent=root,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
