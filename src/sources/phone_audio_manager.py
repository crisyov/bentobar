"""Unified manager for integrated USB-C Audio and Bluetooth Audio Receiver."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QObject, Signal

from src.sources.bt_audio_receiver import BtAudioReceiver
from src.sources.usb_audio_bridge import UsbAudioBridge


class PhoneAudioManager(QObject):
    """Coordinates mutually exclusive USB-C or native Bluetooth audio reception on PC."""

    status_changed = Signal(str, str, str)  # (mode, state, friendly_label)
    bt_devices_changed = Signal(list)       # list[tuple[str, str]]

    def __init__(
        self,
        mode: str = "usb",
        bt_device_id: str = "",
        bt_device_name: str = "",
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._mode = mode if mode in ("usb", "bluetooth", "off") else "usb"
        self._selected_bt_id = bt_device_id
        self._selected_bt_name = bt_device_name
        self._state = "off"
        self._status_label = "Audio del celular desactivado"

        self._usb = UsbAudioBridge(enabled=False, parent=self)
        self._bt = BtAudioReceiver(parent=self)

        self._usb.status_changed.connect(self._on_usb_status)
        self._bt.status_changed.connect(self._on_bt_status)
        self._bt.devices_changed.connect(self.bt_devices_changed.emit)

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def state(self) -> str:
        return self._state

    @property
    def status_label(self) -> str:
        return self._status_label

    @property
    def bt_available(self) -> bool:
        return self._bt.available

    @property
    def bt_devices(self) -> list[tuple[str, str]]:
        return self._bt.devices

    @property
    def selected_bt_id(self) -> str:
        return self._selected_bt_id

    @property
    def selected_bt_name(self) -> str:
        return self._selected_bt_name

    def start(self) -> None:
        self._usb.start()
        self._bt.refresh_devices()
        self.set_mode(self._mode)

    def stop(self) -> None:
        self._usb.stop()
        self._bt.stop()

    def refresh_bt_devices(self) -> None:
        self._bt.refresh_devices()

    def set_mode(self, mode: str) -> None:
        norm = mode if mode in ("usb", "bluetooth", "off") else "off"
        self._mode = norm
        if norm == "usb":
            self._bt.disconnect()
            self._usb.set_enabled(True)
            self._emit("usb", self._usb.state, self._usb.status_text)
        elif norm == "bluetooth":
            self._usb.set_enabled(False)
            self._bt.connect_preferred(self._selected_bt_id, self._selected_bt_name)
        else:
            self._usb.set_enabled(False)
            self._bt.disconnect()
            self._emit("off", "off", "Audio del celular desactivado")

    def connect_bt_device(self, device_id: str, device_name: str = "") -> None:
        self._selected_bt_id = device_id
        self._selected_bt_name = device_name
        self._mode = "bluetooth"
        self._usb.set_enabled(False)
        self._bt.connect_device(device_id, device_name)

    def disconnect_bt(self) -> None:
        self.set_mode("off")

    def _on_usb_status(self, state: str, label: str) -> None:
        if self._mode == "usb":
            self._emit("usb", state, label)

    def _on_bt_status(self, state: str, label: str) -> None:
        if self._mode == "bluetooth":
            if state == "connected" and self._bt.connected_id:
                self._selected_bt_id = self._bt.connected_id
                self._selected_bt_name = self._bt.connected_name
            self._emit("bluetooth", state, label)

    def _emit(self, mode: str, state: str, label: str) -> None:
        self._state = state
        self._status_label = label
        self.status_changed.emit(mode, state, label)
