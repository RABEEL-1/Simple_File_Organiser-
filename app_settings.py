import json
import os
import tempfile
from pathlib import Path


DEFAULT_SETTINGS = {
    "theme": "Light",
    "accent_color": "Blue",
    "remember_last_selected_folder": True,
    "last_selected_folder": "",
}
VALID_THEMES = {"light": "Light", "dark": "Dark"}
VALID_ACCENTS = {
    "blue": "Blue",
    "purple": "Purple",
    "green": "Green",
    "teal": "Teal",
    "orange": "Orange",
}


def default_settings_path():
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

    return data_directory / "FileOrganiser" / "settings.json"


class AppSettings:
    def __init__(self, settings_path=None):
        self.settings_path = Path(settings_path or default_settings_path())

    def load(self):
        try:
            with self.settings_path.open("r", encoding="utf-8") as settings_file:
                raw_settings = json.load(settings_file)
        except (OSError, ValueError, TypeError):
            return dict(DEFAULT_SETTINGS)

        if not isinstance(raw_settings, dict):
            return dict(DEFAULT_SETTINGS)

        theme = VALID_THEMES.get(str(raw_settings.get("theme", "")).lower())
        accent_color = VALID_ACCENTS.get(
            str(raw_settings.get("accent_color", "")).lower()
        )
        remember_last_selected_folder = raw_settings.get(
            "remember_last_selected_folder",
            DEFAULT_SETTINGS["remember_last_selected_folder"],
        )
        if not isinstance(remember_last_selected_folder, bool):
            remember_last_selected_folder = DEFAULT_SETTINGS[
                "remember_last_selected_folder"
            ]
        last_selected_folder = raw_settings.get("last_selected_folder", "")
        if not isinstance(last_selected_folder, str):
            last_selected_folder = ""
        return {
            "theme": theme or DEFAULT_SETTINGS["theme"],
            "accent_color": accent_color or DEFAULT_SETTINGS["accent_color"],
            "remember_last_selected_folder": remember_last_selected_folder,
            "last_selected_folder": last_selected_folder,
        }

    def save(
        self,
        theme,
        accent_color,
        remember_last_selected_folder=None,
        last_selected_folder=None,
    ):
        normalized_theme = VALID_THEMES.get(str(theme).lower())
        normalized_accent = VALID_ACCENTS.get(str(accent_color).lower())
        if normalized_theme is None or normalized_accent is None:
            raise ValueError("Unsupported theme or accent colour")

        existing_settings = self.load()
        if remember_last_selected_folder is None:
            remember_last_selected_folder = existing_settings[
                "remember_last_selected_folder"
            ]
        elif not isinstance(remember_last_selected_folder, bool):
            raise ValueError("Remember Last Selected Folder must be true or false")

        if last_selected_folder is None:
            last_selected_folder = existing_settings["last_selected_folder"]
        elif not isinstance(last_selected_folder, str):
            raise ValueError("The remembered folder path must be text")

        settings = {
            "theme": normalized_theme,
            "accent_color": normalized_accent,
            "remember_last_selected_folder": remember_last_selected_folder,
            "last_selected_folder": last_selected_folder,
        }
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=self.settings_path.parent,
                prefix=f"{self.settings_path.name}.",
                suffix=".tmp",
                delete=False,
            ) as settings_file:
                json.dump(settings, settings_file, indent=2)
                settings_file.write("\n")
                temporary_path = Path(settings_file.name)
            os.replace(temporary_path, self.settings_path)
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()
