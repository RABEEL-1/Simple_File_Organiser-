import os
import sqlite3
from datetime import datetime, timezone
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

    return data_directory / "FileOrganiser" / "saved_folders.sqlite3"


def normalize_folder_path(folder_path):
    """Return an absolute, platform-normalized folder path."""
    expanded_path = os.path.expanduser(os.fspath(folder_path))
    return os.path.abspath(os.path.normpath(expanded_path))


class SavedFolders:
    def __init__(self, database_path=None):
        self.database_path = Path(database_path or default_database_path())
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize_database()

    def _initialize_database(self):
        connection = sqlite3.connect(self.database_path)
        try:
            with connection:
                connection.execute(
                    """CREATE TABLE IF NOT EXISTS saved_folders (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        folder_path TEXT NOT NULL,
                        saved_at TEXT NOT NULL
                    )"""
                )
                collation = " COLLATE NOCASE" if os.name == "nt" else ""
                connection.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS idx_saved_folders_path "
                    f"ON saved_folders (folder_path{collation})"
                )
        finally:
            connection.close()

    def save_folder(self, folder_path):
        normalized_path = normalize_folder_path(folder_path)
        saved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        connection = sqlite3.connect(self.database_path)
        try:
            with connection:
                cursor = connection.execute(
                    """INSERT OR IGNORE INTO saved_folders (folder_path, saved_at)
                       VALUES (?, ?)""",
                    (normalized_path, saved_at)
                )
                if cursor.rowcount == 0:
                    return False
                return True
        finally:
            connection.close()

    def get_saved_folders(self):
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        try:
            rows = connection.execute(
                """SELECT id, folder_path, saved_at
                   FROM saved_folders
                   ORDER BY saved_at DESC, id DESC"""
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            connection.close()

    def remove_folder(self, folder_id):
        connection = sqlite3.connect(self.database_path)
        try:
            with connection:
                cursor = connection.execute(
                    "DELETE FROM saved_folders WHERE id=?",
                    (int(folder_id),)
                )
                return cursor.rowcount == 1
        finally:
            connection.close()
