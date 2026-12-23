"""Windows controls. Tk owns the UI. The tray and mail threads only queue events."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import logging
import os
from queue import Empty
import sqlite3
import sys
from typing import TYPE_CHECKING

from config import VERSION
from storage import Conflict
import windows_tray

if TYPE_CHECKING:
    import tkinter as tk
    from desktop import LocalService
    from engine.worker import Worker


class HealthAlerts:
    """One notice per incident. Re-arm only after the account recovers."""

    def __init__(self, emit: Callable[[str], None]) -> None:
        self._emit = emit
        self._failures: dict[int, int] = {}
        self._alerted: dict[int, str] = {}

    def record(self, account_id: int, event: str) -> None:
        if event == "ok":
            self._failures.pop(account_id, None)
            self._alerted.pop(account_id, None)
            return
        count = self._failures.get(account_id, 0) + 1
        self._failures[account_id] = count
        previous = self._alerted.get(account_id)
        if event == "auth" and previous != "auth":
            self._alerted[account_id] = "auth"
            self._emit("auth")
        elif count >= 3 and not previous:
            self._alerted[account_id] = "error"
            self._emit("error")


@dataclass(frozen=True)
class LiveReview:
    accounts: int
    rules: int
    replies: int
    forwards: int
    pending: int
    unknown: int

    @classmethod
    def snapshot(cls, worker: Worker) -> LiveReview:
        active = {a["id"] for a in worker.store.accounts() if a["enabled"]}
        rules = [r for r in worker.store.rules(summary=True) if r["enabled"]]
        live = [r for r in rules if not r["dry_run"] and (r["account_id"] is None or r["account_id"] in active)]
        return cls(len(active), len(rules), sum(r["reply_enabled"] for r in live),
                   sum(r["forward_enabled"] for r in live), *worker.pending_summary())


FONT = ("Microsoft YaHei UI", 10)
MUTED = "#536079"
ACCENT = "#5046e5"


def confirm_live(root: tk.Tk, snapshot: LiveReview) -> bool | None:
    """Return True for new mail only, False for backlog or None for cancel."""
    import tkinter as tk

    popup = tk.Toplevel(root, bg="white", padx=24, pady=20)
    popup.withdraw()
    popup.title("实发前检查 / Before going live")
    popup.resizable(False, False)
    popup.transient(root)
    result = None
    scope = tk.BooleanVar(popup, True)
    checked = tk.BooleanVar(popup, False)

    def line(text: str, color: str = MUTED, font: tuple = FONT) -> None:
        tk.Label(popup, text=text, justify="left", anchor="w", fg=color,
                 font=font, bg="white").pack(fill="x", pady=3)

    line("确认开启实发  ·  Enable live sending", "#172137", ("Microsoft YaHei UI", 13, "bold"))
    line(f"已启用邮箱 / Mailboxes   {snapshot.accounts}        已启用规则 / Rules   {snapshot.rules}")
    line(f"实发回复规则 / Auto-reply   {snapshot.replies}        实发转发规则 / Forward   {snapshot.forwards}")
    count = str(snapshot.pending) if not snapshot.unknown else f"≥ {snapshot.pending}"
    line(f"上次巡检未处理未读 / Unprocessed unread at last check   {count}")
    if snapshot.unknown:
        line(f"未取得数量的邮箱 / Mailboxes without a count   {snapshot.unknown}", "#a0590c")
    line("此选择适用于所有邮箱并在重启后保留。\nThis choice applies to all mailboxes and persists after restart.")
    for flag, label in (
        (True, "仅处理下次成功同步后到达的新邮件（推荐）\nNew mail after the next successful sync (recommended)"),
        (False, "也处理尚未处理的历史未读邮件，可能批量发信\nInclude existing unread mail. This may send many messages."),
    ):
        tk.Radiobutton(popup, text=label, value=flag, variable=scope, bg="white", activebackground="white",
                       fg="#172137" if flag else "#a0590c", font=FONT, anchor="w",
                       justify="left").pack(fill="x", pady=6)

    def accept() -> None:
        nonlocal result
        if checked.get():
            result = scope.get()
            popup.destroy()

    tk.Checkbutton(
        popup, text="我已核对回复内容和转发目标\nI checked reply content and forwarding destinations.",
        variable=checked, font=FONT, justify="left", anchor="w", bg="white", activebackground="white",
        command=lambda: enable.configure(state="normal" if checked.get() else "disabled"),
    ).pack(fill="x", pady=10)
    row = tk.Frame(popup, bg="white")
    row.pack(fill="x")
    enable = tk.Button(row, text="确认实发 / Enable", state="disabled", command=accept,
                       bg=ACCENT, fg="white", disabledforeground="#c4c1ff",
                       font=FONT, padx=13, pady=6, borderwidth=0)
    enable.pack(side="right")
    tk.Button(row, text="取消 / Cancel", command=popup.destroy, bg="#eef0ff", fg="#3730a3",
              font=FONT, padx=13, pady=6, borderwidth=0).pack(side="right", padx=10)
    popup.bind("<Escape>", lambda _: popup.destroy())
    popup.update_idletasks()
    x = max(0, (root.winfo_screenwidth() - popup.winfo_reqwidth()) // 2)
    y = max(0, (root.winfo_screenheight() - popup.winfo_reqheight()) // 2 - 24)
    popup.geometry(f"+{x}+{y}")
    popup.deiconify()
    popup.grab_set()
    root.wait_window(popup)
    return result


def show_launcher(root: tk.Tk, service: LocalService, *, start_hidden: bool,
                  open_url: Callable[[str], bool]) -> None:
    import tkinter as tk
    from tkinter import messagebox

    root.title(f"MailRelay {VERSION}")
    if os.name == "nt" and getattr(sys, "frozen", False):
        try:
            root.iconbitmap(default=sys.executable)
        except tk.TclError:
            logging.debug("Windows could not load the executable icon")
    root.resizable(False, False)
    root.configure(bg="white")
    panel = tk.Frame(root, bg="white", padx=25, pady=22)
    panel.pack(fill="both", expand=True)

    tray = windows_tray.Tray(service.events.put)
    try:
        tray.start()
    except OSError:
        logging.warning("System tray unavailable. Keeping the launcher visible.")
        tray = None

    ready = closing = reviewing = False
    hidden_start = start_hidden and tray is not None

    def label(text: str, row: int) -> tk.Label:
        widget = tk.Label(panel, text=text, font=FONT, bg="white", fg=MUTED, anchor="w", justify="left")
        widget.grid(row=row, column=0, sticky="ew", pady=(0, 10))
        return widget

    label("MailRelay", 0).configure(font=("Segoe UI", 19, "bold"), fg="#241e66")
    status = label("正在启动  ·  Starting…", 1)
    label(service.url, 2).configure(font=("Consolas", 12), fg="#252e41")
    buttons = tk.Frame(panel, background="white")
    buttons.grid(row=3, column=0, sticky="ew", pady=(4, 14))

    def show() -> None:
        root.deiconify()
        root.lift()

    def dashboard() -> None:
        if ready and not closing and not open_url(service.url):
            show()
            messagebox.showinfo("MailRelay", f"请在浏览器中打开 / Open in your browser\n{service.url}", parent=root)

    def switch_mode() -> None:
        nonlocal reviewing
        if closing or reviewing:
            return
        reviewing = True
        try:
            if service.worker.settings.dry_run:
                scope = confirm_live(root, LiveReview.snapshot(service.worker))
                if scope is None or closing:
                    return
                service.switch_mode(False, new_only=scope)
            else:
                service.switch_mode(True)
        except (OSError, sqlite3.Error, Conflict):
            messagebox.showerror("MailRelay", "切换失败，请检查数据目录、当前模式和各邮箱的收信范围。\n"
                                 "Change failed. Check the data folder, mode and mailbox settings.", parent=root)
        finally:
            reviewing = False

    def quit_app() -> None:
        nonlocal closing
        if closing:
            return
        closing = True
        status.configure(text="正在等待本次处理结束  ·  Finishing current work…")
        open_button.configure(state="disabled")
        change.configure(state="disabled")
        service.stop()

    def update_startup() -> None:
        try:
            windows_tray.set_autostart(startup.get())
        except (OSError, ValueError):
            startup.set(not startup.get())
            messagebox.showerror("MailRelay", "无法更新登录启动设置。\nCould not change startup settings.", parent=root)

    style = dict(font=FONT, padx=12, pady=7, borderwidth=0, state="disabled", cursor="hand2")
    open_button = tk.Button(buttons, text="打开管理台 / Open dashboard", command=dashboard,
                            bg=ACCENT, fg="white", **style)
    open_button.pack(side="left")
    change = tk.Button(buttons, command=switch_mode, bg="#eef0ff", fg="#3730a3",
                       text="切换到实发 / Enable live sending", **style)
    change.pack(side="left", padx=(10, 0))
    startup = tk.BooleanVar(root, False)
    option = tk.Checkbutton(panel, variable=startup, text="登录 Windows 时启动 / Start at sign-in",
                            bg="white", activebackground="white", anchor="w", fg="#172137",
                            font=FONT, command=update_startup)
    option.grid(row=4, column=0, sticky="w", pady=(0, 8))
    try:
        startup.set(windows_tray.autostart_enabled())
    except (OSError, ValueError):
        option.configure(state="disabled")
    if tray:
        note = "关闭窗口后在托盘继续运行，右键托盘图标可退出。\nClosing hides to tray. Right-click the tray icon to quit."
    else:
        note = "托盘不可用，关闭窗口会停止巡检。\nTray unavailable. Closing the window stops monitoring."
    label(note, 5).configure(font=("Microsoft YaHei UI", 9))
    tk.Button(panel, text="退出程序 / Quit", command=quit_app, bg="#f5f6fb", fg=MUTED,
              borderwidth=0, cursor="hand2", font=FONT, padx=8, pady=4).grid(row=6, column=0, sticky="e")

    def handle_event(event: str) -> None:
        if event == "open":
            dashboard()
        elif event == "show":
            show()
        elif event in ("pause", "resume"):
            service.pause(event == "pause")
        elif event == "quit":
            quit_app()
        elif tray and event in ("auth", "error"):
            # No sender, mailbox, server error or message data on the lock screen.
            message = ("邮箱登录失败，请在管理台检查授权码。\nSign-in failed. Check your app password."
                       if event == "auth" else
                       "邮箱连续三次巡检异常，请查看执行日志。\nThree checks failed. Review the logs.")
            tray.notify("MailRelay", message)

    last_status = None

    def monitor() -> None:
        nonlocal ready, last_status
        if not service.is_alive():
            if not closing or service.error:
                show()
                messagebox.showerror("MailRelay", "本地服务已停止。\nThe local service stopped.", parent=root)
            root.destroy()
            return
        if not closing and service.server.started:
            worker = service.worker
            current = (worker.settings.dry_run, worker.paused)
            if current != last_status:
                dry, paused = current
                title = "全局演练  ·  Dry run" if dry else "实发模式  ·  Live sending"
                if paused:
                    title += "     已暂停 / Paused"
                status.configure(text="●  " + title, fg="#a0590c" if dry or paused else "#047857")
                change.configure(text="切换到实发 / Enable live sending" if dry else "切换到演练 / Use dry run")
                if tray:
                    tray.set_paused(paused)
                last_status = current
            request = service.open_request
            if not ready or request.exists():
                startup_only = not ready and hidden_start and not request.exists()
                request.unlink(missing_ok=True)
                ready = True
                open_button.configure(state="normal")
                change.configure(state="normal")
                if not startup_only:
                    show()
                    dashboard()
            while not closing:
                try:
                    event = service.events.get_nowait()
                except Empty:
                    break
                handle_event(event)
        root.after(350, monitor)

    root.protocol("WM_DELETE_WINDOW", root.withdraw if tray else quit_app)
    if not hidden_start:
        show()
    root.after(100, monitor)
    try:
        root.mainloop()
    finally:
        if tray:
            tray.close()
