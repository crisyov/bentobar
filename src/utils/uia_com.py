"""Thread-safe shared UI Automation COM initialization helper."""

from __future__ import annotations

from pathlib import Path
import tempfile
import threading

try:
    import comtypes
    import comtypes.client

    COMTYPES_AVAILABLE = True
except Exception:
    comtypes = None  # type: ignore[assignment]
    COMTYPES_AVAILABLE = False

_UIA_MOD_LOCK = threading.Lock()
_UIA_MOD = None
_UIA_CLSID = "{ff48dba4-60ef-4201-aa87-54103eef594e}"


def init_thread_uia() -> tuple[object | None, object | None, str]:
    """Initialize COM + IUIAutomation on the caller thread without GetModule races."""
    if not COMTYPES_AVAILABLE:
        return None, None, "comtypes not installed"

    try:
        comtypes.CoInitialize()
    except Exception:
        pass

    global _UIA_MOD
    try:
        with _UIA_MOD_LOCK:
            if _UIA_MOD is None:
                gen_dir = Path(tempfile.gettempdir()) / "nusa_comtypes_gen"
                gen_dir.mkdir(parents=True, exist_ok=True)
                comtypes.client.gen_dir = str(gen_dir)
                _UIA_MOD = comtypes.client.GetModule("UIAutomationCore.dll")
        uia_mod = _UIA_MOD
        uia = comtypes.client.CreateObject(_UIA_CLSID, interface=uia_mod.IUIAutomation)
        return uia_mod, uia, ""
    except Exception as exc:
        return None, None, f"{type(exc).__name__}: {exc}"


def uninit_thread_uia() -> None:
    """Safely uninitialize COM on the current thread."""
    if not COMTYPES_AVAILABLE:
        return
    try:
        comtypes.CoUninitialize()
    except Exception:
        pass
