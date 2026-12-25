import os
import weakref
import tkinter as tk

from app_settings import VALID_ACCENTS, VALID_THEMES


LIGHT_COLORS = {
    "page": "#F4F6FA",
    "surface": "#FFFFFF",
    "sidebar": "#192638",
    "text": "#192638",
    "muted": "#64748B",
    "border": "#E2E8F0",
    "border_hover": "#CBD5E1",
    "control": "#E2E8F0",
    "control_hover": "#CBD5E1",
    "nav_hover": "#30435C",
    "row_alt": "#F8FAFC",
    "success": "#16A34A",
    "success_hover": "#15803D",
    "success_text": "#16A34A",
    "success_surface": "#DCFCE7",
    "danger": "#DC2626",
    "danger_hover": "#B91C1C",
    "danger_surface": "#FEE2E2",
    "danger_surface_hover": "#FECACA",
    "danger_text": "#991B1B",
    "on_accent": "#FFFFFF",
}

DARK_COLORS = {
    "page": "#0F172A",
    "surface": "#1E293B",
    "sidebar": "#111827",
    "text": "#F8FAFC",
    "muted": "#94A3B8",
    "border": "#334155",
    "border_hover": "#475569",
    "control": "#334155",
    "control_hover": "#475569",
    "nav_hover": "#263449",
    "row_alt": "#263449",
    "success": "#16A34A",
    "success_hover": "#15803D",
    "success_text": "#4ADE80",
    "success_surface": "#123524",
    "danger": "#DC2626",
    "danger_hover": "#B91C1C",
    "danger_surface": "#451A1A",
    "danger_surface_hover": "#5B2029",
    "danger_text": "#FCA5A5",
    "on_accent": "#FFFFFF",
}

ACCENT_COLORS = {
    "Blue": ("#2563EB", "#1D4ED8", "#1E40AF"),
    "Purple": ("#7C3AED", "#6D28D9", "#5B21B6"),
    "Green": ("#16A34A", "#15803D", "#166534"),
    "Teal": ("#0D9488", "#0F766E", "#115E59"),
    "Orange": ("#EA580C", "#C2410C", "#9A3412"),
}


class ThemeManager:
    """Applies the app palette to Tk widgets and ttk styles."""

    def __init__(self, theme="Light", accent_color="Blue"):
        self.theme = VALID_THEMES.get(str(theme).lower(), "Light")
        self.accent_color = VALID_ACCENTS.get(str(accent_color).lower(), "Blue")
        self.progress_complete = False
        self._accent_widgets = []
        self._combobox_borders = []
        self._combobox_hovered = weakref.WeakKeyDictionary()
        self._native_ttk_theme = None

    def color(self, role):
        palette = LIGHT_COLORS if self.theme == "Light" else DARK_COLORS
        if role == "accent":
            return ACCENT_COLORS[self.accent_color][0]
        if role == "accent_hover":
            return ACCENT_COLORS[self.accent_color][1]
        if role == "accent_pressed":
            return ACCENT_COLORS[self.accent_color][2]
        if role == "accent_soft":
            return self._blend(ACCENT_COLORS[self.accent_color][0], palette["surface"], 0.12)
        if role == "accent_soft_hover":
            return self._blend(ACCENT_COLORS[self.accent_color][0], palette["surface"], 0.20)
        if role == "accent_soft_pressed":
            return self._blend(ACCENT_COLORS[self.accent_color][0], palette["surface"], 0.30)
        if role == "accent_text":
            return self._best_contrast_text(ACCENT_COLORS[self.accent_color][0])
        if role == "accent_tinted_text":
            return self._adjust_text_contrast(
                ACCENT_COLORS[self.accent_color][0],
                self._blend(ACCENT_COLORS[self.accent_color][0], palette["surface"], 0.20),
                "#0B1220" if self.theme == "Light" else "#FFFFFF",
            )
        if role == "accent_soft_text":
            return self._adjust_text_contrast(
                ACCENT_COLORS[self.accent_color][0],
                self._blend(ACCENT_COLORS[self.accent_color][0], palette["surface"], 0.30),
                "#0B1220" if self.theme == "Light" else "#FFFFFF",
            )
        if role == "success_on_color":
            return self._best_contrast_text(palette["success"])
        if role == "combobox_border":
            return palette["border_hover"]
        if role == "combobox_border_hover":
            return "#94A3B8" if self.theme == "Light" else "#64748B"
        if role == "success_pressed":
            return "#166534"
        return palette[role]

    @staticmethod
    def _blend(foreground, background, foreground_ratio):
        foreground_rgb = tuple(
            int(foreground[index:index + 2], 16) for index in (1, 3, 5)
        )
        background_rgb = tuple(
            int(background[index:index + 2], 16) for index in (1, 3, 5)
        )
        blended = tuple(
            round(fg * foreground_ratio + bg * (1 - foreground_ratio))
            for fg, bg in zip(foreground_rgb, background_rgb)
        )
        return "#%02X%02X%02X" % blended

    @staticmethod
    def _relative_luminance(color):
        channels = [int(color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
        linear = [
            channel / 12.92 if channel <= 0.04045
            else ((channel + 0.055) / 1.055) ** 2.4
            for channel in channels
        ]
        return sum(channel * weight for channel, weight in zip(linear, (0.2126, 0.7152, 0.0722)))

    @classmethod
    def _contrast_ratio(cls, first, second):
        lighter, darker = sorted(
            (cls._relative_luminance(first), cls._relative_luminance(second)),
            reverse=True,
        )
        return (lighter + 0.05) / (darker + 0.05)

    @classmethod
    def _best_contrast_text(cls, background):
        light_text = "#FFFFFF"
        dark_text = "#0B1220"
        return max(
            (light_text, dark_text),
            key=lambda candidate: cls._contrast_ratio(candidate, background),
        )

    @classmethod
    def _adjust_text_contrast(cls, foreground, background, target):
        if cls._contrast_ratio(foreground, background) >= 4.5:
            return foreground
        for step in range(1, 101):
            candidate = cls._blend(target, foreground, step / 100)
            if cls._contrast_ratio(candidate, background) >= 4.5:
                return candidate
        return target

    def register(self, widget, role):
        self._accent_widgets.append((weakref.ref(widget), role))
        widget.bind(
            "<Enter>", lambda event, button=widget, button_role=role:
            self._set_button_state(button, button_role, "hover"), add="+"
        )
        widget.bind(
            "<Leave>", lambda event, button=widget, button_role=role:
            self._set_button_state(button, button_role, "normal"), add="+"
        )
        widget.bind(
            "<ButtonPress-1>", lambda event, button=widget, button_role=role:
            self._set_button_state(button, button_role, "pressed"), add="+"
        )
        widget.bind(
            "<ButtonRelease-1>", lambda event, button=widget, button_role=role:
            self._release_button_state(event, button, button_role), add="+"
        )
        self._apply_widget_role(widget, role)

    def set_progress_complete(self, complete):
        self.progress_complete = bool(complete)

    def register_combobox_border(self, border_frame, combobox):
        frame_ref = weakref.ref(border_frame)
        combobox_ref = weakref.ref(combobox)
        self._combobox_borders.append((frame_ref, combobox_ref))
        self._combobox_hovered[border_frame] = False
        for widget in (border_frame, combobox):
            widget.bind(
                "<Enter>",
                lambda _event, frame=border_frame, combo=combobox:
                self._set_combobox_hover(frame, combo, True),
                add="+",
            )
            widget.bind(
                "<Leave>",
                lambda _event, frame=border_frame, combo=combobox:
                self._check_combobox_hover(frame, combo),
                add="+",
            )
        for sequence in ("<FocusIn>", "<FocusOut>"):
            combobox.bind(
                sequence,
                lambda _event, frame=border_frame, combo=combobox:
                self._refresh_combobox_border(frame, combo),
                add="+",
            )
        self._refresh_combobox_border(border_frame, combobox)

    def _set_combobox_hover(self, border_frame, combobox, hovered):
        self._combobox_hovered[border_frame] = bool(hovered)
        self._refresh_combobox_border(border_frame, combobox)

    def _check_combobox_hover(self, border_frame, combobox):
        try:
            border_frame.after_idle(
                self._sync_combobox_hover, border_frame, combobox
            )
        except tk.TclError:
            return

    def _sync_combobox_hover(self, border_frame, combobox):
        try:
            pointer_widget = border_frame.winfo_containing(
                border_frame.winfo_pointerx(), border_frame.winfo_pointery()
            )
            self._set_combobox_hover(
                border_frame,
                combobox,
                pointer_widget in (border_frame, combobox),
            )
        except tk.TclError:
            return

    def _refresh_combobox_border(self, border_frame, combobox):
        try:
            if not border_frame.winfo_exists() or not combobox.winfo_exists():
                return
            focused = combobox.focus_get() is combobox
            hovered = self._combobox_hovered.get(border_frame, False)
            if focused:
                color = self.color("accent")
            elif hovered:
                color = self.color("combobox_border_hover")
            else:
                color = self.color("combobox_border")
            border_frame.configure(bg=color)
        except tk.TclError:
            return

    def _apply_combobox_borders(self):
        live_borders = []
        for frame_ref, combobox_ref in self._combobox_borders:
            border_frame = frame_ref()
            combobox = combobox_ref()
            if border_frame is None or combobox is None:
                continue
            try:
                if border_frame.winfo_exists() and combobox.winfo_exists():
                    self._refresh_combobox_border(border_frame, combobox)
                    live_borders.append((frame_ref, combobox_ref))
            except tk.TclError:
                continue
        self._combobox_borders = live_borders

    def apply(self, root, theme=None, accent_color=None):
        source_theme = self.theme
        target_theme = VALID_THEMES.get(str(theme or self.theme).lower(), self.theme)
        target_accent = VALID_ACCENTS.get(
            str(accent_color or self.accent_color).lower(), self.accent_color
        )
        source_palette = LIGHT_COLORS if source_theme == "Light" else DARK_COLORS
        target_palette = LIGHT_COLORS if target_theme == "Light" else DARK_COLORS

        background_roles = (
            "page", "surface", "sidebar", "control", "control_hover", "nav_hover",
            "border", "border_hover",
            "row_alt", "danger", "danger_hover", "danger_surface",
            "danger_surface_hover", "success", "success_hover", "success_surface"
        )
        foreground_roles = (
            "text", "muted", "on_accent", "success_text", "danger_text"
        )
        active_background_roles = (
            "control_hover", "nav_hover", "success_hover", "danger_hover",
            "danger_surface_hover"
        )
        background_map = {
            source_palette[role].lower(): target_palette[role]
            for role in background_roles
        }
        foreground_map = {
            source_palette[role].lower(): target_palette[role]
            for role in foreground_roles
        }
        active_background_map = {
            source_palette[role].lower(): target_palette[role]
            for role in active_background_roles
        }

        # Accent controls are reapplied explicitly to avoid confusing an accent
        # such as Green with the separate semantic success colour.
        self._recolor_tree(root, background_map, foreground_map, active_background_map, {})

        self.theme = target_theme
        self.accent_color = target_accent
        self._apply_registered_widgets()
        self._apply_combobox_borders()
        self.apply_styles(root)

    def apply_light_defaults_to(self, widget):
        """Theme a newly created subtree whose constructors use Light defaults."""
        target_palette = LIGHT_COLORS if self.theme == "Light" else DARK_COLORS
        light_background_roles = (
            "page", "surface", "sidebar", "control", "control_hover", "nav_hover",
            "border", "border_hover",
            "row_alt", "danger", "danger_hover", "danger_surface",
            "danger_surface_hover", "success", "success_hover", "success_surface"
        )
        light_foreground_roles = (
            "text", "muted", "on_accent", "success_text", "danger_text"
        )
        background_map = {
            LIGHT_COLORS[role].lower(): target_palette[role]
            for role in light_background_roles
        }
        foreground_map = {
            LIGHT_COLORS[role].lower(): target_palette[role]
            for role in light_foreground_roles
        }
        active_background_map = {
            LIGHT_COLORS[role].lower(): target_palette[role]
            for role in ("control_hover", "nav_hover", "success_hover", "danger_hover", "danger_surface_hover")
        }
        self._recolor_tree(widget, background_map, foreground_map, active_background_map, {})
        self._apply_registered_widgets()
        self.apply_styles(widget)

    def _recolor_tree(self, widget, background_map, foreground_map, active_background_map, accent_hover_map):
        option_maps = {
            "bg": background_map,
            "background": background_map,
            "fg": foreground_map,
            "foreground": foreground_map,
            "activebackground": active_background_map | accent_hover_map,
            "highlightbackground": background_map,
            "highlightcolor": background_map,
            "insertbackground": foreground_map,
        }
        try:
            options = widget.keys()
        except (AttributeError, tk.TclError):
            options = ()
        changes = {}
        for option, colors in option_maps.items():
            if option not in options:
                continue
            try:
                current = str(widget.cget(option)).lower()
            except tk.TclError:
                continue
            if current in colors:
                changes[option] = colors[current]
        if changes:
            try:
                widget.configure(**changes)
            except tk.TclError:
                pass
        try:
            children = widget.winfo_children()
        except (AttributeError, tk.TclError):
            children = ()
        for child in children:
            self._recolor_tree(child, background_map, foreground_map, active_background_map, accent_hover_map)

    def _button_colors(self, role):
        if role == "accent_button":
            background = self.color("accent")
            foreground = self.color("accent_text")
            hover = self.color("accent_hover")
            pressed = self.color("accent_pressed")
            if min(
                self._contrast_ratio(foreground, hover),
                self._contrast_ratio(foreground, pressed),
            ) < 4.5:
                hover = self._blend("#FFFFFF", background, 0.10)
                pressed = self._blend("#FFFFFF", background, 0.20)
            return background, foreground, hover, pressed
        if role == "accent_soft_button":
            return self.color("accent_soft"), self.color("accent_soft_text"), self.color("accent_soft_hover"), self.color("accent_soft_pressed")
        if role == "accent_outline_button":
            return self.color("surface"), self.color("accent_tinted_text"), self.color("accent_soft"), self.color("accent_soft_hover")
        if role == "success_button":
            background = self.color("success")
            foreground = self.color("success_on_color")
            return (
                background,
                foreground,
                self._blend("#FFFFFF", background, 0.10),
                self._blend("#FFFFFF", background, 0.20),
            )
        return None

    def _apply_widget_role(self, widget, role):
        colors = self._button_colors(role)
        if colors is None:
            return
        background, foreground, hover, _pressed = colors
        try:
            disabled = str(widget.cget("state")) == "disabled"
            pointer_inside = (
                widget.winfo_containing(widget.winfo_pointerx(), widget.winfo_pointery())
                is widget
            )
            displayed_background = hover if pointer_inside and not disabled else background
            widget.configure(
                bg=displayed_background,
                fg=self.color("muted") if disabled else foreground,
                activebackground=hover,
                activeforeground=foreground,
                disabledforeground=self.color("muted"),
                highlightthickness=1,
                highlightbackground=self.color("accent") if role == "accent_outline_button" else background,
                highlightcolor=self.color("accent") if role == "accent_outline_button" else background,
                borderwidth=0 if role == "accent_outline_button" else 1,
                relief="flat",
            )
        except tk.TclError:
            return

    def _set_button_state(self, widget, role, state):
        colors = self._button_colors(role)
        if colors is None:
            return
        try:
            if str(widget.cget("state")) == "disabled":
                self._apply_widget_role(widget, role)
                return
            background, _foreground, hover, pressed = colors
            state_background = {
                "normal": background,
                "hover": hover,
                "pressed": pressed,
            }[state]
            widget.configure(bg=state_background, activebackground=state_background)
            widget.configure(relief="flat")
            if role == "accent_outline_button":
                widget.configure(
                    highlightbackground=self.color("accent"),
                    highlightcolor=self.color("accent"),
                )
        except tk.TclError:
            return

    def _release_button_state(self, event, widget, role):
        try:
            pointer_inside = (
                widget.winfo_containing(event.x_root, event.y_root) is widget
            )
        except tk.TclError:
            pointer_inside = False
        self._set_button_state(widget, role, "hover" if pointer_inside else "normal")

    def refresh_button(self, widget):
        """Reapply a registered button's role after its enabled state changes."""
        for widget_ref, role in self._accent_widgets:
            if widget_ref() is widget:
                self._apply_widget_role(widget, role)
                break

    def _apply_registered_widgets(self):
        live_widgets = []
        for widget_ref, role in self._accent_widgets:
            widget = widget_ref()
            if widget is None:
                continue
            try:
                if widget.winfo_exists():
                    self._apply_widget_role(widget, role)
                    live_widgets.append((widget_ref, role))
            except Exception:
                continue
        self._accent_widgets = live_widgets

    def apply_styles(self, root):
        try:
            from tkinter import ttk
            style = ttk.Style(root)
        except Exception:
            return

        if self._native_ttk_theme is None:
            self._native_ttk_theme = style.theme_use()
        if os.name == "nt":
            desired_theme = (
                "clam" if self.theme == "Dark" else self._native_ttk_theme
            )
            if desired_theme in style.theme_names() and style.theme_use() != desired_theme:
                style.theme_use(desired_theme)

        page = self.color("page")
        surface = self.color("surface")
        text = self.color("text")
        muted = self.color("muted")
        border = self.color("border")
        control = self.color("control")
        control_hover = self.color("control_hover")
        accent = self.color("accent")
        on_accent = self.color("on_accent")
        accent_text = self.color("accent_text")
        success = self.color("success")
        trough = success if self.progress_complete else control

        style.configure(
            "FileOrganiser.Horizontal.TProgressbar",
            background=success,
            lightcolor=success,
            darkcolor=success,
            troughcolor=trough,
            bordercolor=success if self.progress_complete else border,
        )
        for tree_style in ("FilePreview.Treeview", "FileActivity.Treeview"):
            style.configure(
                tree_style,
                background=surface,
                fieldbackground=surface,
                foreground=text,
                borderwidth=0,
                font=("Segoe UI", 10),
                rowheight=30,
            )
            style.map(
                tree_style,
                background=[("selected", accent)],
                foreground=[("selected", accent_text)],
            )
        for heading_style in ("FilePreview.Treeview.Heading", "FileActivity.Treeview.Heading"):
            style.configure(
                heading_style,
                background=control,
                foreground=text,
                font=("Segoe UI", 10, "bold"),
                padding=(12, 8),
                relief="flat",
            )
            style.map(heading_style, background=[("active", control_hover)])
        style.configure(
            "FileOrganiser.TCombobox",
            fieldbackground=surface,
            background=control,
            foreground=text,
            arrowcolor=text,
            bordercolor=surface,
            lightcolor=surface,
            darkcolor=surface,
            padding=(2, -1),
        )
        style.map(
            "FileOrganiser.TCombobox",
            fieldbackground=[("disabled", control), ("readonly", "focus", surface), ("readonly", surface)],
            foreground=[("disabled", muted), ("readonly", text)],
            selectbackground=[("readonly", accent)],
            selectforeground=[("readonly", accent_text)],
            arrowcolor=[("disabled", muted), ("focus", accent), ("readonly", text)],
            bordercolor=[("focus", accent), ("!focus", border)],
        )
        style.configure("TScrollbar", background=control, troughcolor=page, arrowcolor=muted)
        style.map("TScrollbar", background=[("active", control_hover)])
