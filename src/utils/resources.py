"""Resource loading, cached branding assets, and Windows 11 DWM visual helpers."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import sys
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap

_ICON_CACHE: Optional[QIcon] = None
_PIXMAP_CACHE: dict[tuple[str, int, int], QPixmap] = {}


def get_resource_root() -> Path:
    """Return the base path for bundled assets in source or PyInstaller frozen builds."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent.parent


def get_asset_path(*parts: str) -> Path:
    """Resolve a path inside the repository or frozen bundle's assets directory."""
    return get_resource_root() / "assets" / Path(*parts)


def get_app_icon() -> QIcon:
    """Return the cached official BentoBar Sakura Edition application icon."""
    global _ICON_CACHE
    if _ICON_CACHE is not None and not _ICON_CACHE.isNull():
        return _ICON_CACHE

    candidates = [
        get_asset_path("branding", "BentoBar.ico"),
        get_asset_path("icon.ico"),
        get_asset_path("branding", "Icon.png"),
    ]
    for path in candidates:
        if path.exists():
            icon = QIcon(str(path))
            if not icon.isNull():
                _ICON_CACHE = icon
                return icon
    return QIcon()


def get_brand_pixmap(filename: str, max_w: int = 0, max_h: int = 0) -> QPixmap:
    """Load and cache a branding pixmap, optionally scaled smoothly preserving aspect ratio."""
    key = (filename, int(max_w), int(max_h))
    cached = _PIXMAP_CACHE.get(key)
    if cached is not None:
        return cached

    path = get_asset_path("branding", filename)
    pm = QPixmap(str(path)) if path.exists() else QPixmap()
    if not pm.isNull() and (max_w > 0 or max_h > 0):
        tw = max_w if max_w > 0 else pm.width()
        th = max_h if max_h > 0 else pm.height()
        pm = pm.scaled(
            tw,
            th,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

    if len(_PIXMAP_CACHE) > 32:
        _PIXMAP_CACHE.clear()
    _PIXMAP_CACHE[key] = pm
    return pm


def verify_branding_assets() -> dict[str, bool]:
    """Return existence status for all required Sakura Edition branding assets."""
    names = ("Icon.png", "Logo.png", "Logo_dark.png", "Banner.png", "BentoBar.ico")
    return {name: get_asset_path("branding", name).exists() for name in names}


def apply_win11_window_style(hwnd: int, dark: bool = True, mica: bool = False) -> None:
    """Apply documented Windows 11 DWM attributes (dark frame, rounded corners, optional Mica)."""
    if os.name != "nt" or not hwnd:
        return
    try:
        dwmapi = ctypes.windll.dwmapi
        hwnd_w = wintypes.HWND(int(hwnd))

        # DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        dark_val = ctypes.c_int(1 if dark else 0)
        dwmapi.DwmSetWindowAttribute(hwnd_w, 20, ctypes.byref(dark_val), ctypes.sizeof(dark_val))

        # DWMWA_WINDOW_CORNER_PREFERENCE = 33 (DWMWCP_ROUND = 2)
        corner_val = ctypes.c_int(2)
        dwmapi.DwmSetWindowAttribute(hwnd_w, 33, ctypes.byref(corner_val), ctypes.sizeof(corner_val))

        if mica:
            # DWMWA_SYSTEMBACKDROP_TYPE = 38 (DWMSBT_MAINWINDOW = 2, Mica)
            backdrop_val = ctypes.c_int(2)
            dwmapi.DwmSetWindowAttribute(
                hwnd_w, 38, ctypes.byref(backdrop_val), ctypes.sizeof(backdrop_val)
            )
    except Exception:
        pass
