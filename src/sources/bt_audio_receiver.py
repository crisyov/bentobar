"""Native Windows 11 Bluetooth A2DP Audio Receiver using WinRT AudioPlaybackConnection."""

from __future__ import annotations

import asyncio
import threading
from typing import Optional

from PySide6.QtCore import QObject, Signal

try:
    from winrt.windows.devices.enumeration import DeviceInformation
    from winrt.windows.media.audio import (
        AudioPlaybackConnection,
        AudioPlaybackConnectionOpenResultStatus,
        AudioPlaybackConnectionState,
    )

    _BT_WINRT_AVAILABLE = True
except Exception:
    DeviceInformation = None  # type: ignore[assignment]
    AudioPlaybackConnection = None  # type: ignore[assignment]
    AudioPlaybackConnectionOpenResultStatus = None  # type: ignore[assignment]
    AudioPlaybackConnectionState = None  # type: ignore[assignment]
    _BT_WINRT_AVAILABLE = False


class BtAudioReceiver(QObject):
    """Receives Bluetooth audio on Windows 11 without opening external apps."""

    devices_changed = Signal(list)       # list[tuple[str, str]] -> [(id, name), ...]
    status_changed = Signal(str, str)    # (state, friendly_label)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._run_loop, name="BtAudioLoop", daemon=True
        )
        self._thread.start()

        self._conn = None
        self._state_token = None
        self._state = "off"
        self._status_text = "Bluetooth desconectado"
        self._connected_id = ""
        self._connected_name = ""
        self._devices: list[tuple[str, str]] = []
        self._op_lock = threading.Lock()

    @property
    def available(self) -> bool:
        return _BT_WINRT_AVAILABLE

    @property
    def state(self) -> str:
        return self._state

    @property
    def status_text(self) -> str:
        return self._status_text

    @property
    def devices(self) -> list[tuple[str, str]]:
        return list(self._devices)

    @property
    def connected_id(self) -> str:
        return self._connected_id

    @property
    def connected_name(self) -> str:
        return self._connected_name

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _emit_status(self, state: str, label: str) -> None:
        self._state = state
        self._status_text = label
        self.status_changed.emit(state, label)

    def refresh_devices(self) -> None:
        if not _BT_WINRT_AVAILABLE:
            self._devices = []
            self.devices_changed.emit([])
            return
        asyncio.run_coroutine_threadsafe(self._async_refresh_devices(), self._loop)

    async def _async_refresh_devices(self) -> list[tuple[str, str]]:
        try:
            selector = AudioPlaybackConnection.get_device_selector()
            infos = await DeviceInformation.find_all_async_aqs_filter(selector)
            found: list[tuple[str, str]] = []
            for info in infos:
                did = str(getattr(info, "id", "") or "").strip()
                name = str(getattr(info, "name", "") or "Dispositivo Bluetooth").strip()
                if did:
                    found.append((did, name))
            self._devices = found
            self.devices_changed.emit(found)
            return found
        except Exception:
            return list(self._devices)

    def connect_device(self, device_id: str, device_name: str = "") -> None:
        if not _BT_WINRT_AVAILABLE:
            self._emit_status("error", "API Bluetooth de Windows no disponible")
            return
        if not device_id:
            self.connect_preferred("", device_name)
            return
        asyncio.run_coroutine_threadsafe(
            self._async_connect_device(device_id, device_name), self._loop
        )

    def connect_preferred(self, preferred_id: str = "", preferred_name: str = "") -> None:
        if not _BT_WINRT_AVAILABLE:
            self._emit_status("error", "API Bluetooth de Windows no disponible")
            return
        asyncio.run_coroutine_threadsafe(
            self._async_connect_preferred(preferred_id, preferred_name), self._loop
        )

    async def _async_connect_preferred(
        self, preferred_id: str = "", preferred_name: str = ""
    ) -> None:
        self._emit_status("connecting", "Buscando dispositivos Bluetooth emparejados...")
        devices = await self._async_refresh_devices()
        if not devices:
            self._emit_status("waiting", "Empareja tu celular por Bluetooth en Windows")
            return

        chosen_id, chosen_name = devices[0]
        if preferred_id:
            for did, name in devices:
                if did == preferred_id:
                    chosen_id, chosen_name = did, name
                    break
        elif preferred_name:
            low = preferred_name.lower()
            for did, name in devices:
                if low in name.lower():
                    chosen_id, chosen_name = did, name
                    break

        await self._async_connect_device(chosen_id, chosen_name)

    async def _async_connect_device(self, device_id: str, device_name: str = "") -> None:
        display_name = device_name.strip() or "Dispositivo Bluetooth"
        await self._async_close_current()
        self._emit_status("connecting", f"Conectando Bluetooth ({display_name})...")

        try:
            conn = AudioPlaybackConnection.try_create_from_id(device_id)
            if conn is None:
                self._emit_status("error", f"No se pudo abrir conexión con {display_name}")
                return

            def _on_state_changed(sender, _args) -> None:
                try:
                    st = sender.state
                    if st == AudioPlaybackConnectionState.OPENED:
                        self._emit_status("connected", f"Bluetooth · {display_name}")
                    elif st == AudioPlaybackConnectionState.CLOSED and self._conn is sender:
                        self._connected_id = ""
                        self._emit_status("waiting", f"Bluetooth cerrado ({display_name})")
                except Exception:
                    pass

            token = conn.add_state_changed(_on_state_changed)
            await conn.start_async()
            res = await conn.open_async()
            status = res.status

            if status == AudioPlaybackConnectionOpenResultStatus.SUCCESS:
                self._conn = conn
                self._state_token = token
                self._connected_id = device_id
                self._connected_name = display_name
                self._emit_status("connected", f"Bluetooth · {display_name}")
                return

            try:
                if token is not None:
                    conn.remove_state_changed(token)
                conn.close()
            except Exception:
                pass

            if status == AudioPlaybackConnectionOpenResultStatus.REQUEST_TIMED_OUT:
                self._emit_status("error", "Tiempo agotado: activa Bluetooth en tu celular y acércalo")
            elif status == AudioPlaybackConnectionOpenResultStatus.DENIED_BY_SYSTEM:
                self._emit_status("error", "Windows denegó la conexión Bluetooth")
            else:
                self._emit_status("error", f"No se pudo conectar Bluetooth con {display_name}")
        except Exception as exc:
            self._emit_status("error", f"Error Bluetooth: {exc}")

    async def _async_close_current(self) -> None:
        conn = self._conn
        token = self._state_token
        self._conn = None
        self._state_token = None
        self._connected_id = ""
        if conn is not None:
            try:
                if token is not None:
                    conn.remove_state_changed(token)
            except Exception:
                pass
            try:
                conn.close()
            except Exception:
                pass

    def disconnect(self) -> None:
        if not self._loop.is_running():
            return
        fut = asyncio.run_coroutine_threadsafe(self._async_close_current(), self._loop)
        try:
            fut.result(timeout=2.0)
        except Exception:
            pass
        self._emit_status("off", "Bluetooth desconectado")

    def stop(self) -> None:
        self.disconnect()
        if self._loop.is_running():
            async def _cancel_all() -> None:
                cur = asyncio.current_task()
                for t in asyncio.all_tasks():
                    if t is not cur and not t.done():
                        t.cancel()
            fut = asyncio.run_coroutine_threadsafe(_cancel_all(), self._loop)
            try:
                fut.result(timeout=1.0)
            except Exception:
                pass
            try:
                self._loop.call_soon_threadsafe(self._loop.stop)
            except Exception:
                pass
        if self._thread.is_alive():
            self._thread.join(timeout=1.5)
