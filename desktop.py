"""Windows desktop launcher. The executable contains the application, never its profile."""
from __future__ import annotations

import errno
import json
import logging
import os
from pathlib import Path
import socket
import ssl
import sys
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING
from urllib.request import ProxyHandler, build_opener
import webbrowser

import uvicorn

from config import Settings
from main import create_app

if TYPE_CHECKING:
    import tkinter as tk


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
        self.sock = reserve_socket(port)
        try:
            settings = Settings(
                desktop=True, data_dir=folder, host=HOST, port=self.sock.getsockname()[1],
                dry_run=is_dry_run(folder),
            )
            self.url = f"http://{HOST}:{settings.port}/"
            app = create_app(settings)
            self.worker = app.state.worker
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
                self.server.run(sockets=[self.sock])
            except (Exception, SystemExit) as exc:
                self.error = type(exc).__name__

    def switch_mode(self, dry_run: bool) -> None:
        target = self.folder / MODE_FILE
        temp = target.with_suffix(".tmp")
        temp.write_bytes(b"dry-run\n" if dry_run else b"live\n")
        temp.replace(target)
        self.worker.set_dry_run(dry_run)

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

                if not all(get(path) for path in ("", "app.js", "app.css", "icons.svg", "editor.js", "cooldown.js")):
                    raise RuntimeError("Missing dashboard assets")
                if json.loads(get("api/accounts")) or json.loads(get("api/rules")):
                    raise RuntimeError("Unexpected desktop profile")
                if not json.loads(get("api/overview"))["dry_run"]:
                    raise RuntimeError("Desktop must start in dry run")
            finally:
                service.stop()
                service.join()
            if service.error:
                raise RuntimeError("Desktop server shutdown failed")


def show_launcher(root: tk.Tk, service: LocalService) -> None:
    import tkinter as tk
    from tkinter import messagebox

    root.title("MailRelay")
    if os.name == "nt" and getattr(sys, "frozen", False):
        try:
            root.iconbitmap(default=sys.executable)
        except tk.TclError:
            logging.debug("Windows could not load the executable icon")
    root.resizable(False, False)
    root.configure(bg="white")
    panel = tk.Frame(root, background="white", padx=26, pady=22)
    panel.pack(fill="both", expand=True)
    panel.columnconfigure(0, weight=1)
    font = ("Microsoft YaHei UI", 10)

    def label(text: str, row: int) -> tk.Label:
        widget = tk.Label(panel, text=text, font=font, bg="white", fg="#536079", anchor="w", justify="left")
        widget.grid(row=row, column=0, sticky="ew", pady=(0, 10))
        return widget

    label("MailRelay", 0).configure(font=("Segoe UI", 19, "bold"), fg="#241e66")
    status = label("正在启动  ·  Starting…", 1)
    label(service.url, 2).configure(font=("Consolas", 12), fg="#252e41")
    buttons = tk.Frame(panel, background="white")
    buttons.grid(row=3, column=0, sticky="ew", pady=(4, 16))
    note = label("请保持此窗口运行，最小化后仍会检查邮件。\nKeep this window open. Closing it stops MailRelay.", 4)
    note.configure(font=("Microsoft YaHei UI", 9))
    ready = closing = False

    def open_dashboard() -> None:
        if service.is_alive() and not closing and not webbrowser.open(service.url):
            messagebox.showinfo("MailRelay", f"请在浏览器中打开 / Open in your browser\n{service.url}", parent=root)

    def update_mode() -> None:
        if service.worker.settings.dry_run:
            status.configure(text="●  全局演练  ·  Dry run", fg="#a0590c")
            change.configure(text="切换到实发 / Enable live sending")
        else:
            status.configure(text="●  实发模式  ·  Live sending", fg="#047857")
            change.configure(text="切换到演练 / Use dry run")

    def switch_mode() -> None:
        dry_run = not service.worker.settings.dry_run
        if not dry_run and not messagebox.askyesno(
            "开启实发 / Enable live sending",
            "已启用且关闭演练的规则将真实发送邮件，包括尚未处理的未读邮件。"
            "此设置在重启后保留。确定开启？\n\n"
            "Enabled rules with dry run off can send replies and forwards, including for existing "
            "unread mail. This setting persists after restart. Continue?",
            icon="warning", default="no", parent=root,
        ):
            return
        try:
            service.switch_mode(dry_run)
        except OSError:
            messagebox.showerror("MailRelay", f"无法保存设置 / Could not save settings\n{service.folder}", parent=root)
            return
        update_mode()

    actions = dict(font=font, padx=12, pady=7, borderwidth=0, state="disabled", cursor="hand2")
    open_button = tk.Button(
        buttons, text="打开管理台 / Open dashboard", command=open_dashboard, bg="#5046e5", fg="white", **actions,
    )
    open_button.pack(side="left")
    change = tk.Button(buttons, command=switch_mode, bg="#eef0ff", fg="#3730a3", **actions)
    change.pack(side="left", padx=(10, 0))
    change.configure(text="切换到实发 / Enable live sending")

    def close() -> None:
        nonlocal closing
        closing = True
        status.configure(text="正在等待本次处理结束  ·  Finishing current work…")
        open_button.configure(state="disabled")
        change.configure(state="disabled")
        service.stop()

    def monitor() -> None:
        nonlocal ready
        if not service.is_alive():
            if not closing or service.error:
                messagebox.showerror("MailRelay", "本地服务已意外停止。\nThe local service stopped unexpectedly.", parent=root)
            root.destroy()
            return
        if not closing and service.server.started:
            request = service.folder / OPEN_REQUEST
            if not ready or request.exists():
                request.unlink(missing_ok=True)
                ready = True
                update_mode()
                open_button.configure(state="normal")
                change.configure(state="normal")
                root.deiconify()
                root.lift()
                open_dashboard()
        root.after(500, monitor)

    root.protocol("WM_DELETE_WINDOW", close)
    root.deiconify()
    root.after(100, monitor)
    root.mainloop()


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
    if sys.argv[1:]:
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
                    show_launcher(root, service)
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
