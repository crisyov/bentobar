"""Windows master output and per-app audio session volume control via pycaw."""

from __future__ import annotations

from dataclasses import dataclass
import os
import re
from typing import Optional

try:
    import comtypes
    from ctypes import POINTER, cast
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume, ISimpleAudioVolume

    _PYCAW_AVAILABLE = True
except Exception:
    _PYCAW_AVAILABLE = False


_APP_MAP: dict[str, tuple[str, str]] = {
    "msedge.exe": ("Microsoft Edge", "#00A4EF"),
    "chrome.exe": ("Google Chrome", "#4285F4"),
    "brave.exe": ("Brave", "#FB542B"),
    "firefox.exe": ("Firefox", "#FF7139"),
    "opera.exe": ("Opera", "#FF1B2D"),
    "ms-teams.exe": ("Microsoft Teams", "#6264A7"),
    "teams.exe": ("Microsoft Teams", "#6264A7"),
    "whatsapp.exe": ("WhatsApp", "#25D366"),
    "whatsapp.root.exe": ("WhatsApp", "#25D366"),
    "spotify.exe": ("Spotify", "#1DB954"),
    "discord.exe": ("Discord", "#5865F2"),
    "communicator.exe": ("Cloud PBX", "#0EA5E9"),
    "vlc.exe": ("VLC", "#FF8800"),
    "code.exe": ("VS Code", "#007ACC"),
}


@dataclass
class AppAudioSession:
    """Represents a grouped Windows audio mixer row."""

    session_key: str
    display_name: str
    process_name: str
    exe_path: str
    volume: float
    muted: bool
    is_active: bool
    is_system: bool
    accent_color: str


def friendly_audio_app_name(
    proc_name: str,
    display_name: str = "",
    is_system: bool = False,
    pid: int = 0,
) -> tuple[str, str]:
    """Map an audio session's process/display info to a clean Spanish label and accent color."""
    proc_low = (proc_name or "").strip().lower()
    disp = (display_name or "").strip()
    disp_low = disp.lower()

    if is_system or "audiosrv" in disp_low:
        return ("Sonidos del sistema", "#6B7280")

    if proc_low == "bentobar.exe" or (pid and pid == os.getpid()):
        return ("BentoBar (Audio USB-C)", "#5CE1A6")

    if proc_low == "svchost.exe" and "a2dp snk" in disp_low:
        m = re.search(r"\((.+?)\s+A2DP\s+SNK\)", disp, flags=re.IGNORECASE)
        dev_name = (
            m.group(1).strip()
            if m
            else re.sub(r"\s*A2DP\s+SNK\s*", "", disp, flags=re.IGNORECASE).strip()
        )
        return (f"{dev_name or 'Celular'} (Bluetooth)", "#3B82F6")

    if proc_low in _APP_MAP:
        return _APP_MAP[proc_low]

    if disp and not disp.startswith("@%"):
        return (disp, "#8E8E9E")

    if proc_name:
        base = re.sub(r"\.exe$", "", proc_name.strip(), flags=re.IGNORECASE)
        if base:
            return (base[:1].upper() + base[1:], "#8E8E9E")

    return ("Aplicación", "#8E8E9E")


def _session_group_key(proc_name: str, display_name: str, is_system: bool) -> str:
    if is_system:
        return "__system_sounds__"
    proc_low = (proc_name or "").strip().lower()
    disp_low = (display_name or "").strip().lower()
    if proc_low == "svchost.exe" and disp_low:
        return f"svchost:{disp_low}"
    return proc_low or disp_low or "__unknown__"


def _safe_session_meta(session) -> tuple[str, int, str, str, bool]:
    """Return (session_key, pid, proc_name, exe_path, is_system) safely."""
    pid = 0
    proc_name = ""
    exe_path = ""
    is_system = False
    display_name = ""
    try:
        display_name = str(session.DisplayName or "")
    except Exception:
        display_name = ""

    try:
        proc = session.Process
        if proc is None:
            is_system = True
        else:
            try:
                pid = int(proc.pid or 0)
            except Exception:
                pid = 0
            try:
                proc_name = str(proc.name() or "")
            except Exception:
                proc_name = ""
            try:
                exe_path = str(proc.exe() or "")
            except Exception:
                exe_path = ""
    except Exception:
        if "audiosrv" in display_name.lower():
            is_system = True

    if "audiosrv" in display_name.lower() and not proc_name:
        is_system = True

    key = _session_group_key(proc_name, display_name, is_system)
    return key, pid, proc_name, exe_path, is_system


class SystemVolumeController:
    """Reads and adjusts Windows master volume and individual app audio sessions."""

    def __init__(self) -> None:
        self._endpoint = None
        self._init_endpoint()

    def _co_init(self) -> None:
        if not _PYCAW_AVAILABLE:
            return
        try:
            comtypes.CoInitialize()
        except Exception:
            pass

    def _init_endpoint(self) -> None:
        if not _PYCAW_AVAILABLE:
            return
        self._co_init()
        try:
            devices = AudioUtilities.GetSpeakers()
            if hasattr(devices, "EndpointVolume") and devices.EndpointVolume is not None:
                self._endpoint = devices.EndpointVolume
            else:
                interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                self._endpoint = cast(interface, POINTER(IAudioEndpointVolume))
        except Exception:
            self._endpoint = None

    def refresh_endpoint(self) -> None:
        """Re-acquire the default speaker endpoint (e.g. after switching headset)."""
        self._init_endpoint()

    @property
    def available(self) -> bool:
        return self._endpoint is not None

    def get_output_device_name(self) -> str:
        """Return friendly name of the default Windows output device."""
        if not _PYCAW_AVAILABLE:
            return "Altavoces"
        self._co_init()
        try:
            sp = AudioUtilities.GetSpeakers()
            name = str(getattr(sp, "FriendlyName", "") or "").strip()
            return name or "Altavoces"
        except Exception:
            return "Altavoces"

    def get_volume(self) -> float:
        """Return master volume in [0.0, 1.0]."""
        if self._endpoint is None:
            self._init_endpoint()
        if self._endpoint is None:
            return 0.75
        try:
            return float(self._endpoint.GetMasterVolumeLevelScalar())
        except Exception:
            return 0.75

    def set_volume(self, scalar: float) -> None:
        """Set master volume in [0.0, 1.0]."""
        if self._endpoint is None:
            self._init_endpoint()
        if self._endpoint is None:
            return
        clamped = max(0.0, min(1.0, float(scalar)))
        try:
            self._endpoint.SetMasterVolumeLevelScalar(clamped, None)
        except Exception:
            pass

    def is_muted(self) -> bool:
        if self._endpoint is None:
            self._init_endpoint()
        if self._endpoint is None:
            return False
        try:
            return bool(self._endpoint.GetMute())
        except Exception:
            return False

    def set_muted(self, muted: bool) -> None:
        if self._endpoint is None:
            self._init_endpoint()
        if self._endpoint is None:
            return
        try:
            self._endpoint.SetMute(1 if muted else 0, None)
        except Exception:
            pass

    def toggle_mute(self) -> Optional[bool]:
        if self._endpoint is None:
            self._init_endpoint()
        if self._endpoint is None:
            return None
        new_state = not self.is_muted()
        self.set_muted(new_state)
        return new_state

    def list_app_sessions(self) -> list[AppAudioSession]:
        """Enumerate grouped per-app audio sessions sorted with active apps first."""
        if not _PYCAW_AVAILABLE:
            return []
        self._co_init()
        try:
            raw_sessions = AudioUtilities.GetAllSessions()
        except Exception:
            return []

        grouped: dict[str, AppAudioSession] = {}
        for s in raw_sessions:
            try:
                state = int(s.State)
            except Exception:
                state = 0

            key, pid, proc_name, exe_path, is_system = _safe_session_meta(s)
            if state == 2 and not is_system:
                # AudioSessionStateExpired
                continue

            try:
                disp = str(s.DisplayName or "")
            except Exception:
                disp = ""

            try:
                simple_vol = s._ctl.QueryInterface(ISimpleAudioVolume)
                vol = max(0.0, min(1.0, float(simple_vol.GetMasterVolume())))
                muted = bool(simple_vol.GetMute())
            except Exception:
                continue

            is_active = state == 1
            if key in grouped:
                existing = grouped[key]
                existing.is_active = existing.is_active or is_active
                existing.volume = max(existing.volume, vol)
                existing.muted = existing.muted and muted
                if not existing.exe_path and exe_path:
                    existing.exe_path = exe_path
                continue

            label, color = friendly_audio_app_name(
                proc_name,
                display_name=disp,
                is_system=is_system,
                pid=pid,
            )
            grouped[key] = AppAudioSession(
                session_key=key,
                display_name=label,
                process_name=proc_name,
                exe_path=exe_path,
                volume=vol,
                muted=muted,
                is_active=is_active,
                is_system=is_system,
                accent_color=color,
            )

        items = list(grouped.values())
        items.sort(key=lambda it: (it.is_system, not it.is_active, it.display_name.lower()))
        return items

    def _matching_simple_volumes(self, session_key: str) -> list:
        if not _PYCAW_AVAILABLE or not session_key:
            return []
        self._co_init()
        try:
            raw_sessions = AudioUtilities.GetAllSessions()
        except Exception:
            return []

        vols = []
        for s in raw_sessions:
            key, _pid, _pname, _exe, _is_sys = _safe_session_meta(s)
            if key != session_key:
                continue
            try:
                vols.append(s._ctl.QueryInterface(ISimpleAudioVolume))
            except Exception:
                continue
        return vols

    def set_app_volume(self, session_key: str, scalar: float) -> bool:
        """Set volume [0.0, 1.0] for every session matching `session_key`."""
        clamped = max(0.0, min(1.0, float(scalar)))
        vols = self._matching_simple_volumes(session_key)
        if not vols:
            return False
        updated = False
        for vol in vols:
            try:
                vol.SetMasterVolume(clamped, None)
                if clamped > 0.0 and bool(vol.GetMute()):
                    vol.SetMute(0, None)
                updated = True
            except Exception:
                continue
        return updated

    def set_app_mute(self, session_key: str, muted: bool) -> bool:
        """Set mute state for every session matching `session_key`."""
        vols = self._matching_simple_volumes(session_key)
        if not vols:
            return False
        updated = False
        for vol in vols:
            try:
                vol.SetMute(1 if muted else 0, None)
                updated = True
            except Exception:
                continue
        return updated

    def toggle_app_mute(self, session_key: str) -> Optional[bool]:
        """Toggle mute state across all sessions matching `session_key`."""
        vols = self._matching_simple_volumes(session_key)
        if not vols:
            return None
        try:
            current_muted = all(bool(v.GetMute()) for v in vols)
        except Exception:
            return None
        new_state = not current_muted
        updated = False
        for vol in vols:
            try:
                vol.SetMute(1 if new_state else 0, None)
                updated = True
            except Exception:
                continue
        return new_state if updated else None
