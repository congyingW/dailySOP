"""Typed access to app_settings."""
from __future__ import annotations

from datetime import date, datetime, time

from app import config as C


class Settings:
    """设置的键、默认值与类型校验集中在这里。"""

    KEY_AUTOSTART = "autostart"
    KEY_UNLOCK_POPUP = "unlock_popup"
    KEY_REVIEW_ENABLED = "review_enabled"
    KEY_REVIEW_TIME = "review_time"           # "HH:MM"
    KEY_BACKUP_ENABLED = "backup_enabled"
    KEY_BACKUP_DIR = "backup_dir"             # 空 = 默认目录
    KEY_BACKUP_KEEP = "backup_keep"
    KEY_FIRST_RUN_DONE = "first_run_done"
    KEY_LAST_TOAST_DATE = "last_toast_date"

    DEFAULTS = {
        KEY_AUTOSTART: "1",
        KEY_UNLOCK_POPUP: "1",
        KEY_REVIEW_ENABLED: "1",
        KEY_REVIEW_TIME: "17:00",
        KEY_BACKUP_ENABLED: "1",
        KEY_BACKUP_DIR: "",
        KEY_BACKUP_KEEP: "30",
        KEY_FIRST_RUN_DONE: "0",
        KEY_LAST_TOAST_DATE: "",
    }

    def __init__(self, repo):
        self.repo = repo
        for k, v in self.DEFAULTS.items():
            if repo.get_setting(k) is None:
                repo.set_setting(k, v)

    # --------------------------------------------------------------- basics
    def get(self, key: str) -> str:
        v = self.repo.get_setting(key)
        return self.DEFAULTS.get(key, "") if v is None else v

    def set(self, key: str, value) -> None:
        self.repo.set_setting(key, str(value))

    def get_bool(self, key: str) -> bool:
        return self.get(key) in ("1", "true", "True", "yes")

    def set_bool(self, key: str, value: bool) -> None:
        self.set(key, "1" if value else "0")

    # ---------------------------------------------------------- review time
    def review_time(self) -> time:
        try:
            h, m = self.get(self.KEY_REVIEW_TIME).split(":")
            return time(int(h), int(m))
        except (ValueError, AttributeError):
            return time(17, 0)

    def review_datetime(self, day: date) -> datetime:
        return datetime.combine(day, self.review_time())

    # -------------------------------------------------------------- backup
    def backup_directory(self):
        from pathlib import Path

        custom = self.get(self.KEY_BACKUP_DIR).strip()
        return Path(custom) if custom else C.backup_dir()

    def backup_keep(self) -> int:
        try:
            return max(1, int(self.get(self.KEY_BACKUP_KEEP)))
        except ValueError:
            return 30
