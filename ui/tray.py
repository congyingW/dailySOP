"""System tray icon: open app, add plan, review, exit."""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from app import config as C


class TrayIcon(QObject):
    open_requested = Signal()
    add_requested = Signal()
    review_requested = Signal()
    quit_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        icon = QIcon(str(C.ICON_ICO)) if C.ICON_ICO.exists() else QIcon.fromTheme("appointment")
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip(f"{C.APP_TITLE} · 正在后台运行")
        self.menu = QMenu()
        self.act_open = QAction("打开主窗口", self.menu)
        self.act_add = QAction("添加今天的计划…", self.menu)
        self.act_review = QAction("日终复盘…", self.menu)
        self.act_quit = QAction("退出 Daily SOP", self.menu)
        self.menu.addAction(self.act_open)
        self.menu.addAction(self.act_add)
        self.menu.addAction(self.act_review)
        self.menu.addSeparator()
        self.menu.addAction(self.act_quit)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self._on_activated)
        self.act_open.triggered.connect(self.open_requested.emit)
        self.act_add.triggered.connect(self.add_requested.emit)
        self.act_review.triggered.connect(self.review_requested.emit)
        self.act_quit.triggered.connect(self.quit_requested.emit)
        self._hinted = False

    def show(self) -> None:
        self.tray.show()

    def _on_activated(self, reason):
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.open_requested.emit()

    def notify_hidden(self) -> None:
        if self._hinted:
            return
        self._hinted = True
        self.tray.showMessage(
            C.APP_TITLE,
            "已最小化到托盘，程序继续在后台运行；右键图标可打开或退出。",
            QSystemTrayIcon.MessageIcon.Information,
            4000,
        )

    def message(self, title: str, body: str) -> None:
        self.tray.showMessage(title, body, QSystemTrayIcon.MessageIcon.Information, 6000)

    def set_tooltip(self, text: str) -> None:
        self.tray.setToolTip(text)
