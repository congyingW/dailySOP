"""历史记录页：月历 + 日期明细 + 搜索/筛选 + 修改日志入口。"""
from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QTextCharFormat
from PySide6.QtWidgets import (
    QCalendarWidget,
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app import config as C
from app.models import Task
from services.task_service import ServiceError
from ui import theme
from ui.widgets import Card, TaskRow


class ChangeLogDialog(QDialog):
    def __init__(self, repo, task_id: int, title: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"修改日志 · 任务 #{task_id}")
        self.setMinimumSize(720, 420)
        from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem

        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 14)
        head = QLabel(title)
        head.setStyleSheet("font-size:15px; font-weight:600;")
        head.setWordWrap(True)
        v.addWidget(head)
        logs = repo.logs_for_task(task_id)
        table = QTableWidget(len(logs), 5)
        table.setHorizontalHeaderLabels(["时间", "操作", "字段", "修改前", "修改后"])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        for r, lg in enumerate(logs):
            vals = [
                lg.changed_at.strftime("%Y-%m-%d %H:%M:%S") if lg.changed_at else "",
                lg.action,
                lg.field_name,
                lg.old_value,
                lg.new_value,
            ]
            for c, val in enumerate(vals):
                table.setItem(r, c, QTableWidgetItem(val))
        hh = table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        v.addWidget(table, 1)
        close = QPushButton("关闭")
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(close)
        v.addLayout(row)


class HistoryPage(QWidget):
    data_changed = Signal()

    def __init__(self, services, parent=None):
        super().__init__(parent)
        self.svc = services["task"]
        self.repo = self.svc.repo
        self.current: date = C.today()
        self._rows: list[TaskRow] = []

        root = QVBoxLayout(self)
        self.setObjectName("TransparentRoot")
        root.setContentsMargins(28, 22, 28, 20)
        root.setSpacing(14)

        head = QHBoxLayout()
        hv = QVBoxLayout()
        hv.setSpacing(2)
        t = QLabel("历史记录")
        t.setObjectName("PageTitle")
        s = QLabel("查看任意日期的计划与完成情况，历史任务可以编辑")
        s.setObjectName("PageSub")
        hv.addWidget(t)
        hv.addWidget(s)
        head.addLayout(hv, 1)
        root.addLayout(head)

        body = QHBoxLayout()
        body.setSpacing(14)

        # 左：日历 + 筛选
        left = QVBoxLayout()
        left.setSpacing(12)
        cal_card = Card(padding=12, spacing=8)
        self.calendar = QCalendarWidget()
        self.calendar.setGridVisible(False)
        self.calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.calendar.setMaximumDate(QDate.currentDate())
        self.calendar.clicked.connect(self._on_calendar_clicked)
        self.calendar.selectionChanged.connect(self._on_calendar_clicked)
        cal_card.body().addWidget(self.calendar)
        left.addWidget(cal_card)

        filt_card = Card(padding=12, spacing=8)
        fl = QLabel("筛选")
        fl.setStyleSheet("font-weight:600;")
        filt_card.body().addWidget(fl)
        self.search = QLineEdit()
        self.search.setPlaceholderText("按任务名称搜索（输入后自动筛选）")
        self.search.textChanged.connect(self.refresh)
        filt_card.body().addWidget(self.search)
        self.f_status = QComboBox()
        self.f_status.addItem("全部状态", "")
        for s_ in C.STATUSES:
            self.f_status.addItem(s_, s_)
        self.f_status.currentIndexChanged.connect(self.refresh)
        filt_card.body().addWidget(self.f_status)
        self.f_prio = QComboBox()
        self.f_prio.addItem("全部优先级", "")
        for p in C.PRIORITIES:
            self.f_prio.addItem(p, p)
        self.f_prio.currentIndexChanged.connect(self.refresh)
        filt_card.body().addWidget(self.f_prio)
        self.f_source = QComboBox()
        self.f_source.addItem("全部来源", "")
        for s_ in C.SOURCES:
            self.f_source.addItem(s_, s_)
        self.f_source.currentIndexChanged.connect(self.refresh)
        filt_card.body().addWidget(self.f_source)
        left.addWidget(filt_card)
        left.addStretch(1)
        left_w = QWidget()
        left_w.setLayout(left)
        left_w.setFixedWidth(300)
        body.addWidget(left_w)

        # 右：当日明细
        right = QVBoxLayout()
        right.setSpacing(10)
        bar = QHBoxLayout()
        self.day_title = QLabel()
        self.day_title.setStyleSheet("font-size:16px; font-weight:600;")
        bar.addWidget(self.day_title)
        self.day_stats = QLabel()
        self.day_stats.setObjectName("Muted")
        bar.addWidget(self.day_stats)
        bar.addStretch(1)
        prev_btn = QPushButton("前一天")
        prev_btn.setObjectName("Ghost")
        prev_btn.clicked.connect(lambda: self._shift(-1))
        next_btn = QPushButton("后一天")
        next_btn.setObjectName("Ghost")
        next_btn.clicked.connect(lambda: self._shift(1))
        bar.addWidget(prev_btn)
        bar.addWidget(next_btn)
        right.addLayout(bar)

        card = Card(padding=0, spacing=0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.host = QWidget()
        self.host.setObjectName("Transparent")
        self.list_layout = QVBoxLayout(self.host)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(0)
        self.list_layout.addStretch(1)
        self.empty = QLabel("这一天没有任务记录")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setObjectName("Muted")
        self.empty.setMinimumHeight(120)
        self.scroll.setWidget(self.host)
        card.body().addWidget(self.scroll)
        right.addWidget(card, 1)
        body.addLayout(right, 1)
        root.addLayout(body, 1)

        self._mark_calendar()

    # ------------------------------------------------------------ calendar
    def _mark_calendar(self) -> None:
        fmt_plain = QTextCharFormat()
        try:
            month_start = date(self.calendar.yearShown(), self.calendar.monthShown(), 1)
        except ValueError:
            return
        _, month_end = C.month_range(month_start)
        active = self.repo.active_dates_between(month_start, month_end)
        for d_str in active:
            d = C.s2d(d_str)
            qd = QDate(d.year, d.month, d.day)
            fmt = QTextCharFormat()
            fmt.setFontWeight(600)
            fmt.setForeground(QBrush(QColor(theme.PRIMARY)))
            self.calendar.setDateTextFormat(qd, fmt)
        # 清除本月未记录日期的旧格式
        cur = month_start
        while cur <= month_end:
            if C.d2s(cur) not in active:
                self.calendar.setDateTextFormat(QDate(cur.year, cur.month, cur.day), fmt_plain)
            cur += timedelta(days=1)

    def _on_calendar_clicked(self, *_):
        qd = self.calendar.selectedDate()
        self.current = date(qd.year(), qd.month(), qd.day())
        self.refresh()

    def _shift(self, days: int) -> None:
        d = self.current + timedelta(days=days)
        if d > C.today():
            return
        self.current = d
        qd = QDate(d.year, d.month, d.day())
        self.calendar.blockSignals(True)
        self.calendar.setSelectedDate(qd)
        self.calendar.blockSignals(False)
        self.refresh()

    # ------------------------------------------------------------- content
    def show_date(self, d: date) -> None:
        self.current = d
        qd = QDate(d.year, d.month, d.day())
        self.calendar.setSelectedDate(qd)
        if isinstance(self.calendar.monthShown(), int):
            self.calendar.setCurrentPage(d.year, d.month)
        self.refresh()

    def _clear(self) -> None:
        for r in self._rows:
            self.list_layout.removeWidget(r)
            r.deleteLater()
        self._rows = []

    def refresh(self) -> None:
        self._clear()
        rec = self.repo.day_record_with_tasks(self.current)
        tasks: list[Task] = rec.tasks if rec else []
        q = self.search.text().strip().lower()
        st = self.f_status.currentData()
        pr = self.f_prio.currentData()
        src = self.f_source.currentData()
        if q:
            tasks = [t for t in tasks if q in t.title.lower() or q in (t.remark or "").lower()]
        if st:
            tasks = [t for t in tasks if t.status == st]
        if pr:
            tasks = [t for t in tasks if t.priority == pr]
        if src:
            tasks = [t for t in tasks if t.source == src]

        wd = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"][self.current.weekday()]
        self.day_title.setText(f"{self.current:%Y-%m-%d}  {wd}")
        if rec:
            self.day_stats.setText(
                f"共 {len(rec.tasks)} 项 · 完成 {rec.done} · 未完成 {rec.incomplete} · "
                f"待确认 {rec.pending} · 完成率 {round(rec.rate) if rec.tasks else 0}%"
                f" · {rec.review_status}"
            )
        else:
            self.day_stats.setText("无记录")
        self.empty.setVisible(not tasks)
        if not tasks and self.list_layout.indexOf(self.empty) < 0:
            self.list_layout.insertWidget(0, self.empty)
        for t in tasks:
            copied = None
            if t.status != C.STATUS_DONE:
                try:
                    ex = self.repo.find_delay_copy(t.id)
                    copied = ex.record_date if ex else None
                except Exception:  # noqa: BLE001
                    copied = None
            row = TaskRow(t, copied_to=copied)
            row.toggled_done.connect(self._on_toggle)
            row.edit_requested.connect(self._on_edit)
            row.delete_requested.connect(self._on_delete)
            row.copy_requested.connect(self._on_copy)
            # 双击行查看修改日志
            row.mouseDoubleClickEvent = (lambda ev, tid=t.id, tt=t.title: self._show_logs(tid, tt))  # type: ignore[assignment]
            self._rows.append(row)
            self.list_layout.insertWidget(self.list_layout.count() - 1, row)

    # ------------------------------------------------------------ handlers
    def _on_toggle(self, task_id: int, checked: bool) -> None:
        t = self.svc.get_task(task_id)
        if t is None:
            return
        if checked:
            self.svc.update_task(task_id, {"status": C.STATUS_DONE})
        elif t.status == C.STATUS_INCOMPLETE:
            self.svc.update_task(task_id, {"status": C.STATUS_PENDING, "incomplete_reason": ""})
        else:
            self.svc.update_task(task_id, {"status": C.STATUS_PENDING})
        self.refresh()
        self._mark_calendar()
        self.data_changed.emit()

    def _on_edit(self, task_id: int) -> None:
        from ui.task_dialog import TaskDialog

        task = self.svc.get_task(task_id)
        if task is None:
            return
        dlg = TaskDialog(self, task=task, day_label=task.record_date)
        if dlg.exec():
            try:
                self.svc.update_task(task_id, dlg.values())
            except ServiceError as exc:
                QMessageBox.warning(self, "无法保存", str(exc))
            self.refresh()
            self.data_changed.emit()

    def _on_delete(self, task_id: int) -> None:
        task = self.svc.get_task(task_id)
        if task is None:
            return
        if QMessageBox.question(
            self, "删除任务", f"确定删除「{task.title}」？记录仍会保留在修改日志中。"
        ) == QMessageBox.StandardButton.Yes:
            self.svc.delete_task(task_id)
            self.refresh()
            self._mark_calendar()
            self.data_changed.emit()

    def _on_copy(self, task_id: int) -> None:
        try:
            new = self.svc.copy_to_tomorrow(task_id)
        except ServiceError as exc:
            QMessageBox.information(self, "复制到明天", str(exc))
            self.refresh()
            return
        self.refresh()
        self.data_changed.emit()
        QMessageBox.information(self, "已复制", f"已复制到 {new.record_date}（新任务 ID {new.id}）。")

    def _show_logs(self, task_id: int, title: str) -> None:
        ChangeLogDialog(self.repo, task_id, title, self).exec()
