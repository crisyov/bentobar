"""Windows per-user Run registry helper for automatic startup."""

from __future__ import annotations

from pathlib import Path
import sys
import winreg

_RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
_APP_KEY_NAME = "NusaMusicNotch"


def _startup_command(project_root: Path) -> str:
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"'
    vbs = project_root / "Iniciar_NusaMusic.vbs"
    if vbs.exists():
        return f'wscript.exe "{vbs.resolve()}"'
    pyw = project_root / ".venv" / "Scripts" / "pythonw.exe"
    exe = pyw if pyw.exists() else Path(sys.executable)
    return f'"{exe.resolve()}" -m src.main'


def is_autostart_enabled() -> bool:
    """Return True if NusaMusicNotch is registered in HKCU Run."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_REG_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, _APP_KEY_NAME)
            return bool(str(val).strip())
    except OSError:
        return False


def set_autostart_enabled(enabled: bool, project_root: Path) -> bool:
    """Enable or disable HKCU Run entry for the current user (no Admin required)."""
    try:
        key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_REG_PATH)
        with key:
            if enabled:
                winreg.SetValueEx(key, _APP_KEY_NAME, 0, winreg.REG_SZ, _startup_command(project_root))
            else:
                try:
                    winreg.DeleteValue(key, _APP_KEY_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False
