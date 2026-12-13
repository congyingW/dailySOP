"""“标记未完成”原因选择（今日页直接修改状态时使用）。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
)

from app import config as C
from ui import theme


class IncompleteReasonDialog(QDialog):
    def __init__(self, parent=None, task_title: str = "", current: str = ""):
        super().__init__(parent)
        self.setWindowTitle("未完成原因")
        self.setMinimumWidth(420)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 16)
        v.setSpacing(10)
        head = QLabel("标记为未完成")
        head.setStyleSheet("font-size:16px; font-weight:600;")
        v.addWidget(head)
        t = QLabel(task_title)
        t.setObjectName("Muted")
        t.setWordWrap(True)
        v.addWidget(t)
        self.reason = QComboBox()
        self.reason.addItems(C.INCOMPLETE_REASONS)
        v.addWidget(self.reason)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("补充说明（选择“其他”时必填）")
        self.text.setFixedHeight(64)
        v.addWidget(self.text)
        self.hint = QLabel()
        self.hint.setStyleSheet(f"color:{theme.RED}; font-size:12px;")
        self.hint.setVisible(False)
        v.addWidget(self.hint)
        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        btns.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
        btns.button(QDialogButtonBox.StandardButton.Ok).setObjectName("Primary")
        btns.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        btns.accepted.connect(self._check)
        btns.rejected.connect(self.reject)
        v.addWidget(btns)
        if current:
            for r in C.INCOMPLETE_REASONS:
                if current.startswith(r):
                    self.reason.setCurrentText(r)
                    break

    def _check(self):
        if self.reason.currentText() == C.REASON_OTHER and not self.text.toPlainText().strip():
            self.hint.setText("选择“其他”时需要填写说明")
            self.hint.setVisible(True)
            self.text.setFocus()
            return
        self.accept()

    def reason_value(self) -> tuple[str, str]:
        return self.reason.currentText(), self.text.toPlainText().strip()
