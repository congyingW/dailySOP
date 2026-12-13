"""Small reusable widgets: badges, cards, task row, progress header."""
from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QLayout,
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QGridLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app import config as C
from app.models import DailyRecord, Task
from ui import theme


class Badge(QLabel):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setStyleSheet(theme.badge_css(text))
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(19)

    def set_kind(self, text: str) -> None:
        self.setText(text)
        self.setStyleSheet(theme.badge_css(text))


class _WrappedText(QWidget):
    """Read-only wrapped text whose height follows its actual width.

    QLabel(wordWrap=True) doubles its sizeHint inside nested layouts, which made
    one-line task rows two lines tall. This widget paints the text itself and
    reports an honest heightForWidth.
    """

    _PAD = 1

    def __init__(self, text: str = "", parent=None, size: int = 12, color: str = ""):
        super().__init__(parent)
        self._text = text or ""
        self._color = color
        self._size = size
        self._strike = False
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    # ---------------------------------------------------------------- content
    def text(self) -> str:
        return self._text

    def set_text(self, text: str) -> None:
        self._text = text or ""
        self.updateGeometry()
        self.update()

    def setFontSize(self, px: int) -> None:
        self._size = px
        self.updateGeometry()
        self.update()

    def setStrike(self, on: bool) -> None:
        self._strike = on
        self.update()

    def setColor(self, color: str) -> None:
        self._color = color
        self.update()

    # ----------------------------------------------------------------- layout
    def _font(self):
        f = self.font()
        f.setPixelSize(self._size)
        f.setStrikeOut(self._strike)
        return f

    def _width(self) -> int:
        return max(20, self.width() - 2 * self._PAD)

    def _lines(self, width: int | None = None) -> int:
        fm = QFontMetrics(self._font())
        w = self._width() if width is None else width
        flags = int(
            Qt.TextFlag.TextWordWrap
            | Qt.TextFlag.TextWrapAnywhere
            | Qt.AlignmentFlag.AlignLeft
        )
        rect = fm.boundingRect(QRect(0, 0, w, 10_000), flags, self._text)
        return max(1, round(rect.height() / max(1, fm.lineSpacing())))

    def height(self, width: int | None = None) -> int:
        fm = QFontMetrics(self._font())
        return fm.lineSpacing() * self._lines(width) + 2 * self._PAD + 1

    def sizeHint(self) -> QSize:
        fm = QFontMetrics(self._font())
        return QSize(fm.horizontalAdvance(self._text) + 2, self.height())

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self.height(max(20, width - 2 * self._PAD))

    def minimumSizeHint(self) -> QSize:
        return QSize(20, self.height(20))

    # ------------------------------------------------------------------ paint
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setFont(self._font())
        painter.setPen(QColor(self._color or theme.TEXT))
        flags = int(
            Qt.TextFlag.TextWordWrap
            | Qt.TextFlag.TextWrapAnywhere
            | Qt.AlignmentFlag.AlignLeft
            | Qt.AlignmentFlag.AlignTop
        )
        painter.drawText(
            QRect(self._PAD, self._PAD, self._width(), self.height() - 2 * self._PAD + 2),
            flags,
            self._text,
        )
        painter.end()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self._text)


class WrappedTitle(_WrappedText):
    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent, size=13)


class MutedText(_WrappedText):
    def __init__(self, text: str = "", parent=None, color: str = ""):
        super().__init__(text, parent, size=12, color=color or theme.TEXT_2)


def make_spin_box(spin: QAbstractSpinBox):
    """隐藏 QSpinBox 自带的上下箭头（会渲染到框外），改用滚轮/键盘调节。"""
    spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
    return spin


class Card(QFrame):
    """White rounded container; content goes into ``body()``.

    QFrame honours QSS padding (including the border width), so the border stays
    unclipped while the first row sits exactly at ``padding``. Wrapping the body
    in another widget - as a first attempt did - made Qt 6.8 mis-size the card,
    so the padding is expressed once, in one place.
    """

    def __init__(self, parent=None, padding: int = 16, spacing: int = 10):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(
            f"QFrame#Card {{ background:{theme.CARD}; border:1px solid {theme.BORDER};"
            f" border-radius:10px; padding:{padding - 1}px; }}"
        )
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(spacing)
        self._lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

    def sizeHint(self):
        lay = self._lay
        lay.activate()
        margins = self.contentsMargins()
        return QSize(
            lay.sizeHint().width() + margins.left() + margins.right(),
            lay.sizeHint().height() + margins.top() + margins.bottom(),
        )

    def minimumSizeHint(self):
        # 与 sizeHint 一致，卡片不允许被压到内容之下。
        return self.sizeHint()

    def body(self) -> QVBoxLayout:
        return self._lay


class RoundCheck(QCheckBox):
    """Round checkbox used for 'mark done' on task rows."""


class TaskRow(QFrame):
    """One task line: [check] title + badges | remark | actions."""

    toggled_done = Signal(int, bool)
    edit_requested = Signal(int)
    delete_requested = Signal(int)
    copy_requested = Signal(int)
    copy_disabled = Signal(int)  # already copied

    def __init__(self, task: Task, readonly: bool = False, copied_to: str | None = None, parent=None):
        super().__init__(parent)
        self.task = task
        self.readonly = readonly
        self.setObjectName("TaskRow")
        self.setStyleSheet(
            f"#TaskRow {{ background: transparent; border-bottom: 1px solid {theme.BORDER}; }}"
            " #TaskRow:hover { background: #FBFCFE; }"
        )
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 10, 10, 10)
        h.setSpacing(10)

        self.check = QCheckBox()
        self.check.setFixedSize(20, 20)
        self.check.setToolTip("标记为已完成 / 取消完成")
        self.check.setChecked(task.status == C.STATUS_DONE)
        self.check.setEnabled(not readonly)
        self.check.stateChanged.connect(self._on_check)
        h.addWidget(self.check, 0, Qt.AlignmentFlag.AlignTop)

        # 徽章用网格固定列，避免换行的标题把徽章压到下一行
        rows = QVBoxLayout()
        rows.setSpacing(6)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)
        grid.setColumnStretch(0, 1)

        # 标题用“单段可换行文本框”，高度按实际宽度计算；QLabel 的 wordWrap 在这里会
        # 把 sizeHint 算成两倍行高，导致行高忽高忽低。
        self.title = WrappedTitle(task.title, self)
        self.title.setFontSize(13)
        self.title.setStrike(task.status == C.STATUS_DONE)
        self.title.setColor(
            theme.TEXT_2
            if task.status in (C.STATUS_DONE, C.STATUS_INCOMPLETE)
            else theme.TEXT
        )
        grid.addWidget(self.title, 0, 0, 2 if self._has_extra_badges(task, copied_to) else 1, 1)

        col = 1
        self.status_badge = Badge(task.status)
        grid.addWidget(self.status_badge, 0, col, 1, 1, Qt.AlignmentFlag.AlignRight)
        grid.addWidget(Badge(task.priority), 0, col + 1, 1, 1, Qt.AlignmentFlag.AlignRight)
        col += 2
        if task.source != C.SOURCE_NORMAL:
            grid.addWidget(Badge(task.source), 0, col, 1, 1, Qt.AlignmentFlag.AlignRight)
            col += 1
        self.extra_badges: list[Badge] = []
        if task.source_task_id:
            src = Badge("延期")
            src.setToolTip(f"来源任务 ID：{task.source_task_id}")
            grid.addWidget(src, 1, 1, 1, 1, Qt.AlignmentFlag.AlignRight)
            self.extra_badges.append(src)
        if copied_to:
            cb = Badge(f"已复制→{copied_to[5:]}")
            cb.setToolTip(f"已复制到 {copied_to}，不能重复复制")
            grid.addWidget(cb, 1, 2, 1, 2, Qt.AlignmentFlag.AlignRight)
            self.extra_badges.append(cb)
        rows.addLayout(grid)

        meta_parts = []
        if task.created_at:
            meta_parts.append(f"创建 {task.created_at:%m-%d %H:%M}")
        if task.completed_at and task.status == C.STATUS_DONE:
            meta_parts.append(f"完成 {task.completed_at:%m-%d %H:%M}")
        if meta_parts:
            rows.addWidget(MutedText(" · ".join(meta_parts)))
        if task.remark:
            rows.addWidget(MutedText(f"备注：{task.remark}"))
        if task.status == C.STATUS_INCOMPLETE and task.incomplete_reason:
            rows.addWidget(MutedText(f"未完成原因：{task.incomplete_reason}", color=theme.RED))
        h.addLayout(rows, 1)

        self.btns = QWidget()
        self.btns.setObjectName("Transparent")
        bh = QHBoxLayout(self.btns)
        bh.setContentsMargins(0, 0, 0, 0)
        bh.setSpacing(2)
        if not readonly:
            if task.status != C.STATUS_DONE:
                self._tool(bh, "⧉", "复制到明天", lambda: self.copy_requested.emit(task.id))
            self._tool(bh, "✎", "编辑", lambda: self.edit_requested.emit(task.id))
            self._tool(bh, "🗑", "删除", lambda: self.delete_requested.emit(task.id), danger=True)
        h.addWidget(self.btns, 0, Qt.AlignmentFlag.AlignTop)
        self.btns.setVisible(not readonly)

    @staticmethod
    def _has_extra_badges(task: Task, copied_to: str | None) -> bool:
        return bool(task.source_task_id or copied_to)

    def _tool(self, lay, text, tip, slot, danger=False):
        b = QToolButton()
        b.setText(text)
        b.setToolTip(tip)
        b.setFixedSize(26, 26)
        color = theme.RED if danger else theme.TEXT_2
        b.setStyleSheet(
            f"QToolButton {{ border:none; border-radius:6px; color:{color}; font-size:14px; background:transparent; }}"
            f"QToolButton:hover {{ background:{theme.HOVER}; }}"
        )
        b.clicked.connect(slot)
        lay.addWidget(b)
        return b

    def _on_check(self, state):
        if self.readonly:
            return
        self.toggled_done.emit(self.task.id, bool(state))


class ProgressHeader(QWidget):
    """Date + completion ribbon shown on the Today page."""

    def __init__(self, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        row = QHBoxLayout()
        self.date_label = QLabel()
        self.date_label.setStyleSheet("font-size:13px; font-weight:600;")
        row.addWidget(self.date_label)
        row.addStretch(1)
        self.counts = QLabel()
        self.counts.setObjectName("Muted")
        row.addWidget(self.counts)
        v.addLayout(row)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.bar.setRange(0, 100)
        v.addWidget(self.bar)
        self.detail = QLabel()
        self.detail.setObjectName("Muted")
        v.addWidget(self.detail)
        self.extra = QLabel()
        self.extra.setWordWrap(True)
        v.addWidget(self.extra)
        v.addStretch(1)

    def set_record(self, rec: DailyRecord, weekday_cn: str = "") -> None:
        d = rec.record_date
        self.date_label.setText(f"{d}  {weekday_cn}")
        pct = round(rec.rate) if rec.total else 0
        self.bar.setValue(pct)
        self.counts.setText(f"完成率 {pct}%")
        self.detail.setText(
            f"共 {rec.total} 项 · 已完成 {rec.done} · 未完成 {rec.incomplete} · 待确认 {rec.pending}"
        )
        if rec.review_status == C.REVIEW_DONE:
            t = rec.review_time
            self.extra.setText(f"✓ 今日复盘已完成{('（' + t.strftime('%H:%M')) + '）' if t else ''}")
            self.extra.setStyleSheet(f"color:{theme.GREEN}; font-size:12px;")
        else:
            self.extra.setText("")
            self.extra.setStyleSheet("")


def today_weekday_cn() -> str:
    names = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
    return names[C.today().weekday()]
