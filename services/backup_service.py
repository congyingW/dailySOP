"""Consistent SQLite backups using the online backup API + retention."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from pathlib import Path

from app import config as C

log = logging.getLogger(__name__)


class BackupService:
    def __init__(self, db, repo, settings):
        self.db = db
        self.repo = repo
        self.settings = settings

    def backup_now(self, tag: str = "") -> Path:
        when = C.now()
        target_dir = self.settings.backup_directory()
        name = f"dailysop_{when:%Y%m%d_%H%M%S}{('_' + tag) if tag else ''}.db"
        target = target_dir / name
        try:
            self.db.backup_to(target)
            self._prune()
            self.repo.add_backup_log(str(target), when, "ok")
            return target
        except Exception as exc:  # noqa: BLE001 — 备份失败不能影响主流程
            log.exception("backup failed")
            try:
                self.repo.add_backup_log(str(target), when, f"failed: {exc}")
            except Exception:  # noqa: BLE001
                pass
            raise

    def _prune(self) -> None:
        keep = self.settings.backup_keep()
        d = self.settings.backup_directory()
        if not d.exists():
            return
        files = sorted(d.glob("dailysop_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
        for p in files[keep:]:
            try:
                p.unlink()
            except OSError:
                log.warning("could not remove old backup %s", p)

    def maybe_daily_backup(self) -> Path | None:
        """每天首次运行/首次解锁时做一次备份。"""
        if not self.settings.get_bool(self.settings.KEY_BACKUP_ENABLED):
            return None
        d = self.settings.backup_directory()
        today = C.today()
        if d.exists():
            for p in d.glob("dailysop_*.db"):
                try:
                    if datetime.fromtimestamp(p.stat().st_mtime).date() == today:
                        return None
                except OSError:
                    continue
        return self.backup_now("daily")

    def list_backups(self) -> list[Path]:
        d = self.settings.backup_directory()
        if not d.exists():
            return []
        return sorted(d.glob("dailysop_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
