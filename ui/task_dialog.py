"""新增 / 编辑单个任务（今日页与历史页共用）。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QVBoxLayout,
)

from app import config as C
from app.models import Task
from ui import theme


class TaskDialog(QDialog):
    def __init__(self, parent=None, task: Task | None = None, day_label: str = "", allow_status: bool = False):
        super().__init__(parent)
        self.task = task
        self.setWindowTitle("编辑任务" if task else "新增任务")
        self.setMinimumWidth(460)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 16)
        root.setSpacing(12)

        head = QLabel("编辑任务" if task else "新增任务")
        head.setStyleSheet("font-size:17px; font-weight:600;")
        root.addWidget(head)
        if day_label:
            sub = QLabel(f"所属日期：{day_label}")
            sub.setObjectName("Muted")
            root.addWidget(sub)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(10)

        self.title_edit = QLineEdit(task.title if task else "")
        self.title_edit.setPlaceholderText("任务名称（必填）")
        form.addRow("任务", self.title_edit)

        self.priority = QComboBox()
        self.priority.addItems(C.PRIORITIES)
        if task:
            self.priority.setCurrentText(task.priority)
        form.addRow("优先级", self.priority)

        self.status = QComboBox()
        self.status.addItems([C.STATUS_PENDING, C.STATUS_DONE, C.STATUS_INCOMPLETE])
        self.status.setEnabled(allow_status)
        if task:
            self.status.setCurrentText(task.status)
        if not allow_status:
            self.status.setToolTip("状态请在今日页勾选或通过复盘提交")
        form.addRow("状态", self.status)

        self.remark = QPlainTextEdit(task.remark if task else "")
        self.remark.setPlaceholderText("备注（可选）")
        self.remark.setFixedHeight(72)
        form.addRow("备注", self.remark)

        root.addLayout(form)

        note = QLabel("所有修改都会写入修改日志。")
        note.setObjectName("Muted")
        root.addWidget(note)

        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        btns.button(QDialogButtonBox.StandardButton.Save).setText("保存")
        btns.button(QDialogButtonBox.StandardButton.Save).setObjectName("Primary")
        btns.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        btns.accepted.connect(self._on_accept)
        btns.rejected.connect(self.reject)
        root.addWidget(btns)
        self.title_edit.setFocus()

    def _on_accept(self) -> None:
        if not self.title_edit.text().strip():
            QMessageBox.warning(self, "提示", "任务名称不能为空")
            self.title_edit.setFocus()
            return
        if self.status.currentText() == C.STATUS_INCOMPLETE and not (self.task and self.task.incomplete_reason):
            QMessageBox.information(
                self, "提示",
                "“未完成”需要说明原因，请在日终复盘窗口里确认，或使用今日页的“标记未完成”。",
            )
        self.accept()

    def values(self) -> dict:
        v = {
            "title": self.title_edit.text().strip(),
            "priority": self.priority.currentText(),
            "remark": self.remark.toPlainText().strip(),
        }
        if self.status.isEnabled():
            v["status"] = self.status.currentText()
        return v
