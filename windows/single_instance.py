"""Single instance guard: local named mutex + "please open" named event."""
from __future__ import annotations

import ctypes
import sys

MUTEX_NAME = "Local\\DailySOP.SingleInstance.v1"
SIGNAL_NAME = "Local\\DailySOP.ShowMainWindow.v1"


def _k32():
    return ctypes.WinDLL("kernel32", use_last_error=True)


class SingleInstance:
    def __init__(self, name: str = MUTEX_NAME):
        self.name = name
        self._handle = None
        self._signal = None
        self._timer = None
        self.is_primary = True

    def acquire(self) -> bool:
        if sys.platform != "win32":
            return True
        k = _k32()
        k.CreateMutexW.restype = ctypes.c_void_p
        k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        handle = k.CreateMutexW(None, 0, self.name)
        if not handle:
            return True
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            k.CloseHandle(ctypes.c_void_p(handle))
            self.is_primary = False
            return False
        self._handle = handle
        self.is_primary = True
        return True

    def signal_existing(self) -> None:
        """Ask the running instance to show its main window."""
        if sys.platform != "win32":
            return
        k = _k32()
        k.CreateEventW.restype = ctypes.c_void_p
        k.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p]
        handle = k.CreateEventW(None, 0, 0, SIGNAL_NAME)
        if handle:
            k.SetEvent(ctypes.c_void_p(handle))
            k.CloseHandle(ctypes.c_void_p(handle))

    def listen(self, callback, timer_factory=None):
        """Poll the named event with a Qt timer and call `callback` when raised.

        ``timer_factory`` 缺省时自己建一个 QTimer（需要已存在 QApplication）。
        """
        if sys.platform != "win32":
            return None
        if timer_factory is None:
            try:
                from PySide6.QtCore import QTimer

                timer_factory = QTimer
            except Exception:  # noqa: BLE001 - 无 Qt 时退化为不监听
                return None
        k = _k32()
        k.CreateEventW.restype = ctypes.c_void_p
        k.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p]
        k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        self._signal = k.CreateEventW(None, 0, 0, SIGNAL_NAME)
        if not self._signal:
            return None

        timer = timer_factory()
        timer.setInterval(400)

        def _poll():
            if self._signal and k.WaitForSingleObject(ctypes.c_void_p(self._signal), 0) == 0:
                callback()

        timer.timeout.connect(_poll)
        timer.start()
        self._timer = timer
        return timer

    def release(self) -> None:
        if sys.platform != "win32":
            return
        k = _k32()
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        if self._timer is not None:
            self._timer.stop()
            self._timer = None
        if self._signal:
            k.CloseHandle(ctypes.c_void_p(self._signal))
            self._signal = None
        if self._handle:
            k.CloseHandle(ctypes.c_void_p(self._handle))
            self._handle = None
