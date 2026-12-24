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
            connection.execute("BEGIN IMMEDIATE")
            table = connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='activity_history'"
            ).fetchone()
            if table is None:
                connection.execute(self._table_sql("activity_history"))
            elif ("'running'" not in (table[0] or "")
                  or "processed_count" not in (table[0] or "")):
                connection.execute(self._table_sql("activity_history_new"))
                connection.execute(
                    """INSERT INTO activity_history_new
                       (id, folder_path, occurred_at, files_detected, processed_count,
                        files_organised, failed_operations, status)
                       SELECT id, folder_path, occurred_at, files_detected, 0,
                              files_organised, failed_operations, status
                       FROM activity_history"""
                )
                connection.execute("DROP TABLE activity_history")
                connection.execute(
                    "ALTER TABLE activity_history_new RENAME TO activity_history"
                )
            connection.execute(
                """CREATE INDEX IF NOT EXISTS idx_activity_history_occurred_at
                   ON activity_history (occurred_at DESC, id DESC)"""
            )
            # A row still marked running can only belong to a previous process:
            # the application has not recovered it in the current session yet.
            connection.execute(
                "UPDATE activity_history SET status='interrupted' WHERE status='running'"
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _table_sql(table_name):
        return f"""CREATE TABLE {table_name} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            folder_path TEXT NOT NULL,
            occurred_at TEXT NOT NULL,
            files_detected INTEGER NOT NULL CHECK (files_detected >= 0),
            processed_count INTEGER NOT NULL DEFAULT 0 CHECK (processed_count >= 0),
            files_organised INTEGER NOT NULL CHECK (files_organised >= 0),
            failed_operations INTEGER NOT NULL CHECK (failed_operations >= 0),
            status TEXT NOT NULL CHECK (status IN (
                'running', 'completed', 'completed_with_errors',
                'interrupted', 'failed'
            ))
        )"""

    def start_operation(self, folder_path, occurred_at):
        connection = sqlite3.connect(self.database_path)
        try:
            with connection:
                cursor = connection.execute(
                    """INSERT INTO activity_history
                       (folder_path, occurred_at, files_detected, processed_count, files_organised,
                        failed_operations, status)
                       VALUES (?, ?, 0, 0, 0, 0, 'running')""",
                    (str(folder_path), occurred_at)
                )
                return cursor.lastrowid
        finally:
            connection.close()

    def update_operation(
        self, operation_id, files_detected, processed_count, files_organised,
        failed_operations, status="running"
    ):
        connection = sqlite3.connect(self.database_path)
        try:
            with connection:
                cursor = connection.execute(
                    """UPDATE activity_history
                       SET files_detected=?, processed_count=?, files_organised=?,
                           failed_operations=?, status=?
                       WHERE id=?""",
                    (int(files_detected), int(processed_count), int(files_organised),
                     int(failed_operations), status, int(operation_id))
                )
                if cursor.rowcount != 1:
                    raise LookupError(f"Activity operation {operation_id} was not found")
        finally:
            connection.close()

    def record_operation(
        self,
        folder_path,
        occurred_at,
        files_detected,
        files_organised,
        failed_operations,
        status,
        processed_count=0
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
                        processed_count,
                        files_organised,
                        failed_operations,
                        status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(folder_path),
                        occurred_at,
                        int(files_detected),
                        int(processed_count),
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
                    processed_count,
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
