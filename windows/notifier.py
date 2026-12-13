"""Windows toast notification with graceful fallbacks.

Primary path: WinRT toast (works on Windows 10/11; stays in Action Center).
Fallback: tray balloon message.
"""
from __future__ import annotations

import logging
import re
import sys

log = logging.getLogger(__name__)


def _xml_escape(text: str) -> str:
    return (
        (text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


class Notifier:
    def __init__(self, app_name: str = "Daily SOP", aumid: str = "DailySOP.DailySOP.1"):
        self.app_name = app_name
        self.aumid = aumid
        self.tray = None  # 由 TrayIcon 注入，用于降级

    # ------------------------------------------------------------ toast
    def show(self, title: str, message: str, launch_args: str = "") -> bool:
        """返回 True 表示走了系统通知，False 表示已降级。"""
        if sys.platform == "win32" and self._toast(title, message, launch_args):
            return True
        return self._balloon(title, message)

    def _toast(self, title: str, message: str, launch_args: str) -> bool:
        try:
            from winrt.windows.data.xml.dom import XmlDocument
            from winrt.windows.ui.notifications import (
                ToastNotification,
                ToastNotificationManager,
            )
        except Exception:  # noqa: BLE001 — 未安装 pywinrt 时一路降级
            log.info("winrt toast unavailable, falling back to balloon")
            return False
        try:
            launch = _xml_escape(launch_args)
            xml = (
                "<toast activationType='foreground' launch='%s'>"
                "<visual><binding template='ToastGeneric'>"
                "<text>%s</text><text>%s</text>"
                "</binding></visual>"
                "<audio silent='true'/>"
                "</toast>"
            ) % (launch, _xml_escape(title), _xml_escape(message))
            doc = XmlDocument()
            doc.load_xml(xml)
            notifier = ToastNotificationManager.create_toast_notifier(self.aumid)
            notifier.show(ToastNotification(doc))
            return True
        except Exception:  # noqa: BLE001
            log.exception("toast failed")
            return False

    def _balloon(self, title: str, message: str) -> bool:
        if self.tray is None:
            return False
        try:
            from PySide6.QtWidgets import QSystemTrayIcon

            self.tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 10000)
            return False
        except Exception:  # noqa: BLE001
            log.exception("balloon failed")
            return False

    def beep(self) -> None:
        if sys.platform == "win32":
            try:
                import ctypes

                ctypes.windll.user32.MessageBeep(0x00000040)  # MB_ICONASTERISK
            except Exception:  # noqa: BLE001
                pass
