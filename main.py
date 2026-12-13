"""Daily SOP entry point — wires services, tray, single instance and schedulers."""
from __future__ import annotations

import logging
import os
import sys
from datetime import date, datetime

from app import config as C

C.init_logging()
log = logging.getLogger("main")


def _excepthook(exc_type, exc, tb):
    log.critical("unhandled exception", exc_info=(exc_type, exc, tb))
    sys.__excepthook__(exc_type, exc, tb)


sys.excepthook = _excepthook


def _app_icon():
    from PySide6.QtGui import QIcon

    if C.ICON_ICO.exists():
        return QIcon(str(C.ICON_ICO))
    if C.ICON_PNG.exists():
        return QIcon(str(C.ICON_PNG))
    return QIcon()


def _yes_no_dialog(title: str, text: str) -> bool:
    from PySide6.QtWidgets import QMessageBox

    box = QMessageBox()
    box.setWindowTitle(title)
    box.setText(text)
    box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    box.setDefaultButton(QMessageBox.StandardButton.No)
    return box.exec() == QMessageBox.StandardButton.Yes


def main() -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(C.APP_TITLE)
    app.setApplicationDisplayName(C.APP_TITLE)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(_app_icon())

    from windows.single_instance import SingleInstance

    single = SingleInstance()
    if not single.acquire():
        log.info("another instance is running; asking it to show")
        single.signal_existing()
        return 0

    from app.context import AppContext
    from services.scheduler import decide_unlock_popup, review_due
    from windows import autostart

    try:
        ctx = AppContext()
    except Exception as exc:  # noqa: BLE001
        log.exception("startup failed")
        QMessageBox.critical(
            None,
            "Daily SOP 启动失败",
            f"数据库初始化失败：{exc}\n\n数据目录：{C.data_dir()}\n日志目录：{C.log_dir()}",
        )
        single.release()
        return 1

    services = ctx.services()
    settings = services["settings"]
    repo = services["repo"]
    scheduler = services["scheduler"]
    notifier = services["notifier"]
    unlock = services["unlock"]

    from ui.main_window import MainWindow
    from ui.theme import stylesheet

    app.setStyleSheet(stylesheet())
    win = MainWindow(services)
    win.setWindowIcon(_app_icon())

    quitting = {"flag": False}

    def _quit(code: int = 0) -> None:
        if quitting["flag"]:
            return
        quitting["flag"] = True
        try:
            unlock.stop()
        except Exception:  # noqa: BLE001
            pass
        if "tray" in services and services["tray"] is not None:
            try:
                services["tray"].tray.hide()
            except Exception:  # noqa: BLE001
                pass
        try:
            single.release()
        except Exception:  # noqa: BLE001
            pass
        win.set_force_quit(True)
        # 让 QApplication 退出，随后 finally 中集中收尾
        app.exit(0)

    # ------------------------------------------------------- second instance
    _debounce = {"busy": False}

    def _open_from_other_instance() -> None:
        if _debounce["busy"]:
            return
        _debounce["busy"] = True
        try:
            win.show_and_raise()
        finally:
            _debounce["busy"] = False

    single.listen(_open_from_other_instance)

    # ----------------------------------------------------------- autostart
    try:
        want = settings.get_bool(settings.KEY_AUTOSTART)
        if want and not autostart.is_enabled():
            autostart.enable()
        elif not want and autostart.is_enabled():
            autostart.disable()
        autostart.heal()
    except Exception:  # noqa: BLE001
        log.exception("autostart sync failed")

    # ------------------------------------------------------------- backup
    try:
        ctx.backup.maybe_daily_backup()
    except Exception:  # noqa: BLE001
        log.exception("daily backup failed")

    # -------------------------------------------------------------- popup
    def evaluate_and_popup(reason: str) -> str | None:
        """统一判断是否弹窗。reason: 'startup' | 'unlock' | 'manual'。"""
        today = C.today()
        rec = repo.get_daily_record(today)
        has_tasks = rec is not None and rec.total > 0
        already_reviewed = bool(rec is not None and rec.review_status == C.REVIEW_DONE)
        due = review_due(
            now=datetime.now(),
            day=today,
            review_time=settings.review_time(),
            already_done=already_reviewed,
            has_tasks=has_tasks,
        )
        decision = decide_unlock_popup(
            now=datetime.now(),
            day=today,
            unlock_popup_enabled=settings.get_bool(settings.KEY_UNLOCK_POPUP),
            last_prompt_day=settings.get("last_prompt_date"),
            has_tasks_today=has_tasks,
            pending_review=(
                due.pending
                and settings.get_bool(settings.KEY_REVIEW_ENABLED)
                and reason != "startup"
            ),
        )
        if decision is None:
            return None
        if decision == "review":
            _on_review_prompt(today, rec)
        else:
            _on_entry_prompt(today, rec)
        return decision

    def _on_entry_prompt(today: date, rec) -> None:
        if win._quick_dialog and win._quick_dialog.isVisible():
            win._quick_dialog.raise_()
            win._quick_dialog.activateWindow()
            return
        mode = "add" if rec is not None and rec.total > 0 else "first"
        win.open_quick_entry(mode, today)
        settings.set("last_prompt_date", C.d2s(today))
        settings.set(settings.KEY_FIRST_RUN_DONE, "1")
        log.info("entry popup for %s (mode=%s)", today, mode)

    def _on_review_prompt(today: date, rec) -> None:
        if rec is None or not rec.tasks:
            return
        win.open_review(today)
        scheduler.mark_review_toast_sent(today)
        settings.set("last_prompt_date", C.d2s(today))
        settings.set(settings.KEY_FIRST_RUN_DONE, "1")
        log.info("review popup for %s", today)

    def _tray_add() -> None:
        win.show_and_raise()
        win.open_quick_entry("add")

    def _tray_review() -> None:
        win.show_and_raise()
        win.open_review(C.today())

    # --------------------------------------------------------- unlock hook
    def _on_unlock(ts: datetime) -> None:
        log.info("unlock at %s", ts)
        decision = evaluate_and_popup("unlock")
        if decision is None:
            return
        if not win.isVisible() or win.isMinimized():
            win.show_and_raise()

    unlock.unlock_received.connect(_on_unlock)
    unlock.started.connect(
        lambda ok, err: log.info("unlock watcher started=%s err=%s", ok, err)
    )
    unlock.start()

    # ------------------------------------------------------ 17:00 reminder
    def _on_review_time(day: date) -> None:
        if not settings.get_bool(settings.KEY_REVIEW_ENABLED):
            return
        rec = repo.get_daily_record(day)
        if rec is None or not rec.tasks or rec.status == C.REVIEW_DONE:
            return
        tasks = repo.tasks_for_day(day)
        pending = sum(1 for t in tasks if t.status == C.STATUS_PENDING)
        notifier.show(
            "日终复盘时间到",
            f"今天有 {len(tasks)} 项计划，{pending} 项待确认。请点击「完成剩余复盘」。",
        )
        scheduler.mark_review_toast_sent(day)
        log.info("review-time toast for %s (pending=%d)", day, pending)

    scheduler.review_time_reached.connect(_on_review_time)

    # ------------------------------------------------------------- tray
    tray = None
    if QSystemTrayIcon.isSystemTrayAvailable():
        from ui.tray import TrayIcon

        tray = TrayIcon()
        services["tray"] = tray
        tray.show()
        tray.open_requested.connect(win.show_and_raise)
        tray.add_requested.connect(_tray_add)
        tray.review_requested.connect(_tray_review)
        tray.quit_requested.connect(lambda: _quit())
        notifier.tray = tray
        tray.set_tooltip(f"{C.APP_TITLE} · 数据目录：{C.data_dir()}")
        log.info("tray icon ready")
    else:
        log.warning("system tray unavailable; close button will quit")
        app.setQuitOnLastWindowClosed(True)

    # ------------------------------------------------------------- startup
    def _boot() -> None:
        try:
            try:
                autostart.heal()
            except Exception:  # noqa: BLE001
                log.exception("autostart heal failed")
            decision = evaluate_and_popup("startup")
            args = [a.lower() for a in sys.argv[1:]]
            if "--review" in args:
                win.show_and_raise()
                win.open_review(C.today())
                return
            if settings.get(settings.KEY_FIRST_RUN_DONE) != "1":
                # 首次运行：无论是否已弹过，都显示主窗口，确保用户看到入口
                win.show_and_raise()
            elif decision is None:
                win.hide()
            else:
                win.show_and_raise()
            log.info("startup popup decision=%s", decision)
        except Exception:  # noqa: BLE001
            log.exception("startup sequence failed")
            win.show_and_raise()

    from PySide6.QtCore import QTimer

    QTimer.singleShot(200, _boot)

    # 每日 0 点延迟备份（跨天时）
    def _on_new_day(day: date) -> None:
        try:
            ctx.backup.maybe_daily_backup()
        except Exception:  # noqa: BLE001
            log.exception("daily backup failed")

    scheduler.new_day.connect(_on_new_day)

    rc = 0
    try:
        rc = app.exec()
    finally:
        log.info("event loop exited rc=%s", rc)
        try:
            unlock.stop()
        except Exception:  # noqa: BLE001
            pass
        try:
            ctx.close()
        except Exception:  # noqa: BLE001
            log.exception("cleanup failed")
        try:
            single.release()
        except Exception:  # noqa: BLE001
            pass
    return rc


if __name__ == "__main__":
    sys.exit(main())
