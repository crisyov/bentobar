"""Integrated USB-C Audio & Bluetooth Audio Receiver dialog for BentoBar."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.sources.phone_audio_manager import PhoneAudioManager
from src.ui.tray import _create_tray_icon


class PhoneAudioDialog(QDialog):
    """Dark dialog to control integrated USB-C audio and native Windows Bluetooth reception."""

    mode_selected = Signal(str)              # "usb" | "bluetooth" | "off"
    bt_connect_requested = Signal(str, str)  # (device_id, device_name)

    def __init__(
        self,
        manager: PhoneAudioManager,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._manager = manager
        self.setWindowTitle("Audio del celular en PC — BentoBar")
        self.setWindowIcon(_create_tray_icon())
        self.setMinimumWidth(510)
        self.resize(520, 390)
        self.setStyleSheet(
            """
            QDialog { background-color: #111115; color: #F2F2F7; font-family: 'Segoe UI'; }
            QLabel { color: #D4D4DC; font-size: 12px; }
            QFrame#card {
                background-color: #18181E; border: 1px solid #2A2A34; border-radius: 12px;
            }
            QComboBox {
                background-color: #1C1C22; color: #FFFFFF;
                border: 1px solid #2E2E38; border-radius: 8px;
                padding: 6px 10px; font-size: 12px; min-height: 22px;
            }
            QComboBox QAbstractItemView {
                background-color: #1C1C22; color: #FFFFFF;
                selection-background-color: #2B8A63;
            }
            QPushButton {
                background-color: #25252D; color: #FFFFFF;
                border: none; border-radius: 8px; padding: 8px 14px; font-size: 12px;
            }
            QPushButton:hover { background-color: #32323D; }
            QPushButton:disabled { background-color: #1B1B22; color: #666674; }
            QPushButton#primary { background-color: #2B8A63; font-weight: 600; }
            QPushButton#primary:hover { background-color: #34A476; }
            QPushButton#danger { background-color: #5C2830; color: #FFD6DA; }
            QPushButton#danger:hover { background-color: #76333D; }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        # Top live status banner
        self._banner = QLabel("", self)
        self._banner.setWordWrap(True)
        self._banner.setStyleSheet(
            "background-color: #18181E; border: 1px solid #2A2A34; border-radius: 10px; "
            "padding: 10px 12px; color: #ECECF4; font-size: 12.5px; font-weight: 600;"
        )
        layout.addWidget(self._banner)

        # Card 1: USB-C Audio
        usb_card = QFrame(self)
        usb_card.setObjectName("card")
        ul = QVBoxLayout(usb_card)
        ul.setContentsMargins(14, 12, 14, 12)
        ul.setSpacing(6)

        usb_title = QLabel("Cable USB-C directo (Recomendado · Sin Bluetooth)", usb_card)
        usb_title.setStyleSheet("color: #FFFFFF; font-size: 13px; font-weight: 700;")
        ul.addWidget(usb_title)

        usb_desc = QLabel(
            "Escucha la música y apps multimedia de tu Xiaomi en tus audífonos de la PC "
            "directamente por cable USB-C (48 kHz estéreo, baja latencia y cero apps externas).",
            usb_card,
        )
        usb_desc.setWordWrap(True)
        usb_desc.setStyleSheet("color: #A0A0AE; font-size: 11.5px;")
        ul.addWidget(usb_desc)

        usb_row = QHBoxLayout()
        self._usb_state_lbl = QLabel("", usb_card)
        self._usb_state_lbl.setWordWrap(True)
        self._usb_btn = QPushButton("Usar audio USB-C", usb_card)
        self._usb_btn.setObjectName("primary")
        self._usb_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._usb_btn.clicked.connect(self._on_usb_clicked)
        usb_row.addWidget(self._usb_state_lbl, 1)
        usb_row.addWidget(self._usb_btn)
        ul.addLayout(usb_row)
        layout.addWidget(usb_card)

        # Card 2: Native Windows 11 Bluetooth Audio Receiver
        bt_card = QFrame(self)
        bt_card.setObjectName("card")
        bl = QVBoxLayout(bt_card)
        bl.setContentsMargins(14, 12, 14, 12)
        bl.setSpacing(8)

        bt_title = QLabel("Receptor Bluetooth integrado (como Bluetooth Audio Receiver)", bt_card)
        bt_title.setStyleSheet("color: #FFFFFF; font-size: 13px; font-weight: 700;")
        bl.addWidget(bt_title)

        bt_desc = QLabel(
            "Recibe audio inalámbrico directo en BentoBar sin abrir la app de Windows Store.",
            bt_card,
        )
        bt_desc.setWordWrap(True)
        bt_desc.setStyleSheet("color: #A0A0AE; font-size: 11.5px;")
        bl.addWidget(bt_desc)

        combo_row = QHBoxLayout()
        self._bt_combo = QComboBox(bt_card)
        self._bt_refresh_btn = QPushButton("Actualizar", bt_card)
        self._bt_refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._bt_refresh_btn.clicked.connect(self._manager.refresh_bt_devices)
        combo_row.addWidget(self._bt_combo, 1)
        combo_row.addWidget(self._bt_refresh_btn)
        bl.addLayout(combo_row)

        bt_row = QHBoxLayout()
        self._bt_state_lbl = QLabel("", bt_card)
        self._bt_state_lbl.setWordWrap(True)
        self._bt_btn = QPushButton("Conectar Bluetooth", bt_card)
        self._bt_btn.setObjectName("primary")
        self._bt_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._bt_btn.clicked.connect(self._on_bt_clicked)
        bt_row.addWidget(self._bt_state_lbl, 1)
        bt_row.addWidget(self._bt_btn)
        bl.addLayout(bt_row)
        layout.addWidget(bt_card)

        # Footer buttons
        footer = QHBoxLayout()
        self._off_btn = QPushButton("Desactivar audio del celular", self)
        self._off_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._off_btn.clicked.connect(lambda: self.mode_selected.emit("off"))

        close_btn = QPushButton("Cerrar", self)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.accept)

        footer.addWidget(self._off_btn)
        footer.addStretch(1)
        footer.addWidget(close_btn)
        layout.addLayout(footer)

        self._manager.status_changed.connect(self.refresh_status)
        self._manager.bt_devices_changed.connect(self._populate_bt_devices)

        self._populate_bt_devices(self._manager.bt_devices)
        self._manager.refresh_bt_devices()
        self.refresh_status(self._manager.mode, self._manager.state, self._manager.status_label)

    def _populate_bt_devices(self, devices: list[tuple[str, str]]) -> None:
        current_id = self._manager.selected_bt_id
        current_name = self._manager.selected_bt_name.lower()
        self._bt_combo.blockSignals(True)
        self._bt_combo.clear()
        if not devices:
            self._bt_combo.addItem("Sin dispositivos Bluetooth emparejados", "")
            self._bt_btn.setEnabled(False)
        else:
            sel_idx = 0
            for idx, (did, name) in enumerate(devices):
                self._bt_combo.addItem(name, did)
                if current_id and did == current_id:
                    sel_idx = idx
                elif not current_id and current_name and current_name in name.lower():
                    sel_idx = idx
            self._bt_combo.setCurrentIndex(sel_idx)
            self._bt_btn.setEnabled(self._manager.bt_available)
        self._bt_combo.blockSignals(False)

    def refresh_status(self, mode: str, state: str, label: str) -> None:
        color_map = {
            "connected": "#5CE1A6",
            "connecting": "#F4C259",
            "waiting": "#60A5FA",
            "error": "#FF6B6B",
            "off": "#A0A0AE",
        }
        col = color_map.get(state, "#D4D4DC")
        mode_name = {"usb": "USB-C", "bluetooth": "Bluetooth", "off": "Desactivado"}.get(mode, mode)
        self._banner.setText(f"Modo activo: {mode_name}  ·  {label}")
        self._banner.setStyleSheet(
            f"background-color: #18181E; border: 1px solid {col}; border-radius: 10px; "
            f"padding: 10px 12px; color: {col}; font-size: 12.5px; font-weight: 600;"
        )

        if mode == "usb":
            self._usb_state_lbl.setText(label)
            self._usb_state_lbl.setStyleSheet(f"color: {col}; font-size: 11.5px; font-weight: 600;")
            self._usb_btn.setText("Desactivar USB-C")
            self._usb_btn.setObjectName("danger")
            self._bt_state_lbl.setText("En pausa (USB-C activo)")
            self._bt_state_lbl.setStyleSheet("color: #888896; font-size: 11.5px;")
            self._bt_btn.setText("Cambiar a Bluetooth")
            self._bt_btn.setObjectName("primary")
        elif mode == "bluetooth":
            self._usb_state_lbl.setText("En pausa (Bluetooth activo)")
            self._usb_state_lbl.setStyleSheet("color: #888896; font-size: 11.5px;")
            self._usb_btn.setText("Cambiar a USB-C")
            self._usb_btn.setObjectName("primary")
            self._bt_state_lbl.setText(label)
            self._bt_state_lbl.setStyleSheet(f"color: {col}; font-size: 11.5px; font-weight: 600;")
            if state in ("connected", "connecting"):
                self._bt_btn.setText("Desconectar")
                self._bt_btn.setObjectName("danger")
            else:
                self._bt_btn.setText("Conectar Bluetooth")
                self._bt_btn.setObjectName("primary")
        else:
            self._usb_state_lbl.setText("Inactivo")
            self._usb_state_lbl.setStyleSheet("color: #888896; font-size: 11.5px;")
            self._usb_btn.setText("Usar audio USB-C")
            self._usb_btn.setObjectName("primary")
            self._bt_state_lbl.setText("Desconectado")
            self._bt_state_lbl.setStyleSheet("color: #888896; font-size: 11.5px;")
            self._bt_btn.setText("Conectar Bluetooth")
            self._bt_btn.setObjectName("primary")

        # Refresh button styles after changing objectName
        for btn in (self._usb_btn, self._bt_btn):
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        self._off_btn.setEnabled(mode != "off")

    def _on_usb_clicked(self) -> None:
        if self._manager.mode == "usb":
            self.mode_selected.emit("off")
        else:
            self.mode_selected.emit("usb")

    def _on_bt_clicked(self) -> None:
        if self._manager.mode == "bluetooth" and self._manager.state in ("connected", "connecting"):
            self.mode_selected.emit("off")
            return
        did = str(self._bt_combo.currentData() or "")
        name = self._bt_combo.currentText().strip() if did else ""
        if did:
            self.bt_connect_requested.emit(did, name)
        else:
            self.mode_selected.emit("bluetooth")

    def done(self, result: int) -> None:
        try:
            self._manager.status_changed.disconnect(self.refresh_status)
            self._manager.bt_devices_changed.disconnect(self._populate_bt_devices)
        except Exception:
            pass
        super().done(result)
