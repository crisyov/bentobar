"""Windows master output volume control via pycaw (gracefully degraded)."""

from __future__ import annotations

from typing import Optional

try:
    import comtypes
    from ctypes import POINTER, cast
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

    _PYCAW_AVAILABLE = True
except Exception:
    _PYCAW_AVAILABLE = False


class SystemVolumeController:
    """Reads and adjusts the Windows default speaker master volume."""

    def __init__(self) -> None:
        self._endpoint = None
        self._init_endpoint()

    def _init_endpoint(self) -> None:
        if not _PYCAW_AVAILABLE:
            return
        try:
            comtypes.CoInitialize()
        except Exception:
            pass
        try:
            devices = AudioUtilities.GetSpeakers()
            # pycaw >= 2024 exposes EndpointVolume directly on AudioDevice in some versions,
            # or uses Activate(IAudioEndpointVolume._iid_, ...)
            if hasattr(devices, "EndpointVolume") and devices.EndpointVolume is not None:
                self._endpoint = devices.EndpointVolume
            else:
                interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                self._endpoint = cast(interface, POINTER(IAudioEndpointVolume))
        except Exception:
            self._endpoint = None

    @property
    def available(self) -> bool:
        return self._endpoint is not None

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
