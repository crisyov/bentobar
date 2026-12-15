"""Win32 helper to detect whether a web browser's top tab bar sits behind the notch."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
from typing import Optional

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

_GWL_EXSTYLE = -20
_WS_EX_TRANSPARENT = 0x00000020
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_TOPMOST = 0x00000008
_DWMWA_CLOAKED = 14
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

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


def is_browser_behind_notch_hwnd(notch_hwnd: int, own_pid: Optional[int] = None) -> bool:
    """Return True if the topmost visible desktop window behind the notch's top-center edge is a browser."""
    if not notch_hwnd or not _ensure_win32_apis():
        return False

    try:
        notch_rect = wintypes.RECT()
        if not _USER32.GetWindowRect(wintypes.HWND(notch_hwnd), ctypes.byref(notch_rect)):
            return False

        nx1, ny1, nx2, _ny2 = notch_rect.left, notch_rect.top, notch_rect.right, notch_rect.bottom
        if nx2 <= nx1:
            return False

        center_x = (nx1 + nx2) // 2
        top_y = ny1
        my_pid = own_pid if own_pid is not None else os.getpid()

        result = [False]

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

            # Covers the top-center tab-strip band where BentoBar sits
            if rect.left <= center_x <= rect.right and rect.top <= top_y + 24 and rect.bottom > top_y + 120:
                cls_buf = ctypes.create_unicode_buffer(64)
                _USER32.GetClassNameW(hwnd, cls_buf, 64)
                if cls_buf.value in ("Shell_TrayWnd", "Progman", "WorkerW"):
                    return True

                exe = _get_exe_name_for_pid(int(pid.value))
                result[0] = exe in BROWSER_EXES
                return False  # Stop on the first occluding normal window in Z-order

            return True

        cb = _WNDENUMPROC(_enum_cb)
        _USER32.EnumWindows(cb, 0)
        return bool(result[0])
    except Exception:
        return False
