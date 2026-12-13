"""Composition root: opens the database and builds every service once.

Keeping the wiring here means the GUI code only receives ready-made services
and tests can build the exact same object graph against a temp database.
"""
from __future__ import annotations

import logging
from pathlib import Path

from app import config as C
from database.connection import Database
from database.repository import Repository
from services.backup_service import BackupService
from services.scheduler import Scheduler
from services.settings_service import Settings
from services.task_service import TaskService
from windows.notifier import Notifier
from windows.unlock_watcher import UnlockWatcher

log = logging.getLogger(__name__)


class AppContext:
    def __init__(self, db_file: Path | str | None = None):
        self.db = Database(db_file or C.db_path())
        self._migrate_with_backup_guard()
        self.repo = Repository(self.db)
        self.settings = Settings(self.repo)
        self.task = TaskService(self.repo)
        self.backup = BackupService(self.db, self.repo, self.settings)
        self.scheduler = Scheduler(self.settings, self.repo)
        self.notifier = Notifier()
        self.unlock = UnlockWatcher()

    # ------------------------------------------------------------ startup
    def _migrate_with_backup_guard(self) -> None:
        """升级前先备份，迁移失败保持原库可用（PRD 13）。"""
        existed = self.db.path.exists() and self.db.path.stat().st_size > 0
        before = self.db.version if existed else 0
        from database.schema import SCHEMA_VERSION

        if existed and before < SCHEMA_VERSION:
            try:
                snap = self.db.path.with_name(
                    f"{self.db.path.stem}.pre-migration-v{before}.db"
                )
                self.db.backup_to(snap)
                log.info("pre-migration backup -> %s", snap)
            except Exception:  # noqa: BLE001
                log.exception("pre-migration backup failed")
        try:
            self.db.migrate()
        except Exception:
            log.exception("database migration failed")
            raise

    def close(self) -> None:
        try:
            self.unlock.stop()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.db.close()
        except Exception:  # noqa: BLE001
            pass

    def services(self) -> dict:
        return {
            "repo": self.repo,
            "settings": self.settings,
            "task": self.task,
            "backup": self.backup,
            "scheduler": self.scheduler,
            "notifier": self.notifier,
            "unlock": self.unlock,
        }
