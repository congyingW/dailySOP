"""系统设置页：开机启动、解锁弹窗、复盘时间、备份、导出、数据目录。"""
from __future__ import annotations

from datetime import time
from pathlib import Path

from PySide6.QtCore import QDate, QTime, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDateEdit,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QWidget,
    QFrame,
    QScrollArea,
    QPushButton,
    QSpinBox,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from app import config as C
from services.export_service import ExportError
from ui import theme
from ui.widgets import Card, make_spin_box


def _mid_label(text: str) -> QLabel:
    """和 34px 高输入框同一水平线居中的小标签。"""
    lab = QLabel(text)
    lab.setFixedHeight(34)
    return lab


def _fit_label(label: QLabel) -> QLabel:
    """自动换行的 QLabel 按真实行数申请高度（QLabel 的 sizeHint 只算一行）。"""
    base = label.fontMetrics().lineSpacing()
    label.setMinimumHeight(base)

    def _apply() -> None:
        need = label.heightForWidth(label.width()) if label.width() > 0 else 0
        label.setMinimumHeight(max(base, need))

    orig_resize = label.resizeEvent

    def _on_resize(event):
        orig_resize(event)
        _apply()

    label.resizeEvent = _on_resize
    label._fit = _apply
    _apply()
    return label


class SettingsPage(QWidget):
    settings_changed = Signal()
    export_requested = Signal(object, object)  # (start|None, end|None)

    def __init__(self, services, parent=None):
        super().__init__(parent)
        self.settings = services["settings"]
        self.backup = services["backup"]
        self.svc = services["task"]

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; }")
        inner = QWidget()
        inner.setObjectName("TransparentRoot")
        self.scroll.setWidget(inner)
        shell = QVBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        shell.addWidget(self.scroll)

        root = QVBoxLayout(inner)
        self.setObjectName("TransparentRoot")
        root.setContentsMargins(28, 22, 28, 20)
        root.setSpacing(14)

        t = QLabel("系统设置")
        t.setObjectName("PageTitle")
        s = QLabel("所有数据保存在本机，不需要账号，也不联网。")
        s.setObjectName("PageSub")
        root.addWidget(t)
        root.addWidget(s)

        # 通用
        c1 = Card(padding=16, spacing=12)
        h1 = QLabel("启动与提醒")
        h1.setStyleSheet("font-weight:600; font-size:14px;")
        c1.body().addWidget(h1)
        self.autostart = QCheckBox("开机自动启动（登录后驻留托盘）")
        self.autostart.toggled.connect(self._on_autostart)
        c1.body().addWidget(self.autostart)
        self.unlock_popup = QCheckBox("每天首次解锁屏幕后弹出“今天的计划”")
        self.unlock_popup.toggled.connect(self._save_general)
        c1.body().addWidget(self.unlock_popup)
        row = QHBoxLayout()
        self.review_enabled = QCheckBox("开启日终复盘提醒，时间：")
        self.review_enabled.toggled.connect(self._save_general)
        row.addWidget(self.review_enabled)
        self.review_time = QTimeEdit()
        self.review_time.setDisplayFormat("HH:mm")
        make_spin_box(self.review_time)
        self.review_time.timeChanged.connect(self._save_general)
        row.addWidget(self.review_time)
        row.addStretch(1)
        c1.body().addLayout(row)
        hint = QLabel("复盘提醒以系统通知加窗口的形式出现；如果当时锁屏或休眠，下次解锁/启动时会补提醒。")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        _fit_label(hint)
        c1.body().addWidget(hint)
        root.addWidget(c1)

        # 备份
        c2 = Card(padding=16, spacing=10)
        h2 = QLabel("数据备份")
        h2.setStyleSheet("font-weight:600; font-size:14px;")
        c2.body().addWidget(h2)
        self.backup_enabled = QCheckBox("每天自动备份一次数据库")
        self.backup_enabled.toggled.connect(self._save_general)
        c2.body().addWidget(self.backup_enabled)

        row_dir = QHBoxLayout()
        row_dir.setSpacing(8)
        lbl_dir = QLabel("备份目录")
        lbl_dir.setFixedWidth(64)
        lbl_dir.setFixedHeight(36)
        self.backup_dir = QLineEdit()
        self.backup_dir.setPlaceholderText(f"默认：{C.backup_dir()}")
        self.backup_dir.editingFinished.connect(self._save_general)
        browse = QPushButton("选择…")
        browse.setObjectName("Ghost")
        browse.clicked.connect(self._choose_backup_dir)
        row_dir.addWidget(lbl_dir)
        row_dir.addWidget(self.backup_dir, 1)
        row_dir.addWidget(browse)
        c2.body().addLayout(row_dir)

        row_keep = QHBoxLayout()
        row_keep.setSpacing(8)
        lbl_keep = QLabel("保留份数")
        lbl_keep.setFixedWidth(64)
        lbl_keep.setFixedHeight(36)
        self.backup_keep = QSpinBox()
        self.backup_keep.setRange(1, 365)
        self.backup_keep.setFixedWidth(90)
        make_spin_box(self.backup_keep)
        self.backup_keep.valueChanged.connect(self._save_general)
        row_keep.addWidget(lbl_keep)
        row_keep.addWidget(self.backup_keep)
        lbl_keep_hint = QLabel("份，超出自动删除最旧的备份")
        lbl_keep_hint.setFixedHeight(36)
        row_keep.addWidget(lbl_keep_hint)
        row_keep.addStretch(1)
        c2.body().addLayout(row_keep)

        btns = QHBoxLayout()
        do_backup = QPushButton("立即备份")
        do_backup.clicked.connect(self._backup_now)
        open_dir = QPushButton("打开备份目录")
        open_dir.setObjectName("Ghost")
        open_dir.clicked.connect(self._open_backup_dir)
        btns.addWidget(do_backup)
        btns.addWidget(open_dir)
        btns.addStretch(1)
        c2.body().addLayout(btns)
        self.last_backup = QLabel()
        self.last_backup.setObjectName("Muted")
        self.last_backup.setWordWrap(True)
        self.last_backup.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        _fit_label(self.last_backup)
        c2.body().addWidget(self.last_backup)
        root.addWidget(c2)

        # 导出
        c3 = Card(padding=16, spacing=10)
        h3 = QLabel("导出 Excel")
        h3.setStyleSheet("font-weight:600; font-size:14px;")
        c3.body().addWidget(h3)
        erow = QHBoxLayout()
        self.start_date = QDateEdit(QDate.currentDate().addMonths(-1))
        self.start_date.setCalendarPopup(True)
        self.start_date.setDisplayFormat("yyyy-MM-dd")
        make_spin_box(self.start_date)
        self.end_date = QDateEdit(QDate.currentDate())
        self.end_date.setCalendarPopup(True)
        self.end_date.setDisplayFormat("yyyy-MM-dd")
        make_spin_box(self.end_date)
        erow.addWidget(_mid_label("从"))
        erow.addWidget(self.start_date)
        erow.addWidget(_mid_label("到"))
        erow.addWidget(self.end_date)
        all_btn = QPushButton("导出全部")
        all_btn.clicked.connect(lambda: self.export_requested.emit(None, None))
        range_btn = QPushButton("导出所选范围")
        range_btn.setObjectName("Primary")
        range_btn.clicked.connect(self._export_range)
        erow.addWidget(all_btn)
        erow.addWidget(range_btn)
        erow.addStretch(1)
        c3.body().addLayout(erow)
        ehint = QLabel("导出文件包含三张工作表：任务明细、每日统计、修改日志。")
        ehint.setObjectName("Muted")
        c3.body().addWidget(ehint)
        root.addWidget(c3)

        # 数据位置
        c4 = Card(padding=16, spacing=8)
        h4 = QLabel("数据与程序")
        h4.setStyleSheet("font-weight:600; font-size:14px;")
        c4.body().addWidget(h4)
        mode = "便携模式（数据在程序目录 data/ 下）" if C.is_portable() else "标准模式（数据在 %LOCALAPPDATA%\\DailySOP）"
        self.mode_label = QLabel(f"运行模式：{mode}")
        self.mode_label.setObjectName("Muted")
        c4.body().addWidget(self.mode_label)
        self.path_label = QLabel(f"数据库：{C.db_path()}")
        self.path_label.setObjectName("Muted")
        self.path_label.setWordWrap(True)
        self.path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        _fit_label(self.path_label)
        c4.body().addWidget(self.path_label)
        orow = QHBoxLayout()
        open_data = QPushButton("打开数据目录")
        open_data.setObjectName("Ghost")
        open_data.clicked.connect(self._open_data_dir)
        orow.addWidget(open_data)
        orow.addStretch(1)
        c4.body().addLayout(orow)
        self.remote_label = QLabel(
            "远程会话：Remote Desktop 登录时不会误当成“本机解锁”自动弹窗（可在托盘手动打开）。"
        )
        self.remote_label.setObjectName("Muted")
        self.remote_label.setWordWrap(True)
        _fit_label(self.remote_label)
        c4.body().addWidget(self.remote_label)
        root.addWidget(c4)
        root.addStretch(1)

        self.reload()

    # ------------------------------------------------------------ loading
    def reload(self) -> None:
        from windows import autostart

        st = self.settings
        self._loading = True
        try:
            try:
                reg_enabled = autostart.is_enabled()
            except Exception:  # noqa: BLE001
                reg_enabled = st.get_bool(st.KEY_AUTOSTART)
            self.autostart.setChecked(reg_enabled)
            self.unlock_popup.setChecked(st.get_bool(st.KEY_UNLOCK_POPUP))
            self.review_enabled.setChecked(st.get_bool(st.KEY_REVIEW_ENABLED))
            t = st.review_time()
            self.review_time.setTime(QTime(t.hour, t.minute))
            self.backup_enabled.setChecked(st.get_bool(st.KEY_BACKUP_ENABLED))
            self.backup_dir.setText(st.get(st.KEY_BACKUP_DIR))
            self.backup_keep.setValue(st.backup_keep())
        finally:
            self._loading = False
        self._refresh_last_backup()
        self.layout().activate()

    def _refresh_last_backup(self) -> None:
        row = self.repo_last_backup()
        if row:
            self.last_backup.setText(f"最近一次备份：{row['backup_time']} · {row['backup_path']}")
        else:
            self.last_backup.setText("还没有备份记录")

    def repo_last_backup(self):
        try:
            return self.svc.repo.last_backup() if hasattr(self.svc, "repo") else None
        except Exception:  # noqa: BLE001
            return None

    # ------------------------------------------------------------ saving
    def _save_general(self, *_):
        if getattr(self, "_loading", False):
            return
        st = self.settings
        st.set_bool(st.KEY_UNLOCK_POPUP, self.unlock_popup.isChecked())
        st.set_bool(st.KEY_REVIEW_ENABLED, self.review_enabled.isChecked())
        t = self.review_time.time()
        st.set(st.KEY_REVIEW_TIME, f"{t.hour():02d}:{t.minute():02d}")
        st.set_bool(st.KEY_BACKUP_ENABLED, self.backup_enabled.isChecked())
        st.set(st.KEY_BACKUP_DIR, self.backup_dir.text().strip())
        st.set(st.KEY_BACKUP_KEEP, self.backup_keep.value())
        self.settings_changed.emit()

    def _on_autostart(self, checked: bool) -> None:
        if getattr(self, "_loading", False):
            return
        from windows import autostart

        ok = autostart.set_enabled(checked)
        self.settings.set_bool(self.settings.KEY_AUTOSTART, checked)
        if not ok:
            QMessageBox.warning(self, "开机启动", "写入启动项失败，请检查系统权限或安全软件设置。")
            self.reload()

    # ------------------------------------------------------------ actions
    def _choose_backup_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "选择备份目录", str(self.settings.backup_directory()))
        if d:
            self.backup_dir.setText(d)
            self._save_general()

    def _backup_now(self) -> None:
        try:
            path = self.backup.backup_now("manual")
            self._refresh_last_backup()
            QMessageBox.information(self, "备份完成", f"已备份到：\n{path}")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "备份失败", f"备份失败：{exc}")

    def _open_backup_dir(self) -> None:
        self._open_path(self.settings.backup_directory())

    def _open_data_dir(self) -> None:
        self._open_path(C.data_dir())

    def _open_path(self, path: Path) -> None:
        import os
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _export_range(self) -> None:
        qs, qe = self.start_date.date(), self.end_date.date()
        s = qs.toPython()
        e = qe.toPython()
        if s > e:
            QMessageBox.warning(self, "日期范围", "开始日期不能晚于结束日期")
            return
        self.export_requested.emit(s, e)
