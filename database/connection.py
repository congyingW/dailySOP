"""Per-thread SQLite connections with WAL, foreign keys and busy timeout."""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from database.schema import MIGRATIONS, SCHEMA_VERSION


class Database:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._keepalive: sqlite3.Connection | None = None
        self._keepalive_lock = threading.Lock()

    # ------------------------------------------------------------------ conn
    def _configure(self, conn: sqlite3.Connection) -> None:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("PRAGMA busy_timeout = 5000")

    def conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "conn", None)
        if c is None:
            c = sqlite3.connect(str(self.path), timeout=10.0)
            self._configure(c)
            self._local.conn = c
        return c

    def close_thread_conn(self) -> None:
        c = getattr(self._local, "conn", None)
        if c is not None:
            try:
                c.close()
            finally:
                self._local.conn = None

    def keepalive_connection(self) -> sqlite3.Connection:
        """A connection owned by the UI thread, prevents WAL file vanishing."""
        with self._keepalive_lock:
            if self._keepalive is None:
                self._keepalive = sqlite3.connect(str(self.path), timeout=10.0, check_same_thread=False)
                self._configure(self._keepalive)
            return self._keepalive

    # --------------------------------------------------------------- schema
    @property
    def version(self) -> int:
        return int(self.conn().execute("PRAGMA user_version").fetchone()[0])

    def migrate(self) -> None:
        conn = self.conn()
        current = self.version
        for version, statements in MIGRATIONS:
            if version <= current:
                continue
            try:
                conn.execute("BEGIN")
                for sql in statements:
                    conn.execute(sql)
                conn.execute(f"PRAGMA user_version = {version}")
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        # 保持版本号与代码一致
        if self.version != SCHEMA_VERSION:
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def backup_to(self, target: Path) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        dest = sqlite3.connect(str(target))
        try:
            self.keepalive_connection().backup(dest)
        finally:
            dest.close()

    def close(self) -> None:
        self.close_thread_conn()
        with self._keepalive_lock:
            if self._keepalive is not None:
                try:
                    self._keepalive.close()
                finally:
                    self._keepalive = None
