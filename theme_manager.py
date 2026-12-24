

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


class ThemeManager:
    """Temporary light palette. The full theme system replaces this later."""

    def color(self, role):
        if role == "accent":
            return "#2563EB"
        if role == "accent_hover":
            return "#1D4ED8"
        if role == "accent_soft":
            return "#E5ECFD"
        return LIGHT_COLORS[role]
