"""日终复盘窗口（PRD 6 / 7）：逐项确认，未完成必填原因，全部通过才可提交。"""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app import config as C
from app.models import Task
from ui import theme


class ReviewItem(QFrame):
    def __init__(self, task: Task, parent=None):
        super().__init__(parent)
        self.task = task
        self.setObjectName("ReviewItem")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        # Qt 只能用常量颜色给容器画背景；圆角交给内层卡片
        self.setStyleSheet(
            "QFrame#ReviewItem {"
            f" background-color:{theme.CARD}; border:1px solid {theme.BORDER};"
            " border-radius:10px; }"
            " QFrame#ReviewItem > * { background: transparent; }"
        )
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 11, 14, 11)
        v.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        title = QLabel(task.title)
        title.setWordWrap(True)
        title.setStyleSheet("font-size:13px; font-weight:600; background:transparent;")
        title.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        top.addWidget(title, 1)
        prio = QLabel(task.priority)
        prio.setStyleSheet(theme.badge_css(task.priority))
        top.addWidget(prio, 0, Qt.AlignmentFlag.AlignTop)
        src = QLabel(task.source)
        src.setStyleSheet(theme.badge_css(task.source))
        top.addWidget(src, 0, Qt.AlignmentFlag.AlignTop)
        v.addLayout(top)
        if task.remark:
            rm = QLabel(f"备注：{task.remark}")
            rm.setWordWrap(True)
            rm.setObjectName("Muted")
            v.addWidget(rm)

        choice = QHBoxLayout()
        choice.setSpacing(14)
        self.rb_done = QRadioButton("已完成")
        self.rb_undone = QRadioButton("未完成")
        self.group = QButtonGroup(self)
        self.group.addButton(self.rb_done)
        self.group.addButton(self.rb_undone)
        choice.addWidget(self.rb_done)
        choice.addWidget(self.rb_undone)
        choice.addStretch(1)
        v.addLayout(choice)
        if task.status == C.STATUS_DONE:
            self.rb_done.setChecked(True)
            self._result = C.STATUS_DONE
        else:
            # 未确认的任务不预选，强制用户逐项确认
            self._result = None

        self.reason_box = QWidget()
        self.reason_box.setObjectName("Transparent")
        rv = QHBoxLayout(self.reason_box)
        rv.setContentsMargins(24, 0, 0, 0)
        rv.setSpacing(8)
        self.reason = QComboBox()
        self.reason.addItems(["-- 选择原因 --", *C.INCOMPLETE_REASONS])
        self.reason.setFixedWidth(150)
        rv.addWidget(self.reason)
        self.reason_text = QLineEdit()
        self.reason_text.setPlaceholderText("补充说明")
        rv.addWidget(self.reason_text, 1)
        self.reason_box.setVisible(False)
        v.addWidget(self.reason_box)

        self.rb_done.toggled.connect(self._sync)
        self.rb_undone.toggled.connect(self._sync)
        self.reason.currentIndexChanged.connect(lambda _i: self._sync())

        if task.status == C.STATUS_INCOMPLETE and task.incomplete_reason:
            for r in C.INCOMPLETE_REASONS:
                if task.incomplete_reason.startswith(r):
                    self.reason.setCurrentText(r)
                    break
            rest = task.incomplete_reason
            for r in C.INCOMPLETE_REASONS:
                if rest.startswith(r):
                    rest = rest[len(r):].strip("（）() ")
                    break
            self.reason_text.setText(rest)

    def _sync(self, *_):
        if self.rb_undone.isChecked():
            self.reason_box.setVisible(True)
            self._result = C.STATUS_INCOMPLETE
        elif self.rb_done.isChecked():
            self.reason_box.setVisible(False)
            self._result = C.STATUS_DONE
        else:
            self.reason_box.setVisible(False)
            self._result = None
        dlg = self.window()
        if hasattr(dlg, "refresh_progress"):
            dlg.refresh_progress()

    def confirmed(self) -> bool:
        return self._result is not None

    def value(self) -> dict | None:
        if self._result is None:
            return None
        return {
            "status": self._result,
            "reason": self.reason.currentText() if self._result == C.STATUS_INCOMPLETE else "",
            "reason_text": self.reason_text.text().strip() if self._result == C.STATUS_INCOMPLETE else "",
        }


class ReviewDialog(QDialog):
    submit_requested = Signal(dict)

    def __init__(self, day: date, tasks: list[Task], parent=None):
        super().__init__(parent)
        self.day = day
        self.setWindowTitle(f"日终复盘 · {day:%Y-%m-%d}")
        if C.ICON_ICO.exists():
            self.setWindowIcon(QIcon(str(C.ICON_ICO)))
        self.setMinimumSize(720, 560)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self._items: list[ReviewItem] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 16)
        root.setSpacing(12)

        head = QHBoxLayout()
        hv = QVBoxLayout()
        hv.setSpacing(2)
        t = QLabel("日终复盘")
        t.setStyleSheet("font-size:20px; font-weight:600;")
        s = QLabel(f"{day:%Y-%m-%d} · 逐项确认今天的任务结果")
        s.setObjectName("Muted")
        hv.addWidget(t)
        hv.addWidget(s)
        head.addLayout(hv, 1)
        root.addLayout(head)

        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        root.addWidget(self.bar)
        self.progress_label = QLabel()
        self.progress_label.setObjectName("Muted")
        root.addWidget(self.progress_label)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host = QWidget()
        host.setObjectName("Transparent")
        hl = QVBoxLayout(host)
        hl.setContentsMargins(0, 0, 6, 0)
        hl.setSpacing(8)
        for task in tasks:
            it = ReviewItem(task)
            self._items.append(it)
            hl.addWidget(it)
        hl.addStretch(1)
        scroll.setWidget(host)
        root.addWidget(scroll, 1)

        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setStyleSheet(f"color:{theme.RED}; font-size:12px;")
        self.error.setVisible(False)
        root.addWidget(self.error)

        foot = QHBoxLayout()
        self.pending_label = QLabel()
        self.pending_label.setObjectName("Muted")
        foot.addWidget(self.pending_label)
        foot.addStretch(1)
        cancel = QPushButton("稍后")
        cancel.clicked.connect(self.reject)
        foot.addWidget(cancel)
        self.submit_btn = QPushButton("提交复盘")
        self.submit_btn.setObjectName("Primary")
        self.submit_btn.setMinimumWidth(120)
        self.submit_btn.clicked.connect(self._on_submit)
        foot.addWidget(self.submit_btn)
        root.addLayout(foot)

        hint = QLabel("未完成的任务必须选择原因；“其他”需要填写说明。全部确认后才能提交。")
        hint.setObjectName("Muted")
        root.addWidget(hint)

        self._submit_payload: dict | None = None
        self.refresh_progress()

    def refresh_progress(self) -> None:
        total = len(self._items)
        done = sum(1 for i in self._items if i.confirmed())
        self.bar.setRange(0, max(total, 1))
        self.bar.setValue(done)
        self.progress_label.setText(f"已确认 {done} / {total}")
        outstanding = total - done
        self.pending_label.setText(f"还有 {outstanding} 项未确认" if outstanding else "全部已确认")
        self.submit_btn.setEnabled(outstanding == 0 and total > 0)

    def _on_submit(self) -> None:
        results = {}
        first_missing = None
        for it in self._items:
            v = it.value()
            if v is None:
                first_missing = first_missing or it
                continue
            if v["status"] == C.STATUS_INCOMPLETE:
                if not v["reason"]:
                    self.error.setText(f"「{it.task.title}」请选择未完成原因")
                    self.error.setVisible(True)
                    return
                if v["reason"] == C.REASON_OTHER and not v["reason_text"]:
                    self.error.setText(f"「{it.task.title}」选择“其他”时需要填写说明")
                    self.error.setVisible(True)
                    return
            results[it.task.id] = v
        if first_missing is not None:
            self.error.setText(f"「{first_missing.task.title}」尚未确认结果")
            self.error.setVisible(True)
            return
        self.error.setVisible(False)
        self._submit_payload = results
        self.submit_requested.emit(results)

    def on_save_failed(self, message: str) -> None:
        self.error.setText(message)
        self.error.setVisible(True)

    def on_save_succeeded(self) -> None:
        self.accept()

    def submit_payload(self) -> dict | None:
        return self._submit_payload
