"""Headless smoke test: import every module, build services on a temp DB."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["DAILYSOP_DATA_DIR"] = tempfile.mkdtemp(prefix="dailysop-smoke-")

failures = []


def step(name):
    def deco(fn):
        try:
            fn()
            print(f"  OK   {name}")
        except Exception as exc:  # noqa: BLE001
            import traceback

            traceback.print_exc()
            failures.append(f"{name}: {exc}")
            print(f"  FAIL {name}: {exc}")
        return fn

    return deco


def main() -> int:
    print("== data dir:", os.environ["DAILYSOP_DATA_DIR"])

    @step("import app.config")
    def _():
        from app import config as C

        assert C.data_dir().exists()
        print("     data_dir =", C.data_dir())
        print("     portable =", C.is_portable())

    @step("import database/schema/connection/repository")
    def _():
        import database.connection  # noqa: F401
        import database.repository  # noqa: F401
        import database.schema  # noqa: F401

    @step("import services")
    def _():
        import services.backup_service  # noqa: F401
        import services.export_service  # noqa: F401
        import services.scheduler  # noqa: F401
        import services.settings_service  # noqa: F401
        import services.task_service  # noqa: F401

    @step("import windows (autostart/single_instance/notifier)")
    def _():
        import windows.autostart  # noqa: F401
        import windows.notifier  # noqa: F401
        import windows.single_instance  # noqa: F401

    @step("import windows.unlock_watcher (pywin32/WinDLL)")
    def _():
        import windows.unlock_watcher  # noqa: F401

    @step("import ui modules")
    def _():
        import ui.incomplete_dialog  # noqa: F401
        import ui.main_window  # noqa: F401
        import ui.pages.history_page  # noqa: F401
        import ui.pages.settings_page  # noqa: F401
        import ui.pages.stats_page  # noqa: F401
        import ui.pages.today_page  # noqa: F401
        import ui.quick_entry  # noqa: F401
        import ui.review_dialog  # noqa: F401
        import ui.task_dialog  # noqa: F401
        import ui.theme  # noqa: F401
        import ui.tray  # noqa: F401
        import ui.widgets  # noqa: F401

    @step("AppContext builds + CRUD roundtrip")
    def _():
        from app import config as C
        from app.context import AppContext

        ctx = AppContext()
        try:
            svc = ctx.task
            d = C.today()
            svc.add_task("写周报", "重要", "周五前", d)
            svc.add_task("review PR", "普通", "", d)
            rec = svc.day(d)
            assert rec.total == 2, rec.total
            t = rec.tasks[0]
            svc.update_task(t.id, {"status": C.STATUS_DONE})
            rec = svc.day(d)
            assert rec.done == 1, rec.done
            # 未完成必须有原因
            other = [x for x in rec.tasks if x.id != t.id][0]
            try:
                svc.update_task(other.id, {"status": C.STATUS_INCOMPLETE})
                raise AssertionError("expected ServiceError for missing reason")
            except Exception as exc:
                assert "未完成原因" in str(exc), exc
            # 复盘必须逐项确认
            try:
                svc.submit_review(d, {t.id: {"status": C.STATUS_DONE}})
                raise AssertionError("expected ServiceError for unconfirmed task")
            except Exception as exc:
                assert "尚未确认" in str(exc), exc
            rr = svc.submit_review(d, {
                t.id: {"status": C.STATUS_DONE},
                other.id: {"status": C.STATUS_INCOMPLETE, "reason": "时间不足"},
            })
            assert rr.status == C.REVIEW_DONE
            print("     review ok: total=%s done=%s rate=%.1f" % (rr.total, rr.done, rr.rate))
            # 延期复制
            cp = svc.copy_to_tomorrow(other.id)
            assert cp.status == C.STATUS_PENDING and cp.source_task_id == other.id
            try:
                svc.copy_to_tomorrow(other.id)
                raise AssertionError("expected duplicate-copy error")
            except Exception as exc:
                assert "复制" in str(exc), exc
            # 删除（软删除）
            svc.delete_task(cp.id)
            assert svc.get_task(cp.id) is not None
            # 设置读写
            s = ctx.settings
            s.set_bool(s.KEY_UNLOCK_POPUP, False)
            assert s.get_bool(s.KEY_UNLOCK_POPUP) is False
            s.set_bool(s.KEY_UNLOCK_POPUP, True)
            # 备份
            snap = ctx.backup.backup_now(tag="test")
            print("     backup ->", snap)
        finally:
            ctx.close()

    @step("export xlsx (3 sheets)")
    def _():
        from app import config as C
        from app.context import AppContext
        from services.export_service import export_xlsx
        from openpyxl import load_workbook

        ctx = AppContext()
        try:
            out = C.data_dir() / "export-test.xlsx"
            export_xlsx(ctx.repo, out)
            assert out.exists() and out.stat().st_size > 0
            wb = load_workbook(out)
            names = wb.sheetnames
            print("     sheets:", names, "bytes:", out.stat().st_size)
            for want in ("任务明细", "每日统计", "修改日志"):
                assert want in names, names
        finally:
            ctx.close()

    @step("scheduler pure rules")
    def _():
        from datetime import date, datetime

        from services.scheduler import ReviewState, decide_unlock_popup, review_due

        d = date(2026, 12, 13)
        morning = datetime(2026, 12, 13, 9, 0)
        evening = datetime(2026, 12, 13, 18, 0)
        def run(label, now, enabled, last_prompt, has_tasks, pending_review, expect):
            got = decide_unlock_popup(
                now=now,
                day=now.date(),
                unlock_popup_enabled=enabled,
                last_prompt_day=last_prompt,
                has_tasks_today=has_tasks,
                pending_review=pending_review,
            )
            flag = "ok " if got == expect else "BUG"
            print(f"     [{flag}] {label:<26} expect={expect} got={got}")
            assert got == expect, (label, expect, got)

        run("解锁+无计划+未提示", morning, True, None, False, False, "entry")
        run("同一天已提示过", morning, True, "2026-12-13", False, False, None)
        run("有未填完的计划", morning, True, None, True, False, None)
        run("有未填完的计划(换行)", morning, True, None, False, False, "entry")
        run("过点未复盘(已有计划)", evening, True, None, True, True, "review")
        run("关闭解锁弹窗+无计划", morning, False, None, False, False, None)
        run("关闭解锁弹窗+待复盘", evening, False, None, True, True, "review")
        import datetime as _dt
        st = review_due(evening, d, _dt.time(17, 0), already_done=False, has_tasks=True)
        assert st.pending
        assert isinstance(st, ReviewState)

    @step("autostart status")
    def _():
        import windows.autostart as A

        print("     enabled =", A.is_enabled(), " cmd =", A.launch_command())
        print("     heal   ->", A.heal())

    @step("single instance")
    def _():
        from windows.single_instance import SingleInstance

        s = SingleInstance()
        assert s.acquire()
        s2 = SingleInstance()
        assert not s2.acquire(), "second acquire should fail"
        s.release()

    @step("unlock watcher start/stop")
    def _():
        from windows.unlock_watcher import UnlockWatcher

        w = UnlockWatcher()
        w.start()
        print("     enabled =", w.enabled)
        w.stop()

    @step("Qt main window construction (offscreen)")
    def _():
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication(sys.argv)
        from app import config as C
        from app.context import AppContext
        from ui.main_window import MainWindow
        from ui.theme import stylesheet

        app.setStyleSheet(stylesheet())
        ctx = AppContext(db_file=C.data_dir() / "ui-test.db")
        win = MainWindow(ctx.services())
        win.show()
        for i in range(4):
            win.switch_page(i)
        win.today_page.refresh()
        win.history_page.refresh()
        win.stats_page.refresh()
        win.settings_page.reload()
        win.close()
        ctx.close()

    print()
    if failures:
        print(f"FAILED {len(failures)} step(s)")
        for f in failures:
            print("  -", f)
        return 1
    print("ALL SMOKE CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
