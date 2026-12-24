import os
import sqlite3
from pathlib import Path


def default_database_path():
    if os.name == "nt":
        data_directory = Path(
            os.environ.get(
                "LOCALAPPDATA",
                Path.home() / "AppData" / "Local"
            )
        )
    else:
        data_directory = Path(
            os.environ.get(
                "XDG_DATA_HOME",
                Path.home() / ".local" / "share"
            )
        )

    return data_directory / "FileOrganiser" / "activity_history.sqlite3"


class ActivityHistory:
    def __init__(self, database_path=None):
        self.database_path = Path(database_path or default_database_path())
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize_database()

    def _initialize_database(self):
        connection = sqlite3.connect(self.database_path)
        try:
            with connection:
                connection.execute(
                    """CREATE TABLE IF NOT EXISTS activity_history (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        folder_path TEXT NOT NULL,
                        occurred_at TEXT NOT NULL,
                        files_detected INTEGER NOT NULL CHECK (files_detected >= 0),
                        files_organised INTEGER NOT NULL CHECK (files_organised >= 0),
                        failed_operations INTEGER NOT NULL CHECK (failed_operations >= 0),
                        status TEXT NOT NULL CHECK (status IN (
                            'completed', 'completed_with_errors',
                            'interrupted', 'failed'
                        ))
                    )"""
                )
                connection.execute(
                    """CREATE INDEX IF NOT EXISTS idx_activity_history_occurred_at
                       ON activity_history (occurred_at DESC, id DESC)"""
                )
        finally:
            connection.close()

    def record_operation(
        self,
        folder_path,
        occurred_at,
        files_detected,
        files_organised,
        failed_operations,
        status
    ):
        connection = sqlite3.connect(self.database_path)
        try:
            with connection:
                cursor = connection.execute(
                    """
                    INSERT INTO activity_history (
                        folder_path,
                        occurred_at,
                        files_detected,
                        files_organised,
                        failed_operations,
                        status
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(folder_path),
                        occurred_at,
                        int(files_detected),
                        int(files_organised),
                        int(failed_operations),
                        status
                    )
                )
                return cursor.lastrowid
        finally:
            connection.close()

    def get_recent_operations(self, limit=200):
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        try:
            rows = connection.execute(
                """
                SELECT
                    id,
                    folder_path,
                    occurred_at,
                    files_detected,
                    files_organised,
                    failed_operations,
                    status
                FROM activity_history
                ORDER BY occurred_at DESC, id DESC
                LIMIT ?
                """,
                (max(1, int(limit)),)
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            connection.close()

    def clear_operations(self):
        connection = sqlite3.connect(self.database_path)
        try:
            with connection:
                connection.execute("DELETE FROM activity_history")
        finally:
            connection.close()
