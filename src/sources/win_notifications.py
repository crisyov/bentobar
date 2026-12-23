"""Windows 11 notification capture (wpndatabase.db + UIA Teams capture) & toast dismissal."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import threading
import time
from typing import Callable, Optional
import winreg
import xml.etree.ElementTree as ET

from PySide6.QtCore import QObject, Signal

from src.models import NotificationItem
from src.utils.uia_com import COMTYPES_AVAILABLE, init_thread_uia, uninit_thread_uia

_EPOCH_DIFF_100NS = 116444736000000000
_NOTIF_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Notifications\Settings"
_NOTIF_GLOBAL_VAL = "NOC_GLOBAL_SETTING_TOASTS_ENABLED"

_TEAMS_CHROME_NOISE = {
    "microsoft teams",
    "teams",
    "cerrar",
    "close",
    "descartar",
    "dismiss",
    "responder",
    "reply",
    "enviar",
    "send",
    "más opciones",
    "mas opciones",
    "more options",
    "nueva notificación",
    "new notification",
    "type a reply",
    "escribe una respuesta",
    "...",
}

_APP_MAP: list[tuple[str, str, str]] = [
    ("msteams", "Microsoft Teams", "#7B83EB"),
    ("teams", "Microsoft Teams", "#7B83EB"),
    ("whatsapp", "WhatsApp", "#25D366"),
    ("outlook", "Outlook", "#2B88D8"),
    ("mail", "Correo", "#2B88D8"),
    ("lightshot", "Lightshot", "#A855F7"),
    ("slack", "Slack", "#E01E5A"),
    ("discord", "Discord", "#5865F2"),
    ("telegram", "Telegram", "#2AABEE"),
    ("spotify", "Spotify", "#1DB954"),
    ("chrome", "Chrome", "#4285F4"),
    ("microsoftedge", "Microsoft Edge", "#00A4EF"),
    ("msedge", "Microsoft Edge", "#00A4EF"),
    ("firefox", "Firefox", "#FF7139"),
    ("brave", "Brave", "#FB542B"),
    ("bentobar", "BentoBar", "#5CE1A6"),
    ("antigravity", "Antigravity", "#5CE1A6"),
    ("snipping", "Recortes", "#38BDF8"),
    ("screensketch", "Recortes", "#38BDF8"),
    ("securityhealth", "Seguridad de Windows", "#60A5FA"),
    ("autoplay", "Dispositivo USB", "#F4C259"),
    ("windows.systemtoast", "Windows", "#60A5FA"),
]

_GENERIC_AUMID_TOKENS = (
    "notifyicongeneratedaumid",
    "immersivecontrolpanel",
    "shellexperience",
    "windows.explorer",
    "microsoft.windows.explorer",
)
_HASH_SUFFIX_RE = re.compile(r"_[a-z0-9]{10,}$", re.IGNORECASE)
_GUID_RE = re.compile(r"^\{?[0-9a-f]{8}-[0-9a-f]{4}-", re.IGNORECASE)


def friendly_app_info(primary_id: str, title: str = "") -> tuple[str, str]:
    """Map an AUMID/PrimaryId (and optional toast title) to (friendly_name, hex_accent_color)."""
    low = (primary_id or "").lower().strip()
    for needle, name, color in _APP_MAP:
        if needle in low:
            return name, color

    is_generic = (
        not low
        or any(tok in low for tok in _GENERIC_AUMID_TOKENS)
        or bool(_GUID_RE.match(low))
    )
    if is_generic:
        t_clean = (title or "").strip()
        t_low = t_clean.lower()
        for needle, name, color in _APP_MAP:
            if needle in t_low:
                return name, color
        if t_clean and len(t_clean) <= 26 and len(t_clean.split()) <= 3:
            return t_clean, "#60A5FA"
        return "Windows", "#60A5FA"

    cleaned = (primary_id or "").strip()
    if "!" in cleaned:
        tail = cleaned.split("!", 1)[1].strip()
        head = cleaned.split("!", 1)[0].strip()
        cleaned = head if (not tail or tail.lower() in ("app", "default")) else tail
    cleaned = _HASH_SUFFIX_RE.sub("", cleaned)
    if "\\" in cleaned or "/" in cleaned:
        cleaned = cleaned.replace("/", "\\").rsplit("\\", 1)[-1]
    if "." in cleaned:
        parts = [
            p
            for p in cleaned.split(".")
            if p and p.lower() not in ("app", "electron", "com", "org", "net", "exe", "desktop", "client")
        ]
        if len(parts) > 1 and (parts[0].isdigit() or len(parts[0]) >= 8):
            parts = parts[1:]
        if parts:
            cleaned = parts[-1]
    cleaned = _HASH_SUFFIX_RE.sub("", cleaned).replace("_", " ").strip()[:24]
    if not cleaned:
        return "Windows", "#60A5FA"
    return (cleaned.capitalize() if cleaned.islower() else cleaned), "#5CE1A6"


def filetime_to_local_str(filetime_val: int | float | None, clock_24h: bool = False) -> str:
    """Convert Windows FILETIME (100ns ticks since 1601-01-01 UTC) to local clock string."""
    if not filetime_val:
        return current_clock_str(clock_24h)
    try:
        unix_sec = (int(filetime_val) - _EPOCH_DIFF_100NS) / 10_000_000.0
        dt = datetime.fromtimestamp(unix_sec, tz=timezone.utc).astimezone()
        if clock_24h:
            return dt.strftime("%H:%M")
        hour = dt.hour % 12 or 12
        ampm = "AM" if dt.hour < 12 else "PM"
        return f"{hour}:{dt.minute:02d} {ampm}"
    except Exception:
        return current_clock_str(clock_24h)


def current_clock_str(clock_24h: bool = False) -> str:
    dt = datetime.now()
    if clock_24h:
        return dt.strftime("%H:%M")
    hour = dt.hour % 12 or 12
    ampm = "AM" if dt.hour < 12 else "PM"
    return f"{hour}:{dt.minute:02d} {ampm}"


def parse_toast_xml(payload: str | bytes) -> tuple[str, str, str]:
    """Extract (title, body, image_path) from a Windows Toast XML payload."""
    if isinstance(payload, bytes):
        xml_str = payload.decode("utf-8", errors="replace")
    else:
        xml_str = str(payload or "")

    xml_str = xml_str.strip()
    if not xml_str:
        return "", "", ""

    try:
        root = ET.fromstring(xml_str)
    except Exception:
        return "", "", ""

    texts: list[str] = []
    image_path = ""
    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        if tag == "text":
            txt = "".join(elem.itertext()).strip()
            if txt:
                texts.append(txt)
        elif tag == "image" and not image_path:
            src = (elem.attrib.get("src") or "").strip()
            if src.startswith("file:///"):
                src = src[8:].replace("/", "\\")
            if src and os.path.exists(src):
                image_path = src

    title = texts[0] if texts else ""
    body = "\n".join(texts[1:3]) if len(texts) > 1 else ""
    return title, body, image_path


def extract_teams_notification_texts(raw_texts: list[str]) -> tuple[str, str]:
    """Clean and extract (title, body) from New Microsoft Teams toast UIA text nodes."""
    cleaned: list[str] = []
    for raw in raw_texts:
        txt = (raw or "").strip()
        if not txt:
            continue
        low = txt.lower()
        if low in _TEAMS_CHROME_NOISE:
            continue
        if len(txt) <= 1 and not txt.isalnum():
            continue
        if cleaned and cleaned[-1] == txt:
            continue
        cleaned.append(txt)

    if not cleaned:
        return "", ""
    title = cleaned[0]
    body = "\n".join(cleaned[1:3])
    return title, body


def open_windows_dnd_settings() -> None:
    """Open Windows 11 Notification / Do Not Disturb settings page."""
    try:
        os.startfile("ms-settings:notifications")
    except Exception:
        pass


def _restore_global_toasts_if_zero() -> None:
    """Restore NOC_GLOBAL_SETTING_TOASTS_ENABLED to 1 if a prior build left it at 0."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _NOTIF_REG_PATH, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
            val, _ = winreg.QueryValueEx(key, _NOTIF_GLOBAL_VAL)
            if int(val) == 0:
                winreg.SetValueEx(key, _NOTIF_GLOBAL_VAL, 0, winreg.REG_DWORD, 1)
    except OSError:
        pass


class _UiaNotificationHandler:
    """Watches top-level UIA windows to capture New Teams popups and dismiss Windows toasts."""

    _WIN_TOAST_TITLES = {"new notification", "nueva notificación", "notificación nueva", "notification"}
    _SHELL_PROCS = {"shellexperiencehost.exe", "shellhost.exe"}
    _TEAMS_PROCS = {"ms-teams.exe", "teams.exe"}
    _DISMISS_WORDS = ("dismiss", "descartar", "cerrar", "close")

    def __init__(
        self,
        on_teams_popup: Optional[Callable[[str, str], None]] = None,
        on_before_dismiss_win_toast: Optional[Callable[[], None]] = None,
    ) -> None:
        self._on_teams_popup = on_teams_popup
        self._on_before_dismiss_win_toast = on_before_dismiss_win_toast

        self._user32 = ctypes.windll.user32
        self._kernel32 = ctypes.windll.kernel32
        self._setup_win32_signatures()

        self._uia_mod = None
        self._uia = None
        self._true_cond = None
        self._txt_cond = None
        self._btn_cond = None

        self._recent_teams: dict[tuple[str, str], float] = {}
        self._handled_hwnds: dict[int, float] = {}

    def _setup_win32_signatures(self) -> None:
        self._kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self._kernel32.OpenProcess.restype = wintypes.HANDLE
        self._kernel32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
        ]
        self._kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        self._kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        self._kernel32.CloseHandle.restype = wintypes.BOOL

        self._user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        self._user32.ShowWindow.restype = wintypes.BOOL
        self._user32.SetWindowPos.argtypes = [
            wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.c_int, wintypes.UINT,
        ]
        self._user32.SetWindowPos.restype = wintypes.BOOL
        self._user32.GetForegroundWindow.argtypes = []
        self._user32.GetForegroundWindow.restype = wintypes.HWND
        self._user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        self._user32.SetForegroundWindow.restype = wintypes.BOOL

    def init_com_uia(self) -> bool:
        """Initialize COM + IUIAutomation on the current worker thread."""
        if not COMTYPES_AVAILABLE:
            return False
        uia_mod, uia, _err = init_thread_uia()
        if uia_mod is None or uia is None:
            self._uia = None
            return False
        try:
            self._uia_mod = uia_mod
            self._uia = uia
            self._true_cond = self._uia.CreateTrueCondition()
            self._txt_cond = self._uia.CreatePropertyCondition(
                self._uia_mod.UIA_ControlTypePropertyId,
                self._uia_mod.UIA_TextControlTypeId,
            )
            self._btn_cond = self._uia.CreatePropertyCondition(
                self._uia_mod.UIA_ControlTypePropertyId,
                self._uia_mod.UIA_ButtonControlTypeId,
            )
            return True
        except Exception:
            self._uia = None
            return False

    def uninit_com(self) -> None:
        self._uia = None
        uninit_thread_uia()

    def _get_process_name_by_pid(self, pid: int) -> str:
        if not pid:
            return ""
        handle = self._kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(512)
            size = wintypes.DWORD(512)
            if self._kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return Path(buf.value).name.lower()
        finally:
            self._kernel32.CloseHandle(handle)
        return ""

    def _hide_hwnd(self, hwnd: int) -> None:
        if not hwnd:
            return
        try:
            # SWP_HIDEWINDOW | SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE
            self._user32.SetWindowPos(
                hwnd, 0, 0, 0, 0, 0, 0x0080 | 0x0002 | 0x0001 | 0x0004 | 0x0010
            )
        except Exception:
            pass

    def _dismiss_without_focus_steal(self, elem, hwnd: int) -> bool:
        """Invoke Dismiss/Close and hide toast without stealing keyboard focus."""
        prev_fg = 0
        try:
            prev_fg = int(self._user32.GetForegroundWindow() or 0)
        except Exception:
            prev_fg = 0

        invoked = self._invoke_dismiss_button(elem)
        self._hide_hwnd(hwnd)

        if prev_fg:
            try:
                cur_fg = int(self._user32.GetForegroundWindow() or 0)
                if cur_fg != prev_fg:
                    self._user32.SetForegroundWindow(prev_fg)
            except Exception:
                pass
        return invoked

    def _invoke_dismiss_button(self, container_elem) -> bool:
        """Find Dismiss/Close button inside a toast UIA subtree and invoke it."""
        if self._uia_mod is None or self._btn_cond is None:
            return False
        try:
            btns = container_elem.FindAll(self._uia_mod.TreeScope_Descendants, self._btn_cond)
            if not btns or btns.Length == 0:
                return False
            for idx in range(btns.Length):
                btn = btns.GetElement(idx)
                aid = (btn.CurrentAutomationId or "").strip().lower()
                bname = (btn.CurrentName or "").strip().lower()
                is_dismiss = (
                    aid in ("dismissbutton", "closebutton", "close")
                    or any(w in bname for w in self._DISMISS_WORDS)
                )
                if not is_dismiss:
                    continue
                try:
                    pat_unk = btn.GetCurrentPattern(self._uia_mod.UIA_InvokePatternId)
                    if pat_unk:
                        pat = pat_unk.QueryInterface(self._uia_mod.IUIAutomationInvokePattern)
                        pat.Invoke()
                        return True
                except Exception:
                    continue
        except Exception:
            pass
        return False

    def scan_once(self, capture_enabled: bool, suppress_toasts: bool) -> int:
        """Scan desktop top-level UIA windows once for Windows toasts & Teams popups."""
        if self._uia is None or self._uia_mod is None:
            return 0

        now = time.monotonic()
        # Prune stale dedup entries
        self._recent_teams = {k: ts for k, ts in self._recent_teams.items() if now - ts < 16.0}
        self._handled_hwnds = {h: ts for h, ts in self._handled_hwnds.items() if now - ts < 8.0}

        acted = 0
        try:
            root = self._uia.GetRootElement()
            children = root.FindAll(self._uia_mod.TreeScope_Children, self._true_cond)
            if not children or children.Length == 0:
                return 0

            for idx in range(children.Length):
                elem = children.GetElement(idx)
                try:
                    if elem.CurrentIsOffscreen:
                        continue
                    rect = elem.CurrentBoundingRectangle
                    w = rect.right - rect.left
                    h = rect.bottom - rect.top
                    if not (160 <= w <= 580 and 45 <= h <= 440):
                        continue

                    name = (elem.CurrentName or "").strip()
                    name_low = name.lower()
                    cls = (elem.CurrentClassName or "").strip()
                    pid = int(elem.CurrentProcessId or 0)
                    hwnd = int(elem.CurrentNativeWindowHandle or 0)
                    proc_name = self._get_process_name_by_pid(pid)

                    # 1. Windows 11 native toast banner (WhatsApp, Antigravity, Edge, etc.)
                    is_win_toast = (
                        name_low in self._WIN_TOAST_TITLES
                        or (cls == "Windows.UI.Core.CoreWindow" and proc_name in self._SHELL_PROCS)
                    )
                    if is_win_toast:
                        if suppress_toasts:
                            if self._on_before_dismiss_win_toast:
                                self._on_before_dismiss_win_toast()
                            invoked = self._dismiss_without_focus_steal(elem, hwnd)
                            if invoked or hwnd:
                                acted += 1
                        continue

                    # 2. New Microsoft Teams built-in popup window
                    is_teams_win = (
                        proc_name in self._TEAMS_PROCS
                        or (proc_name == "msedgewebview2.exe" and "teams" in name_low)
                    )
                    if is_teams_win and capture_enabled:
                        if hwnd and hwnd in self._handled_hwnds:
                            if suppress_toasts:
                                self._dismiss_without_focus_steal(elem, hwnd)
                            continue

                        raw_texts = self._collect_texts(elem, name)
                        title, body = extract_teams_notification_texts(raw_texts)
                        if title:
                            key = (title, body)
                            if key not in self._recent_teams:
                                self._recent_teams[key] = now
                                if hwnd:
                                    self._handled_hwnds[hwnd] = now
                                if self._on_teams_popup:
                                    self._on_teams_popup(title, body)
                                acted += 1

                            if suppress_toasts:
                                self._dismiss_without_focus_steal(elem, hwnd)
                except Exception:
                    continue
        except Exception:
            pass
        return acted

    def _collect_texts(self, elem, fallback_name: str) -> list[str]:
        texts: list[str] = []
        try:
            nodes = elem.FindAll(self._uia_mod.TreeScope_Descendants, self._txt_cond)
            if nodes and nodes.Length > 0:
                for i in range(min(12, nodes.Length)):
                    t = (nodes.GetElement(i).CurrentName or "").strip()
                    if t:
                        texts.append(t)
        except Exception:
            pass
        if not texts and fallback_name:
            texts.append(fallback_name)
        return texts


class WindowsNotificationMonitor(QObject):
    """Captures notifications from wpndatabase.db + Teams UIA and optionally hides Windows popups."""

    notification_arrived = Signal(object)       # NotificationItem
    notifications_updated = Signal(list, int)   # list[NotificationItem], unread_count

    def __init__(
        self,
        enabled: bool = True,
        suppress_windows_toasts: bool = True,
        clock_24h: bool = False,
        max_items: int = 40,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._enabled = enabled
        self._suppress_toasts = suppress_windows_toasts
        self._clock_24h = clock_24h
        self._max_items = max_items

        self._db_path = (
            Path(os.environ.get("LOCALAPPDATA", ""))
            / "Microsoft"
            / "Windows"
            / "Notifications"
            / "wpndatabase.db"
        )
        self._running = False
        self._db_thread: Optional[threading.Thread] = None
        self._uia_thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._poll_lock = threading.Lock()
        self._last_seen_id = 0
        self._initialized = False
        self._items: list[NotificationItem] = []
        self._next_synthetic_id = -1

        self._uia_handler = _UiaNotificationHandler(
            on_teams_popup=self._on_teams_popup_captured,
            on_before_dismiss_win_toast=self._poll_once_safe,
        )

    def start(self) -> None:
        if self._running:
            return
        _restore_global_toasts_if_zero()
        self._running = True
        self._db_thread = threading.Thread(target=self._poll_loop, name="WinNotifPoll", daemon=True)
        self._db_thread.start()
        self._uia_thread = threading.Thread(target=self._uia_loop, name="WinUiaNotif", daemon=True)
        self._uia_thread.start()

    def stop(self) -> None:
        self._running = False
        for t in (self._db_thread, self._uia_thread):
            if t and t.is_alive():
                t.join(timeout=1.5)

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled

    def set_suppress_windows_toasts(self, suppress: bool) -> None:
        self._suppress_toasts = suppress

    def set_clock_24h(self, is_24h: bool) -> None:
        self._clock_24h = is_24h

    def get_snapshot(self) -> tuple[list[NotificationItem], int]:
        with self._lock:
            unread = sum(1 for item in self._items if not item.is_read)
            return list(self._items), unread

    def mark_all_read(self) -> None:
        with self._lock:
            changed = False
            for item in self._items:
                if not item.is_read:
                    item.is_read = True
                    changed = True
            items_copy = list(self._items)
        if changed:
            self.notifications_updated.emit(items_copy, 0)

    def dismiss_notification(self, notif_id: int) -> None:
        with self._lock:
            self._items = [it for it in self._items if it.notif_id != notif_id]
            items_copy = list(self._items)
            unread = sum(1 for it in items_copy if not it.is_read)
        self.notifications_updated.emit(items_copy, unread)

    def clear_all(self) -> None:
        with self._lock:
            self._items.clear()
        self.notifications_updated.emit([], 0)

    def inject_external_notification(
        self,
        item: NotificationItem,
        emit_toast: bool = True,
    ) -> None:
        """Insert a UIA-captured notification (e.g. Microsoft Teams) into history & emit signals."""
        with self._lock:
            # Assign unique negative ID if not already assigned
            if item.notif_id >= 0:
                item.notif_id = self._next_synthetic_id
                self._next_synthetic_id -= 1
            # Avoid duplicate consecutive entry with exact same app/title/body
            if self._items:
                top = self._items[0]
                if top.app_name == item.app_name and top.title == item.title and top.body == item.body:
                    return
            self._items.insert(0, item)
            self._items = self._items[: self._max_items]
            items_copy = list(self._items)
            unread = sum(1 for it in items_copy if not it.is_read)

        if emit_toast:
            self.notification_arrived.emit(item)
        self.notifications_updated.emit(items_copy, unread)

    def _on_teams_popup_captured(self, title: str, body: str) -> None:
        item = NotificationItem(
            notif_id=-1,
            app_id="MSTeams_8wekyb3d8bbwe!MSTeams",
            app_name="Microsoft Teams",
            app_color="#7B83EB",
            title=title,
            body=body,
            timestamp_str=current_clock_str(self._clock_24h),
            image_path="",
            is_read=False,
        )
        with self._lock:
            item.notif_id = self._next_synthetic_id
            self._next_synthetic_id -= 1
        self.inject_external_notification(item)

    def _uia_loop(self) -> None:
        if not self._uia_handler.init_com_uia():
            return
        try:
            while self._running:
                if self._enabled or self._suppress_toasts:
                    self._uia_handler.scan_once(
                        capture_enabled=self._enabled,
                        suppress_toasts=self._enabled and self._suppress_toasts,
                    )
                    time.sleep(0.16)
                else:
                    time.sleep(0.4)
        finally:
            self._uia_handler.uninit_com()

    def _poll_loop(self) -> None:
        while self._running:
            if self._enabled and self._db_path.exists():
                self._poll_once_safe()
            time.sleep(0.45)

    def _poll_once_safe(self) -> None:
        if not self._db_path.exists():
            return
        with self._poll_lock:
            try:
                self._poll_once()
            except Exception:
                pass

    def _poll_once(self) -> None:
        uri = f"file:{self._db_path}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=0.8)
        try:
            cur = conn.cursor()
            if not self._initialized:
                cur.execute(
                    """
                    SELECT n.Id, COALESCE(h.PrimaryId, ''), n.ArrivalTime, n.Payload
                    FROM Notification n
                    LEFT JOIN NotificationHandler h ON n.HandlerId = h.RecordId
                    WHERE LOWER(n.Type) = 'toast'
                    ORDER BY n.Id DESC
                    LIMIT 25
                    """
                )
                rows = cur.fetchall()
                initial_items: list[NotificationItem] = []
                max_id = 0
                for row in rows:
                    nid, primary_id, arrival, payload = row
                    max_id = max(max_id, int(nid))
                    title, body, img = parse_toast_xml(payload)
                    if not title and not body:
                        continue
                    app_name, app_color = friendly_app_info(primary_id, title)
                    initial_items.append(
                        NotificationItem(
                            notif_id=int(nid),
                            app_id=str(primary_id),
                            app_name=app_name,
                            app_color=app_color,
                            title=title or app_name,
                            body=body,
                            timestamp_str=filetime_to_local_str(arrival, self._clock_24h),
                            image_path=img,
                            is_read=True,
                        )
                    )
                if max_id == 0:
                    cur.execute("SELECT COALESCE(MAX(Id), 0) FROM Notification")
                    r = cur.fetchone()
                    max_id = int(r[0]) if r else 0

                with self._lock:
                    self._last_seen_id = max_id
                    self._items = initial_items[: self._max_items]
                    self._initialized = True
                    items_copy = list(self._items)
                self.notifications_updated.emit(items_copy, 0)
                return

            cur.execute(
                """
                SELECT n.Id, COALESCE(h.PrimaryId, ''), n.ArrivalTime, n.Payload
                FROM Notification n
                LEFT JOIN NotificationHandler h ON n.HandlerId = h.RecordId
                WHERE n.Id > ? AND LOWER(n.Type) = 'toast'
                ORDER BY n.Id ASC
                """,
                (self._last_seen_id,),
            )
            rows = cur.fetchall()
            if not rows:
                return

            new_items: list[NotificationItem] = []
            max_id = self._last_seen_id
            for row in rows:
                nid, primary_id, arrival, payload = row
                max_id = max(max_id, int(nid))
                title, body, img = parse_toast_xml(payload)
                if not title and not body:
                    continue
                app_name, app_color = friendly_app_info(primary_id, title)
                new_items.append(
                    NotificationItem(
                        notif_id=int(nid),
                        app_id=str(primary_id),
                        app_name=app_name,
                        app_color=app_color,
                        title=title or app_name,
                        body=body,
                        timestamp_str=filetime_to_local_str(arrival, self._clock_24h),
                        image_path=img,
                        is_read=False,
                    )
                )

            with self._lock:
                self._last_seen_id = max_id
                for item in new_items:
                    self._items.insert(0, item)
                self._items = self._items[: self._max_items]
                items_copy = list(self._items)
                unread = sum(1 for it in items_copy if not it.is_read)

            if new_items:
                for item in new_items:
                    self.notification_arrived.emit(item)
                self.notifications_updated.emit(items_copy, unread)
        finally:
            conn.close()
