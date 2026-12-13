"""Per-user auto-start through HKCU\\...\\Run (no admin rights needed).

In portable mode the value stores the *absolute* exe path, because the user may
move the whole folder. Every start calls `heal()` which rewrites the value if the
stored path no longer exists, so a moved portable folder repairs itself.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

log = logging.getLogger(__name__)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "DailySOP"


def launch_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"'
    # 源码运行：用 pythonw 避免黑框
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    runner = pythonw if pythonw.exists() else exe
    main_py = Path(__file__).resolve().parent.parent / "main.py"
    return f'"{runner}" "{main_py}"'


def _read() -> str | None:
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, VALUE_NAME)[0]
    except FileNotFoundError:
        return None
    except OSError:
        return None


def is_enabled() -> bool:
    return _read() is not None


def enable() -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, launch_command())
        return True
    except OSError:
        log.exception("enable autostart failed")
        return False


def disable() -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, VALUE_NAME)
        return True
    except FileNotFoundError:
        return True
    except OSError:
        log.exception("disable autostart failed")
        return False


def set_enabled(enabled: bool) -> bool:
    return enable() if enabled else disable()


def heal() -> None:
    """Self-repair: if the registered path no longer exists, point it at this exe."""
    current = _read()
    if current is None:
        return
    desired = launch_command()
    if current == desired:
        return
    patched = current.replace("/", "\\").lower()
    exe = Path(sys.executable).resolve()
    if str(exe).lower() not in patched and not getattr(sys, "frozen", False):
        _write_raw(desired)
        log.info("autostart entry healed (dev mode)")
        return
    if str(exe).lower() not in patched:
        _write_raw(desired)
        log.info("autostart entry healed after move")


def _write_raw(cmd: str) -> bool:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, cmd)
        return True
    except OSError:
        return False
