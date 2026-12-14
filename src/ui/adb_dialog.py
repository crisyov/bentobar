"""USB & Wireless ADB connection helper dialog."""

from __future__ import annotations

import threading
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.sources.adb_source import AdbSource


class AdbConnectDialog(QDialog):
    """Dark dialog showing USB ADB setup/status and optional Wireless ADB pairing."""

    _result_signal = Signal(bool, str)
    _usb_status_signal = Signal(str, str)

    def __init__(
        self,
        adb_source: AdbSource,
        last_host: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._adb = adb_source
        self._result_signal.connect(self._on_adb_result)
        self._usb_status_signal.connect(self._on_usb_status)

        self.setWindowTitle("Conexión Celular (USB / ADB)")
        self.setFixedWidth(440)
        self.setStyleSheet(
            """
            QDialog { background-color: #111115; color: #F2F2F7; font-family: 'Segoe UI'; }
            QLabel { color: #D4D4DC; font-size: 12px; }
            QFrame#card {
                background-color: #18181E; border: 1px solid #2A2A34; border-radius: 10px;
            }
            QLineEdit {
                background-color: #1C1C22; color: #FFFFFF;
                border: 1px solid #2E2E38; border-radius: 8px;
                padding: 7px 10px; font-size: 12px;
            }
            QLineEdit:focus { border-color: #5CE1A6; }
            QPushButton {
                background-color: #25252D; color: #FFFFFF;
                border: none; border-radius: 8px; padding: 7px 14px; font-size: 12px;
            }
            QPushButton:hover { background-color: #32323D; }
            QPushButton#primary { background-color: #2B8A63; font-weight: 600; }
            QPushButton#primary:hover { background-color: #34A476; }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        # ---- USB Section ----
        usb_card = QFrame(self)
        usb_card.setObjectName("card")
        ul = QVBoxLayout(usb_card)
        ul.setContentsMargins(14, 12, 14, 12)
        ul.setSpacing(8)

        usb_title = QLabel("Conexión por cable USB (Recomendada en oficina)", usb_card)
        usb_title.setStyleSheet("color: #FFFFFF; font-size: 13px; font-weight: 600;")
        ul.addWidget(usb_title)

        steps = QLabel(
            "1. En tu Xiaomi: Ajustes → Acerca del teléfono → toca 7 veces 'Versión MIUI / HyperOS'.\n"
            "2. Ve a Ajustes adicionales → Opciones de desarrollador → activa 'Depuración USB'.\n"
            "3. Conecta el cable USB y acepta 'Permitir depuración USB' en la pantalla del celular.",
            usb_card,
        )
        steps.setWordWrap(True)
        steps.setStyleSheet("color: #A0A0AE; font-size: 11.5px;")
        ul.addWidget(steps)

        usb_row = QHBoxLayout()
        self._usb_status_lbl = QLabel("Verificando USB...", usb_card)
        self._usb_status_lbl.setWordWrap(True)
        verify_btn = QPushButton("Verificar USB", usb_card)
        verify_btn.setObjectName("primary")
        verify_btn.clicked.connect(self._check_usb)
        usb_row.addWidget(self._usb_status_lbl, 1)
        usb_row.addWidget(verify_btn)
        ul.addLayout(usb_row)
        layout.addWidget(usb_card)

        # ---- Optional Wi-Fi ADB Section ----
        wifi_title = QLabel("Opcional: ADB por Wi-Fi (si tu red permite conexión local)")
        wifi_title.setStyleSheet("color: #B4B4C0; font-size: 12px; font-weight: 600;")
        layout.addWidget(wifi_title)

        pair_row = QHBoxLayout()
        self._pair_host = QLineEdit()
        self._pair_host.setPlaceholderText("Emparejar IP:Puerto (ej. 192.168.1.50:37123)")
        self._pair_code = QLineEdit()
        self._pair_code.setPlaceholderText("Código")
        self._pair_code.setFixedWidth(96)
        pair_btn = QPushButton("Emparejar")
        pair_btn.clicked.connect(self._do_pair)
        pair_row.addWidget(self._pair_host, 1)
        pair_row.addWidget(self._pair_code)
        pair_row.addWidget(pair_btn)
        layout.addLayout(pair_row)

        conn_row = QHBoxLayout()
        self._conn_host = QLineEdit(last_host)
        self._conn_host.setPlaceholderText("Conectar IP:Puerto (ej. 192.168.1.50:41567)")
        conn_btn = QPushButton("Conectar")
        conn_btn.clicked.connect(self._do_connect)
        conn_row.addWidget(self._conn_host, 1)
        conn_row.addWidget(conn_btn)
        layout.addLayout(conn_row)

        self._status = QLabel("")
        self._status.setWordWrap(True)
        self._status.setStyleSheet("color: #5CE1A6; font-size: 11.5px;")
        layout.addWidget(self._status)

        close_row = QHBoxLayout()
        close_row.addStretch(1)
        close_btn = QPushButton("Cerrar")
        close_btn.clicked.connect(self.accept)
        close_row.addWidget(close_btn)
        layout.addLayout(close_row)

        self._check_usb()

    @property
    def last_host(self) -> str:
        return self._conn_host.text().strip()

    def _check_usb(self) -> None:
        self._usb_status_lbl.setStyleSheet("color: #D4D4DC; font-size: 11.5px;")
        self._usb_status_lbl.setText("Verificando...")

        def worker() -> None:
            self._adb._last_device_check = 0.0
            state, serial = self._adb.get_connection_status()
            if state == "connected" and serial:
                model = self._adb.get_device_model(serial)
                label = f"{model} ({serial})" if model else serial
                self._usb_status_signal.emit("connected", f"Conectado: {label}")
            elif state == "unauthorized":
                self._usb_status_signal.emit(
                    "unauthorized",
                    "Celular detectado: acepta 'Permitir depuración USB' en tu Xiaomi.",
                )
            elif state == "no_adb":
                self._usb_status_signal.emit("error", "No se encontró adb.exe.")
            else:
                self._usb_status_signal.emit(
                    "disconnected",
                    "No conectado. Conecta el cable USB con Depuración USB activa.",
                )

        threading.Thread(target=worker, daemon=True).start()

    def _on_usb_status(self, state: str, msg: str) -> None:
        color_map = {
            "connected": "#5CE1A6",
            "unauthorized": "#F4C259",
            "disconnected": "#A0A0AE",
            "error": "#FF6B6B",
        }
        color = color_map.get(state, "#D4D4DC")
        self._usb_status_lbl.setStyleSheet(f"color: {color}; font-size: 11.5px; font-weight: 600;")
        self._usb_status_lbl.setText(msg)

    def _do_pair(self) -> None:
        host = self._pair_host.text().strip()
        code = self._pair_code.text().strip()
        if not host or not code:
            self._on_adb_result(False, "Ingresa IP:Puerto y el código de emparejamiento.")
            return
        self._status.setStyleSheet("color: #D4D4DC; font-size: 11.5px;")
        self._status.setText("Emparejando...")
        threading.Thread(
            target=lambda: self._result_signal.emit(*self._adb.pair_device(host, code)),
            daemon=True,
        ).start()

    def _do_connect(self) -> None:
        host = self._conn_host.text().strip()
        if not host:
            self._on_adb_result(False, "Ingresa la IP:Puerto para conectar.")
            return
        self._status.setStyleSheet("color: #D4D4DC; font-size: 11.5px;")
        self._status.setText("Conectando...")
        threading.Thread(
            target=lambda: self._result_signal.emit(*self._adb.connect_device(host)),
            daemon=True,
        ).start()

    def _on_adb_result(self, ok: bool, message: str) -> None:
        color = "#5CE1A6" if ok else "#FF6B6B"
        self._status.setStyleSheet(f"color: {color}; font-size: 11.5px;")
        self._status.setText(message)
        if ok:
            self._check_usb()
