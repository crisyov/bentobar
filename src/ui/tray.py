"""System tray icon and Spanish settings menu for NusaMusic Notch."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from src import __version__


def _create_tray_icon() -> QIcon:
    """Render a crisp dark rounded-pill music icon for the Windows tray."""
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    p.setPen(QPen(QColor(255, 255, 255, 45), 2.0))
    p.setBrush(QColor("#0B0B10"))
    p.drawRoundedRect(4, 4, 56, 56, 16, 16)

    note_color = QColor("#5CE1A6")
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(note_color)
    p.drawEllipse(QPointF(23, 43), 5.5, 4.2)
    p.drawEllipse(QPointF(41, 39), 5.5, 4.2)

    pen = QPen(note_color, 3.6)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.drawLine(QPointF(27.5, 43), QPointF(27.5, 20))
    p.drawLine(QPointF(45.5, 39), QPointF(45.5, 16))
    p.drawLine(QPointF(27.5, 20), QPointF(45.5, 16))
    p.end()
    return QIcon(pm)


class NusaTrayIcon(QSystemTrayIcon):
    """System tray icon with quick actions, source selector, and clock/monitor options."""

    toggle_visible_requested = Signal()
    detect_now_requested = Signal()
    pin_toggled = Signal(bool)
    floating_lyrics_requested = Signal()
    romanize_toggled = Signal(bool)
    notifications_requested = Signal()
    volume_mixer_requested = Signal()
    capture_notifications_toggled = Signal(bool)
    suppress_toasts_toggled = Signal(bool)
    open_dnd_requested = Signal()
    auto_hide_changed = Signal(int)
    auto_hide_browser_toggled = Signal(bool)
    phone_audio_mode_changed = Signal(str)
    audio_dialog_requested = Signal()
    source_mode_changed = Signal(str)
    clock_format_changed = Signal(bool)
    notch_scale_changed = Signal(str)
    monitor_changed = Signal(int)
    autostart_toggled = Signal(bool)
    adb_dialog_requested = Signal()
    check_updates_requested = Signal()
    quit_requested = Signal()

    def __init__(
        self,
        clock_24h: bool = False,
        source_mode: str = "usb_pc",
        monitor_index: int = 0,
        pinned: bool = False,
        auto_hide_minutes: int = 2,
        auto_hide_on_browser: bool = True,
        capture_notifications: bool = True,
        suppress_toasts: bool = True,
        romanize_lyrics: bool = True,
        autostart_enabled: bool = False,
        phone_audio_mode: str = "usb",
        notch_scale: str = "auto",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(_create_tray_icon(), parent)
        self.setToolTip(f"BentoBar v{__version__} — Reloj, Música, Letras y Notificaciones")
        self._build_menu(
            clock_24h,
            source_mode,
            monitor_index,
            pinned,
            auto_hide_minutes,
            auto_hide_on_browser,
            capture_notifications,
            suppress_toasts,
            romanize_lyrics,
            autostart_enabled,
            phone_audio_mode,
            notch_scale,
        )
        self.activated.connect(self._on_activated)

    def _build_menu(
        self,
        clock_24h: bool,
        source_mode: str,
        monitor_index: int,
        pinned: bool,
        auto_hide_minutes: int,
        auto_hide_on_browser: bool,
        capture_notifications: bool,
        suppress_toasts: bool,
        romanize_lyrics: bool,
        autostart_enabled: bool,
        phone_audio_mode: str,
        notch_scale: str,
    ) -> None:
        menu = QMenu()

        show_act = QAction("Mostrar / Ocultar BentoBar", menu)
        show_act.triggered.connect(self.toggle_visible_requested.emit)
        menu.addAction(show_act)

        float_act = QAction("Abrir / Cerrar letra flotante", menu)
        float_act.triggered.connect(self.floating_lyrics_requested.emit)
        menu.addAction(float_act)

        mixer_act = QAction("Mezclador de volumen...", menu)
        mixer_act.triggered.connect(self.volume_mixer_requested.emit)
        menu.addAction(mixer_act)

        self._romaji_act = QAction("Letras en Romaji (Japonés / Coreano)", menu)
        self._romaji_act.setCheckable(True)
        self._romaji_act.setChecked(romanize_lyrics)
        self._romaji_act.toggled.connect(self.romanize_toggled.emit)
        menu.addAction(self._romaji_act)

        notif_act = QAction("Ver notificaciones", menu)
        notif_act.triggered.connect(self.notifications_requested.emit)
        menu.addAction(notif_act)

        detect_act = QAction("Actualizar / Detectar canción", menu)
        detect_act.triggered.connect(self.detect_now_requested.emit)
        menu.addAction(detect_act)

        self._pin_act = QAction("Fijar BentoBar abierto", menu)
        self._pin_act.setCheckable(True)
        self._pin_act.setChecked(pinned)
        self._pin_act.toggled.connect(self.pin_toggled.emit)
        menu.addAction(self._pin_act)

        menu.addSeparator()

        # Notifications submenu
        notif_menu = menu.addMenu("Notificaciones de Windows")
        self._cap_act = QAction("Mostrar notificaciones en BentoBar", notif_menu)
        self._cap_act.setCheckable(True)
        self._cap_act.setChecked(capture_notifications)
        self._cap_act.toggled.connect(self.capture_notifications_toggled.emit)
        notif_menu.addAction(self._cap_act)

        self._supp_act = QAction("Ocultar popups abajo a la derecha", notif_menu)
        self._supp_act.setCheckable(True)
        self._supp_act.setChecked(suppress_toasts)
        self._supp_act.toggled.connect(self.suppress_toasts_toggled.emit)
        notif_menu.addAction(self._supp_act)

        dnd_act = QAction("Abrir 'No molestar' de Windows...", notif_menu)
        dnd_act.triggered.connect(self.open_dnd_requested.emit)
        notif_menu.addAction(dnd_act)

        # Auto-hide submenu
        hide_menu = menu.addMenu("Auto-ocultar por inactividad")
        self._browser_hide_act = QAction("Minimizar si hay pestañas detrás", hide_menu)
        self._browser_hide_act.setCheckable(True)
        self._browser_hide_act.setChecked(auto_hide_on_browser)
        self._browser_hide_act.toggled.connect(self.auto_hide_browser_toggled.emit)
        hide_menu.addAction(self._browser_hide_act)
        hide_menu.addSeparator()

        hide_group = QActionGroup(hide_menu)
        hide_group.setExclusive(True)
        for mins, label in [(1, "1 minuto"), (2, "2 minutos"), (5, "5 minutos"), (0, "Nunca")]:
            act = QAction(label, hide_menu)
            act.setCheckable(True)
            act.setChecked(auto_hide_minutes == mins)
            act.triggered.connect(lambda checked, m=mins: self.auto_hide_changed.emit(m))
            hide_group.addAction(act)
            hide_menu.addAction(act)

        menu.addSeparator()

        # Source mode submenu
        src_menu = menu.addMenu("Fuente de música")
        src_group = QActionGroup(src_menu)
        src_group.setExclusive(True)
        sources = [
            ("usb_pc", "Celular USB + PC (Recomendado oficina)"),
            ("adb", "Solo Celular por USB / ADB"),
            ("smtc", "Solo Reproductores de PC (SMTC)"),
            ("auto", "Audio Bluetooth / Shazam (Sin bloqueo)"),
        ]
        for key, label in sources:
            act = QAction(label, src_menu)
            act.setCheckable(True)
            act.setChecked(source_mode == key)
            act.triggered.connect(lambda checked, k=key: self.source_mode_changed.emit(k))
            src_group.addAction(act)
            src_menu.addAction(act)

        # Phone audio bridge submenu (USB-C / Integrated Bluetooth Receiver)
        audio_menu = menu.addMenu("Audio del celular en PC")
        audio_group = QActionGroup(audio_menu)
        audio_group.setExclusive(True)
        self._phone_audio_actions: dict[str, QAction] = {}
        for key, label in [
            ("usb", "Cable USB-C (Automático)"),
            ("bluetooth", "Bluetooth integrado (A2DP)"),
            ("off", "Desactivado"),
        ]:
            act = QAction(label, audio_menu)
            act.setCheckable(True)
            act.setChecked(phone_audio_mode == key)
            act.triggered.connect(lambda checked, k=key: self.phone_audio_mode_changed.emit(k))
            audio_group.addAction(act)
            audio_menu.addAction(act)
            self._phone_audio_actions[key] = act

        audio_menu.addSeparator()
        audio_cfg_act = QAction("Configurar receptor de audio...", audio_menu)
        audio_cfg_act.triggered.connect(self.audio_dialog_requested.emit)
        audio_menu.addAction(audio_cfg_act)

        adb_act = QAction("Conexión USB / ADB Wi-Fi...", menu)
        adb_act.triggered.connect(self.adb_dialog_requested.emit)
        menu.addAction(adb_act)

        menu.addSeparator()

        # Clock format submenu
        clk_menu = menu.addMenu("Formato del reloj")
        clk_group = QActionGroup(clk_menu)
        clk_group.setExclusive(True)
        act_12 = QAction("12 horas (9:50 AM)", clk_menu)
        act_12.setCheckable(True)
        act_12.setChecked(not clock_24h)
        act_12.triggered.connect(lambda: self.clock_format_changed.emit(False))

        act_24 = QAction("24 horas (09:50)", clk_menu)
        act_24.setCheckable(True)
        act_24.setChecked(clock_24h)
        act_24.triggered.connect(lambda: self.clock_format_changed.emit(True))
        clk_group.addAction(act_12)
        clk_group.addAction(act_24)
        clk_menu.addAction(act_12)
        clk_menu.addAction(act_24)

        # Notch size submenu
        size_menu = menu.addMenu("Tamaño del notch")
        size_group = QActionGroup(size_menu)
        size_group.setExclusive(True)
        self._scale_actions: dict[str, QAction] = {}
        for key, label in [
            ("auto", "Auto"),
            ("small", "Small (100%)"),
            ("medium", "Medium (115%)"),
            ("large", "Large (130%)"),
            ("xlarge", "Extra Large (150%)"),
        ]:
            act = QAction(label, size_menu)
            act.setCheckable(True)
            act.setChecked(notch_scale == key)
            act.triggered.connect(lambda checked, k=key: self.notch_scale_changed.emit(k))
            size_group.addAction(act)
            size_menu.addAction(act)
            self._scale_actions[key] = act

        # Monitor submenu
        mon_menu = menu.addMenu("Monitor")
        mon_group = QActionGroup(mon_menu)
        mon_group.setExclusive(True)
        for idx, scr in enumerate(QApplication.screens()):
            geo = scr.geometry()
            act = QAction(f"Pantalla {idx + 1} ({geo.width()}×{geo.height()})", mon_menu)
            act.setCheckable(True)
            act.setChecked(idx == monitor_index)
            act.triggered.connect(lambda checked, i=idx: self.monitor_changed.emit(i))
            mon_group.addAction(act)
            mon_menu.addAction(act)

        menu.addSeparator()

        self._autostart_act = QAction("Iniciar con Windows", menu)
        self._autostart_act.setCheckable(True)
        self._autostart_act.setChecked(autostart_enabled)
        self._autostart_act.toggled.connect(self.autostart_toggled.emit)
        menu.addAction(self._autostart_act)

        upd_act = QAction(f"Buscar actualizaciones (v{__version__})...", menu)
        upd_act.triggered.connect(self.check_updates_requested.emit)
        menu.addAction(upd_act)

        quit_act = QAction("Salir", menu)
        quit_act.triggered.connect(self.quit_requested.emit)
        menu.addAction(quit_act)

        self._menu = menu
        self.setContextMenu(menu)

    def set_pinned_checked(self, pinned: bool) -> None:
        self._pin_act.blockSignals(True)
        self._pin_act.setChecked(pinned)
        self._pin_act.blockSignals(False)

    def set_suppress_toasts_checked(self, checked: bool) -> None:
        self._supp_act.blockSignals(True)
        self._supp_act.setChecked(checked)
        self._supp_act.blockSignals(False)

    def set_romanize_checked(self, checked: bool) -> None:
        self._romaji_act.blockSignals(True)
        self._romaji_act.setChecked(checked)
        self._romaji_act.blockSignals(False)

    def set_phone_audio_mode_checked(self, mode: str) -> None:
        for key, act in self._phone_audio_actions.items():
            act.blockSignals(True)
            act.setChecked(key == mode)
            act.blockSignals(False)

    def set_notch_scale_checked(self, mode: str) -> None:
        for key, act in self._scale_actions.items():
            act.blockSignals(True)
            act.setChecked(key == mode)
            act.blockSignals(False)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.toggle_visible_requested.emit()
