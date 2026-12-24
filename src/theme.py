"""Centralized Sakura Edition design tokens, contrast utilities, and live ThemeManager."""

from __future__ import annotations

from dataclasses import dataclass, replace
import os
from typing import Optional

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor, QFont

# ---- Spatial & Geometry Scales ----
SPACING = (4, 8, 12, 16, 20, 24, 32, 40)

RADII = {
    "btn_sm": 8,
    "control": 12,
    "card": 16,
    "panel": 20,
    "floating": 24,
}

# ---- Core Brand Palette ----
SAKURA_PINK = "#F69BCC"
SAKURA_LIGHT = "#FFC4DF"
SAKURA_PRESSED = "#E680B5"
MIDNIGHT_INDIGO = "#190537"
LAVENDER = "#9575AD"
LAVENDER_LIGHT = "#C9A9E3"
WARM_IVORY = "#FFF0DE"

# ---- Typography Chain ----
FONT_FAMILY_PRIMARY = "Segoe UI Variable Text"
FONT_FALLBACKS = (
    "Segoe UI Variable Text",
    "Segoe UI",
    "Yu Gothic UI",
    "Meiryo",
    "Noto Sans JP",
)
FONT_CSS_STACK = "'Segoe UI Variable Text', 'Segoe UI', 'Yu Gothic UI', 'Meiryo', sans-serif"


def make_font(
    point_size: float,
    weight: QFont.Weight = QFont.Weight.Normal,
    tabular: bool = False,
) -> QFont:
    """Create a QFont with Japanese fallback chain and optional tabular numerals."""
    font = QFont(FONT_FAMILY_PRIMARY)
    font.setFamilies(list(FONT_FALLBACKS))
    font.setPointSizeF(max(6.0, float(point_size)))
    font.setWeight(weight)
    if tabular:
        font.setStyleHint(QFont.StyleHint.SansSerif)
    return font


@dataclass(frozen=True)
class ThemeTokens:
    """Immutable color/style token set consumed by all BentoBar Sakura Edition widgets."""

    name: str
    is_dark: bool
    background: str
    surface: str
    surface_elevated: str
    surface_hover: str
    surface_pressed: str
    surface_selected: str
    border: str
    border_subtle: str
    accent: str
    accent_hover: str
    accent_pressed: str
    text_primary: str
    text_secondary: str
    text_muted: str
    text_on_accent: str
    success: str
    warning: str
    error: str
    information: str
    lavender: str
    lavender_light: str
    is_high_contrast: bool = False
    pulse_flower: str = SAKURA_PINK
    pulse_bars: str = MIDNIGHT_INDIGO
    pulse_pause: str = "#D2A4D7"


SAKURA_DARK = ThemeTokens(
    name="SakuraDark",
    is_dark=True,
    background="#100D19",
    surface="#191321",
    surface_elevated="#21162F",
    surface_hover="#32213F",
    surface_pressed="#40294F",
    surface_selected="#49345F",
    border="#45334F",
    border_subtle="#30233B",
    accent="#F69BCC",
    accent_hover="#FFC4DF",
    accent_pressed="#E680B5",
    text_primary="#FFF0DE",
    text_secondary="#C7B6D2",
    text_muted="#AA96B7",
    text_on_accent="#190537",
    success="#91D6B1",
    warning="#F4CC88",
    error="#FF929F",
    information="#AABCF5",
    lavender=LAVENDER,
    lavender_light=LAVENDER_LIGHT,
)

SAKURA_LIGHT = ThemeTokens(
    name="SakuraLight",
    is_dark=False,
    background="#FAF7FB",
    surface="#FFFFFF",
    surface_elevated="#F7EFF8",
    surface_hover="#F3E5F0",
    surface_pressed="#EBD8E9",
    surface_selected="#F6DCEB",
    border="#E6D9E8",
    border_subtle="#F0E7F1",
    accent="#A33270",
    accent_hover="#8C285D",
    accent_pressed="#75234E",
    text_primary="#190537",
    text_secondary="#584663",
    text_muted="#74617D",
    text_on_accent="#FFFFFF",
    success="#2D7A56",
    warning="#9E6A14",
    error="#B83249",
    information="#3B5B9D",
    lavender=LAVENDER,
    lavender_light="#D8C2EA",
)

# ---- WCAG 2.1 Contrast Utilities ----


def _relative_luminance(hex_color: str) -> float:
    c = QColor(hex_color)
    if not c.isValid():
        return 0.0

    def _chan(val: float) -> float:
        s = val / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    return 0.2126 * _chan(c.red()) + 0.7152 * _chan(c.green()) + 0.0722 * _chan(c.blue())


def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    """Compute WCAG 2.1 contrast ratio between two hex colors (1.0 to 21.0)."""
    l1 = _relative_luminance(fg_hex)
    l2 = _relative_luminance(bg_hex)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def qcolor_alpha(hex_color: str, alpha: float) -> QColor:
    """Return a QColor with alpha clamped in [0.0, 1.0]."""
    c = QColor(hex_color)
    c.setAlphaF(max(0.0, min(1.0, float(alpha))))
    return c


def rgba_css(hex_color: str, alpha: float) -> str:
    """Return a CSS rgba(...) string from a hex color and float alpha."""
    c = QColor(hex_color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {max(0.0, min(1.0, float(alpha))):.3f})"


# ---- Windows 11 System Preferences ----


def is_windows_dark_mode() -> bool:
    """Read Windows AppsUseLightTheme registry preference (defaults to True / dark)."""
    if os.name != "nt":
        return True
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return int(val) == 0
    except Exception:
        return True


def is_windows_transparency_enabled() -> bool:
    """Read Windows EnableTransparency registry preference (defaults to True)."""
    if os.name != "nt":
        return True
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            val, _ = winreg.QueryValueEx(key, "EnableTransparency")
            return int(val) != 0
    except Exception:
        return True


def is_windows_high_contrast() -> bool:
    """Query Win32 SPI_GETHIGHCONTRAST flag safely."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        class _HIGHCONTRASTW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("dwFlags", wintypes.DWORD),
                ("lpszDefaultScheme", wintypes.LPWSTR),
            ]

        hc = _HIGHCONTRASTW()
        hc.cbSize = ctypes.sizeof(hc)
        SPI_GETHIGHCONTRAST = 0x0042
        HCF_HIGHCONTRASTON = 0x00000001
        ok = ctypes.windll.user32.SystemParametersInfoW(
            SPI_GETHIGHCONTRAST, hc.cbSize, ctypes.byref(hc), 0
        )
        return bool(ok) and bool(hc.dwFlags & HCF_HIGHCONTRASTON)
    except Exception:
        return False


def is_windows_reduced_motion() -> bool:
    """Query Windows SPI_GETCLIENTAREAANIMATION (returns True when animations are disabled)."""
    if os.name != "nt":
        return False
    try:
        import ctypes

        SPI_GETCLIENTAREAANIMATION = 0x1042
        enabled = ctypes.c_int(1)
        ok = ctypes.windll.user32.SystemParametersInfoW(
            SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(enabled), 0
        )
        return bool(ok) and enabled.value == 0
    except Exception:
        return False


def _pick_accessible_on_accent(accent_hex: str) -> str:
    return MIDNIGHT_INDIGO if contrast_ratio(MIDNIGHT_INDIGO, accent_hex) >= 4.5 else "#FFFFFF"


def build_dialog_qss(t: ThemeTokens) -> str:
    """Shared Qt stylesheet for dialogs, settings pages, and popups."""
    from src.utils.resources import get_asset_path

    check_name = "check_dark.png" if t.is_dark else "check_light.png"
    check_path = get_asset_path("branding", check_name).as_posix()
    return f"""
        QDialog {{
            background-color: {t.background};
            color: {t.text_primary};
            font-family: {FONT_CSS_STACK};
        }}
        QLabel {{
            color: {t.text_secondary};
            font-size: 12px;
            background: transparent;
        }}
        QFrame#card {{
            background-color: {t.surface};
            border: 1px solid {t.border_subtle};
            border-radius: {RADII['card']}px;
        }}
        QLineEdit, QTextEdit {{
            background-color: {t.surface_elevated};
            color: {t.text_primary};
            border: 1px solid {t.border};
            border-radius: {RADII['btn_sm']}px;
            padding: 7px 10px;
            font-size: 12px;
            selection-background-color: {t.accent};
            selection-color: {t.text_on_accent};
        }}
        QLineEdit:focus, QTextEdit:focus {{
            border-color: {t.accent};
        }}
        QComboBox {{
            background-color: {t.surface_elevated};
            color: {t.text_primary};
            border: 1px solid {t.border};
            border-radius: {RADII['btn_sm']}px;
            padding: 6px 10px;
            font-size: 12px;
            min-height: 22px;
        }}
        QComboBox:hover {{
            border-color: {t.accent};
        }}
        QComboBox QAbstractItemView {{
            background-color: {t.surface_elevated};
            color: {t.text_primary};
            border: 1px solid {t.border};
            selection-background-color: {t.accent};
            selection-color: {t.text_on_accent};
        }}
        QPushButton {{
            background-color: {t.surface_elevated};
            color: {t.text_primary};
            border: 1px solid {t.border_subtle};
            border-radius: {RADII['btn_sm']}px;
            padding: 7px 14px;
            font-size: 12px;
            font-weight: 600;
        }}
        QPushButton:hover {{
            background-color: {t.surface_hover};
            border-color: {t.border};
        }}
        QPushButton:pressed {{
            background-color: {t.surface_pressed};
        }}
        QPushButton:disabled {{
            background-color: {t.surface};
            color: {t.text_muted};
            border-color: {t.border_subtle};
        }}
        QFrame#card QLabel {{
            border: none;
            background: transparent;
        }}
        QPushButton#primary {{
            background-color: {t.accent};
            color: {t.text_on_accent};
            border: none;
            font-weight: 700;
        }}
        QPushButton#primary:hover {{
            background-color: {t.accent_hover};
        }}
        QPushButton#primary:pressed {{
            background-color: {t.accent_pressed};
        }}
        QPushButton#danger {{
            background-color: {rgba_css(t.error, 0.22)};
            color: {t.error};
            border: 1px solid {rgba_css(t.error, 0.45)};
        }}
        QPushButton#danger:hover {{
            background-color: {rgba_css(t.error, 0.34)};
        }}
        QProgressBar {{
            background-color: {t.surface_elevated};
            border: 1px solid {t.border_subtle};
            border-radius: 7px;
        }}
        QProgressBar::chunk {{
            background-color: {t.accent};
            border-radius: 6px;
        }}
        QCheckBox {{
            color: {t.text_primary};
            spacing: 8px;
            font-size: 12.5px;
        }}
        QCheckBox::indicator {{
            width: 16px;
            height: 16px;
            border-radius: 5px;
            border: 1px solid {t.border};
            background: {t.surface_elevated};
        }}
        QCheckBox::indicator:checked {{
            background: {t.accent};
            border-color: {t.accent};
            image: url({check_path});
        }}
        QSlider::groove:horizontal {{
            height: 4px;
            background: {rgba_css(t.lavender, 0.35)};
            border-radius: 2px;
        }}
        QSlider::sub-page:horizontal {{
            background: {t.accent};
            border-radius: 2px;
        }}
        QSlider::handle:horizontal {{
            background: {t.accent};
            width: 14px;
            height: 14px;
            margin: -5px 0;
            border-radius: 7px;
        }}
        QScrollArea {{
            background: transparent;
            border: none;
        }}
        QScrollBar:vertical {{
            background: transparent;
            width: 6px;
            margin: 2px 0;
        }}
        QScrollBar::handle:vertical {{
            background: {rgba_css(t.lavender, 0.40)};
            border-radius: 3px;
            min-height: 24px;
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
            height: 0px;
        }}
    """


class ThemeManager(QObject):
    """Singleton managing active Sakura theme mode, accent override, opacity, and live updates."""

    theme_changed = Signal(object)  # emits ThemeTokens

    def __init__(self) -> None:
        super().__init__()
        self._mode = "SakuraDark"
        self._accent_override = ""
        self._opacity = 0.96
        self._corner_radius = 22
        self._transparency_enabled = True
        self._tokens = self._resolve_tokens()

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def opacity(self) -> float:
        return self._opacity if (self._transparency_enabled and is_windows_transparency_enabled()) else 1.0

    @property
    def corner_radius(self) -> int:
        return self._corner_radius

    @property
    def tokens(self) -> ThemeTokens:
        return self._tokens

    def _resolve_tokens(self) -> ThemeTokens:
        mode = self._mode
        if mode == "System":
            is_dark = is_windows_dark_mode()
        elif mode == "SakuraLight":
            is_dark = False
        else:
            is_dark = True

        base = SAKURA_DARK if is_dark else SAKURA_LIGHT
        hc = is_windows_high_contrast()

        accent = self._accent_override.strip()
        if accent and QColor(accent).isValid():
            # Ensure light-mode accent remains legible if user picks very light pink
            qc = QColor(accent)
            if not is_dark and contrast_ratio(accent, base.surface) < 3.0:
                qc = qc.darker(160)
                accent = qc.name().upper()
            on_acc = _pick_accessible_on_accent(accent)
            hov = qc.lighter(115).name().upper() if is_dark else qc.darker(115).name().upper()
            prs = qc.darker(115).name().upper()
            base = replace(
                base,
                accent=accent,
                accent_hover=hov,
                accent_pressed=prs,
                text_on_accent=on_acc,
            )

        if hc:
            base = replace(
                base,
                background="#000000" if is_dark else "#FFFFFF",
                surface="#000000" if is_dark else "#FFFFFF",
                border="#FFFFFF" if is_dark else "#000000",
                border_subtle="#FFFFFF" if is_dark else "#000000",
                text_primary="#FFFFFF" if is_dark else "#000000",
                is_high_contrast=True,
            )
        return base

    def configure(
        self,
        mode: Optional[str] = None,
        accent_override: Optional[str] = None,
        opacity: Optional[float] = None,
        corner_radius: Optional[int] = None,
        transparency_enabled: Optional[bool] = None,
        emit: bool = True,
    ) -> ThemeTokens:
        if mode is not None and mode in ("SakuraDark", "SakuraLight", "System"):
            self._mode = mode
        if accent_override is not None:
            self._accent_override = accent_override.strip()
        if opacity is not None:
            self._opacity = max(0.70, min(1.0, float(opacity)))
        if corner_radius is not None:
            self._corner_radius = max(12, min(28, int(corner_radius)))
        if transparency_enabled is not None:
            self._transparency_enabled = bool(transparency_enabled)

        self._tokens = self._resolve_tokens()
        if emit:
            self.theme_changed.emit(self._tokens)
        return self._tokens

    def refresh_system(self) -> None:
        """Re-evaluate tokens when Windows system preferences change."""
        new_tokens = self._resolve_tokens()
        if new_tokens != self._tokens:
            self._tokens = new_tokens
            self.theme_changed.emit(self._tokens)


_MANAGER: Optional[ThemeManager] = None


def get_theme_manager() -> ThemeManager:
    """Return the process-wide ThemeManager singleton."""
    global _MANAGER
    if _MANAGER is None:
        _MANAGER = ThemeManager()
    return _MANAGER
