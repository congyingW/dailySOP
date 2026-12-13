"""主窗口：左侧导航 + 右侧内容区；负责把各页面和弹窗接到 service 上。"""
from __future__ import annotations

import logging
from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app import config as C
from services.export_service import ExportError, export_xlsx
from services.task_service import ServiceError
from ui import theme
from ui.incomplete_dialog import IncompleteReasonDialog
from ui.pages.history_page import HistoryPage
from ui.pages.settings_page import SettingsPage
from ui.pages.stats_page import StatsPage
from ui.pages.today_page import TodayPage
from ui.quick_entry import QuickEntryDialog
from ui.review_dialog import ReviewDialog

log = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    # 由 tray/app 连接
    quit_requested = Signal()
    data_changed = Signal()

    def __init__(self, services: dict, parent=None):
        super().__init__(parent)
        self.services = services
        self.task_svc = services["task"]
        self.settings = services["settings"]
        self.notifier = services["notifier"]

        self.setWindowTitle(f"{C.APP_TITLE}")
        if C.ICON_ICO.exists():
            self.setWindowIcon(QIcon(str(C.ICON_ICO)))
        self.resize(1160, 760)
        self.setMinimumSize(920, 620)

        central = QWidget()
        self.setCentralWidget(central)
        h = QHBoxLayout(central)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        # ---------------- sidebar
        side = QWidget()
        side.setObjectName("Sidebar")
        side.setFixedWidth(216)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 0, 0, 12)
        sv.setSpacing(0)
        brand = QLabel("Daily SOP")
        brand.setObjectName("Brand")
        sub = QLabel("每日计划 · 复盘 · 回顾")
        sub.setObjectName("BrandSub")
        sv.addWidget(brand)
        sv.addWidget(sub)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: list[QPushButton] = []
        for i, name in enumerate(["今日计划", "历史记录", "数据统计", "系统设置"]):
            b = QPushButton(name)
            b.setObjectName("NavButton")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.nav_group.addButton(b, i)
            self.nav_buttons.append(b)
            sv.addWidget(b)
        self.nav_group.idClicked.connect(self.switch_page)
        sv.addStretch(1)

        quit_btn = QPushButton("隐藏到托盘")
        quit_btn.setObjectName("Ghost")
        quit_btn.clicked.connect(self.hide_to_tray)
        sv.addWidget(quit_btn)
        h.addWidget(side)

        # ---------------- pages
        self.stack = QStackedWidget()
        h.addWidget(self.stack, 1)

        self.today_page = TodayPage(services)
        self.history_page = HistoryPage(services)
        self.stats_page = StatsPage(services)
        self.settings_page = SettingsPage(services)
        for p in (self.today_page, self.history_page, self.stats_page, self.settings_page):
            self.stack.addWidget(p)

        self.today_page.review_requested.connect(self.open_review)
        self.today_page.data_changed.connect(self._on_data_changed)
        self.today_page.export_xlsx_requested.connect(lambda: self.export_excel(None, None))
        self.today_page.add_plan_requested.connect(lambda: self.open_quick_entry("add"))
        self.history_page.data_changed.connect(self._on_data_changed)
        self.settings_page.settings_changed.connect(self._on_settings_changed)
        self.settings_page.export_requested.connect(self.export_excel)

        self.nav_buttons[0].setChecked(True)
        self.switch_page(0)

        self._quick_dialog: QuickEntryDialog | None = None
        self._review_dialog: ReviewDialog | None = None
        self._force_quit = False

        # 菜单栏（便于键盘访问 & 快捷操作）
        mb = self.menuBar()
        mb.setVisible(False)
        act_add = QAction(self)
        act_add.setShortcut("Ctrl+N")
        act_add.triggered.connect(self._focus_quick_add)
        self.addAction(act_add)
        act_review = QAction(self)
        act_review.setShortcut("Ctrl+R")
        act_review.triggered.connect(self.open_review)
        self.addAction(act_review)

    # ------------------------------------------------------------ pages
    def switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        if 0 <= index < len(self.nav_buttons):
            self.nav_buttons[index].setChecked(True)
        page = self.stack.currentWidget()
        if page is not None and hasattr(page, "refresh"):
            page.refresh()
        if page is self.history_page:
            self.history_page._mark_calendar()

    def _focus_quick_add(self) -> None:
        self.switch_page(0)
        self.today_page.new_title.setFocus()

    def _on_data_changed(self) -> None:
        self.data_changed.emit()
        self.stats_page.refresh()

    def _on_settings_changed(self) -> None:
        self.data_changed.emit()

    # ------------------------------------------------------------ entry
    def open_quick_entry(self, mode: str = "first", day: date | None = None) -> QuickEntryDialog:
        if self._quick_dialog and self._quick_dialog.isVisible():
            self._quick_dialog.raise_()
            self._quick_dialog.activateWindow()
            return self._quick_dialog
        day = day or C.today()
        existing = [t.title for t in self.task_svc.day(day).tasks]
        dlg = QuickEntryDialog(day=day, mode=mode, existing_titles=existing, parent=self)
        dlg.save_requested.connect(lambda items, d=dlg, dd=day: self._save_quick(d, items, dd))
        dlg.finished.connect(lambda _r, d=dlg: self._on_quick_finished(d))
        self._quick_dialog = dlg
        self._center_on_screen(dlg)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        return dlg

    def _save_quick(self, dlg: QuickEntryDialog, items: list[dict], day: date) -> None:
        try:
            created = self.task_svc.add_tasks_bulk(items, day)
        except ServiceError as exc:
            dlg.on_save_failed(str(exc))
            return
        dlg.on_save_succeeded(len(created))
        # 当天首次保存 → 标记“已提示”，同一天后续解锁不再自动弹
        self.settings.set(self.settings.KEY_FIRST_RUN_DONE, "1")
        self._mark_prompted(day)
        self._on_data_changed()
        if self.stack.currentIndex() == 0:
            self.today_page.refresh()
        self.notifier.show(
            "计划已保存",
            f"今天共 {len(self.task_svc.day(day).tasks)} 项计划。可以随时从托盘追加。",
        )

    def _mark_prompted(self, day: date) -> None:
        self.settings.set("last_prompt_date", C.d2s(day))

    def prompted_day(self) -> str | None:
        return self.settings.get("last_prompt_date") or None

    def _on_quick_finished(self, dlg) -> None:
        if dlg is self._quick_dialog:
            self._quick_dialog = None
        dlg.deleteLater()

    # ----------------------------------------------------------- review
    def open_review(self, day: date | None = None) -> None:
        day = day or C.today()
        if self._review_dialog and self._review_dialog.isVisible():
            self._review_dialog.raise_()
            self._review_dialog.activateWindow()
            return
        rec = self.task_svc.day(day)
        if not rec.tasks:
            QMessageBox.information(self, "日终复盘", "今天没有需要复盘的任务。")
            return
        if rec.review_status == C.REVIEW_DONE:
            ans = QMessageBox.question(
                self, "日终复盘",
                f"{day:%Y-%m-%d} 的复盘已完成。要重新核对吗？修改会写入修改日志。",
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        dlg = ReviewDialog(day, rec.tasks, parent=self)
        dlg.submit_requested.connect(lambda results: self._submit_review(dlg, day, results))
        dlg.finished.connect(lambda _r: self._on_review_finished(dlg))
        self._review_dialog = dlg
        self.show_and_raise()
        self._center_on_screen(dlg)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _submit_review(self, dlg: ReviewDialog, day: date, results: dict) -> None:
        try:
            rec = self.task_svc.submit_review(day, results)
        except ServiceError as exc:
            dlg.on_save_failed(str(exc))
            return
        dlg.on_save_succeeded()
        done_pct = round(rec.rate) if rec.tasks else 0
        self.notifier.show("复盘完成", f"{day:%m-%d} 完成率 {done_pct}%（{rec.done}/{rec.total}）")
        self._on_data_changed()
        self.today_page.refresh()
        self.history_page.refresh()

    def _on_review_finished(self, dlg) -> None:
        if dlg is self._review_dialog:
            self._review_dialog = None
        dlg.deleteLater()
        self.services.get("on_review_closed", lambda: None)()

    # ----------------------------------------------------------- export
    def export_excel(self, start: date | None, end: date | None) -> None:
        default_name = f"DailySOP_{C.today():%Y%m%d}.xlsx"
        if start and end:
            default_name = f"DailySOP_{start:%Y%m%d}_{end:%Y%m%d}.xlsx"
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 Excel", str(C.data_dir() / default_name), "Excel 工作簿 (*.xlsx)"
        )
        if not path:
            return
        try:
            out = export_xlsx(self.task_svc.repo, path, start, end)
        except ExportError as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            log.exception("export failed")
            QMessageBox.critical(self, "导出失败", f"导出失败：{exc}")
            return
        QMessageBox.information(self, "导出完成", f"已导出到：\n{out}")

    # ------------------------------------------------------------ window
    def show_and_raise(self) -> None:
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def _center_on_screen(self, w) -> None:
        screen = self.screen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        w.adjustSize()
        size = w.size()
        w.move(
            geo.center().x() - size.width() // 2,
            max(geo.top() + 40, geo.center().y() - size.height() // 2),
        )

    def hide_to_tray(self) -> None:
        self.hide()

    def closeEvent(self, ev):  # noqa: N802
        if self._force_quit:
            ev.accept()
            return
        ev.ignore()
        self.hide_to_tray()
        tray = self.services.get("tray")
        if tray is not None:
            tray.notify_hidden()

    def set_force_quit(self, value: bool) -> None:
        self._force_quit = value
