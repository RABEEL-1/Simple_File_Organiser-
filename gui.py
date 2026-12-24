
import tkinter as tk
from tkinter import filedialog, ttk, messagebox
import os
from theme_manager import ThemeManager
from organiser import (
    organise_files,
    scan_files
)


class FileOrganiserApp:

    def __init__(self, root, activity_history=None, saved_folders=None, app_settings=None):

        self.root = root

        self.theme_manager = ThemeManager()

        self.root.title("File Organiser")
        self.root.geometry("1000x650")
        self.root.configure(bg=self.theme_manager.color("page"))

        # Store the selected folder
        self.selected_folder = ""
        self.files_detected = 0
        self.files_organised = 0
        self.preview_window = None
        self.preview_tree = None
        self._preview_bindings = {}
        self.organising = False
        self._confirmation_pending = False
        self._confirmation_dialog = None

        self.create_sidebar()
        self.create_main_content()
        self._sync_navigation_state()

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
        buttons = ["Dashboard"]
        page_commands = {
            "Dashboard": self.show_dashboard_page,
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
        self.dashboard_content.place(x=0, y=0, relwidth=1, relheight=1)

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


    # ==========================
    # FOLDER SELECTION
    # ==========================

    def browse_folder(self):
        if self.organising:
            return
        folder = filedialog.askdirectory(
            title="Select a folder to organise"
        )

        if folder:
            self._select_folder(folder)

    def _select_folder(self, folder_path):
        self.selected_folder = folder_path
        self.files_detected = 0
        self.files_organised = 0
        self.files_detected_label.config(text=self.files_detected)
        self.files_organised_label.config(text=self.files_organised)
        self.folder_label.config(text=folder_path, fg=self.theme_manager.color("text"))
        try:
            self.files_detected = len(scan_files(folder_path))
        except OSError as error:
            messagebox.showerror(
                "Scanning error",
                f"Could not scan the selected folder:\n{folder_path}\n\n{error}"
            )
            return
        self.files_detected_label.config(text=self.files_detected)

    def preview_files(self):
        if self.preview_window is not None and self.preview_window.winfo_exists():
            self.preview_window.lift()
            self.preview_window.focus_force()
            return

        if self.organising:
            return

        if not self.selected_folder:
            messagebox.showwarning(
                "No folder selected",
                "Please select a folder first."
        )
            return

        try:
            files = scan_files(self.selected_folder)
        except OSError as error:
            messagebox.showerror("Scanning error", f"Could not scan the selected folder:\n{error}")
            return
        self.files_detected = len(files)
        self.files_detected_label.config(text=self.files_detected)
        self._show_preview_window(files)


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
        organise_button.configure(
            bg=self.theme_manager.color("success"),
            fg=self.theme_manager.color("on_accent")
        )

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
        if (self.organising or self._confirmation_pending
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

        folder_path = self.selected_folder
        try:
            files_detected = len(scan_files(folder_path))
        except OSError as error:
            messagebox.showerror("Scanning error", f"Could not scan the selected folder:\n{error}")
            return
        self.files_detected = files_detected
        self.files_detected_label.config(text=self.files_detected)

        self._confirmation_pending = True
        confirmed = self._show_organise_confirmation_dialog(folder_path, files_detected)
        self._confirmation_pending = False
        if confirmed:
            self._begin_organising(folder_path)

    def _begin_organising(self, folder_path):
        if self.organising or folder_path != self.selected_folder:
            return
        if not os.path.isdir(folder_path):
            messagebox.showerror(
                "Folder Unavailable",
                f"The selected folder is no longer available:\n{folder_path}"
            )
            return

        self.organising = True
        self.files_organised = 0
        self.files_organised_label.config(text=self.files_organised)
        try:
            organised_count, errors = organise_files(folder_path)
        except Exception as error:
            self.organising = False
            messagebox.showerror("Organisation Error", str(error))
            return
        self._finish_organising(organised_count, errors)


    def _finish_organising(self, organised_count, errors):
        self.organising = False
        self.files_organised = organised_count
        self.files_organised_label.config(text=self.files_organised)

        message = f"Successfully organised {organised_count} file(s)."
        if errors:
            message += "\n\nSome files could not be moved:\n"
            message += "\n".join(errors[:5])
            if len(errors) > 5:
                message += f"\n...and {len(errors) - 5} more error(s)."

        messagebox.showinfo("Organisation Complete", message)
