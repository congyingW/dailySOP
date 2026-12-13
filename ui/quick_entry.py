"""首次解锁 / 开机后弹出的“今天的计划”快速录入窗口（PRD 7 首次录入弹窗）。

多行批量录入：每一行是一项任务，可单独设优先级、备注；Enter 新增行，
Ctrl+Enter 保存。本窗口只负责收集内容，保存动作由主窗口的 service 完成，
因此“关闭窗口 ≠ 已完成录入”（PRD 4.1）。
"""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app import config as C
from ui import theme


class EntryLine(QFrame):
    removed = Signal(object)
    enter_pressed = Signal(object)

    def __init__(self, index: int, parent=None):
        super().__init__(parent)
        self.setObjectName("EntryLine")
        self.setStyleSheet(f"#EntryLine {{ background: transparent; }}")
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 2, 0, 2)
        h.setSpacing(8)

        self.index = QLabel(str(index))
        self.index.setFixedWidth(20)
        self.index.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.index.setObjectName("Muted")
        h.addWidget(self.index)

        left = QVBoxLayout()
        left.setSpacing(4)
        self.title = QLineEdit()
        self.title.setPlaceholderText("要完成的事情…")
        self.title.returnPressed.connect(lambda: self.enter_pressed.emit(self))
        self.title.textChanged.connect(lambda _t: self.window().update_count() if isinstance(self.window(), QuickEntryDialog) else None)
        left.addWidget(self.title)
        self.remark_row = QWidget()
        self.remark_row.setObjectName("Transparent")
        rr = QHBoxLayout(self.remark_row)
        rr.setContentsMargins(0, 0, 0, 0)
        rr.setSpacing(6)
        self.remark = QLineEdit()
        self.remark.setPlaceholderText("备注（可选）")
        rr.addWidget(self.remark, 1)
        self.remark_row.setVisible(False)
        left.addWidget(self.remark_row)
        h.addLayout(left, 1)

        self.priority = QComboBox()
        self.priority.addItems(C.PRIORITIES)
        self.priority.setFixedWidth(76)
        self.priority.setToolTip("优先级")
        h.addWidget(self.priority)

        self.remark_toggle = QToolButton()
        self.remark_toggle.setText("💬")
        self.remark_toggle.setToolTip("添加备注")
        self.remark_toggle.setFixedSize(26, 26)
        self.remark_toggle.setStyleSheet(
            "QToolButton{border:none;border-radius:6px;color:#747B86;}"
            f"QToolButton:hover{{background:{theme.HOVER};}}"
        )
        self.remark_toggle.clicked.connect(self.toggle_remark)
        h.addWidget(self.remark_toggle)

        self.remove_btn = QToolButton()
        self.remove_btn.setText("✕")
        self.remove_btn.setToolTip("删除这一行")
        self.remove_btn.setFixedSize(26, 26)
        self.remove_btn.setStyleSheet(
            "QToolButton{border:none;border-radius:6px;color:#B3B9C3;}"
            f"QToolButton:hover{{background:#FDECEC;color:{theme.RED};}}"
        )
        self.remove_btn.clicked.connect(lambda: self.removed.emit(self))
        h.addWidget(self.remove_btn)

    def toggle_remark(self) -> None:
        self.remark_row.setVisible(not self.remark_row.isVisible())
        if self.remark_row.isVisible():
            self.remark.setFocus()

    def set_index(self, i: int) -> None:
        self.index.setText(str(i))

    def value(self) -> dict | None:
        title = self.title.text().strip()
        if not title:
            return None
        return {
            "title": title,
            "priority": self.priority.currentText(),
            "remark": self.remark.text().strip() if self.remark_row.isVisible() else "",
        }

    def clear(self) -> None:
        self.title.clear()
        self.remark.clear()
        self.priority.setCurrentIndex(0)


class QuickEntryDialog(QDialog):
    """mode='first' 首次弹出（提示可中途追加）; 'add' 手动打开追加计划。"""

    save_requested = Signal(list)  # list[dict]

    def __init__(self, day: date | None = None, mode: str = "first", existing_titles: list[str] | None = None, parent=None):
        super().__init__(parent)
        self.day = day or C.today()
        self.mode = mode
        self.existing_titles = set(existing_titles or [])
        self._lines: list[EntryLine] = []
        self._saving = False

        self.setWindowTitle("今天的计划" if mode == "first" else "添加计划")
        if C.ICON_ICO.exists():
            self.setWindowIcon(QIcon(str(C.ICON_ICO)))
        self.setModal(False)
        self.setMinimumWidth(600)
        self.resize(620, 480)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 16)
        root.setSpacing(12)

        top = QHBoxLayout()
        head = QVBoxLayout()
        head.setSpacing(2)
        title = QLabel("今天的计划")
        title.setStyleSheet("font-size:20px; font-weight:600;")
        sub = QLabel(f"{self.day:%Y-%m-%d}  {_weekday_cn(self.day)}")
        sub.setObjectName("Muted")
        head.addWidget(title)
        head.addWidget(sub)
        top.addLayout(head, 1)
        root.addLayout(top)

        hint = QLabel(
            "每行一项任务；Enter 新增下一行，Ctrl+Enter 保存。"
            + ("中途还能从托盘随时追加。" if mode == "first" else "")
        )
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        root.addWidget(hint)

        card = QFrame()
        card.setObjectName("Card")
        cv = QVBoxLayout(card)
        cv.setContentsMargins(12, 10, 12, 10)
        cv.setSpacing(2)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_host = QWidget()
        self.list_host.setObjectName("Transparent")
        self.list_layout = QVBoxLayout(self.list_host)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(2)
        self.list_layout.addStretch(1)
        self.scroll.setWidget(self.list_host)
        cv.addWidget(self.scroll)
        root.addWidget(card, 1)

        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setStyleSheet(f"color:{theme.RED}; font-size:12px;")
        self.error.setVisible(False)
        root.addWidget(self.error)

        foot = QHBoxLayout()
        self.add_btn = QPushButton("＋ 再加一行")
        self.add_btn.setObjectName("Ghost")
        self.add_btn.clicked.connect(self.add_line)
        foot.addWidget(self.add_btn)
        self.count_label = QLabel()
        self.count_label.setObjectName("Muted")
        foot.addWidget(self.count_label)
        foot.addStretch(1)
        cancel = QPushButton("稍后再说")
        cancel.clicked.connect(self.reject)
        foot.addWidget(cancel)
        self.save_btn = QPushButton("保存计划")
        self.save_btn.setObjectName("Primary")
        self.save_btn.setDefault(True)
        self.save_btn.setMinimumWidth(110)
        self.save_btn.clicked.connect(self._on_save)
        foot.addWidget(self.save_btn)
        root.addLayout(foot)

        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self._on_save)
        QShortcut(QKeySequence("Ctrl+Enter"), self, activated=self._on_save)

        for _ in range(3):
            self.add_line()
        self._lines[0].title.setFocus()

    # ------------------------------------------------------------ helpers
    def add_line(self, after: EntryLine | None = None, focus: bool = True) -> EntryLine:
        line = EntryLine(len(self._lines) + 1)
        line.removed.connect(self.remove_line)
        line.enter_pressed.connect(self._on_enter)
        idx = self._lines.index(after) + 1 if after in self._lines else len(self._lines)
        self._lines.insert(idx, line)
        self.list_layout.insertWidget(idx, line)
        self._renumber()
        if focus:
            line.title.setFocus()
        return line

    def remove_line(self, line: EntryLine) -> None:
        if len(self._lines) <= 1:
            line.clear()
            return
        self._lines.remove(line)
        self.list_layout.removeWidget(line)
        line.deleteLater()
        self._renumber()

    def update_count(self) -> None:
        self._renumber()

    def _renumber(self) -> None:
        for i, ln in enumerate(self._lines, 1):
            ln.set_index(i)
        filled = sum(1 for ln in self._lines if ln.title.text().strip())
        self.count_label.setText(f"已填 {filled} 项" if filled else "")

    def _on_enter(self, line: EntryLine) -> None:
        idx = self._lines.index(line) if line in self._lines else -1
        if idx == len(self._lines) - 1:
            nxt = self.add_line()
        else:
            nxt = self._lines[idx + 1]
        nxt.title.setFocus()

    def _collect(self) -> list[dict]:
        items = []
        for ln in self._lines:
            v = ln.value()
            if v:
                items.append(v)
        return items

    # ------------------------------------------------------------- saving
    def _on_save(self) -> None:
        if self._saving:
            return
        items = self._collect()
        if not items:
            self._show_error("还没有填写任何任务")
            return
        dupes = [it["title"] for it in items if it["title"] in self.existing_titles]
        if dupes:
            self._show_error("当天已存在同名任务：" + "、".join(dupes[:3]))
            return
        self._saving = True
        self.save_requested.emit(items)  # 主窗口负责落库；失败调用 on_save_failed

    def on_save_succeeded(self, added: int) -> None:
        self._saving = False
        self.accept()
        self.added = added

    def on_save_failed(self, message: str) -> None:
        self._saving = False
        self._show_error(message)

    def _show_error(self, msg: str) -> None:
        self.error.setText(msg)
        self.error.setVisible(True)

    def reject(self) -> None:  # noqa: D401 - “关闭窗口不等于完成录入”
        self._saving = False
        super().reject()


def _weekday_cn(d: date) -> str:
    return ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"][d.weekday()]
