"""今日计划页：日期、完成进度、任务列表、快速新增、复盘入口。"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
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
from services.task_service import ServiceError
from ui import theme
from ui.widgets import Card, ProgressHeader, TaskRow


class TodayPage(QWidget):
    review_requested = Signal()
    data_changed = Signal()
    export_xlsx_requested = Signal()
    add_plan_requested = Signal()

    def __init__(self, services, parent=None):
        super().__init__(parent)
        self.svc = services["task"]
        self.review_svc = services.get("review")
        self._rows: list[TaskRow] = []

        self.setObjectName("TransparentRoot")
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 20)
        root.setSpacing(16)

        head = QHBoxLayout()
        hv = QVBoxLayout()
        hv.setSpacing(2)
        self.title = QLabel("今日计划")
        self.title.setObjectName("PageTitle")
        self.sub = QLabel()
        self.sub.setObjectName("PageSub")
        hv.addWidget(self.title)
        hv.addWidget(self.sub)
        head.addLayout(hv, 1)
        self.export_btn = QPushButton("导出 Excel")
        self.export_btn.clicked.connect(self.export_xlsx_requested.emit)
        head.addWidget(self.export_btn)
        self.review_btn = QPushButton("日终复盘")
        self.review_btn.setObjectName("Primary")
        self.review_btn.clicked.connect(self.review_requested.emit)
        head.addWidget(self.review_btn)
        root.addLayout(head)

        # 进度卡片
        prog_card = Card(padding=16, spacing=6)
        self.progress = ProgressHeader()
        prog_card.body().addWidget(self.progress)
        root.addWidget(prog_card)

        # 快速新增
        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        self.new_title = QLineEdit()
        self.new_title.setPlaceholderText("快速新增今天要做的事，回车添加…")
        self.new_title.returnPressed.connect(self._quick_add)
        add_row.addWidget(self.new_title, 1)
        self.new_prio = QComboBox()
        self.new_prio.addItems(C.PRIORITIES)
        self.new_prio.setFixedWidth(84)
        add_row.addWidget(self.new_prio)
        add_btn = QPushButton("添加")
        add_btn.clicked.connect(self._quick_add)
        add_row.addWidget(add_btn)
        more = QPushButton("批量录入")
        more.setObjectName("Ghost")
        more.clicked.connect(self.add_plan_requested.emit)
        add_row.addWidget(more)
        root.addLayout(add_row)

        # 任务列表
        list_card = QFrame()
        list_card.setObjectName("Card")
        lv = QVBoxLayout(list_card)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.host = QWidget()
        self.host.setObjectName("Transparent")
        self.list_layout = QVBoxLayout(self.host)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(0)
        self.list_layout.addStretch(1)
        self.empty = QLabel("今天还没有计划。在上面输入框添加，或点“批量录入”。")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setObjectName("Muted")
        self.empty.setMinimumHeight(120)
        self.list_layout.insertWidget(0, self.empty)
        self.scroll.setWidget(self.host)
        lv.addWidget(self.scroll)
        root.addWidget(list_card, 1)

        self.refresh()

    # ------------------------------------------------------------ actions
    def _quick_add(self) -> None:
        title = self.new_title.text().strip()
        if not title:
            return
        try:
            self.svc.add_task(title, self.new_prio.currentText())
        except ServiceError as exc:
            QMessageBox.warning(self, "无法添加", str(exc))
            return
        self.new_title.clear()
        self.refresh()
        self.data_changed.emit()

    def _clear_rows(self) -> None:
        for r in self._rows:
            self.list_layout.removeWidget(r)
            r.setParent(None)
            r.deleteLater()
        self._rows = []

    def refresh(self) -> None:
        rec = self.svc.day()
        self._clear_rows()
        self.progress.set_record(rec, _weekday_cn())
        self.sub.setText(f"{rec.record_date} · {_weekday_cn()} · 计划只归属于创建它的日期")
        self.empty.setVisible(not rec.tasks)
        for t in rec.tasks:
            copied = None
            if t.status != C.STATUS_DONE:
                try:
                    existing = self.svc.repo.find_delay_copy(t.id)
                    copied = existing.record_date if existing else None
                except Exception:  # noqa: BLE001
                    copied = None
            row = TaskRow(t, copied_to=copied)
            row.toggled_done.connect(self._on_toggle)
            row.edit_requested.connect(self._on_edit)
            row.delete_requested.connect(self._on_delete)
            row.copy_requested.connect(self._on_copy)
            self._rows.append(row)
            self.list_layout.insertWidget(self.list_layout.count() - 1, row)
        # 复盘按钮
        can_review = rec.review_status != C.REVIEW_DONE and bool(rec.tasks)
        self.review_btn.setEnabled(can_review)
        self.review_btn.setToolTip("" if can_review else ("今天没有任务" if not rec.tasks else "今日复盘已完成，可在历史记录中查看"))

    # ------------------------------------------------------------ handlers
    def _on_toggle(self, task_id: int, checked: bool) -> None:
        task = self.svc.get_task(task_id)
        if task is None:
            return
        try:
            if checked:
                self.svc.update_task(task_id, {"status": C.STATUS_DONE})
            elif task.status == C.STATUS_INCOMPLETE:
                # 取消勾选时回到待完成
                self.svc.update_task(task_id, {"status": C.STATUS_PENDING, "incomplete_reason": ""})
            else:
                self.svc.update_task(task_id, {"status": C.STATUS_PENDING})
        except ServiceError as exc:
            QMessageBox.warning(self, "无法修改", str(exc))
        self.refresh()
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
        box = QMessageBox(self)
        box.setWindowTitle("删除任务")
        box.setText(f"确定删除「{task.title}」？")
        box.setInformativeText("删除只是隐藏任务，修改日志和统计记录都会保留。")
        yes = box.addButton("删除", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is yes:
            self.svc.delete_task(task_id)
            self.refresh()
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
        QMessageBox.information(self, "已复制", f"已复制到 {new.record_date}（新任务 ID {new.id}），原任务保持不变。")


def _weekday_cn() -> str:
    return ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"][C.today().weekday()]
