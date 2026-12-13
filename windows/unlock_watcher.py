"""Listen for WTS_SESSION_UNLOCK through the Windows Terminal Services API.

The listener only *reports* raw events on the Qt main thread via signals. All
"should we pop up?" decisions live in the scheduler, so the rules are testable
without Windows.

A message-only window lives on a dedicated thread (so the Qt event loop is
never blocked) and is registered with WTSRegisterSessionNotification. A
QAbstractNativeEventFilter is available as a back-up path.

All Win32 entry points get explicit ctypes prototypes: on 64-bit Windows the
default ``ctypes.windll`` prototypes assume ``c_int`` and silently overflow on
handles, which causes "int too long to convert".
"""
from __future__ import annotations

import ctypes
import logging
import sys
import threading
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal

log = logging.getLogger(__name__)

IS_WINDOWS = sys.platform == "win32"

NOTIFY_FOR_THIS_SESSION = 0

WM_WTSSESSION_CHANGE = 0x02B1
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WTS_SESSION_LOCK = 0x7
WTS_SESSION_UNLOCK = 0x8
WTS_SESSION_LOGON = 0x5
WTS_CONSOLE_CONNECT = 0x1
WTS_REMOTE_CONNECT = 0x3

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(
    LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
)


def _event_name(code: int) -> str:
    return {
        WTS_CONSOLE_CONNECT: "WTS_CONSOLE_CONNECT",
        WTS_REMOTE_CONNECT: "WTS_REMOTE_CONNECT",
        WTS_SESSION_LOGON: "WTS_SESSION_LOGON",
        WTS_SESSION_LOCK: "WTS_SESSION_LOCK",
        WTS_SESSION_UNLOCK: "WTS_SESSION_UNLOCK",
    }.get(code, f"WTS_{code}")


def event_kind(code: int) -> str:
    """Map a WTS event code to a coarse kind: unlock / lock / other."""
    if code in (WTS_SESSION_UNLOCK, WTS_CONSOLE_CONNECT, WTS_SESSION_LOGON):
        return "unlock"
    if code == WTS_SESSION_LOCK:
        return "lock"
    return "other"


class _WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", ctypes.c_void_p),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


_GWLP_USERDATA = -21
_WNDPROC_REF = None  # module-level keep-alive


def _install_prototypes(user32, wtsapi32, kernel32) -> None:
    user32.RegisterClassExW.argtypes = [ctypes.POINTER(_WNDCLASSEXW)]
    user32.RegisterClassExW.restype = wintypes.ATOM
    user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
    user32.UnregisterClassW.restype = wintypes.BOOL
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
    ]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.DestroyWindow.restype = wintypes.BOOL
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PostMessageW.restype = wintypes.BOOL
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.SendMessageW.restype = LRESULT
    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    user32.PostQuitMessage.restype = None
    user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    user32.GetMessageW.restype = wintypes.BOOL
    user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.TranslateMessage.restype = wintypes.BOOL
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.restype = LRESULT
    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = LRESULT
    user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
    user32.SetWindowLongPtrW.restype = ctypes.c_void_p
    user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongPtrW.restype = ctypes.c_void_p

    wtsapi32.WTSRegisterSessionNotification.argtypes = [wintypes.HWND, wintypes.DWORD]
    wtsapi32.WTSRegisterSessionNotification.restype = wintypes.BOOL
    wtsapi32.WTSUnRegisterSessionNotification.argtypes = [wintypes.HWND]
    wtsapi32.WTSUnRegisterSessionNotification.restype = wintypes.BOOL

    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    kernel32.WTSGetActiveConsoleSessionId.argtypes = []
    kernel32.WTSGetActiveConsoleSessionId.restype = wintypes.DWORD


class UnlockWatcher(QObject):
    """Qt-signal bridge for Windows session notifications."""

    unlock_received = Signal()           # 本机会话解锁 / 登录 / 控制台连接
    lock_received = Signal()             # 本机会话锁定
    remote_session_connected = Signal()  # RDP 等远程会话连上
    session_changed = Signal()           # 任意会话事件（用于补偿检查）
    started = Signal(bool, str)          # (是否成功, 说明)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._hwnd = None
        self._class_name: str | None = None
        self._native_filter = None
        self.enabled = IS_WINDOWS
        self._console_session_id = 1

    # ------------------------------------------------------------- public
    def start(self) -> None:
        if not self.enabled:
            self.started.emit(False, "非 Windows 平台，解锁监听已禁用")
            return
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="WTS-unlock-watcher", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        hwnd = self._hwnd
        if hwnd and IS_WINDOWS:
            try:
                ctypes.windll.user32.PostMessageW(int(hwnd), WM_CLOSE, 0, 0)
            except Exception:  # noqa: BLE001
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None

    def install_native_filter(self, qapp) -> None:
        """Fallback: also watch messages delivered to Qt's own hidden windows."""
        if not self.enabled or self._native_filter is not None:
            return

        watcher = self

        class _Filter(QAbstractNativeEventFilter):
            def nativeEventFilter(self, event_type, message):  # noqa: N802
                try:
                    name = event_type
                    if isinstance(name, (bytes, bytearray)):
                        name = bytes(name)
                    if name in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                        msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
                        if msg.message == WM_WTSSESSION_CHANGE:
                            watcher.handle_event(int(msg.wParam), int(msg.lParam))
                except Exception:  # noqa: BLE001
                    log.debug("native filter error", exc_info=True)
                return False, 0

        self._native_filter = _Filter()
        qapp.installNativeEventFilter(self._native_filter)

    # ------------------------------------------------------------ routing
    def handle_event(self, session_id: int, event_code: int) -> None:
        """Decide which signal to raise for one WTS notification."""
        kind = event_kind(event_code)
        log.info(
            "WTS %s session=%s (console=%s)",
            _event_name(event_code), session_id, self._console_session_id,
        )
        self.session_changed.emit()
        if event_code == WTS_REMOTE_CONNECT and session_id != self._console_session_id:
            self.remote_session_connected.emit()
            return
        if kind == "unlock":
            self.unlock_received.emit()
        elif kind == "lock":
            self.lock_received.emit()

    # ------------------------------------------------------------ internal
    def _run(self) -> None:
        try:
            ok, msg = self._listen()
        except Exception as exc:  # noqa: BLE001
            log.exception("unlock watcher crashed")
            ok, msg = False, f"解锁监听异常：{exc}"
        self.started.emit(ok, msg)

    def _listen(self) -> tuple[bool, str]:
        if not IS_WINDOWS:
            return False, "非 Windows 平台"
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        wtsapi32 = ctypes.WinDLL("wtsapi32", use_last_error=True)
        _install_prototypes(user32, wtsapi32, kernel32)

        try:
            sid = int(kernel32.WTSGetActiveConsoleSessionId())
            if sid in (0xFFFFFFFF, -1):
                sid = 1
            self._console_session_id = sid
        except Exception:  # noqa: BLE001
            self._console_session_id = 1

        watcher = self

        def _on_message(hwnd, msg, wparam, lparam):
            try:
                if msg == WM_WTSSESSION_CHANGE:
                    watcher.handle_event(int(wparam), int(lparam))
                    return 0
                if msg in (WM_CLOSE, WM_DESTROY):
                    user32.PostQuitMessage(0)
                    return 0
            except Exception:  # noqa: BLE001
                log.exception("error while handling WTS message")
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc_ref = WNDPROC(_on_message)

        wc = _WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = kernel32.GetModuleHandleW(None)
        class_name = f"DailySOP_WTS_{threading.get_ident()}"
        self._class_name = class_name
        wc.lpszClassName = class_name
        if not user32.RegisterClassExW(ctypes.byref(wc)):
            return False, f"RegisterClassExW 失败 (err={ctypes.get_last_error()})"

        hwnd = user32.CreateWindowExW(
            0, class_name, "DailySOP", 0, 0, 0, 0, 0,
            None, None, wc.hInstance, None,
        )
        if not hwnd:
            user32.UnregisterClassW(class_name, wc.hInstance)
            return False, f"CreateWindowExW 失败 (err={ctypes.get_last_error()})"
        self._hwnd = hwnd

        if not wtsapi32.WTSRegisterSessionNotification(hwnd, NOTIFY_FOR_THIS_SESSION):
            err = ctypes.get_last_error()
            log.warning("WTSRegisterSessionNotification failed (err=%s)", err)
            # 仍然保留窗口：原生事件过滤器可作为兜底
            msg = wintypes.MSG()
            while not self._stop.is_set():
                if user32.GetMessageW(ctypes.byref(msg), hwnd, 0, 0) in (0, -1):
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            try:
                user32.DestroyWindow(hwnd)
                user32.UnregisterClassW(class_name, wc.hInstance)
            except Exception:  # noqa: BLE001
                pass
            self._hwnd = None
            return False, f"WTSRegisterSessionNotification 失败 (err={err})"

        log.info("WTS session notifications registered for session %s", self._console_session_id)
        msg = wintypes.MSG()
        while not self._stop.is_set():
            ret = user32.GetMessageW(ctypes.byref(msg), hwnd, 0, 0)
            if ret in (0, -1):
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        try:
            wtsapi32.WTSUnRegisterSessionNotification(hwnd)
            user32.DestroyWindow(hwnd)
            user32.UnregisterClassW(class_name, wc.hInstance)
        except Exception:  # noqa: BLE001
            log.debug("cleanup error", exc_info=True)
        self._hwnd = None
        return True, "解锁监听已就绪"
