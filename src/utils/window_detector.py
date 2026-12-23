"""Win32 + UIA watcher to detect when a window's actual tabs overlap the notch."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import tempfile
import threading
import time
from typing import Optional

from PySide6.QtCore import QObject, Signal

from src.utils.uia_com import COMTYPES_AVAILABLE, init_thread_uia, uninit_thread_uia

BROWSER_EXES: frozenset[str] = frozenset(
    {
        "msedge.exe",
        "chrome.exe",
        "brave.exe",
        "firefox.exe",
        "opera.exe",
        "opera_gx.exe",
        "vivaldi.exe",
        "arc.exe",
        "zen.exe",
        "waterfox.exe",
        "floorp.exe",
    }
)

TABBED_APP_EXES: frozenset[str] = BROWSER_EXES | frozenset(
    {
        "explorer.exe",
        "windowsterminal.exe",
        "notepad.exe",
    }
)

_GWL_EXSTYLE = -20
_WS_EX_TRANSPARENT = 0x00000020
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_TOPMOST = 0x00000008
_DWMWA_CLOAKED = 14
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

_UIA_CONTROL_TYPE_PROP_ID = 30003
_UIA_TAB_CONTROL_TYPE_ID = 50018
_UIA_TAB_ITEM_CONTROL_TYPE_ID = 50019
_TREE_SCOPE_SUBTREE = 4

_WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

_INITIALIZED = False
_USER32 = None
_KERNEL32 = None
_DWMAPI = None


def _ensure_win32_apis() -> bool:
    global _INITIALIZED, _USER32, _KERNEL32, _DWMAPI
    if _INITIALIZED:
        return _USER32 is not None and _KERNEL32 is not None

    _INITIALIZED = True
    if os.name != "nt":
        return False

    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        dwmapi = ctypes.windll.dwmapi

        user32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]
        user32.EnumWindows.restype = wintypes.BOOL

        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsWindowVisible.restype = wintypes.BOOL

        user32.IsIconic.argtypes = [wintypes.HWND]
        user32.IsIconic.restype = wintypes.BOOL

        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.GetWindowRect.restype = wintypes.BOOL

        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongW.restype = ctypes.c_long

        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD

        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetClassNameW.restype = ctypes.c_int

        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE

        kernel32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ]
        kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL

        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        dwmapi.DwmGetWindowAttribute.argtypes = [
            wintypes.HWND,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long

        _USER32 = user32
        _KERNEL32 = kernel32
        _DWMAPI = dwmapi
        return True
    except Exception:
        _USER32 = None
        _KERNEL32 = None
        _DWMAPI = None
        return False


def _is_cloaked(hwnd: int) -> bool:
    if _DWMAPI is None:
        return False
    cloaked = wintypes.DWORD(0)
    hr = _DWMAPI.DwmGetWindowAttribute(
        wintypes.HWND(hwnd),
        _DWMWA_CLOAKED,
        ctypes.byref(cloaked),
        ctypes.sizeof(cloaked),
    )
    return hr == 0 and cloaked.value != 0


def _get_exe_name_for_pid(pid: int) -> str:
    if pid <= 0 or _KERNEL32 is None:
        return ""
    handle = _KERNEL32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, wintypes.DWORD(pid))
    if not handle:
        return ""
    try:
        buf_len = wintypes.DWORD(512)
        buf = ctypes.create_unicode_buffer(buf_len.value)
        if _KERNEL32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(buf_len)):
            return os.path.basename(buf.value).lower()
        return ""
    finally:
        _KERNEL32.CloseHandle(handle)


def has_tab_overlapping_band(
    tab_rects: list[tuple[int, int, int, int]],
    band_left: int,
    band_right: int,
    band_top: int,
    band_bottom: int,
) -> bool:
    """Return True if any tab rectangle physically overlaps the collapsed notch footprint."""
    for l, t, r, b in tab_rects:
        if r <= l or b <= t:
            continue
        if t <= band_bottom and b >= band_top and r > band_left and l < band_right:
            return True
    return False


def find_topmost_tabbed_window_behind_notch(
    notch_hwnd: int, own_pid: Optional[int] = None
) -> tuple[int, str, tuple[int, int, int, int]]:
    """Find the topmost tabbed desktop window behind the notch's top-center edge."""
    if not notch_hwnd or not _ensure_win32_apis():
        return 0, "", (0, 0, 0, 0)

    try:
        notch_rect = wintypes.RECT()
        if not _USER32.GetWindowRect(wintypes.HWND(notch_hwnd), ctypes.byref(notch_rect)):
            return 0, "", (0, 0, 0, 0)

        nbox = (notch_rect.left, notch_rect.top, notch_rect.right, notch_rect.bottom)
        nx1, ny1, nx2, _ny2 = nbox
        if nx2 <= nx1:
            return 0, "", nbox

        center_x = (nx1 + nx2) // 2
        top_y = ny1
        my_pid = own_pid if own_pid is not None else os.getpid()

        found: list[tuple[int, str]] = [(0, "")]

        def _enum_cb(hwnd: int, _lparam: int) -> bool:
            if int(hwnd) == int(notch_hwnd):
                return True
            if not _USER32.IsWindowVisible(hwnd) or _USER32.IsIconic(hwnd):
                return True
            if _is_cloaked(hwnd):
                return True

            ex_style = _USER32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
            if ex_style & (_WS_EX_TOOLWINDOW | _WS_EX_TRANSPARENT | _WS_EX_TOPMOST):
                return True

            pid = wintypes.DWORD(0)
            _USER32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == 0 or pid.value == my_pid:
                return True

            rect = wintypes.RECT()
            if not _USER32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return True

            w = rect.right - rect.left
            h = rect.bottom - rect.top
            if w < 300 or h < 150:
                return True

            if rect.left <= center_x <= rect.right and rect.top <= top_y + 24 and rect.bottom > top_y + 120:
                cls_buf = ctypes.create_unicode_buffer(64)
                _USER32.GetClassNameW(hwnd, cls_buf, 64)
                if cls_buf.value in ("Shell_TrayWnd", "Progman", "WorkerW"):
                    return True

                exe = _get_exe_name_for_pid(int(pid.value))
                if exe in TABBED_APP_EXES:
                    found[0] = (int(hwnd), exe)
                return False

            return True

        cb = _WNDENUMPROC(_enum_cb)
        _USER32.EnumWindows(cb, 0)
        return found[0][0], found[0][1], nbox
    except Exception:
        return 0, "", (0, 0, 0, 0)


def is_browser_behind_notch_hwnd(notch_hwnd: int, own_pid: Optional[int] = None) -> bool:
    """Return True if the topmost visible desktop window behind the notch is a tabbed browser/app."""
    hwnd, _exe, _box = find_topmost_tabbed_window_behind_notch(notch_hwnd, own_pid=own_pid)
    return hwnd != 0


def is_fullscreen_app_active(
    monitor_rect: tuple[int, int, int, int], own_hwnd: int = 0
) -> bool:
    """Return True if a fullscreen game/video/presentation covers the given monitor (no hooks)."""
    if not _ensure_win32_apis():
        return False
    try:
        # 1. Documented Windows shell notification state (QUNS_BUSY=2, D3D_FULL_SCREEN=3, PRESENTATION=4)
        state = ctypes.c_int(0)
        hr = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
        if hr == 0 and state.value in (2, 3, 4):
            return True

        # 2. Foreground window physically matching monitor bounds (e.g., borderless fullscreen video/browser)
        fg = _USER32.GetForegroundWindow()
        if not fg or int(fg) == int(own_hwnd):
            return False
        cls_buf = ctypes.create_unicode_buffer(64)
        _USER32.GetClassNameW(fg, cls_buf, 64)
        if cls_buf.value in ("Shell_TrayWnd", "Progman", "WorkerW", "SecondaryTrayWnd"):
            return False

        rect = wintypes.RECT()
        if not _USER32.GetWindowRect(fg, ctypes.byref(rect)):
            return False
        ml, mt, mr, mb = monitor_rect
        tol = 4
        return (
            rect.left <= ml + tol
            and rect.top <= mt + tol
            and rect.right >= mr - tol
            and rect.bottom >= mb - tol
        )
    except Exception:
        return False


class TabOverlapWatcher(QObject):
    """Background UIA watcher checking whether an actual tab sits behind the collapsed notch."""

    overlap_changed = Signal(bool)

    def __init__(self, enabled: bool = True, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._enabled = bool(enabled)
        self._notch_hwnd = 0
        self._collapsed_width_phys = 220
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._last_overlap = False

        self._uia_mod = None
        self._uia = None
        self._cond_tab = None
        self._cond_tabitem = None
        self._tab_ctl_cache: dict[int, tuple[object | None, float]] = {}

    def start(self) -> None:
        if self._running or os.name != "nt" or not COMTYPES_AVAILABLE:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="TabOverlapWatcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)

    @property
    def current_overlap(self) -> bool:
        with self._lock:
            return self._last_overlap

    def set_enabled(self, enabled: bool) -> None:
        emit_false = False
        with self._lock:
            self._enabled = bool(enabled)
            if not self._enabled and self._last_overlap:
                self._last_overlap = False
                emit_false = True
        if emit_false:
            self.overlap_changed.emit(False)

    def set_notch_params(self, notch_hwnd: int, collapsed_width_phys: int) -> None:
        with self._lock:
            self._notch_hwnd = int(notch_hwnd or 0)
            self._collapsed_width_phys = max(140, int(collapsed_width_phys))

    def _log_error_once(self, msg: str) -> None:
        if getattr(self, "_logged_err", False):
            return
        self._logged_err = True
        try:
            appdata = os.environ.get("APPDATA")
            log_dir = (Path(appdata) / "BentoBar") if appdata else Path(tempfile.gettempdir())
            log_dir.mkdir(parents=True, exist_ok=True)
            log_file = log_dir / "tab_watcher.log"
            log_file.write_text(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n", encoding="utf-8")
        except Exception:
            pass

    def _init_com_uia(self) -> bool:
        if not COMTYPES_AVAILABLE:
            self._log_error_once("COMTYPES_AVAILABLE=False")
            return False
        uia_mod, uia, err = init_thread_uia()
        if uia_mod is None or uia is None:
            self._uia = None
            if err:
                self._log_error_once(f"init_thread_uia failed: {err}")
            return False
        try:
            self._uia_mod = uia_mod
            self._uia = uia
            self._cond_tab = self._uia.CreatePropertyCondition(
                _UIA_CONTROL_TYPE_PROP_ID, _UIA_TAB_CONTROL_TYPE_ID
            )
            self._cond_tabitem = self._uia.CreatePropertyCondition(
                _UIA_CONTROL_TYPE_PROP_ID, _UIA_TAB_ITEM_CONTROL_TYPE_ID
            )
            return True
        except Exception as exc:
            self._uia = None
            self._log_error_once(f"CreatePropertyCondition failed: {type(exc).__name__}: {exc}")
            return False

    def _get_tab_strip_element(self, hwnd: int, top_y: int):
        now = time.monotonic()
        cached = self._tab_ctl_cache.get(hwnd)
        if cached is not None:
            el, ts = cached
            if el is not None:
                return el
            if (now - ts) < 2.0:
                return None

        if len(self._tab_ctl_cache) >= 16:
            oldest_key = min(self._tab_ctl_cache.keys(), key=lambda k: self._tab_ctl_cache[k][1])
            self._tab_ctl_cache.pop(oldest_key, None)

        try:
            win_el = self._uia.ElementFromHandle(hwnd)
            if not win_el:
                self._tab_ctl_cache[hwnd] = (None, now)
                return None
            tabs = win_el.FindAll(_TREE_SCOPE_SUBTREE, self._cond_tab)
            best_ctl = None
            best_score = None
            if tabs:
                for i in range(tabs.Length):
                    cand = tabs.GetElement(i)
                    try:
                        br = cand.CurrentBoundingRectangle
                    except Exception:
                        continue
                    if br.right > br.left and br.bottom > top_y and br.top <= top_y + 60:
                        score = (int(br.top), -(int(br.right) - int(br.left)))
                        if best_score is None or score < best_score:
                            best_score = score
                            best_ctl = cand
                if best_ctl is None and tabs.Length > 0:
                    best_ctl = tabs.GetElement(0)
            self._tab_ctl_cache[hwnd] = (best_ctl, now)
            return best_ctl
        except Exception:
            self._tab_ctl_cache[hwnd] = (None, now)
            return None

    def _query_top_tab_rects(self, target_hwnd: int, top_y: int) -> list[tuple[int, int, int, int]]:
        rects: list[tuple[int, int, int, int]] = []
        for attempt in range(2):
            tab_ctl = self._get_tab_strip_element(target_hwnd, top_y)
            if tab_ctl is None:
                return rects
            try:
                arr = tab_ctl.FindAll(_TREE_SCOPE_SUBTREE, self._cond_tabitem)
                if not arr or arr.Length == 0:
                    self._tab_ctl_cache.pop(target_hwnd, None)
                    if attempt == 0:
                        continue
                    return rects
                for i in range(arr.Length):
                    item = arr.GetElement(i)
                    br = item.CurrentBoundingRectangle
                    if br.right > br.left and br.bottom > br.top and br.top <= top_y + 60:
                        rects.append((int(br.left), int(br.top), int(br.right), int(br.bottom)))
                return rects
            except Exception:
                self._tab_ctl_cache.pop(target_hwnd, None)
                if attempt == 0:
                    continue
        return rects

    def _loop(self) -> None:
        inited = False
        for _ in range(5):
            if not self._running:
                return
            if self._init_com_uia():
                inited = True
                break
            time.sleep(1.0)
        if not inited:
            return
        try:
            while self._running:
                try:
                    with self._lock:
                        enabled = self._enabled
                        notch_hwnd = self._notch_hwnd
                        collapsed_w = self._collapsed_width_phys

                    if not enabled or notch_hwnd == 0:
                        overlap = False
                    else:
                        target_hwnd, _exe, nbox = find_topmost_tabbed_window_behind_notch(notch_hwnd)
                        if target_hwnd == 0:
                            overlap = False
                        else:
                            nx1, ny1, nx2, _ny2 = nbox
                            center_x = (nx1 + nx2) // 2
                            half_w = max(90, collapsed_w // 2)
                            band_left = center_x - half_w - 6
                            band_right = center_x + half_w + 6
                            band_top = ny1 - 12
                            band_bottom = ny1 + 48
                            tab_rects = self._query_top_tab_rects(target_hwnd, ny1)
                            overlap = has_tab_overlapping_band(
                                tab_rects, band_left, band_right, band_top, band_bottom
                            )

                    changed = False
                    with self._lock:
                        if overlap != self._last_overlap:
                            self._last_overlap = overlap
                            changed = True
                    if changed:
                        self.overlap_changed.emit(overlap)
                except Exception as exc:
                    self._log_error_once(f"scan loop error: {type(exc).__name__}: {exc}")

                time.sleep(0.45)
        finally:
            self._uia = None
            uninit_thread_uia()
