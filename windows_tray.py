"""Windows desktop integration. The tray thread only sends actions to the launcher."""
from __future__ import annotations

import ctypes as C
import logging
from collections import deque
from collections.abc import Callable
from pathlib import Path
import sys
import threading

if sys.platform == "win32":
    from ctypes import wintypes as W
    import winreg
else:
    winreg = None


_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_VALUE = "MailRelay.Desktop"


def _startup_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --tray'
    python = Path(sys.executable)
    windowed = python.with_name("pythonw.exe")
    script = Path(__file__).resolve().with_name("desktop.py")
    return f'"{windowed if windowed.is_file() else python}" "{script}" --tray'


def _read_startup() -> str | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            value, kind = winreg.QueryValueEx(key, _RUN_VALUE)
            return value if kind == winreg.REG_SZ else ""
    except FileNotFoundError:
        return None


def autostart_enabled() -> bool:
    """Report registration for this executable, never the presence of the Run key alone."""
    return winreg is not None and (_read_startup() or "").casefold() == _startup_command().casefold()


def set_autostart(enabled: bool) -> None:
    """Change only the current user's MailRelay value, on explicit opt-in."""
    if winreg is None:
        raise OSError("Windows only")
    command = _startup_command()
    existing = _read_startup()
    if existing is not None and existing.casefold() != command.casefold():
        # A moved portable executable may have left an obsolete entry. Never
        # overwrite an unrelated application's command that happens to use our name.
        if not existing.casefold().endswith(('\\mailrelay-windows-x64.exe" --tray', '\\desktop.py" --tray')):
            raise FileExistsError(_RUN_VALUE)
    if enabled:
        if len(command.encode("utf-16-le")) > 260 * 2:
            raise OSError("路径过长，请移至较短路径。 / Windows startup command exceeds 260 characters.")
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, _RUN_VALUE, 0, winreg.REG_SZ, command)
    elif existing is not None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, _RUN_VALUE)
        except FileNotFoundError:
            return  # Already removed by Windows or another user action.


def _limited(text: str, capacity: int) -> str:
    """Reserve the terminating WCHAR and avoid splitting supplementary characters."""
    data = text.replace("\x00", " ").encode("utf-16-le", errors="replace")
    return data[:2 * (capacity - 1)].decode("utf-16-le", errors="ignore")


def _items(paused: bool) -> tuple[tuple[str, str], ...]:
    return (
        ("open", "打开管理台 / Open dashboard"),
        ("show", "显示启动器 / Show launcher"),
        ("resume", "恢复检查 / Resume polling") if paused else ("pause", "暂停检查 / Pause polling"),
        ("quit", "退出 / Quit"),
    )


_WM_ICON, _WM_REFRESH, _WM_NOTIFY, _WM_STOP = range(0x8001, 0x8005)
_NIM_ADD, _NIM_MODIFY, _NIM_DELETE = 0, 1, 2
_NIF_MESSAGE, _NIF_ICON, _NIF_TIP, _NIF_INFO = 1, 2, 4, 16
_ICON_ID = 1


if sys.platform == "win32":
    # LRESULT, WPARAM, LPARAM, handles and menu IDs are pointer-sized on Win64.
    _WNDPROC = C.WINFUNCTYPE(C.c_ssize_t, W.HWND, W.UINT, W.WPARAM, W.LPARAM)

    class _WindowClass(C.Structure):
        _fields_ = [
            ("style", W.UINT), ("lpfnWndProc", _WNDPROC), ("cbClsExtra", C.c_int),
            ("cbWndExtra", C.c_int), ("hInstance", W.HINSTANCE), ("hIcon", W.HICON),
            ("hCursor", W.HANDLE), ("hbrBackground", W.HBRUSH),
            ("lpszMenuName", W.LPCWSTR), ("lpszClassName", W.LPCWSTR),
        ]

    class _IconData(C.Structure):
        _fields_ = [
            ("cbSize", W.DWORD), ("hWnd", W.HWND), ("uID", W.UINT), ("uFlags", W.UINT),
            ("uCallbackMessage", W.UINT), ("hIcon", W.HICON), ("szTip", W.WCHAR * 128),
            ("dwState", W.DWORD), ("dwStateMask", W.DWORD), ("szInfo", W.WCHAR * 256),
            ("uTimeout", W.UINT), ("szInfoTitle", W.WCHAR * 64), ("dwInfoFlags", W.DWORD),
            ("guidItem", W.DWORD * 4), ("hBalloonIcon", W.HICON),
        ]

    def _bind(dll: C.WinDLL, name: str, result: object, *args: object):
        fn = getattr(dll, name)
        fn.restype = result
        fn.argtypes = args
        return fn

    _kernel = C.WinDLL("kernel32", use_last_error=True)
    _user = C.WinDLL("user32", use_last_error=True)
    _shell = C.WinDLL("shell32", use_last_error=True)
    _module = _bind(_kernel, "GetModuleHandleW", W.HMODULE, W.LPCWSTR)
    _register = _bind(_user, "RegisterClassW", W.ATOM, C.POINTER(_WindowClass))
    _unregister = _bind(_user, "UnregisterClassW", W.BOOL, W.LPCWSTR, W.HINSTANCE)
    _register_message = _bind(_user, "RegisterWindowMessageW", W.UINT, W.LPCWSTR)
    _create = _bind(_user, "CreateWindowExW", W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD,
                    C.c_int, C.c_int, C.c_int, C.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID)
    _destroy = _bind(_user, "DestroyWindow", W.BOOL, W.HWND)
    _default_proc = _bind(_user, "DefWindowProcW", C.c_ssize_t, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
    _get = _bind(_user, "GetMessageW", C.c_int, W.LPMSG, W.HWND, W.UINT, W.UINT)
    _dispatch = _bind(_user, "DispatchMessageW", C.c_ssize_t, W.LPMSG)
    _post = _bind(_user, "PostMessageW", W.BOOL, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
    _post_quit = _bind(_user, "PostQuitMessage", None, C.c_int)
    _extract = _bind(_shell, "ExtractIconExW", W.UINT, W.LPCWSTR, C.c_int,
                     C.POINTER(W.HICON), C.POINTER(W.HICON), W.UINT)
    _destroy_icon = _bind(_user, "DestroyIcon", W.BOOL, W.HICON)
    _notify_icon = _bind(_shell, "Shell_NotifyIconW", W.BOOL, W.DWORD, C.POINTER(_IconData))
    _popup = _bind(_user, "CreatePopupMenu", W.HMENU)
    _append = _bind(_user, "AppendMenuW", W.BOOL, W.HMENU, W.UINT, C.c_size_t, W.LPCWSTR)
    _cursor = _bind(_user, "GetCursorPos", W.BOOL, W.LPPOINT)
    _foreground = _bind(_user, "SetForegroundWindow", W.BOOL, W.HWND)
    _track = _bind(_user, "TrackPopupMenu", C.c_int, W.HMENU, W.UINT, C.c_int, C.c_int,
                   C.c_int, W.HWND, W.LPRECT)
    _destroy_menu = _bind(_user, "DestroyMenu", W.BOOL, W.HMENU)


class Tray:
    """Native notification area. The callback runs off the Tk thread (use a queue)."""

    def __init__(self, callback: Callable[[str], None]):
        self._callback = callback
        self._paused = False
        self._pending: deque[tuple[str, str]] = deque(maxlen=1)
        self._hwnd: int | None = None
        self._ready = threading.Event()
        self._closed = threading.Event()
        self._error: Exception | None = None
        self._thread = threading.Thread(target=self._run, name="MailRelay tray", daemon=True)

    def start(self) -> None:
        if sys.platform != "win32":
            raise OSError("The Windows notification area is unavailable")
        self._thread.start()
        if not self._ready.wait(8):
            self.close()
            raise TimeoutError("Windows notification area did not respond")
        if self._error:
            raise OSError("Could not create the Windows tray icon") from self._error

    def set_paused(self, paused: bool) -> None:
        if self._paused != paused:
            self._paused = paused
            if self._hwnd and not self._closed.is_set():
                _post(self._hwnd, _WM_REFRESH, 0, 0)

    def notify(self, title: str, message: str) -> None:
        if self._hwnd and not self._closed.is_set():
            self._pending.append((_limited(title, 64), _limited(message, 256)))
            _post(self._hwnd, _WM_NOTIFY, 0, 0)

    def close(self) -> None:
        self._closed.set()
        if self._hwnd:
            _post(self._hwnd, 0x001F, 0, 0)  # WM_CANCELMODE releases an active popup.
            _post(self._hwnd, _WM_STOP, 0, 0)
        if self._thread.is_alive() and self._thread is not threading.current_thread():
            self._thread.join(timeout=3)

    def _menu(self, hwnd: int) -> None:
        point = W.POINT()
        if not _cursor(C.byref(point)):
            return
        menu = _popup()
        if not menu:
            return
        items = _items(self._paused)
        try:
            for index, (action, label) in enumerate(items, start=1):
                if action == "quit":
                    _append(menu, 0x0800, 0, None)  # MF_SEPARATOR
                _append(menu, 0, index, label)
            _foreground(hwnd)
            # TPM_RETURNCMD | TPM_NONOTIFY | TPM_RIGHTBUTTON
            selected = _track(menu, 0x0182, point.x, point.y, 0, hwnd, None)
            _post(hwnd, 0, 0, 0)  # Ensure the next menu can also be dismissed.
            if 1 <= selected <= len(items) and not self._closed.is_set():
                self._callback(items[selected - 1][0])
        finally:
            _destroy_menu(menu)

    def _icon_message(self, hwnd: int, event: int) -> None:
        if event in (0x0203, 0x0405):  # WM_LBUTTONDBLCLK / NIN_BALLOONUSERCLICK
            self._callback("open")
        elif event in (0x0205, 0x007B):  # WM_RBUTTONUP / WM_CONTEXTMENU
            self._menu(hwnd)

    def _update(self, operation: int, flags: int, notice: tuple[str, str] | None = None) -> bool:
        data = _IconData(cbSize=C.sizeof(_IconData), hWnd=self._hwnd, uID=_ICON_ID, uFlags=flags)
        data.hIcon = self._icon
        data.uCallbackMessage = _WM_ICON
        data.szTip = "MailRelay · 已暂停 / Paused" if self._paused else "MailRelay · 运行中 / Running"
        if notice:
            data.szInfoTitle, data.szInfo = notice
            data.dwInfoFlags = 0x82  # NIIF_WARNING | NIIF_RESPECT_QUIET_TIME
        return bool(_notify_icon(operation, C.byref(data)))

    def _proc(self, hwnd: int, msg: int, wp: int, lp: int) -> int:
        try:
            if msg == _WM_STOP:
                _post_quit(0)
            elif msg == _WM_ICON and wp == _ICON_ID:
                self._icon_message(hwnd, lp)
            elif msg == self._restart and self._hwnd:
                self._add()
            elif msg == _WM_REFRESH:
                self._update(_NIM_MODIFY, _NIF_TIP)
            elif msg == _WM_NOTIFY and self._pending:
                self._update(_NIM_MODIFY, _NIF_INFO, self._pending.pop())
            elif msg == 0x0010:  # WM_CLOSE
                self._callback("quit")
            else:
                return _default_proc(hwnd, msg, wp, lp)
        except Exception as exc:
            # Never unwind a Python exception across a native callback.
            logging.warning("Tray callback failed (%s)", type(exc).__name__)
        return 0

    def _add(self) -> None:
        if not self._update(_NIM_ADD, _NIF_ICON | _NIF_MESSAGE | _NIF_TIP):
            raise OSError("Shell_NotifyIconW failed")

    def _run(self) -> None:
        try:
            self._pump()
        except Exception as exc:
            self._error = exc
            if self._ready.is_set() and not self._closed.is_set():
                self._callback("show")
        finally:
            self._ready.set()

    def _pump(self) -> None:
        instance = _module(None)
        name = f"MailRelay.Tray.{id(self):x}"
        self._restart = _register_message("TaskbarCreated")
        # Keep the callback alive until after UnregisterClassW.
        window_class = _WindowClass(lpfnWndProc=_WNDPROC(self._proc), hInstance=instance, lpszClassName=name)
        if not self._restart or not _register(C.byref(window_class)):
            raise C.WinError(C.get_last_error())
        self._icon = W.HICON()
        try:
            # An invisible top-level window receives Explorer's TaskbarCreated broadcasts.
            self._hwnd = _create(0, name, "MailRelay", 0x80000000, 0, 0, 0, 0, None, None, instance, None)
            if not self._hwnd:
                raise C.WinError(C.get_last_error())
            source = sys.executable if getattr(sys, "frozen", False) else str(Path(__file__).parent / "scripts" / "MailRelay.ico")
            if _extract(source, 0, None, C.byref(self._icon), 1) != 1 or not self._icon:
                raise OSError("Could not extract the MailRelay icon")
            self._add()
            self._ready.set()
            message = W.MSG()
            while not self._closed.is_set():
                result = _get(C.byref(message), None, 0, 0)
                if result < 0:
                    raise C.WinError(C.get_last_error())
                if not result:
                    break
                _dispatch(C.byref(message))
        finally:
            if self._hwnd:
                self._update(_NIM_DELETE, 0)
                _destroy(self._hwnd)
                self._hwnd = None
            if self._icon:
                _destroy_icon(self._icon)
            _unregister(name, instance)
