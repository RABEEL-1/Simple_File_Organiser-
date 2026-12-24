
import tkinter as tk
from theme_manager import ThemeManager


class FileOrganiserApp:

    def __init__(self, root, activity_history=None, saved_folders=None, app_settings=None):

        self.root = root

        self.theme_manager = ThemeManager()

        self.root.title("File Organiser")
        self.root.geometry("1000x650")
        self.root.configure(bg=self.theme_manager.color("page"))

        self.files_detected = 0
        self.files_organised = 0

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
