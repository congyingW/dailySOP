"""Drive the real MainWindow offscreen and screenshot every key surface.

Run:  .venv\\Scripts\\python.exe ui_shot.py
Writes PNGs into ./_shots and prints any dialog errors it catches.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_SHOT_DIR = Path(tempfile.mkdtemp(prefix="dsh_"))
os.environ["DAILYSOP_DATA_DIR"] = str(_SHOT_DIR)

OUT = ROOT / "_shots"
OUT.mkdir(exist_ok=True)

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402


def settle(app, rounds: int = 4) -> None:
    """跑几轮事件循环，让布局收敛（换页后一次 processEvents 不够）。"""
    for _ in range(rounds):
        app.processEvents()
    win = app.activeWindow()


def grab(widget: QWidget, name: str) -> None:
    widget.grab().save(str(OUT / f"{name}.png"))
    print("  saved", name)


def main() -> int:
    app = QApplication(sys.argv)
    from app import config as C
    from app.context import AppContext
    from ui.main_window import MainWindow
    from ui.theme import stylesheet

    app.setStyleSheet(stylesheet())
    ctx = AppContext()
    svc = ctx.task
    d = C.today()

    # seed data: today + a few past days
    from datetime import timedelta

    svc.add_task("完成 PRD 评审并同步给产品", "紧急", "16:00 前给结论", d)
    svc.add_task("写每日计划模块的接口文档", "重要", "", d)
    svc.add_task("回复客户邮件", "普通", "", d)
    svc.add_task("修复登录页白屏问题", "重要", "线上反馈", d)
    t4 = svc.day(d).tasks[-1]
    svc.update_task(t4.id, {"status": C.STATUS_DONE})
    for i in range(1, 9):
        day = d - timedelta(days=i)
        a = svc.add_task(f"历史任务 A{i}", "普通", "", day)
        b = svc.add_task(f"历史任务 B{i}", "重要", "", day)
        if i % 3:
            svc.update_task(a.id, {"status": C.STATUS_DONE})
        if i % 2:
            svc.submit_review(
                day,
                {a.id: {"status": C.STATUS_DONE}, b.id: {"status": C.STATUS_INCOMPLETE, "reason": "时间不足"}},
            )
    win = MainWindow(ctx.services())
    win.resize(1180, 780)
    win.show()
    settle(app)
    grab(win, "01_today")

    # stats + history + settings
    win.switch_page(2)
    settle(app)
    grab(win, "02_stats")
    win.switch_page(1)
    settle(app)
    grab(win, "03_history")
    win.switch_page(3)
    settle(app)
    grab(win, "04_settings")
    win.switch_page(0)

    # quick entry dialog
    dlg = win.open_quick_entry("add")
    settle(app)
    dlg._lines[0].title.setText("检查打包脚本能否在别的电脑运行")
    dlg.add_line()
    dlg._lines[1].title.setText("整理本周复盘结论")
    settle(app)
    grab(dlg, "05_quick_entry")
    items = [v for v in (ln.value() for ln in dlg._lines) if v]
    win._save_quick(dlg, items, d)
    settle(app)
    print("  quick save -> total now", svc.day(d).total)

    # review dialog
    rec = svc.day(d)
    from ui.review_dialog import ReviewDialog

    rv = ReviewDialog(d, rec.tasks)
    rv.resize(760, 700)
    rv.show()
    settle(app)
    grab(rv, "06_review")
    results = {}
    for i, it in enumerate(rv._items):
        if i == 1:
            it.rb_undone.setChecked(True)
            it.reason.setCurrentText("临时工作插入")
        else:
            it.rb_done.setChecked(True)
        results[it.task.id] = it.value()
    win._submit_review(rv, d, results)
    settle(app)
    print("  review ->", svc.day(d).review_status, svc.day(d).done, "/", svc.day(d).total)
    win.today_page.refresh()
    settle(app)
    grab(win, "07_today_after_review")

    # task edit dialog
    from ui.task_dialog import TaskDialog

    td = TaskDialog(win, svc.day(d).tasks[0], f"{d:%Y-%m-%d}", allow_status=True)
    td.show()
    settle(app)
    grab(td, "08_task_dialog")

    # reason dialog
    from ui.incomplete_dialog import IncompleteReasonDialog

    rd = IncompleteReasonDialog(win, "示例任务", "")
    rd.show()
    settle(app)
    grab(rd, "09_reason")

    win.set_force_quit(True)
    win.close()
    ctx.close()
    print("shots in", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
