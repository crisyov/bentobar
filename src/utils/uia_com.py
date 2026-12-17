"""Thread-safe shared UI Automation COM initialization helper."""

from __future__ import annotations

import importlib
from pathlib import Path
import shutil
import sys
import tempfile
import threading

try:
    import comtypes
    import comtypes.client
    import comtypes.gen

    COMTYPES_AVAILABLE = True
except Exception:
    comtypes = None  # type: ignore[assignment]
    COMTYPES_AVAILABLE = False

_UIA_MOD_LOCK = threading.Lock()
_UIA_MOD = None
_UIA_CLSID = "{ff48dba4-60ef-4201-aa87-54103eef594e}"


def _purge_uia_comtypes_modules() -> None:
    for mod_name in list(sys.modules.keys()):
        if mod_name.startswith("comtypes.gen.UIAutomation") or mod_name.startswith(
            "comtypes.gen._944DE083_"
        ):
            sys.modules.pop(mod_name, None)
    importlib.invalidate_caches()


def _load_uia_module():
    global _UIA_MOD
    if _UIA_MOD is not None:
        return _UIA_MOD

    # First try existing/bundled comtypes.gen (already bundled inside frozen EXE).
    try:
        _UIA_MOD = comtypes.client.GetModule("UIAutomationCore.dll")
        return _UIA_MOD
    except Exception:
        pass

    # Fallback: regenerate cleanly inside a dedicated writable temp folder.
    gen_dir = Path(tempfile.gettempdir()) / "nusa_comtypes_gen_v2"
    for attempt in range(2):
        try:
            if attempt == 1:
                shutil.rmtree(gen_dir, ignore_errors=True)
            gen_dir.mkdir(parents=True, exist_ok=True)
            _purge_uia_comtypes_modules()
            comtypes.client.gen_dir = str(gen_dir)
            comtypes.gen.__path__ = [str(gen_dir)]
            _UIA_MOD = comtypes.client.GetModule("UIAutomationCore.dll")
            return _UIA_MOD
        except Exception:
            if attempt == 1:
                raise
    return None


def init_thread_uia() -> tuple[object | None, object | None, str]:
    """Initialize COM + IUIAutomation on the caller thread without GetModule races."""
    if not COMTYPES_AVAILABLE:
        return None, None, "comtypes not installed"

    try:
        comtypes.CoInitialize()
    except Exception:
        pass

    try:
        with _UIA_MOD_LOCK:
            uia_mod = _load_uia_module()
        if uia_mod is None:
            return None, None, "UIAutomationCore module load returned None"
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
