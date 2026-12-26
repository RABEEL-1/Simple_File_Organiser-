
import tkinter as tk
from tkinter import font as tkfont
from tkinter import filedialog, ttk, messagebox
from datetime import datetime, timezone
import math
import ctypes
import os
import queue
import threading
import time
from activity_history import ActivityHistory
from saved_folders import SavedFolders
from app_settings import AppSettings
from theme_manager import ThemeManager
from organiser import (
    FILE_CATEGORIES,
    OrganisationInterruptedError,
    OperationProgress,
    organise_files,
    scan_files
)


def _get_windows_work_area():
    """Return the primary Windows work area as (left, top, right, bottom)."""
    if os.name != "nt":
        return None

    class RECT(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("right", ctypes.c_long),
            ("bottom", ctypes.c_long),
        ]

    try:
        rectangle = RECT()
        system_parameters_info = ctypes.windll.user32.SystemParametersInfoW
        succeeded = system_parameters_info(
            0x0030, 0, ctypes.byref(rectangle), 0  # SPI_GETWORKAREA
        )
        if succeeded and rectangle.right > rectangle.left and rectangle.bottom > rectangle.top:
            return (
                rectangle.left,
                rectangle.top,
                rectangle.right,
                rectangle.bottom,
            )
    except (AttributeError, OSError, TypeError, ValueError):
        pass
    return None


def _calculate_startup_geometry(work_area):
    """Return (width, height, x, y) fitted and centred in a work area."""
    left, top, right, bottom = work_area
    work_width = max(1, right - left)
    work_height = max(1, bottom - top)

    # Keep the previous minimum-size protections while ensuring that the
    # requested client dimensions never exceed the usable desktop bounds.
    minimum_width = max(1, min(760, work_width - 40 if work_width > 40 else work_width))
    minimum_height = max(1, min(520, work_height - 60 if work_height > 60 else work_height))
    available_width = max(minimum_width, work_width - 40)
    available_height = max(minimum_height, work_height - 60)
    width = min(available_width, max(minimum_width, round(work_width * 0.81)))
    height = min(available_height, max(minimum_height, round(work_height * 0.83)))
    x = left + (work_width - width) // 2
    centered_y = top + (work_height - height) // 2
    y = max(top, centered_y - 25)
    return width, height, x, y


class FileOrganiserApp:

    def __init__(self, root, activity_history=None, saved_folders=None, app_settings=None):

        self.root = root

        self.settings_store = app_settings if app_settings is not None else AppSettings()
        self.appearance_settings = self.settings_store.load()
        self.remember_last_selected_folder = self.appearance_settings.get(
            "remember_last_selected_folder", True
        )
        self.last_selected_folder = self.appearance_settings.get(
            "last_selected_folder", ""
        )
        self.theme_manager = ThemeManager(
            self.appearance_settings["theme"],
            self.appearance_settings["accent_color"]
        )

        self.root.title("File Organiser")
        work_area = _get_windows_work_area()
        if work_area is None:
            work_area = (
                0,
                0,
                self.root.winfo_screenwidth(),
                self.root.winfo_screenheight(),
            )
        work_left, work_top, work_right, work_bottom = work_area
        work_width = max(1, work_right - work_left)
        work_height = max(1, work_bottom - work_top)
        minimum_width = max(1, min(760, work_width - 40 if work_width > 40 else work_width))
        minimum_height = max(1, min(520, work_height - 60 if work_height > 60 else work_height))
        self.root.minsize(minimum_width, minimum_height)
        initial_width, initial_height, x, y = _calculate_startup_geometry(work_area)
        self.root.geometry(
            f"{initial_width}x{initial_height}+"
            f"{x}+{y}"
        )
        self.root.configure(bg=self.theme_manager.color("page"))

        # Store the selected folder
        self.selected_folder = ""
        self.files_detected = 0
        self.files_organised = 0
        self.preview_window = None
        self.preview_tree = None
        self._preview_bindings = {}
        self.organising = False
        self.scanning = False
        self._confirmation_pending = False
        self._confirmation_dialog = None
        self._organising_queue = None
        self._organising_thread = None
        self._organising_total = 0
        self._scan_queue = None
        self._scan_thread = None
        self._scan_purpose = None
        self._scan_folder_path = None
        self._operation_folder_path = ""
        self._operation_started_at = None
        self._operation_history_id = None
        self._operation_progress = None
        self._last_history_snapshot = None
        self._last_history_write = 0.0
        self._history_write_interval = 0.5
        self._history_error_reported = False
        self.activity_history = (
            activity_history if activity_history is not None else ActivityHistory()
        )
        self.saved_folders = (
            saved_folders if saved_folders is not None else SavedFolders()
        )

        self.create_sidebar()
        self.create_main_content()
        self.theme_manager.apply(self.root)
        self._sync_navigation_state()
        if self.remember_last_selected_folder and self.last_selected_folder:
            self.root.after_idle(self._restore_last_selected_folder)

    # ==========================
    # SIDEBAR
    # ==========================

    def create_sidebar(self):

        self.sidebar = tk.Frame(
            self.root,
            bg=self.theme_manager.color("sidebar"),
            width=220
        )

        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        app_name = tk.Label(
            self.sidebar,
            text="📁 File Organiser",
            bg=self.theme_manager.color("sidebar"),
            fg=self.theme_manager.color("on_accent"),
            font=("Segoe UI", 16, "bold")
        )

        app_name.pack(pady=30)

        # Navigation buttons
        buttons = ["Dashboard", "My Folders", "Activity", "Settings"]
        page_commands = {
            "Dashboard": self.show_dashboard_page,
            "My Folders": self.show_my_folders_page,
            "Activity": self.show_activity_page,
            "Settings": self.show_settings_page
        }
        self.navigation_buttons = {}

        for button_name in buttons:

            button = tk.Button(
                self.sidebar,
                text=button_name,
                bg=self.theme_manager.color("sidebar"),
                fg=self.theme_manager.color("on_accent"),
                activebackground=self.theme_manager.color("nav_hover"),
                activeforeground=self.theme_manager.color("on_accent"),
                font=("Segoe UI", 11),
                relief="flat",
                anchor="w",
                padx=25,
                pady=12,
                command=page_commands.get(button_name)
            )

            button.pack(fill="x", padx=10, pady=3)
            self.navigation_buttons[button_name] = button
            button._navigation_hovered = False
            button.bind(
                "<Enter>",
                lambda _event, item=button:
                self._set_navigation_hover(item, True),
                add="+",
            )
            button.bind(
                "<Leave>",
                lambda _event, item=button:
                self._set_navigation_hover(item, False),
                add="+",
            )

    def _set_navigation_hover(self, button, hovered):
        button._navigation_hovered = hovered
        self._sync_navigation_state()

    def _sync_navigation_state(self):
        page_names = (
            ("Dashboard", getattr(self, "dashboard_page", None)),
            ("My Folders", getattr(self, "my_folders_page", None)),
            ("Activity", getattr(self, "activity_page", None)),
            ("Settings", getattr(self, "settings_page", None)),
        )
        current_name = next(
            (name for name, page in page_names if page is self.current_page),
            None,
        )
        for name, button in self.navigation_buttons.items():
            selected = name == current_name
            hovered = bool(getattr(button, "_navigation_hovered", False))
            button.configure(
                bg=(
                    self.theme_manager.color("nav_hover")
                    if selected or hovered
                    else self.theme_manager.color("sidebar")
                ),
                fg=self.theme_manager.color("on_accent"),
                activebackground=self.theme_manager.color("nav_hover"),
                activeforeground=self.theme_manager.color("on_accent"),
                font=("Segoe UI Semibold", 10) if selected else ("Segoe UI", 10),
            )

    # ==========================
    # MAIN CONTENT
    # ==========================

    def create_main_content(self):

        self.main_content = tk.Frame(
            self.root,
            bg=self.theme_manager.color("page")
        )

        self.main_content.pack(
            side="right",
            fill="both",
            expand=True
        )

        self.dashboard_page = tk.Frame(self.main_content, bg=self.theme_manager.color("page"))
        self.dashboard_page.pack(fill="both", expand=True)
        self.current_page = self.dashboard_page
        self.dashboard_content = tk.Frame(self.dashboard_page, bg=self.theme_manager.color("page"))
        self.dashboard_content.place(relx=0.5, y=0, anchor="n", width=1, height=1)
        self.dashboard_page.bind(
            "<Configure>", self._resize_dashboard_content, add="+"
        )

        # Dashboard heading
        heading = tk.Label(
            self.dashboard_content,
            text="Dashboard",
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 24, "bold")
        )

        heading.pack(anchor="w", padx=30, pady=(10, 0))

        description = tk.Label(
            self.dashboard_content,
            text="Manage and organise your files easily.",
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 11)
        )

        description.pack(anchor="w", padx=30)

        # Statistics section
        stats_frame = tk.Frame(
            self.dashboard_content,
            bg=self.theme_manager.color("page")
        )

        stats_frame.pack(fill="x", padx=30, pady=(12, 10))

        self.files_detected_label = self.create_stat_card(
            stats_frame,
            "Files Detected",
            self.files_detected,
            0
        )

        self.files_organised_label = self.create_stat_card(
            stats_frame,
            "Files Organised",
            self.files_organised,
            1
        )

        # Folder selection section
        folder_frame = tk.Frame(
            self.dashboard_content,
            bg=self.theme_manager.color("surface"),
            padx=20,
            pady=12
        )

        folder_frame.pack(
            fill="x",
            padx=30,
            pady=(0, 20)
        )

        self._configure_progressbar_style()

        folder_title = tk.Label(
            folder_frame,
            text="Select a folder",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 16, "bold")
        )

        folder_title.pack(anchor="w")

        folder_description = tk.Label(
            folder_frame,
            text="Choose the folder you want to organise.",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 10)
        )

        folder_description.pack(anchor="w", pady=5)

        # Display selected folder
        self.folder_label = tk.Label(
            folder_frame,
            text="No folder selected",
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 10),
            anchor="w",
            padx=12,
            pady=12
        )

        self.folder_label.pack(fill="x", pady=7)

        # Browse button
        folder_actions = tk.Frame(folder_frame, bg=self.theme_manager.color("surface"))
        folder_actions.pack(fill="x", pady=(5, 2))
        folder_actions.grid_columnconfigure(0, weight=1, uniform="folder_actions")
        folder_actions.grid_columnconfigure(1, weight=1, uniform="folder_actions")
        self.browse_button = tk.Button(
            folder_actions,
            text="Browse Folder",
            command=self.browse_folder,
            bg=self.theme_manager.color("accent"),
            fg=self.theme_manager.color("on_accent"),
            activebackground=self.theme_manager.color("accent_hover"),
            activeforeground=self.theme_manager.color("on_accent"),
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=12,
            pady=6,
            cursor="hand2"
        )

        self.browse_button.grid(row=0, column=0, sticky="ew", padx=(0, 5), pady=4)
        self.theme_manager.register(self.browse_button, "accent_button")
        self.save_folder_button = tk.Button(
            folder_actions,
            text="Save Current Folder",
            command=self.save_current_folder,
            bg=self.theme_manager.color("control"),
            fg=self.theme_manager.color("text"),
            activebackground=self.theme_manager.color("control_hover"),
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=12,
            pady=6,
            cursor="hand2"
        )
        self.save_folder_button.grid(row=0, column=1, sticky="ew", padx=(5, 0), pady=4)
        self.theme_manager.register(self.save_folder_button, "accent_soft_button")
        self.preview_button = tk.Button(
            folder_actions,
            text="Preview Files",
            command=self.preview_files,
            bg=self.theme_manager.color("control"),
            fg=self.theme_manager.color("text"),
            activebackground=self.theme_manager.color("control_hover"),
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=12,
            pady=6,
            cursor="hand2"
        )
        self.preview_button.grid(row=1, column=0, sticky="ew", padx=(0, 5), pady=4)
        self.theme_manager.register(self.preview_button, "accent_outline_button")
        self.organise_button = tk.Button(
            folder_actions,
            text="Organise Files",
            command=self.run_organising,
            bg=self.theme_manager.color("success"),
            fg=self.theme_manager.color("on_accent"),
            activebackground=self.theme_manager.color("success_hover"),
            activeforeground=self.theme_manager.color("on_accent"),
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=12,
            pady=6,
            cursor="hand2"
        )
        self.organise_button.grid(row=1, column=1, sticky="ew", padx=(5, 0), pady=4)
        self.theme_manager.register(self.organise_button, "success_button")

        progress_frame = tk.Frame(folder_frame, bg=self.theme_manager.color("surface"))
        progress_frame.pack(fill="x", pady=(8, 0))

        self.progress_bar = ttk.Progressbar(
            progress_frame,
            style=self._progressbar_style_name,
            mode="determinate",
            maximum=100
        )
        self.progress_bar.pack(fill="x")

        progress_labels = tk.Frame(progress_frame, bg=self.theme_manager.color("surface"))
        progress_labels.pack(fill="x", pady=(6, 0))

        self.progress_count_label = tk.Label(
            progress_labels,
            text="Processed 0 of 0 files",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 10)
        )
        self.progress_count_label.pack(side="left")

        self.progress_percent_label = tk.Label(
            progress_labels,
            text="0%",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 10, "bold")
        )
        self.progress_percent_label.pack(side="right")

        self._create_activity_page()
        self._create_my_folders_page()
        self._create_settings_page()

    def _create_settings_page(self):
        self.settings_page = tk.Frame(
            self.main_content,
            bg=self.theme_manager.color("page")
        )
        heading = tk.Label(
            self.settings_page,
            text="Settings",
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 24, "bold")
        )
        heading.pack(anchor="w", padx=30, pady=(18, 4))
        description = tk.Label(
            self.settings_page,
            text="Adjust the appearance and file organisation information.",
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 10)
        )
        description.pack(anchor="w", padx=30, pady=(0, 12))

        self.settings_section_open = {
            "appearance": False,
            "general": False,
            "file_organisation": False,
            "about": False,
        }

        appearance_section = tk.Frame(
            self.settings_page,
            bg=self.theme_manager.color("surface"),
            padx=18,
            pady=12
        )
        appearance_section.pack(fill="x", padx=30, pady=(0, 12))
        appearance_header = tk.Frame(
            appearance_section,
            bg=self.theme_manager.color("surface"),
            cursor="hand2"
        )
        appearance_header.pack(fill="x")
        appearance_text = tk.Frame(
            appearance_header,
            bg=self.theme_manager.color("surface"),
            cursor="hand2"
        )
        appearance_text.pack(side="left", fill="x", expand=True)
        appearance_title = tk.Label(
            appearance_text,
            text="Appearance",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 15, "bold")
        )
        appearance_title.pack(anchor="w")
        appearance_description = tk.Label(
            appearance_text,
            text="Choose the theme and accent colour used throughout the application.",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI Semibold", 9),
            wraplength=700,
            justify="left",
            cursor="hand2"
        )
        appearance_description.pack(anchor="w", pady=(2, 0))
        self.appearance_indicator = tk.Label(
            appearance_header,
            text=">",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 14, "bold"),
            cursor="hand2"
        )
        self.appearance_indicator.pack(side="right", padx=(12, 4))
        self.appearance_content = tk.Frame(
            appearance_section,
            bg=self.theme_manager.color("surface")
        )

        def toggle_appearance(_event=None):
            self._toggle_settings_section("appearance")

        for widget in (appearance_header, appearance_text, appearance_title,
                       appearance_description, self.appearance_indicator):
            widget.bind("<Button-1>", toggle_appearance, add="+")

        theme_row = tk.Frame(self.appearance_content, bg=self.theme_manager.color("surface"))
        theme_row.pack(fill="x", pady=6)
        theme_text = tk.Frame(theme_row, bg=self.theme_manager.color("surface"))
        theme_text.pack(side="left", fill="x", expand=True)
        tk.Label(
            theme_text,
            text="Theme",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 11, "bold")
        ).pack(anchor="w")
        tk.Label(
            theme_text,
            text="Choose Light or Dark appearance.",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 9)
        ).pack(anchor="w", pady=(2, 0))
        self.theme_var = tk.StringVar(value=self.theme_manager.theme)
        self.theme_choice_border = tk.Frame(
            theme_row,
            bg=self.theme_manager.color("combobox_border"),
            padx=1,
            pady=1,
        )
        self.theme_choice_border.pack(side="right", padx=(16, 0))
        self.theme_choice = ttk.Combobox(
            self.theme_choice_border,
            textvariable=self.theme_var,
            values=("Light", "Dark"),
            state="readonly",
            width=14,
            style="FileOrganiser.TCombobox"
        )
        self.theme_choice.pack()
        self.theme_manager.register_combobox_border(
            self.theme_choice_border, self.theme_choice
        )
        self.theme_choice.bind("<<ComboboxSelected>>", self._apply_appearance_settings)

        separator = tk.Frame(self.appearance_content, height=1, bg=self.theme_manager.color("border"))
        separator.pack(fill="x", pady=12)

        accent_row = tk.Frame(self.appearance_content, bg=self.theme_manager.color("surface"))
        accent_row.pack(fill="x", pady=6)
        accent_text = tk.Frame(accent_row, bg=self.theme_manager.color("surface"))
        accent_text.pack(side="left", fill="x", expand=True)
        tk.Label(
            accent_text,
            text="Accent Colour",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 11, "bold")
        ).pack(anchor="w")
        tk.Label(
            accent_text,
            text="Choose the colour used for primary actions and selection highlights.",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 9),
            wraplength=560,
            justify="left"
        ).pack(anchor="w", pady=(2, 0))
        self.accent_var = tk.StringVar(value=self.theme_manager.accent_color)
        self.accent_choice_border = tk.Frame(
            accent_row,
            bg=self.theme_manager.color("combobox_border"),
            padx=1,
            pady=1,
        )
        self.accent_choice_border.pack(side="right", padx=(16, 0))
        self.accent_choice = ttk.Combobox(
            self.accent_choice_border,
            textvariable=self.accent_var,
            values=("Blue", "Purple", "Green", "Teal", "Orange"),
            state="readonly",
            width=14,
            style="FileOrganiser.TCombobox"
        )
        self.accent_choice.pack()
        self.theme_manager.register_combobox_border(
            self.accent_choice_border, self.accent_choice
        )
        self.accent_choice.bind("<<ComboboxSelected>>", self._apply_appearance_settings)

        general_section = tk.Frame(
            self.settings_page,
            bg=self.theme_manager.color("surface"),
            padx=18,
            pady=12
        )
        general_section.pack(fill="x", padx=30, pady=(0, 12))
        general_header = tk.Frame(
            general_section,
            bg=self.theme_manager.color("surface"),
            cursor="hand2"
        )
        general_header.pack(fill="x")
        general_text = tk.Frame(
            general_header,
            bg=self.theme_manager.color("surface"),
            cursor="hand2"
        )
        general_text.pack(side="left", fill="x", expand=True)
        general_title = tk.Label(
            general_text,
            text="General",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 15, "bold"),
            cursor="hand2"
        )
        general_title.pack(anchor="w")
        general_description = tk.Label(
            general_text,
            text="Set everyday application preferences.",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 9),
            cursor="hand2"
        )
        general_description.pack(anchor="w", pady=(2, 0))
        self.general_indicator = tk.Label(
            general_header,
            text=">",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 14, "bold"),
            cursor="hand2"
        )
        self.general_indicator.pack(side="right", padx=(12, 4))
        self.general_content = tk.Frame(
            general_section,
            bg=self.theme_manager.color("surface")
        )

        def toggle_general(_event=None):
            self._toggle_settings_section("general")

        for widget in (general_header, general_text, general_title,
                       general_description, self.general_indicator):
            widget.bind("<Button-1>", toggle_general, add="+")

        remember_row = tk.Frame(
            self.general_content,
            bg=self.theme_manager.color("surface")
        )
        remember_row.pack(fill="x", pady=(2, 4))
        remember_text = tk.Frame(
            remember_row,
            bg=self.theme_manager.color("surface")
        )
        remember_text.pack(side="left", fill="x", expand=True)
        tk.Label(
            remember_text,
            text="Remember Last Selected Folder",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 11, "bold")
        ).pack(anchor="w")
        tk.Label(
            remember_text,
            text="Automatically reopen the last folder you selected when the application starts.",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 9),
            wraplength=620,
            justify="left"
        ).pack(anchor="w", pady=(2, 0))
        self.remember_last_selected_folder_var = tk.BooleanVar(
            master=self.root,
            value=self.remember_last_selected_folder
        )
        self.remember_last_selected_folder_checkbox = tk.Checkbutton(
            remember_row,
            text="Enabled" if self.remember_last_selected_folder else "Disabled",
            variable=self.remember_last_selected_folder_var,
            command=self._on_remember_last_selected_folder_changed,
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("text"),
            activebackground=self.theme_manager.color("surface"),
            activeforeground=self.theme_manager.color("text"),
            selectcolor=self.theme_manager.color("accent_soft"),
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=8,
            pady=5,
            cursor="hand2"
        )
        self.remember_last_selected_folder_checkbox.pack(side="right", padx=(12, 0))

        file_section = tk.Frame(
            self.settings_page,
            bg=self.theme_manager.color("surface"),
            padx=18,
            pady=12
        )
        file_section.pack(fill="x", padx=30, pady=(0, 12))
        file_header = tk.Frame(
            file_section,
            bg=self.theme_manager.color("surface"),
            cursor="hand2"
        )
        file_header.pack(fill="x")
        file_text = tk.Frame(
            file_header,
            bg=self.theme_manager.color("surface"),
            cursor="hand2"
        )
        file_text.pack(side="left", fill="x", expand=True)
        tk.Label(
            file_text,
            text="File Organisation",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 15, "bold")
        ).pack(anchor="w")
        tk.Label(
            file_text,
            text="View the supported categories and extensions. These definitions are read-only.",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 9),
            wraplength=700,
            justify="left",
            cursor="hand2"
        ).pack(anchor="w", pady=(2, 0))
        self.file_organisation_indicator = tk.Label(
            file_header,
            text=">",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 14, "bold"),
            cursor="hand2"
        )
        self.file_organisation_indicator.pack(side="right", padx=(12, 4))

        self.file_organisation_content = tk.Frame(
            file_section,
            bg=self.theme_manager.color("surface")
        )
        self.file_organisation_canvas = tk.Canvas(
            self.file_organisation_content,
            bg=self.theme_manager.color("surface"),
            highlightthickness=0,
            borderwidth=0
        )
        self.file_organisation_scrollbar = ttk.Scrollbar(
            self.file_organisation_content,
            orient="vertical",
            command=self.file_organisation_canvas.yview
        )
        self.file_organisation_canvas.configure(
            yscrollcommand=self.file_organisation_scrollbar.set
        )
        self.file_organisation_canvas.pack(side="left", fill="x", expand=True, pady=(10, 0))
        self.file_organisation_scrollbar.pack(side="right", fill="y", pady=(10, 0))
        self.file_organisation_rows = tk.Frame(
            self.file_organisation_canvas,
            bg=self.theme_manager.color("surface")
        )
        self._file_organisation_canvas_window = self.file_organisation_canvas.create_window(
            (0, 0), window=self.file_organisation_rows, anchor="nw"
        )
        self.file_organisation_rows.bind(
            "<Configure>", self._update_file_organisation_scrollregion, add="+"
        )
        self.file_organisation_canvas.bind(
            "<Configure>", self._resize_file_organisation_canvas, add="+"
        )

        self.category_extension_labels = []
        for index, (category_name, extensions) in enumerate(FILE_CATEGORIES.items()):
            if index:
                tk.Frame(
                    self.file_organisation_rows,
                    height=1,
                    bg=self.theme_manager.color("border")
                ).pack(fill="x", pady=6)

            category_row = tk.Frame(
                self.file_organisation_rows,
                bg=self.theme_manager.color("surface")
            )
            category_row.pack(fill="x", pady=2)
            category_row.columnconfigure(1, weight=1)
            tk.Label(
                category_row,
                text=category_name,
                bg=self.theme_manager.color("surface"),
                fg=self.theme_manager.color("text"),
                font=("Segoe UI", 10, "bold"),
                anchor="w",
                width=25
            ).grid(row=0, column=0, sticky="nw", padx=(0, 16))
            extension_text = (
                "Fallback for unrecognised file types"
                if category_name == "Other"
                else ", ".join(extensions)
            )
            extension_label = tk.Label(
                category_row,
                text=extension_text,
                bg=self.theme_manager.color("surface"),
                fg=self.theme_manager.color("muted"),
                font=("Segoe UI", 9),
                anchor="w",
                justify="left",
                wraplength=760
            )
            extension_label.grid(row=0, column=1, sticky="ew")
            self.category_extension_labels.append((category_row, extension_label))

        self.file_organisation_canvas.bind("<MouseWheel>", self._scroll_file_organisation, add="+")
        self.file_organisation_canvas.bind("<Button-4>", self._scroll_file_organisation, add="+")
        self.file_organisation_canvas.bind("<Button-5>", self._scroll_file_organisation, add="+")
        self._bind_file_organisation_scroll(self.file_organisation_rows)

        def toggle_file_organisation(_event=None):
            self._toggle_settings_section("file_organisation")

        for widget in (file_header, file_text, self.file_organisation_indicator):
            widget.bind("<Button-1>", toggle_file_organisation, add="+")
        for widget in file_text.winfo_children():
            widget.bind("<Button-1>", toggle_file_organisation, add="+")

        self.about_section = tk.Frame(
            self.settings_page,
            bg=self.theme_manager.color("surface"),
            padx=18,
            pady=12
        )
        self.about_section.pack(fill="x", padx=30, pady=(0, 12))
        self.about_header = tk.Frame(
            self.about_section,
            bg=self.theme_manager.color("surface"),
            cursor="hand2"
        )
        self.about_header.pack(fill="x")
        about_header_text = tk.Frame(
            self.about_header,
            bg=self.theme_manager.color("surface"),
            cursor="hand2"
        )
        about_header_text.pack(side="left", fill="x", expand=True)
        about_title = tk.Label(
            about_header_text,
            text="About",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 15, "bold"),
            cursor="hand2"
        )
        about_title.pack(anchor="w")
        self.about_indicator = tk.Label(
            self.about_header,
            text=">",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 14, "bold"),
            cursor="hand2"
        )
        self.about_indicator.pack(side="right", padx=(12, 4))
        self.about_expanded = tk.Frame(
            self.about_section,
            bg=self.theme_manager.color("surface")
        )
        self.about_canvas = tk.Canvas(
            self.about_expanded,
            bg=self.theme_manager.color("surface"),
            highlightthickness=0,
            borderwidth=0
        )
        self.about_scrollbar = ttk.Scrollbar(
            self.about_expanded,
            orient="vertical",
            command=self.about_canvas.yview
        )
        self.about_canvas.configure(yscrollcommand=self.about_scrollbar.set)
        self.about_canvas.pack(side="left", fill="x", expand=True, pady=(10, 0))
        self.about_scrollbar.pack(side="right", fill="y", pady=(10, 0))
        self.about_content = tk.Frame(
            self.about_canvas,
            bg=self.theme_manager.color("surface"),
            padx=2
        )
        self._about_canvas_window = self.about_canvas.create_window(
            (0, 0), window=self.about_content, anchor="nw"
        )
        self.about_content.bind(
            "<Configure>", self._update_about_scrollregion, add="+"
        )
        self.about_canvas.bind(
            "<Configure>", self._resize_about_canvas, add="+"
        )
        self.about_canvas.bind("<MouseWheel>", self._scroll_about_content, add="+")
        self.about_canvas.bind("<Button-4>", self._scroll_about_content, add="+")
        self.about_canvas.bind("<Button-5>", self._scroll_about_content, add="+")

        def toggle_about(_event=None):
            self._toggle_settings_section("about")

        for widget in (self.about_header, about_header_text, about_title,
                       self.about_indicator):
            widget.bind("<Button-1>", toggle_about, add="+")

        self.about_content.columnconfigure(0, weight=1, uniform="about_columns")
        self.about_content.columnconfigure(1, weight=1, uniform="about_columns")
        self.about_developer_column = tk.Frame(
            self.about_content,
            bg=self.theme_manager.color("surface")
        )
        self.about_developer_column.grid(
            row=0, column=0, sticky="nw", padx=(0, 18)
        )
        self.about_built_column = tk.Frame(
            self.about_content,
            bg=self.theme_manager.color("surface")
        )
        self.about_built_column.grid(row=0, column=1, sticky="new")

        developer_label = tk.Label(
            self.about_developer_column,
            text="Developer",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 9, "bold")
        )
        developer_label.pack(anchor="w")
        self.about_signature_label = tk.Label(
            self.about_developer_column,
            text="Raubeel",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("accent_tinted_text"),
            font=self._about_signature_font()
        )
        self.about_signature_label.pack(anchor="w", pady=(1, 12))

        tk.Label(
            self.about_built_column,
            text="Built with",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 9, "bold")
        ).pack(anchor="w", pady=(0, 5))
        technology_row = tk.Frame(
            self.about_built_column,
            bg=self.theme_manager.color("surface")
        )
        technology_row.pack(fill="x", anchor="w")
        self.about_technology_row = technology_row
        self.about_technology_labels = []
        for technology in ("Python", "Tkinter", "SQLite", "JSON"):
            chip = tk.Label(
                technology_row,
                text=technology,
                bg=self.theme_manager.color("accent_soft"),
                fg=self.theme_manager.color("accent_tinted_text"),
                font=("Segoe UI", 8, "bold"),
                padx=9,
                pady=4
            )
            self.about_technology_labels.append(chip)
        self.about_technology_row.bind(
            "<Configure>", self._layout_about_technology_labels, add="+"
        )

        self._bind_about_scroll(self.about_content)
        self.settings_page.bind("<Configure>", self._resize_settings_category_area, add="+")
        self.settings_page.bind("<Configure>", self._resize_about_area, add="+")

    def _about_signature_font(self):
        try:
            installed_families = {
                family.casefold(): family for family in tkfont.families(self.root)
            }
        except tk.TclError:
            installed_families = {}
        for family in (
            "Segoe Script",
            "Lucida Handwriting",
            "Monotype Corsiva",
            "Brush Script MT",
            "Segoe Print",
        ):
            installed = installed_families.get(family.casefold())
            if installed:
                return (installed, 18)
        fallback_family = installed_families.get("segoe ui", "Segoe UI")
        return (fallback_family, 15, "italic")

    def _layout_about_technology_labels(self, event=None):
        available_width = max(
            1,
            event.width if event is not None else self.about_technology_row.winfo_width()
        )
        row = 0
        column = 0
        used_width = 0
        gap = 6
        for chip in self.about_technology_labels:
            chip_width = chip.winfo_reqwidth()
            if column and used_width + chip_width > available_width:
                row += 1
                column = 0
                used_width = 0
            chip.grid(
                row=row,
                column=column,
                sticky="w",
                padx=(0, gap),
                pady=(0, 4)
            )
            used_width += chip_width + gap
            column += 1

    def _refresh_about_theme(self):
        if not hasattr(self, "about_signature_label"):
            return
        soft_accent = self.theme_manager.color("accent_soft")
        self.about_signature_label.configure(
            fg=self.theme_manager.color("accent_tinted_text")
        )
        for chip in self.about_technology_labels:
            chip.configure(
                bg=soft_accent,
                fg=self.theme_manager.color("accent_tinted_text")
            )

    def _toggle_settings_section(self, section):
        is_open = not self.settings_section_open[section]
        self.settings_section_open[section] = is_open
        if section == "appearance":
            if is_open:
                self.appearance_content.pack(fill="x", pady=(10, 0))
            else:
                self.appearance_content.pack_forget()
            self.appearance_indicator.configure(text="v" if is_open else ">")
        elif section == "general":
            if is_open:
                self.general_content.pack(fill="x", pady=(10, 0))
            else:
                self.general_content.pack_forget()
            self.general_indicator.configure(text="v" if is_open else ">")
        elif section == "about":
            if is_open:
                self.about_expanded.pack(fill="x", pady=(10, 0))
                self.about_expanded.pack_propagate(False)
            else:
                self.about_expanded.pack_forget()
            self.about_indicator.configure(text="v" if is_open else ">")
        else:
            if is_open:
                self.file_organisation_content.pack(fill="x", pady=(10, 0))
                self.file_organisation_content.pack_propagate(False)
            else:
                self.file_organisation_content.pack_forget()
            self.file_organisation_indicator.configure(text="v" if is_open else ">")
        self._resize_settings_category_area()

    def _resize_settings_category_area(self, _event=None):
        if not self.settings_section_open.get("file_organisation"):
            return
        page_height = max(1, self.settings_page.winfo_height())
        reserved_height = (
            self.settings_page.winfo_children()[0].winfo_height()
            + self.settings_page.winfo_children()[1].winfo_height()
            + self.appearance_indicator.winfo_height()
            + self.general_indicator.winfo_height()
            + self.file_organisation_indicator.winfo_height()
            + self.about_indicator.winfo_height()
            + 110
        )
        if self.settings_section_open.get("appearance"):
            reserved_height += self.appearance_content.winfo_reqheight()
        if self.settings_section_open.get("general"):
            reserved_height += self.general_content.winfo_reqheight()
        if self.settings_section_open.get("about"):
            reserved_height += self.about_expanded.winfo_height()
        available_height = max(90, page_height - reserved_height)
        available_height = min(available_height, max(100, int(page_height * 0.45)))
        canvas_height = min(220, available_height)
        self.file_organisation_canvas.configure(height=canvas_height)
        self.file_organisation_content.configure(height=canvas_height + 10)

    def _resize_about_area(self, _event=None):
        if not self.settings_section_open.get("about"):
            return
        page_height = max(1, self.settings_page.winfo_height())
        reserved_height = (
            self.settings_page.winfo_children()[0].winfo_height()
            + self.settings_page.winfo_children()[1].winfo_height()
            + self.appearance_indicator.winfo_height()
            + self.general_indicator.winfo_height()
            + self.file_organisation_indicator.winfo_height()
            + self.about_indicator.winfo_height()
            + 110
        )
        if self.settings_section_open.get("appearance"):
            reserved_height += self.appearance_content.winfo_reqheight()
        if self.settings_section_open.get("general"):
            reserved_height += self.general_content.winfo_reqheight()
        if self.settings_section_open.get("file_organisation"):
            reserved_height += self.file_organisation_content.winfo_height()
        available_height = max(72, page_height - reserved_height)
        available_height = min(240, available_height, max(80, int(page_height * 0.40)))
        self.about_canvas.configure(height=available_height)
        self.about_expanded.configure(height=available_height + 10)

    def _resize_about_canvas(self, event):
        self.about_canvas.itemconfigure(self._about_canvas_window, width=event.width)

    def _update_about_scrollregion(self, _event=None):
        self.about_canvas.configure(scrollregion=self.about_canvas.bbox("all"))

    def _scroll_about_content(self, event):
        if getattr(event, "num", None) == 4:
            direction = -1
        elif getattr(event, "num", None) == 5:
            direction = 1
        else:
            direction = -1 if event.delta > 0 else 1
        self.about_canvas.yview_scroll(direction, "units")
        return "break"

    def _bind_about_scroll(self, widget):
        widget.bind("<MouseWheel>", self._scroll_about_content, add="+")
        widget.bind("<Button-4>", self._scroll_about_content, add="+")
        widget.bind("<Button-5>", self._scroll_about_content, add="+")
        for child in widget.winfo_children():
            self._bind_about_scroll(child)

    def _resize_file_organisation_canvas(self, event):
        self.file_organisation_canvas.itemconfigure(
            self._file_organisation_canvas_window,
            width=event.width
        )
        available_text_width = max(180, event.width - 250)
        for _row, extension_label in self.category_extension_labels:
            extension_label.configure(wraplength=available_text_width)

    def _update_file_organisation_scrollregion(self, _event=None):
        self.file_organisation_canvas.configure(
            scrollregion=self.file_organisation_canvas.bbox("all")
        )

    def _scroll_file_organisation(self, event):
        if getattr(event, "num", None) == 4:
            direction = -1
        elif getattr(event, "num", None) == 5:
            direction = 1
        else:
            direction = -1 if event.delta > 0 else 1
        self.file_organisation_canvas.yview_scroll(direction, "units")
        return "break"

    def _bind_file_organisation_scroll(self, widget):
        widget.bind("<MouseWheel>", self._scroll_file_organisation, add="+")
        widget.bind("<Button-4>", self._scroll_file_organisation, add="+")
        widget.bind("<Button-5>", self._scroll_file_organisation, add="+")
        for child in widget.winfo_children():
            self._bind_file_organisation_scroll(child)

    def _apply_appearance_settings(self, _event=None):
        changed_combobox = getattr(_event, "widget", None) if _event is not None else None
        theme = self.theme_var.get()
        accent_color = self.accent_var.get()
        selected_value = changed_combobox.get() if changed_combobox is not None else None
        if changed_combobox is not None:
            # On Windows, ttk's native readonly Combobox emits this event while
            # its dropdown is closing. Defer restyling until that popup is gone.
            self.root.after_idle(
                self._apply_appearance_settings_values,
                theme,
                accent_color,
                changed_combobox,
                selected_value,
            )
            return

        self._apply_appearance_settings_values(theme, accent_color)

    def _apply_appearance_settings_values(
        self, theme, accent_color, changed_combobox=None, selected_value=None
    ):
        self.theme_manager.apply(self.root, theme, accent_color)
        self._refresh_remember_folder_checkbox()
        self._refresh_about_theme()
        self.appearance_settings = {
            "theme": self.theme_manager.theme,
            "accent_color": self.theme_manager.accent_color,
        }
        if self.preview_tree is not None:
            self.preview_tree.tag_configure(
                "evenrow",
                background=self.theme_manager.color("surface"),
                foreground=self.theme_manager.color("text")
            )
            self.preview_tree.tag_configure(
                "oddrow",
                background=self.theme_manager.color("row_alt"),
                foreground=self.theme_manager.color("text")
            )
        if hasattr(self, "saved_folders_rows"):
            self._refresh_saved_folders()
        self._save_app_settings("Appearance Settings Error")
        if changed_combobox is not None:
            try:
                if changed_combobox.winfo_exists():
                    changed_combobox.set(selected_value)
                    changed_combobox.selection_clear()
                    changed_combobox.icursor(tk.END)
                    self.root.focus_set()
            except (AttributeError, tk.TclError):
                pass

    def _refresh_remember_folder_checkbox(self):
        checkbox = getattr(self, "remember_last_selected_folder_checkbox", None)
        if checkbox is None:
            return
        try:
            if checkbox.winfo_exists():
                checkbox.configure(
                    bg=self.theme_manager.color("surface"),
                    fg=self.theme_manager.color("text"),
                    activebackground=self.theme_manager.color("surface"),
                    activeforeground=self.theme_manager.color("text"),
                    selectcolor=self.theme_manager.color("accent_soft"),
                )
        except tk.TclError:
            pass

    def _save_app_settings(self, error_title="Settings Error"):
        try:
            self.settings_store.save(
                self.theme_manager.theme,
                self.theme_manager.accent_color,
                remember_last_selected_folder=self.remember_last_selected_folder,
                last_selected_folder=self.last_selected_folder,
            )
        except (OSError, ValueError) as error:
            messagebox.showerror(
                error_title,
                f"The setting changed for this session but could not be saved:\n{error}"
            )
            return False
        return True

    def _on_remember_last_selected_folder_changed(self):
        self.remember_last_selected_folder = bool(
            self.remember_last_selected_folder_var.get()
        )
        self.remember_last_selected_folder_checkbox.configure(
            text="Enabled" if self.remember_last_selected_folder else "Disabled"
        )
        self._save_app_settings("General Settings Error")

    def _restore_last_selected_folder(self):
        if not self.remember_last_selected_folder or not self.last_selected_folder:
            return
        try:
            available = os.path.isdir(self.last_selected_folder)
        except (OSError, TypeError, ValueError):
            available = False
        if available:
            self._select_folder(
                self.last_selected_folder,
                scan_purpose="startup_restore"
            )


    def _create_activity_page(self):
        self.activity_page = tk.Frame(self.main_content, bg=self.theme_manager.color("page"))

        heading = tk.Label(
            self.activity_page,
            text="Activity History",
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 24, "bold")
        )
        heading.pack(anchor="w", padx=30, pady=(18, 4))

        toolbar = tk.Frame(self.activity_page, bg=self.theme_manager.color("page"))
        toolbar.pack(fill="x", padx=30, pady=(0, 12))

        description = tk.Label(
            toolbar,
            text="Past file organisation operations, newest first.",
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 10)
        )
        description.pack(side="left")

        refresh_button = tk.Button(
            toolbar,
            text="Refresh",
            command=self._refresh_activity_history,
            bg=self.theme_manager.color("control"),
            fg=self.theme_manager.color("text"),
            activebackground=self.theme_manager.color("control_hover"),
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2"
        )
        refresh_button.pack(side="right")
        self.clear_activity_button = tk.Button(
            toolbar,
            text="Clear Activity",
            command=self.clear_activity_history,
            bg=self.theme_manager.color("danger_surface"),
            fg=self.theme_manager.color("danger_text"),
            activebackground=self.theme_manager.color("danger_surface_hover"),
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2"
        )
        self.clear_activity_button.pack(side="right", padx=(0, 8))

        table_frame = tk.Frame(self.activity_page, bg=self.theme_manager.color("surface"))
        table_frame.pack(fill="both", expand=True, padx=30, pady=(0, 24))
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)

        columns = (
            "occurred_at",
            "folder_path",
            "files_detected",
            "files_organised",
            "failed_operations",
            "status"
        )
        self.activity_tree = ttk.Treeview(
            table_frame,
            columns=columns,
            show="headings",
            height=15,
            style="FileActivity.Treeview"
        )
        headings = {
            "occurred_at": "Date and Time",
            "folder_path": "Folder",
            "files_detected": "Detected",
            "files_organised": "Organised",
            "failed_operations": "Failed",
            "status": "Status"
        }
        widths = {
            "occurred_at": 120,
            "folder_path": 230,
            "files_detected": 70,
            "files_organised": 75,
            "failed_operations": 65,
            "status": 135
        }
        self._activity_column_weights = {
            "occurred_at": (0.17, 100),
            "folder_path": (0.40, 150),
            "files_detected": (0.10, 60),
            "files_organised": (0.11, 65),
            "failed_operations": (0.09, 60),
            "status": (0.13, 110)
        }
        for column in columns:
            self.activity_tree.heading(column, text=headings[column])
            self.activity_tree.column(
                column,
                width=widths[column],
                minwidth=self._activity_column_weights[column][1],
                stretch=True,
                anchor="w" if column in ("occurred_at", "folder_path") else "center"
            )

        vertical_scrollbar = ttk.Scrollbar(
            table_frame,
            orient="vertical",
            command=self.activity_tree.yview
        )
        horizontal_scrollbar = ttk.Scrollbar(
            table_frame,
            orient="horizontal",
            command=self.activity_tree.xview
        )
        self.activity_tree.configure(
            yscrollcommand=vertical_scrollbar.set,
            xscrollcommand=horizontal_scrollbar.set
        )
        self.activity_tree.grid(row=0, column=0, sticky="nsew")
        self.activity_tree.bind("<Configure>", self._resize_activity_columns, add="+")
        vertical_scrollbar.grid(row=0, column=1, sticky="ns")
        horizontal_scrollbar.grid(row=1, column=0, sticky="ew")
        self.activity_empty_label = tk.Label(
            table_frame,
            text="No activity history yet.",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 11)
        )
        self.activity_empty_label.place(relx=0.5, rely=0.5, anchor="center")

        # Keep selection feedback transient and scoped to Activity History.
        self.activity_tree.bind(
            "<ButtonRelease-1>", self._clear_activity_selection, add="+"
        )
        self.activity_page.bind(
            "<Button-1>", self._clear_activity_selection, add="+"
        )
        table_frame.bind(
            "<Button-1>", self._clear_activity_selection, add="+"
        )

    def _resize_activity_columns(self, event=None):
        if not hasattr(self, "activity_tree"):
            return
        available_width = event.width if event is not None else self.activity_tree.winfo_width()
        available_width = max(1, available_width - 2)
        minimum_total = sum(minimum for _weight, minimum in self._activity_column_weights.values())
        distributable = max(0, available_width - minimum_total)
        total_weight = sum(weight for weight, _minimum in self._activity_column_weights.values())
        for column, (weight, minimum) in self._activity_column_weights.items():
            width = minimum + int(distributable * weight / total_weight)
            self.activity_tree.column(column, width=width, minwidth=minimum, stretch=True)

    def _clear_activity_selection(self, _event=None):
        selection = self.activity_tree.selection()
        if selection:
            self.activity_tree.selection_remove(*selection)

    def _create_my_folders_page(self):
        self.my_folders_page = tk.Frame(self.main_content, bg=self.theme_manager.color("page"))

        heading = tk.Label(
            self.my_folders_page,
            text="My Folders",
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 24, "bold")
        )
        heading.pack(anchor="w", padx=30, pady=(18, 4))

        toolbar = tk.Frame(self.my_folders_page, bg=self.theme_manager.color("page"))
        toolbar.pack(fill="x", padx=30, pady=(0, 12))
        description = tk.Label(
            toolbar,
            text="Your saved folders, ready to organise again.",
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 10)
        )
        description.pack(side="left")
        refresh_button = tk.Button(
            toolbar,
            text="Refresh",
            command=self._refresh_saved_folders,
            bg=self.theme_manager.color("control"),
            fg=self.theme_manager.color("text"),
            activebackground=self.theme_manager.color("control_hover"),
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2"
        )
        refresh_button.pack(side="right")

        list_frame = tk.Frame(self.my_folders_page, bg=self.theme_manager.color("surface"))
        list_frame.pack(fill="both", expand=True, padx=30, pady=(0, 24))
        self.saved_folders_canvas = tk.Canvas(
            list_frame,
            bg=self.theme_manager.color("surface"),
            highlightthickness=0
        )
        scrollbar = ttk.Scrollbar(
            list_frame,
            orient="vertical",
            command=self.saved_folders_canvas.yview
        )
        self.saved_folders_canvas.configure(yscrollcommand=scrollbar.set)
        self.saved_folders_canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.saved_folders_rows = tk.Frame(self.saved_folders_canvas, bg=self.theme_manager.color("surface"))
        self._saved_folders_canvas_window = self.saved_folders_canvas.create_window(
            (0, 0), window=self.saved_folders_rows, anchor="nw"
        )
        self.saved_folders_rows.bind(
            "<Configure>",
            self._update_saved_folders_scrollregion
        )
        self.saved_folders_canvas.bind(
            "<Configure>",
            self._resize_saved_folders_canvas
        )
        self.saved_folders_canvas.bind("<MouseWheel>", self._scroll_saved_folders)
        self.saved_folders_canvas.bind("<Button-4>", self._scroll_saved_folders)
        self.saved_folders_canvas.bind("<Button-5>", self._scroll_saved_folders)

        self._refresh_saved_folders()

    def _scroll_saved_folders(self, event):
        if getattr(event, "num", None) == 4:
            direction = -1
        elif getattr(event, "num", None) == 5:
            direction = 1
        else:
            direction = -1 if event.delta > 0 else 1
        top, _bottom = self.saved_folders_canvas.yview()
        if direction < 0 and top <= 0:
            self.saved_folders_canvas.yview_moveto(0)
            return "break"
        self.saved_folders_canvas.yview_scroll(direction, "units")
        return "break"

    def _update_saved_folders_scrollregion(self, _event=None):
        bounds = self.saved_folders_canvas.bbox("all")
        canvas_width = max(1, self.saved_folders_canvas.winfo_width())
        canvas_height = max(1, self.saved_folders_canvas.winfo_height())
        if bounds is None:
            width = canvas_width
            height = canvas_height
        else:
            width = max(canvas_width, bounds[2])
            height = max(canvas_height, bounds[3])
        self.saved_folders_canvas.configure(
            scrollregion=(0, 0, width, height)
        )

    def _resize_saved_folders_canvas(self, event):
        self.saved_folders_canvas.itemconfigure(
            self._saved_folders_canvas_window, width=event.width
        )
        for details, icon, title, status, path_label in getattr(
            self, "_saved_folder_layouts", ()
        ):
            if details.winfo_exists():
                self._fit_saved_folder_text(
                    details.winfo_width(), icon, title, status, path_label
                )
        self._update_saved_folders_scrollregion()

    @staticmethod
    def _fit_saved_folder_text(details_width, icon, title, status, path_label):
        if details_width > 1:
            available_name_width = max(
                0,
                details_width - icon.winfo_reqwidth()
                - status.winfo_reqwidth() - 14,
            )
            full_name = getattr(title, "_saved_folder_full_name", title.cget("text"))
            title_font = getattr(title, "_saved_folder_font", None)
            if title_font is None:
                title_font = tkfont.Font(root=title, font=title.cget("font"))
                title._saved_folder_font = title_font
            ellipsis = "..."
            if title_font.measure(full_name) <= available_name_width:
                displayed_name = full_name
            else:
                low = 0
                high = len(full_name)
                while low < high:
                    middle = (low + high + 1) // 2
                    candidate = full_name[:middle].rstrip() + ellipsis
                    if title_font.measure(candidate) <= available_name_width:
                        low = middle
                    else:
                        high = middle - 1
                displayed_name = full_name[:low].rstrip() + ellipsis
            title.configure(text=displayed_name, wraplength=0)
            path_label.configure(wraplength=max(100, details_width))

    def _create_saved_folder_badge(self, parent, text, foreground, background):
        badge_font = tkfont.Font(root=self.root, family="Segoe UI", size=8, weight="bold")
        width = badge_font.measure(text) + 18
        height = badge_font.metrics("linespace") + 6
        badge = tk.Canvas(
            parent,
            width=width,
            height=height,
            bg=self.theme_manager.color("surface"),
            highlightthickness=0,
            borderwidth=0,
        )
        label = tk.Label(
            badge,
            text=text,
            bg=background,
            fg=foreground,
            font=badge_font,
        )
        badge.create_polygon(
            *self._rounded_card_points(width - 1, height - 1, radius=height / 2),
            smooth=True,
            splinesteps=10,
            fill=background,
            outline=background,
        )
        badge.create_window(
            width / 2,
            height / 2,
            window=label,
            anchor="center",
        )
        return badge

    def _bind_saved_folders_scroll(self, widget):
        widget.bind("<MouseWheel>", self._scroll_saved_folders, add="+")
        widget.bind("<Button-4>", self._scroll_saved_folders, add="+")
        widget.bind("<Button-5>", self._scroll_saved_folders, add="+")
        for child in widget.winfo_children():
            self._bind_saved_folders_scroll(child)

    def show_my_folders_page(self):
        self._refresh_saved_folders()
        self._show_content_page(self.my_folders_page)

    @staticmethod
    def _rounded_card_points(width, height, radius=10):
        radius = min(radius, width / 2, height / 2)
        corners = (
            (width - radius, radius, -90, 0),
            (width - radius, height - radius, 0, 90),
            (radius, height - radius, 90, 180),
            (radius, radius, 180, 270),
        )
        points = []
        for center_x, center_y, start_angle, end_angle in corners:
            for step in range(13):
                angle = math.radians(start_angle + (end_angle - start_angle) * step / 12)
                points.extend((
                    center_x + radius * math.cos(angle),
                    center_y + radius * math.sin(angle),
                ))
        return tuple(points)

    def _draw_saved_folder_card(self, card_canvas):
        width = max(1, card_canvas.winfo_width())
        height = max(1, card_canvas.winfo_height())
        hovered = bool(getattr(card_canvas, "_saved_card_hovered", False))
        points = self._rounded_card_points(width - 1, height - 1)
        fill = self.theme_manager.color("surface")
        outline = self.theme_manager.color("border_hover" if hovered else "border")
        shape = getattr(card_canvas, "_saved_card_shape", None)
        if shape is None:
            card_canvas._saved_card_shape = card_canvas.create_polygon(
                *points,
                fill=fill,
                outline=outline,
                width=1,
            )
            card_canvas.tag_lower(card_canvas._saved_card_shape)
        else:
            card_canvas.coords(shape, *points)
            card_canvas.itemconfigure(shape, fill=fill, outline=outline)

    def _resize_saved_folder_card(self, card_canvas, event):
        card_canvas.itemconfigure(
            card_canvas._saved_card_window,
            width=max(1, event.width - 16),
        )
        self._draw_saved_folder_card(card_canvas)

    def _size_saved_folder_card_to_content(self, card_canvas, event):
        card_canvas.configure(height=event.height + 12)
        self._draw_saved_folder_card(card_canvas)

    def _set_saved_folder_card_hover(self, card_canvas, hovered):
        card_canvas._saved_card_hovered = hovered
        self._draw_saved_folder_card(card_canvas)

    def _clear_saved_folder_card_hover(self, card_canvas):
        def update_hover():
            if not card_canvas.winfo_exists():
                return
            pointer_widget = card_canvas.winfo_containing(
                card_canvas.winfo_pointerx(), card_canvas.winfo_pointery()
            )
            is_child = False
            while pointer_widget is not None:
                if pointer_widget is card_canvas:
                    is_child = True
                    break
                pointer_widget = getattr(pointer_widget, "master", None)
            self._set_saved_folder_card_hover(card_canvas, is_child)

        try:
            card_canvas.after_idle(update_hover)
        except tk.TclError:
            return

    def _create_saved_folder_action(
        self, parent, label, action, command, disabled=False
    ):
        button = tk.Canvas(
            parent,
            width=108,
            height=34,
            bg=self.theme_manager.color("surface"),
            highlightthickness=0,
            borderwidth=0,
            cursor="arrow" if disabled else "hand2",
            takefocus=not disabled,
        )
        button._saved_action = action
        button._saved_action_command = command
        button._saved_action_disabled = disabled
        button._saved_action_hovered = False
        button._saved_action_pressed = False
        button._saved_action_shape = button.create_polygon(
            *self._rounded_card_points(107, 33, radius=7),
            fill=self.theme_manager.color("surface"),
            outline=self.theme_manager.color("border"),
            width=1,
            tags=("saved_action_shape",),
        )

        icon_color = self.theme_manager.color("muted")
        if action == "open" and not disabled:
            icon_color = self.theme_manager.color("accent_tinted_text")
        elif action == "remove":
            icon_color = self.theme_manager.color("muted")

        if action == "open":
            button.create_line(
                10, 20, 10, 14, 13, 10, 19, 10, 21, 13,
                25, 13, 23, 22, 12, 22, 10, 20,
                fill=icon_color,
                width=1.5,
                joinstyle="round",
                tags=("saved_action_icon",),
            )
            button.create_line(
                11, 16, 23, 16,
                fill=icon_color,
                width=1.5,
                tags=("saved_action_icon",),
            )
        else:
            button.create_line(
                11, 12, 23, 12,
                fill=icon_color,
                width=1.5,
                tags=("saved_action_icon",),
            )
            button.create_line(
                14, 10, 20, 10,
                fill=icon_color,
                width=1.5,
                tags=("saved_action_icon",),
            )
            button.create_polygon(
                12, 14, 22, 14, 21, 23, 13, 23,
                fill=self.theme_manager.color("surface"),
                outline=icon_color,
                width=1.5,
                tags=("saved_action_icon", "saved_action_trash_body"),
            )
            button.create_line(
                15, 16, 15, 21,
                fill=icon_color,
                width=1,
                tags=("saved_action_icon",),
            )
            button.create_line(
                19, 16, 19, 21,
                fill=icon_color,
                width=1,
                tags=("saved_action_icon",),
            )

        button._saved_action_label = button.create_text(
            33,
            17,
            text=label,
            anchor="w",
            fill=icon_color,
            font=("Segoe UI", 9),
            tags=("saved_action_label",),
        )
        self._set_saved_folder_action_appearance(button)
        button.bind(
            "<Enter>",
            lambda _event, widget=button:
            self._set_saved_folder_action_hover(widget, True),
            add="+",
        )
        button.bind(
            "<Leave>",
            lambda _event, widget=button:
            self._set_saved_folder_action_hover(widget, False),
            add="+",
        )
        button.bind(
            "<Button-1>",
            lambda event, widget=button:
            self._press_saved_folder_action(event, widget),
            add="+",
        )
        button.bind(
            "<ButtonRelease-1>",
            lambda event, widget=button:
            self._release_saved_folder_action(event, widget),
            add="+",
        )
        button.bind(
            "<Return>",
            lambda _event, widget=button: self._invoke_saved_folder_action(widget),
            add="+",
        )
        button.bind(
            "<space>",
            lambda _event, widget=button: self._invoke_saved_folder_action(widget),
            add="+",
        )
        return button

    def _set_saved_folder_action_appearance(self, button):
        action = button._saved_action
        disabled = button._saved_action_disabled
        hovered = button._saved_action_hovered and not disabled
        pressed = button._saved_action_pressed and not disabled
        if action == "open":
            outline = self.theme_manager.color(
                "border" if disabled else "accent"
            )
            foreground = self.theme_manager.color(
                "muted" if disabled else "accent_tinted_text"
            )
            if pressed:
                background = self.theme_manager.color("accent_soft_pressed")
            elif hovered:
                background = self.theme_manager.color("accent_soft")
            else:
                background = self.theme_manager.color("surface")
        else:
            outline = self.theme_manager.color(
                "danger_text" if hovered or pressed else "border"
            )
            foreground = self.theme_manager.color(
                "danger_text" if hovered or pressed else "muted"
            )
            if pressed:
                background = self.theme_manager.color("danger_surface_hover")
            elif hovered:
                background = self.theme_manager.color("danger_surface")
            else:
                background = self.theme_manager.color("surface")

        button.configure(bg=self.theme_manager.color("surface"))
        button.itemconfigure(
            button._saved_action_shape,
            fill=background,
            outline=outline,
        )
        button.itemconfigure("saved_action_icon", fill=foreground)
        button.itemconfigure("saved_action_label", fill=foreground)
        if action == "remove":
            button.itemconfigure(
                "saved_action_trash_body",
                fill=background,
                outline=foreground,
            )

    def _set_saved_folder_action_hover(self, button, hovered):
        if button._saved_action_disabled:
            return
        button._saved_action_hovered = hovered
        self._set_saved_folder_action_appearance(button)

    def _press_saved_folder_action(self, event, button):
        if button._saved_action_disabled:
            return "break"
        button._saved_action_pressed = True
        button._saved_action_hovered = True
        self._set_saved_folder_action_appearance(button)
        return "break"

    def _release_saved_folder_action(self, event, button):
        if button._saved_action_disabled:
            return "break"
        invoke = (
            button._saved_action_pressed
            and 0 <= event.x < button.winfo_width()
            and 0 <= event.y < button.winfo_height()
        )
        button._saved_action_pressed = False
        button._saved_action_hovered = (
            0 <= event.x < button.winfo_width()
            and 0 <= event.y < button.winfo_height()
        )
        self._set_saved_folder_action_appearance(button)
        if invoke:
            button._saved_action_command()
        return "break"

    @staticmethod
    def _invoke_saved_folder_action(button):
        if button._saved_action_disabled:
            return "break"
        button._saved_action_command()
        return "break"

    def _refresh_saved_folders(self):
        try:
            records = self.saved_folders.get_saved_folders()
        except Exception as error:
            messagebox.showerror(
                "My Folders Error",
                f"Could not load saved folders:\n{error}"
            )
            return

        for child in self.saved_folders_rows.winfo_children():
            child.destroy()
        self._saved_folder_layouts = []

        if not records:
            empty_label = tk.Label(
                self.saved_folders_rows,
                text="No saved folders yet. Select a folder on the Dashboard and choose Save Current Folder.",
                bg=self.theme_manager.color("surface"),
                fg=self.theme_manager.color("muted"),
                font=("Segoe UI", 11),
                wraplength=700,
                justify="left"
            )
            empty_label.pack(anchor="w", padx=22, pady=24)
            self._bind_saved_folders_scroll(empty_label)
            return

        for record in records:
            folder_path = record["folder_path"]
            available = os.path.isdir(folder_path)
            folder_name = os.path.basename(os.path.normpath(folder_path)) or folder_path

            card_canvas = tk.Canvas(
                self.saved_folders_rows,
                bg=self.theme_manager.color("page"),
                highlightthickness=0,
                borderwidth=0,
            )
            card_canvas.pack(fill="x", padx=14, pady=(10, 0))
            card = tk.Frame(
                card_canvas,
                bg=self.theme_manager.color("surface"),
                padx=8,
                pady=3
            )
            card_canvas._saved_card_hovered = False
            card_canvas._saved_card_shape = None
            card_canvas._saved_card_window = card_canvas.create_window(
                (8, 6), window=card, anchor="nw"
            )
            card_canvas.bind(
                "<Configure>",
                lambda event, canvas=card_canvas:
                self._resize_saved_folder_card(canvas, event),
                add="+",
            )
            card.bind(
                "<Configure>",
                lambda event, canvas=card_canvas:
                self._size_saved_folder_card_to_content(canvas, event),
                add="+",
            )
            card_canvas.bind(
                "<Enter>",
                lambda _event, canvas=card_canvas:
                self._set_saved_folder_card_hover(canvas, True),
                add="+",
            )
            card_canvas.bind(
                "<Leave>",
                lambda _event, canvas=card_canvas:
                self._clear_saved_folder_card_hover(canvas),
                add="+",
            )

            content_row = tk.Frame(card, bg=self.theme_manager.color("surface"))
            content_row.pack(fill="x")
            content_row.grid_columnconfigure(0, weight=1)
            actions = tk.Frame(content_row, bg=self.theme_manager.color("surface"))
            actions.grid_columnconfigure(0, weight=1, uniform="saved_folder_actions")
            actions.grid_columnconfigure(1, weight=1, uniform="saved_folder_actions")
            actions.grid(row=0, column=1, sticky="ne", padx=(12, 0))
            details = tk.Frame(content_row, bg=self.theme_manager.color("surface"))
            details.grid(row=0, column=0, sticky="nsew")

            title_row = tk.Frame(details, bg=self.theme_manager.color("surface"))
            title_row.pack(fill="x")
            folder_icon = tk.Label(
                title_row,
                text="\U0001F4C1",
                bg=self.theme_manager.color("accent_soft"),
                fg=self.theme_manager.color("accent"),
                font=("Segoe UI Emoji", 11),
                padx=6,
                pady=2,
            )
            folder_icon.grid(row=0, column=0, sticky="nw", padx=(0, 7))
            title = tk.Label(
                title_row,
                text=folder_name,
                bg=self.theme_manager.color("surface"),
                fg=self.theme_manager.color("text"),
                font=("Segoe UI", 12, "bold"),
                anchor="w"
            )
            title._saved_folder_full_name = folder_name
            title._saved_folder_font = tkfont.Font(
                root=self.root,
                font=title.cget("font")
            )
            title.grid(row=0, column=1, sticky="nw")
            status_text = "Available" if available else "Unavailable"
            status_background = (
                self.theme_manager.color("success_surface")
                if available else self.theme_manager.color("danger_surface")
            )
            status_color = (
                self.theme_manager.color("success_text")
                if available else self.theme_manager.color("danger_text")
            )
            status = self._create_saved_folder_badge(
                title_row,
                status_text,
                status_color,
                status_background,
            )
            status.grid(row=0, column=2, sticky="nw", padx=(7, 0))

            path_label = tk.Label(
                details,
                text=folder_path,
                bg=self.theme_manager.color("surface"),
                fg=self.theme_manager.color("muted"),
                font=("Segoe UI", 9),
                anchor="w",
                justify="left",
                wraplength=max(240, self.saved_folders_canvas.winfo_width() - 72)
            )
            path_label.pack(fill="x", pady=(3, 0))
            self._saved_folder_layouts.append(
                (details, folder_icon, title, status, path_label)
            )
            details.bind(
                "<Configure>",
                lambda event, icon=folder_icon, folder_title=title,
                folder_status=status, folder_path_label=path_label:
                self._fit_saved_folder_text(
                    event.width, icon, folder_title, folder_status,
                    folder_path_label
                ),
                add="+",
            )
            open_button = self._create_saved_folder_action(
                actions,
                "Open Folder",
                "open",
                lambda path=folder_path: self.use_saved_folder(path),
                disabled=not available,
            )
            open_button.grid(row=0, column=0, sticky="ew", padx=(0, 3))
            remove_button = self._create_saved_folder_action(
                actions,
                "Remove",
                "remove",
                lambda folder_id=record["id"]:
                self.remove_saved_folder(folder_id),
            )
            remove_button.grid(row=0, column=1, sticky="ew", padx=(3, 0))
            self._bind_saved_folders_scroll(card_canvas)

    def save_current_folder(self):
        if self.organising or self.scanning:
            return
        if not self.selected_folder:
            messagebox.showwarning(
                "No folder selected",
                "Select a folder on the Dashboard before saving it."
            )
            return

        try:
            saved = self.saved_folders.save_folder(self.selected_folder)
        except Exception as error:
            messagebox.showerror(
                "My Folders Error",
                f"Could not save this folder:\n{error}"
            )
            return

        self._refresh_saved_folders()
        if saved:
            messagebox.showinfo("Folder Saved", "The folder was added to My Folders.")
        else:
            messagebox.showinfo("Folder Already Saved", "This folder is already in My Folders.")

    def use_saved_folder(self, folder_path):
        if self.organising or self.scanning:
            return
        if not os.path.isdir(folder_path):
            messagebox.showerror(
                "Folder Unavailable",
                f"This saved folder is no longer available:\n{folder_path}"
            )
            self._refresh_saved_folders()
            return

        self._show_content_page(self.dashboard_page)
        self._select_folder(folder_path)

    def remove_saved_folder(self, folder_id):
        confirmed = messagebox.askyesno(
            "Remove Saved Folder",
            "Remove this folder from My Folders? The folder and its contents will not be deleted."
        )
        if not confirmed:
            return
        try:
            removed = self.saved_folders.remove_folder(folder_id)
        except Exception as error:
            messagebox.showerror(
                "My Folders Error",
                f"Could not remove this saved folder:\n{error}"
            )
            return
        if removed:
            self._refresh_saved_folders()

    def _show_content_page(self, page):
        if self.current_page is page:
            self._sync_navigation_state()
            return
        self.current_page.pack_forget()
        page.pack(fill="both", expand=True)
        self.current_page = page
        self._sync_navigation_state()

    def show_dashboard_page(self):
        self._show_content_page(self.dashboard_page)

    def show_activity_page(self):
        self._refresh_activity_history()
        self._show_content_page(self.activity_page)

    def show_settings_page(self):
        self._show_content_page(self.settings_page)

    def _refresh_activity_history(self):
        try:
            records = self.activity_history.get_recent_operations()
        except Exception as error:
            messagebox.showerror(
                "Activity History Error",
                f"Could not load activity history:\n{error}"
            )
            return

        for row_id in self.activity_tree.get_children():
            self.activity_tree.delete(row_id)
        if records:
            self.activity_empty_label.place_forget()
        else:
            self.activity_empty_label.place(relx=0.5, rely=0.5, anchor="center")

        status_labels = {
            "running": "Running",
            "completed": "Completed",
            "completed_with_errors": "Completed with Errors",
            "interrupted": "Interrupted",
            "failed": "Failed"
        }
        for record in records:
            try:
                occurred_at = datetime.fromisoformat(
                    record["occurred_at"]
                ).astimezone().strftime("%Y-%m-%d %H:%M:%S")
            except (TypeError, ValueError):
                occurred_at = record["occurred_at"]

            display_status = status_labels.get(
                record["status"],
                record["status"].replace("_", " ").title()
            )

            self.activity_tree.insert(
                "",
                "end",
                values=(
                    occurred_at,
                    record["folder_path"],
                    record["files_detected"],
                    record["files_organised"],
                    record["failed_operations"],
                    display_status
                )
            )

    def clear_activity_history(self):
        if self.organising:
            messagebox.showwarning(
                "Organisation in Progress",
                "Activity History cannot be cleared while file organisation is running."
            )
            return
        if not self._confirm_clear_activity():
            return

        try:
            self.activity_history.clear_operations()
        except Exception as error:
            messagebox.showerror(
                "Activity History Error",
                f"Could not clear Activity History:\n{error}"
            )
            return

        self._refresh_activity_history()

    def _confirm_clear_activity(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Clear Activity History")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        dialog.configure(bg=self.theme_manager.color("page"))

        content = tk.Frame(dialog, bg=self.theme_manager.color("page"), padx=22, pady=18)
        content.pack(fill="both", expand=True)
        heading = tk.Label(
            content,
            text="Clear all Activity History?",
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 14, "bold")
        )
        heading.pack(anchor="w")
        message = tk.Label(
            content,
            text="All Activity History records will be permanently deleted. This cannot be undone.",
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 10),
            wraplength=390,
            justify="left"
        )
        message.pack(anchor="w", pady=(8, 18))

        result = {"confirmed": False}
        actions = tk.Frame(content, bg=self.theme_manager.color("page"))
        actions.pack(fill="x")

        def close_dialog(confirmed=False):
            result["confirmed"] = confirmed
            if dialog.winfo_exists():
                dialog.grab_release()
                dialog.destroy()

        cancel_button = tk.Button(
            actions,
            text="Cancel",
            command=close_dialog,
            bg=self.theme_manager.color("control"),
            fg=self.theme_manager.color("text"),
            activebackground=self.theme_manager.color("control_hover"),
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2"
        )
        cancel_button.pack(side="right")
        clear_button = tk.Button(
            actions,
            text="Clear History",
            command=lambda: close_dialog(True),
            bg=self.theme_manager.color("danger"),
            fg=self.theme_manager.color("on_accent"),
            activebackground=self.theme_manager.color("danger_hover"),
            activeforeground=self.theme_manager.color("on_accent"),
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2"
        )
        clear_button.pack(side="right", padx=(0, 8))
        dialog.protocol("WM_DELETE_WINDOW", close_dialog)
        dialog.bind("<Escape>", lambda _event: close_dialog())

        dialog.update_idletasks()
        root_x = self.root.winfo_rootx()
        root_y = self.root.winfo_rooty()
        x = root_x + (self.root.winfo_width() - dialog.winfo_reqwidth()) // 2
        y = root_y + (self.root.winfo_height() - dialog.winfo_reqheight()) // 2
        dialog.geometry(f"+{max(0, x)}+{max(0, y)}")
        dialog.grab_set()
        dialog.focus_force()
        cancel_button.focus_set()
        self.root.wait_window(dialog)
        return result["confirmed"]

    def _record_activity(
        self,
        files_detected,
        files_organised,
        failed_operations,
        status,
        processed_count=None
    ):
        if self._operation_history_id is None:
            return
        if processed_count is None and self._operation_progress is not None:
            processed_count = self._operation_progress.snapshot()["processed_count"]
        if processed_count is None:
            processed_count = 0
        try:
            self.activity_history.update_operation(
                operation_id=self._operation_history_id,
                files_detected=files_detected,
                processed_count=processed_count,
                files_organised=files_organised,
                failed_operations=failed_operations,
                status=status
            )
        except Exception as error:
            if not self._history_error_reported:
                self._history_error_reported = True
                messagebox.showerror("Activity History Error",
                    f"The operation finished, but its history could not be saved:\n{error}")
            return

        if status != "running":
            self._operation_history_id = None
            self._last_history_snapshot = None
        if self.current_page is self.activity_page:
            self._refresh_activity_history()

    def _persist_progress_snapshot(self, force=False, status="running"):
        if self._operation_history_id is None or self._operation_progress is None:
            return
        now = time.monotonic()
        if not force and now - self._last_history_write < self._history_write_interval:
            return
        snapshot = self._operation_progress.snapshot()
        values = (
            snapshot["files_detected"], snapshot["organised_count"],
            snapshot["failed_operations"], snapshot["processed_count"]
        )
        if not force and values == self._last_history_snapshot:
            return
        self._record_activity(
            values[0], values[1], values[2], status, processed_count=values[3]
        )
        self._last_history_write = now
        self._last_history_snapshot = values

    def _configure_progressbar_style(self):
        style = ttk.Style(self.root)
        self._progressbar_style_name = "FileOrganiser.Horizontal.TProgressbar"
        trough_element = "FileOrganiser.Progressbar.trough"
        bar_element = "FileOrganiser.Progressbar.pbar"

        existing_elements = style.element_names()
        if trough_element not in existing_elements:
            style.element_create(
                trough_element,
                "from",
                "clam",
                "Horizontal.Progressbar.trough"
            )
        if bar_element not in existing_elements:
            style.element_create(
                bar_element,
                "from",
                "clam",
                "Horizontal.Progressbar.pbar"
            )

        style.layout(
            self._progressbar_style_name,
            [(
                trough_element,
                {
                    "sticky": "nswe",
                    "children": [(bar_element, {"side": "left", "sticky": "ns"})]
                }
            )]
        )
        self.theme_manager.apply_styles(self.root)

    # ==========================
    # STATISTICS CARDS
    # ==========================

    def create_stat_card(self, parent, title, value, column):

        card = tk.Frame(
            parent,
            bg=self.theme_manager.color("surface"),
            padx=25,
            pady=12
        )

        card.grid(
            row=0,
            column=column,
            sticky="ew",
            padx=(0, 15)
        )

        parent.grid_columnconfigure(column, weight=1)
        parent.grid_columnconfigure(column, uniform="stat_cards")

        title_label = tk.Label(
            card,
            text=title,
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 11)
        )

        title_label.pack(anchor="w")

        value_label = tk.Label(
            card,
            text=value,
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 25, "bold")
        )

        value_label.pack(anchor="w", pady=8)
        return value_label

    def _resize_dashboard_content(self, event):
        if event.widget is not self.dashboard_page or event.width <= 1:
            return
        content_width = min(1280, max(1, event.width - min(48, event.width - 1)))
        self.dashboard_content.place_configure(
            relx=0.5,
            x=0,
            y=0,
            anchor="n",
            width=content_width,
            height=max(1, event.height)
        )

    # ==========================
    # FOLDER SELECTION
    # ==========================

    def browse_folder(self):
        if self.organising or self.scanning:
            return

        folder = filedialog.askdirectory(
            title="Select a folder to organise"
        )

        if folder:
            self._select_folder(folder)

    def _select_folder(self, folder_path, scan_purpose="detection"):
        self.selected_folder = folder_path
        if self.remember_last_selected_folder:
            try:
                folder_is_valid = os.path.isdir(folder_path)
            except (OSError, TypeError, ValueError):
                folder_is_valid = False
            if folder_is_valid:
                remembered_path = os.path.abspath(folder_path)
                if remembered_path != self.last_selected_folder:
                    self.last_selected_folder = remembered_path
                    self._save_app_settings("Folder Preference Error")
        self.files_detected = 0
        self.files_organised = 0
        self.files_detected_label.config(text=self.files_detected)
        self.files_organised_label.config(text=self.files_organised)
        self._reset_progress_display()
        self.folder_label.config(text=folder_path, fg=self.theme_manager.color("text"))
        self._start_file_scan(folder_path, purpose=scan_purpose)

    def _reset_progress_display(self):
        self._organising_total = 0
        self.theme_manager.set_progress_complete(False)
        self.progress_bar.stop()
        self.progress_bar.configure(
            mode="determinate",
            maximum=100,
            value=0
        )
        self.theme_manager.apply_styles(self.root)
        self.progress_percent_label.config(text="0%")
        self.progress_count_label.config(text="Processed 0 of 0 files")
    def preview_files(self):
        if self.preview_window is not None and self.preview_window.winfo_exists():
            self.preview_window.lift()
            self.preview_window.focus_force()
            return

        if self.organising or self.scanning:
            return

        if not self.selected_folder:
            messagebox.showwarning(
                "No folder selected",
                "Please select a folder first."
        )
            return

        self._start_file_scan(self.selected_folder, purpose="preview")

    def _start_file_scan(self, folder_path, purpose):
        if self.organising or self.scanning:
            return

        self.scanning = True
        self._scan_purpose = purpose
        self._scan_folder_path = folder_path
        self._scan_queue = queue.Queue()
        self.files_detected_label.config(text="...")
        self._set_organising_controls_enabled(False)

        self._scan_thread = threading.Thread(
            target=self._scan_in_background,
            args=(folder_path, self._scan_queue),
            daemon=True
        )
        try:
            self._scan_thread.start()
        except Exception as error:
            self.scanning = False
            if purpose == "organise_confirmation":
                self._confirmation_pending = False
            self._set_organising_controls_enabled(True)
            self._scan_queue = None
            self._scan_thread = None
            self.files_detected = 0
            self.files_detected_label.config(text=0)
            if purpose == "startup_restore":
                self.selected_folder = ""
                self.folder_label.config(
                    text="No folder selected",
                    fg=self.theme_manager.color("muted")
                )
                return
            messagebox.showerror(
                "Scanning error",
                f"Could not start scanning the selected folder:\n{error}"
            )
            return

        self.root.after(50, self._poll_file_scan_queue)

    def _scan_in_background(self, folder_path, result_queue):
        try:
            result_queue.put(("complete", scan_files(folder_path)))
        except Exception as error:
            result_queue.put(("error", str(error)))

    def _poll_file_scan_queue(self):
        if not self.scanning or self._scan_queue is None:
            return

        try:
            result = self._scan_queue.get_nowait()
        except queue.Empty:
            if self._scan_thread is not None and not self._scan_thread.is_alive():
                self._finish_file_scan(
                    "error",
                    "The scan stopped before returning a result."
                )
                return
            self.root.after(50, self._poll_file_scan_queue)
            return

        self._finish_file_scan(*result)

    def _finish_file_scan(self, result_type, result):
        purpose = self._scan_purpose
        folder_path = self._scan_folder_path
        self.scanning = False
        self._set_organising_controls_enabled(True)
        self._scan_queue = None
        self._scan_thread = None
        self._scan_purpose = None
        self._scan_folder_path = None

        if folder_path != self.selected_folder:
            if purpose == "organise_confirmation":
                self._confirmation_pending = False
            return

        if result_type == "error":
            if purpose == "organise_confirmation":
                self._confirmation_pending = False
            self.files_detected = 0
            self.files_detected_label.config(text=0)
            if purpose == "startup_restore":
                self.selected_folder = ""
                self.folder_label.config(
                    text="No folder selected",
                    fg=self.theme_manager.color("muted")
                )
                return
            messagebox.showerror(
                "Scanning error",
                f"Could not scan the selected folder:\n{folder_path}\n\n{result}"
            )
            return

        files = result
        self.files_detected = len(files)
        self.files_detected_label.config(text=self.files_detected)
        if purpose == "preview":
            self._show_preview_window(files)
        elif purpose == "organise_confirmation":
            if not os.path.isdir(folder_path):
                self._confirmation_pending = False
                messagebox.showerror(
                    "Folder Unavailable",
                    f"The selected folder is no longer available:\n{folder_path}"
                )
                return
            confirmed = self._show_organise_confirmation_dialog(
                folder_path, len(files)
            )
            self._confirmation_pending = False
            if confirmed:
                self._begin_organising(folder_path)

    def _show_preview_window(self, files):
        preview_window = tk.Toplevel(self.root)
        self.preview_window = preview_window
        preview_window.title("File Preview")
        screen_width = preview_window.winfo_screenwidth()
        screen_height = preview_window.winfo_screenheight()
        minimum_width = max(1, min(520, screen_width - 40))
        minimum_height = max(1, min(320, screen_height - 80))
        width = min(620, max(minimum_width, screen_width - 40))
        height = min(380, max(minimum_height, screen_height - 80))
        preview_window.minsize(minimum_width, minimum_height)
        self.root.update_idletasks()
        root_x = self.root.winfo_rootx()
        root_y = self.root.winfo_rooty()
        x = root_x + (self.root.winfo_width() - width) // 2
        y = root_y + (self.root.winfo_height() - height) // 2
        x = min(max(0, x), max(0, screen_width - width))
        y = min(max(0, y), max(0, screen_height - height))
        preview_window.geometry(f"{width}x{height}+{x}+{y}")
        preview_window.update_idletasks()
        target_center_x = root_x + self.root.winfo_width() / 2
        target_center_y = root_y + self.root.winfo_height() / 2
        x -= round(preview_window.winfo_rootx() + width / 2 - target_center_x)
        y -= round(preview_window.winfo_rooty() + height / 2 - target_center_y)
        x = min(max(0, x), max(0, screen_width - width))
        y = min(max(0, y), max(0, screen_height - height))
        preview_window.geometry(f"{width}x{height}+{x}+{y}")
        preview_window.resizable(True, True)
        preview_window.configure(bg=self.theme_manager.color("page"))
        self._preview_bindings = {
            "<Escape>": preview_window.bind(
                "<Escape>", self._close_preview_window, add="+"
            ),
            "<FocusOut>": preview_window.bind(
                "<FocusOut>", self._handle_preview_focus_out, add="+"
            ),
        }
        preview_window.protocol("WM_DELETE_WINDOW", self._close_preview_window)
        preview_window.lift()
        preview_window.focus_force()

        header_frame = tk.Frame(preview_window, bg=self.theme_manager.color("page"))
        header_frame.pack(fill="x", padx=18, pady=(12, 4))

        heading = tk.Label(
            header_frame,
            text="Files to be organised",
            font=("Segoe UI", 20, "bold"),
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("text")
        )
        heading.pack(anchor="w")

        description = tk.Label(
            header_frame,
            text="Review each file and its assigned category before organising.",
            font=("Segoe UI", 10),
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("muted")
        )
        description.pack(anchor="w", pady=(4, 0))

        columns = ("filename", "extension", "category")
        self._configure_preview_tree_style()

        table_frame = tk.Frame(preview_window, bg=self.theme_manager.color("surface"))
        table_frame.pack(fill="both", expand=True, padx=18, pady=(2, 4))
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)

        table = ttk.Treeview(
            table_frame,
            columns=columns,
            show="headings",
            style="FilePreview.Treeview",
            selectmode="browse",
            height=max(3, min(7, (height - 150) // 30))
        )

        table.heading("filename", text="File Name", anchor="w")
        table.heading("extension", text="Extension", anchor="center")
        table.heading("category", text="Category", anchor="w")

        extension_width = min(95, max(70, int(width * 0.15)))
        category_width = min(145, max(110, int(width * 0.23)))
        filename_width = max(120, width - 36 - extension_width - category_width - 20)
        table.column(
            "filename", width=filename_width, minwidth=min(180, filename_width),
            stretch=True, anchor="w"
        )
        table.column(
            "extension", width=extension_width, minwidth=min(70, extension_width),
            stretch=False, anchor="center"
        )
        table.column(
            "category", width=category_width, minwidth=min(110, category_width),
            stretch=False, anchor="w"
        )

        vertical_scrollbar = ttk.Scrollbar(
            table_frame,
            orient="vertical",
            command=table.yview
        )
        horizontal_scrollbar = ttk.Scrollbar(
            table_frame,
            orient="horizontal",
            command=table.xview
        )
        table.configure(
            yscrollcommand=vertical_scrollbar.set,
            xscrollcommand=horizontal_scrollbar.set
        )
        table.grid(row=0, column=0, sticky="nsew")
        vertical_scrollbar.grid(row=0, column=1, sticky="ns")
        horizontal_scrollbar.grid(row=1, column=0, sticky="ew")
        self.preview_tree = table
        table.tag_configure(
            "evenrow",
            background=self.theme_manager.color("surface"),
            foreground=self.theme_manager.color("text")
        )
        table.tag_configure(
            "oddrow",
            background=self.theme_manager.color("row_alt"),
            foreground=self.theme_manager.color("text")
        )

        for index, (filename, extension, category, _source_path) in enumerate(files):
            table.insert(
                "",
                "end",
                values=(filename, extension or "No extension", category),
                tags=("evenrow" if index % 2 == 0 else "oddrow",)
            )

        footer_frame = tk.Frame(preview_window, bg=self.theme_manager.color("page"))
        footer_frame.pack(fill="x", padx=18, pady=(4, 6))

        total_label = tk.Label(
            footer_frame,
            text=f"Total files found: {len(files)}",
            font=("Segoe UI", 10, "bold"),
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("muted")
        )
        total_label.pack(side="right")

    def _configure_preview_tree_style(self):
        self.theme_manager.apply_styles(self.root)

    def _close_preview_window(self, event=None):
        preview_window = self.preview_window
        if preview_window is not None and preview_window.winfo_exists():
            self.preview_window = None
            self.preview_tree = None
            for sequence, binding_id in self._preview_bindings.items():
                if binding_id:
                    preview_window.unbind(sequence, binding_id)
            self._preview_bindings = {}
            preview_window.destroy()

    def _handle_preview_focus_out(self, event):
        preview_window = self.preview_window
        if preview_window is not None and event.widget.winfo_toplevel() == preview_window:
            self.root.after_idle(self._close_preview_if_focus_left, preview_window)

    def _close_preview_if_focus_left(self, preview_window):
        if self.preview_window is not preview_window or not preview_window.winfo_exists():
            return
        if self.current_page is getattr(self, "settings_page", None):
            return

        focused_widget = self.root.focus_get()
        if focused_widget is None or focused_widget.winfo_toplevel() != preview_window:
            self._close_preview_window()

    def _show_organise_confirmation_dialog(self, folder_path, files_detected):
        existing_dialog = self._confirmation_dialog
        if existing_dialog is not None and existing_dialog.winfo_exists():
            existing_dialog.lift()
            existing_dialog.focus_force()
            return False

        result = {"confirmed": False, "invalid_folder": False}
        dialog = tk.Toplevel(self.root)
        self._confirmation_dialog = dialog
        dialog.title("Confirm File Organisation")
        dialog.configure(bg=self.theme_manager.color("page"))
        dialog.resizable(False, False)
        dialog.transient(self.root)

        def close_dialog(confirmed=False):
            if not dialog.winfo_exists():
                return
            if confirmed and (
                folder_path != self.selected_folder or not os.path.isdir(folder_path)
            ):
                result["invalid_folder"] = True
                confirmed = False
            result["confirmed"] = confirmed
            try:
                dialog.grab_release()
            except tk.TclError:
                pass
            dialog.destroy()

        dialog.protocol("WM_DELETE_WINDOW", lambda: close_dialog(False))
        dialog.bind("<Escape>", lambda _event: close_dialog(False))
        dialog.bind("<Return>", lambda _event: close_dialog(True))

        border = tk.Frame(
            dialog,
            bg=self.theme_manager.color("border"),
            padx=1,
            pady=1
        )
        border.pack(fill="both", expand=True, padx=16, pady=16)
        card = tk.Frame(
            border,
            bg=self.theme_manager.color("surface"),
            padx=24,
            pady=22
        )
        card.pack(fill="both", expand=True)

        header = tk.Frame(card, bg=self.theme_manager.color("surface"))
        header.pack(fill="x")
        icon_badge = tk.Frame(
            header,
            bg=self.theme_manager.color("accent_soft"),
            width=48,
            height=48
        )
        icon_badge.pack(side="left", padx=(0, 14))
        icon_badge.pack_propagate(False)
        tk.Label(
            icon_badge,
            text="📁",
            bg=self.theme_manager.color("accent_soft"),
            fg=self.theme_manager.color("accent"),
            font=("Segoe UI Emoji", 21)
        ).pack(expand=True)
        header_text = tk.Frame(header, bg=self.theme_manager.color("surface"))
        header_text.pack(side="left", fill="x", expand=True)
        tk.Label(
            header_text,
            text="Ready to organise files?",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 17, "bold"),
            anchor="w"
        ).pack(anchor="w")
        tk.Label(
            header_text,
            text="Please review the details before continuing.",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 9),
            anchor="w"
        ).pack(anchor="w", pady=(4, 0))

        details = tk.Frame(
            card,
            bg=self.theme_manager.color("page"),
            padx=14,
            pady=12,
            highlightthickness=1,
            highlightbackground=self.theme_manager.color("border")
        )
        details.pack(fill="x", pady=(20, 14))
        folder_name = os.path.basename(os.path.normpath(folder_path)) or folder_path
        tk.Label(
            details,
            text=folder_name,
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 11, "bold"),
            anchor="w"
        ).pack(anchor="w")
        tk.Label(
            details,
            text=folder_path,
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
            wraplength=470
        ).pack(anchor="w", fill="x", pady=(3, 10))
        stats = tk.Frame(details, bg=self.theme_manager.color("page"))
        stats.pack(fill="x")
        tk.Label(
            stats,
            text="Files detected",
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 9)
        ).pack(side="left")
        tk.Label(
            stats,
            text=str(files_detected),
            bg=self.theme_manager.color("page"),
            fg=self.theme_manager.color("text"),
            font=("Segoe UI", 11, "bold")
        ).pack(side="right")

        explanation = tk.Label(
            card,
            text="Files will be moved into their respective category folders.",
            bg=self.theme_manager.color("surface"),
            fg=self.theme_manager.color("muted"),
            font=("Segoe UI", 9),
            justify="left",
            wraplength=500
        )
        explanation.pack(anchor="w", fill="x", pady=(0, 18))

        actions = tk.Frame(card, bg=self.theme_manager.color("surface"))
        actions.pack(fill="x")
        cancel_button = tk.Button(
            actions,
            text="Cancel",
            command=lambda: close_dialog(False),
            bg=self.theme_manager.color("control"),
            fg=self.theme_manager.color("text"),
            activebackground=self.theme_manager.color("control_hover"),
            activeforeground=self.theme_manager.color("text"),
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            bd=0,
            padx=18,
            pady=9,
            cursor="hand2"
        )
        cancel_button.pack(side="right", padx=(10, 0))
        organise_button = tk.Button(
            actions,
            text="Organise Files",
            command=lambda: close_dialog(True),
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            bd=0,
            padx=18,
            pady=9,
            cursor="hand2"
        )
        organise_button.pack(side="right")
        self.theme_manager.register(organise_button, "accent_button")

        dialog.update_idletasks()
        width = min(max(500, dialog.winfo_reqwidth()), max(500, self.root.winfo_screenwidth() - 40))
        height = min(max(420, dialog.winfo_reqheight()), max(420, self.root.winfo_screenheight() - 80))
        root_x = self.root.winfo_rootx()
        root_y = self.root.winfo_rooty()
        x = root_x + (self.root.winfo_width() - width) // 2
        y = root_y + (self.root.winfo_height() - height) // 2
        x = max(0, min(x, self.root.winfo_screenwidth() - width))
        y = max(0, min(y, self.root.winfo_screenheight() - height))
        dialog.geometry(f"{width}x{height}+{x}+{y}")
        dialog.lift()
        dialog.grab_set()
        organise_button.focus_set()
        self.root.wait_window(dialog)
        self._confirmation_dialog = None
        if result["invalid_folder"]:
            messagebox.showerror(
                "Folder Unavailable",
                f"The selected folder is no longer available:\n{folder_path}"
            )
        return result["confirmed"]

    def run_organising(self):
        if (self.organising or self.scanning or self._confirmation_pending
                or (self._confirmation_dialog is not None
                    and self._confirmation_dialog.winfo_exists())):
            return

        if not self.selected_folder:
            messagebox.showwarning(
                "No folder selected",
                "Please select a folder first."
            )
            return
        if not os.path.isdir(self.selected_folder):
            messagebox.showerror(
                "Folder Unavailable",
                f"The selected folder is no longer available:\n{self.selected_folder}"
            )
            return

        self._confirmation_pending = True
        self._start_file_scan(self.selected_folder, purpose="organise_confirmation")

    def _begin_organising(self, folder_path):
        if self.organising or self.scanning or folder_path != self.selected_folder:
            return
        if not os.path.isdir(folder_path):
            messagebox.showerror(
                "Folder Unavailable",
                f"The selected folder is no longer available:\n{folder_path}"
            )
            return

        self._operation_folder_path = folder_path
        self._operation_started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            self._operation_history_id = self.activity_history.start_operation(
                folder_path, self._operation_started_at
            )
        except Exception as error:
            messagebox.showerror(
                "Activity History Error",
                f"Could not start the operation because its history could not be saved:\n{error}"
            )
            return
        self._operation_progress = OperationProgress()
        self._last_history_snapshot = (0, 0, 0, 0)
        self._last_history_write = time.monotonic()
        self._history_error_reported = False
        self.organising = True
        self._organising_total = 0
        self.files_detected = 0
        self.files_detected_label.config(text=self.files_detected)
        self.files_organised = 0
        self.files_organised_label.config(text=self.files_organised)
        self._reset_progress_display()
        self.progress_bar.configure(mode="indeterminate", maximum=100, value=0)
        self.progress_bar.start(10)
        self.progress_count_label.config(text="Scanning folder...")
        self.progress_percent_label.config(text="...")
        self._set_organising_controls_enabled(False)

        self._organising_queue = queue.Queue()
        self._organising_thread = threading.Thread(
            target=self._organise_in_background,
            args=(folder_path, self._organising_queue, self._operation_progress),
            daemon=True
        )

        try:
            self._organising_thread.start()
        except Exception as error:
            self._finish_organising_error(
                f"Could not start the background operation: {error}"
            )
            return

        self.root.after(50, self._poll_organising_queue)

    def _set_organising_controls_enabled(self, enabled):
        state = "normal" if enabled else "disabled"
        self.browse_button.config(state=state)
        self.save_folder_button.config(state=state)
        self.preview_button.config(state=state)
        self.organise_button.config(state=state)
        for button in (
            self.browse_button,
            self.save_folder_button,
            self.preview_button,
            self.organise_button,
        ):
            self.theme_manager.refresh_button(button)
        if hasattr(self, "clear_activity_button"):
            self.clear_activity_button.config(state=state)

    def _organise_in_background(self, folder_path, result_queue, progress_state=None):
        def report_progress(processed_count, total_files):
            result_queue.put(("progress", processed_count, total_files))

        try:
            try:
                delay_seconds = max(
                    0.0,
                    float(os.environ.get("FILE_ORGANISER_TEST_DELAY_SECONDS", "0"))
                )
            except (TypeError, ValueError):
                delay_seconds = 0.0

            organised_count, errors = organise_files(
                folder_path,
                progress_callback=report_progress,
                delay_seconds=delay_seconds,
                progress_state=progress_state
            )
            result_queue.put(("complete", organised_count, errors))
        except OrganisationInterruptedError as error:
            result_queue.put((
                "interrupted",
                error.organised_count,
                error.errors,
                error.files_detected,
                error.processed_count,
                error.failed_operations,
                str(error)
            ))
        except Exception as error:
            result_queue.put((
                "interrupted",
                getattr(error, "organised_count", 0),
                getattr(error, "errors", [str(error)]),
                getattr(error, "files_detected", 0),
                getattr(error, "processed_count", 0),
                getattr(error, "failed_operations", 0),
                f"{type(error).__name__}: {error}"
            ))

    def _poll_organising_queue(self):
        if not self.organising or self._organising_queue is None:
            return

        latest_progress = None
        terminal_event = None
        for _ in range(250):
            try:
                event = self._organising_queue.get_nowait()
            except queue.Empty:
                break

            if event[0] == "progress":
                latest_progress = event[1:]
            else:
                terminal_event = event
                break

        if latest_progress is not None:
            self._update_organising_progress(*latest_progress)

        self._persist_progress_snapshot()

        if terminal_event is not None:
            if terminal_event[0] == "complete":
                self._finish_organising(*terminal_event[1:])
            else:
                self._finish_organising_interrupted(*terminal_event[1:])
            return

        if self._organising_thread is not None and not self._organising_thread.is_alive():
            snapshot = (self._operation_progress.snapshot()
                        if self._operation_progress is not None else {})
            self._finish_organising_interrupted(
                snapshot.get("organised_count", 0),
                ["The background operation stopped before returning a result."],
                snapshot.get("files_detected", 0),
                snapshot.get("processed_count", 0),
                snapshot.get("failed_operations", 0),
                "The background operation stopped before returning a result."
            )
            return

        delay = 10 if not self._organising_queue.empty() else 50
        self.root.after(delay, self._poll_organising_queue)

    def _update_organising_progress(self, processed_count, total_files):
        if str(self.progress_bar["mode"]) == "indeterminate":
            self.progress_bar.stop()
            self.progress_bar.configure(
                mode="determinate",
                maximum=max(total_files, 1),
                value=processed_count
            )

        self._organising_total = total_files
        self.files_detected = total_files
        self.files_detected_label.config(text=self.files_detected)
        self.progress_bar.configure(
            maximum=max(total_files, 1),
            value=processed_count
        )
        percentage = int(processed_count * 100 / total_files) if total_files else 0
        self.progress_percent_label.config(text=f"{percentage}%")
        self.progress_count_label.config(
            text=f"Processed {processed_count} of {total_files} files"
        )

    def _finish_organising(self, organised_count, errors):
        self._stop_organising_progress()
        snapshot = self._operation_progress.snapshot() if self._operation_progress else {}
        actual_failures = snapshot.get("failed_operations", 0)
        self.files_organised = organised_count
        self.files_organised_label.config(text=self.files_organised)

        if self._organising_total == 0 and errors:
            self._restore_organising_controls()
            self.progress_count_label.config(text="Could not scan folder")
            self._record_activity(
                0,
                0,
                actual_failures,
                "failed"
            )
            messagebox.showerror(
                "Folder access error",
                "The selected folder could not be scanned:\n\n" + "\n".join(errors[:5])
            )
            return

        completed_value = max(self._organising_total, 1)
        self.progress_bar.configure(
            maximum=completed_value,
            value=completed_value
        )
        self.theme_manager.set_progress_complete(True)
        self.theme_manager.apply_styles(self.root)
        self.progress_percent_label.config(text="100%")
        if self._organising_total:
            self.progress_count_label.config(
                text=f"Processed {self._organising_total} of {self._organising_total} files"
            )

        self._restore_organising_controls()
        status = "completed_with_errors" if errors else "completed"
        self._record_activity(
            self._organising_total,
            organised_count,
            actual_failures,
            status
        )
        message = f"Successfully organised {organised_count} file(s)."
        if errors:
            message += "\n\nSome files could not be moved:\n"
            message += "\n".join(errors[:5])
            if len(errors) > 5:
                message += f"\n...and {len(errors) - 5} more error(s)."

        messagebox.showinfo("Organisation Complete", message)

    def _finish_organising_interrupted(
        self,
        organised_count,
        errors,
        files_detected,
        processed_count,
        failed_operations,
        error_message
    ):
        self._stop_organising_progress()
        self._organising_total = files_detected
        self.files_detected = files_detected
        self.files_organised = organised_count
        self.files_detected_label.config(text=files_detected)
        self.files_organised_label.config(text=organised_count)

        progress_maximum = max(files_detected, 1)
        processed_count = min(max(processed_count, 0), progress_maximum)
        self.progress_bar.configure(
            mode="determinate",
            maximum=progress_maximum,
            value=processed_count
        )
        percentage = int(processed_count * 100 / files_detected) if files_detected else 0
        self.progress_percent_label.config(text=f"{percentage}%")
        self.progress_count_label.config(
            text=f"Processed {processed_count} of {files_detected} files"
        )

        status = "interrupted" if organised_count else "failed"
        self._restore_organising_controls()
        self._persist_progress_snapshot(force=True, status=status)
        message = (
            f"Organisation was interrupted. Successfully organised "
            f"{organised_count} file(s); {failed_operations} operation(s) failed."
        )
        if error_message:
            message += f"\n\n{error_message}"
        if errors:
            message += "\n\nErrors:\n" + "\n".join(errors[:5])
            if len(errors) > 5:
                message += f"\n...and {len(errors) - 5} more error(s)."
        messagebox.showerror("Organisation Interrupted", message)

    def _finish_organising_error(self, error_message):
        self._stop_organising_progress()
        self._restore_organising_controls()
        self.progress_count_label.config(text="Organisation failed")
        snapshot = self._operation_progress.snapshot() if self._operation_progress else {}
        status = "interrupted" if snapshot.get("organised_count", 0) else "failed"
        self._persist_progress_snapshot(force=True, status=status)
        messagebox.showerror("Organisation Error", error_message)

    def _stop_organising_progress(self):
        self.progress_bar.stop()
        self.progress_bar.configure(mode="determinate")

    def _restore_organising_controls(self):
        self.organising = False
        self._set_organising_controls_enabled(True)
        self._organising_thread = None
        self._organising_queue = None
