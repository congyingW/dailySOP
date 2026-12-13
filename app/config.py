"""Paths, constants and small runtime helpers shared by every layer."""
from __future__ import annotations

import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

APP_NAME = "DailySOP"
APP_TITLE = "Daily SOP"
APP_VERSION = "1.0.0"
ORG_NAME = "DailySOP"

PRIORITIES = ("普通", "重要", "紧急")
STATUS_PENDING = "待完成"
STATUS_DONE = "已完成"
STATUS_INCOMPLETE = "未完成"
STATUSES = (STATUS_PENDING, STATUS_DONE, STATUS_INCOMPLETE)

SOURCE_NORMAL = "正常"
SOURCE_BACKFILL = "补录"
SOURCE_DELAYED = "延期复制"
SOURCES = (SOURCE_NORMAL, SOURCE_BACKFILL, SOURCE_DELAYED)

REVIEW_PENDING = "待复盘"
REVIEW_DONE = "已复盘"

INCOMPLETE_REASONS = ("时间不足", "临时工作插入", "等待他人反馈", "任务取消", "其他")
REASON_OTHER = "其他"

# 时间格式统一（导出与界面共用）
DT_FMT = "%Y-%m-%d %H:%M:%S"
DATE_FMT = "%Y-%m-%d"

if getattr(sys, "frozen", False):
    # PyInstaller：资源解压到 _MEIPASS；程序目录用于“便携模式”
    BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    EXE_DIR = Path(sys.executable).parent
    FROZEN = True
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
    EXE_DIR = BASE_DIR
    FROZEN = False

RESOURCES_DIR = BASE_DIR / "resources"
ICON_ICO = RESOURCES_DIR / "app.ico"
ICON_PNG = RESOURCES_DIR / "app.png"

PORTABLE_MARKER = EXE_DIR / "portable.txt"


def is_portable() -> bool:
    """便携模式：exe 同级存在 portable.txt，或环境变量 DAILYSOP_PORTABLE=1。"""
    if os.environ.get("DAILYSOP_PORTABLE") == "1":
        return True
    return PORTABLE_MARKER.exists()


def data_dir() -> Path:
    """便携模式数据在程序目录 data/；否则 %LOCALAPPDATA%\\DailySOP\\。

    优先级：环境变量 DAILYSOP_DATA_DIR > 便携模式 > LOCALAPPDATA。
    """
    override = os.environ.get("DAILYSOP_DATA_DIR")
    if override:
        d = Path(override)
    elif is_portable():
        d = EXE_DIR / "data"
    else:
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
        d = Path(base) / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def db_path() -> Path:
    return data_dir() / "dailysop.db"


def backup_dir() -> Path:
    return data_dir() / "backups"


def log_dir() -> Path:
    return data_dir() / "logs"


def today() -> date:
    return datetime.now().date()


def now() -> datetime:
    return datetime.now()


def d2s(d: date | None) -> str | None:
    return d.strftime(DATE_FMT) if d else None


def s2d(s: str | None) -> date | None:
    if not s:
        return None
    return datetime.strptime(s[:10], DATE_FMT).date()


def dt2s(dt: datetime | None) -> str | None:
    return dt.strftime(DT_FMT) if dt else None


def s2dt(s: str | None) -> datetime | None:
    if not s:
        return None
    return datetime.strptime(s, DT_FMT)


def init_logging() -> None:
    import logging
    from logging.handlers import RotatingFileHandler

    logging.basicConfig(level=logging.INFO)
    root = logging.getLogger()
    for h in list(root.handlers):
        if isinstance(h, RotatingFileHandler):
            return
    try:
        log_dir().mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            log_dir() / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
        root.addHandler(handler)
    except OSError:
        pass


def week_range(d: date, monday_first: bool = True) -> tuple[date, date]:
    start = d - timedelta(days=d.weekday() if monday_first else (d.weekday() + 1) % 7)
    return start, start + timedelta(days=6)


def month_range(d: date) -> tuple[date, date]:
    start = d.replace(day=1)
    if start.month == 12:
        nxt = start.replace(year=start.year + 1, month=1)
    else:
        nxt = start.replace(month=start.month + 1)
    return start, nxt - timedelta(days=1)
