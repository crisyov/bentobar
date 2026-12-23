"""Sakura Edition Settings & About dialog with 9 functional sections and live preview."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPainter, QPainterPath, QPen, QColor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src import APP_NAME, GITHUB_REPO, __version__
from src.config import AppConfig
from src.theme import (
    FONT_CSS_STACK,
    SAKURA_PINK,
    build_dialog_qss,
    get_theme_manager,
    qcolor_alpha,
    rgba_css,
)
from src.ui.widgets import SakuraEmblemWidget
from src.utils.resources import apply_win11_window_style, get_app_icon, get_brand_pixmap


class _SakuraPreviewCard(QWidget):
    """Live miniature preview of the compact BentoBar pill using active theme tokens."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(78)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        tok = get_theme_manager().tokens
        opacity = get_theme_manager().opacity
        radius = min(24.0, float(get_theme_manager().corner_radius))

        # Subtle nocturnal backdrop frame
        bg_rect = self.rect().adjusted(1, 1, -1, -1)
        painter.setPen(QPen(QColor(tok.border_subtle), 1.0))
        painter.setBrush(QColor(tok.surface_elevated))
        painter.drawRoundedRect(bg_rect, 14.0, 14.0)

        # Mini pill centered inside preview
        pw = min(250.0, float(self.width()) - 40.0)
        ph = 38.0
        px = (float(self.width()) - pw) / 2.0
        py = (float(self.height()) - ph) / 2.0
        pill = QPainterPath()
        pill.addRoundedRect(px, py, pw, ph, min(ph / 2.0, radius), min(ph / 2.0, radius))
        painter.setPen(QPen(QColor(tok.border), 1.0))
        painter.setBrush(qcolor_alpha(tok.background, opacity))
        painter.drawPath(pill)

        # Mini Sakura dot + clock text
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(tok.accent))
        painter.drawEllipse(int(px + 22), int(py + 13), 12, 12)
        painter.setPen(QColor(tok.text_primary))
        f = painter.font()
        f.setBold(True)
        f.setPointSizeF(10.5)
        painter.setFont(f)
        painter.drawText(int(px + 42), int(py + 24), "21:40  ·  Sakura")


class SettingsWindow(QDialog):
    """Unified Sakura Edition configuration and About window."""

    config_changed = Signal(object)  # emits AppConfig
    autostart_toggled = Signal(bool)
    open_audio_dialog_requested = Signal()
    open_adb_dialog_requested = Signal()
    open_floating_lyrics_requested = Signal()
    open_dnd_requested = Signal()
    check_updates_requested = Signal()

    SECTION_KEYS = (
        ("general", "General"),
        ("appearance", "Apariencia"),
        ("animations", "Animaciones"),
        ("clock", "Reloj"),
        ("multimedia", "Multimedia"),
        ("lyrics", "Letras y Romaji"),
        ("notifications", "Notificaciones"),
        ("performance", "Rendimiento"),
        ("about", "Acerca de"),
    )

    def __init__(
        self,
        cfg: AppConfig,
        autostart_enabled: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._cfg = cfg
        self._autostart_enabled = autostart_enabled
        self._loading = True

        self.setWindowTitle(f"Configuración — {APP_NAME} Sakura Edition")
        self.setWindowIcon(get_app_icon())
        self.setMinimumSize(780, 560)
        self.resize(840, 610)

        self._build_ui()
        self.applyTheme()
        get_theme_manager().theme_changed.connect(self.applyTheme)
        self._loading = False

    def open_section(self, key: str) -> None:
        for idx, (k, _label) in enumerate(self.SECTION_KEYS):
            if k == key:
                self._nav.setCurrentRow(idx)
                break
        self.show()
        self.raise_()
        self.activateWindow()

    def _build_ui(self) -> None:
        outer = QHBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(14)

        # ---- Left Sidebar ----
        sidebar = QFrame(self)
        sidebar.setObjectName("card")
        sidebar.setFixedWidth(198)
        sl = QVBoxLayout(sidebar)
        sl.setContentsMargins(10, 14, 10, 12)
        sl.setSpacing(10)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(8)
        self._side_emblem = SakuraEmblemWidget(size=24, parent=sidebar)
        self._side_title = QLabel(APP_NAME, sidebar)
        brand_row.addWidget(self._side_emblem)
        brand_row.addWidget(self._side_title, 1)
        sl.addLayout(brand_row)

        self._side_sub = QLabel("Sakura Edition", sidebar)
        sl.addWidget(self._side_sub)

        self._nav = QListWidget(sidebar)
        self._nav.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for _key, label in self.SECTION_KEYS:
            self._nav.addItem(QListWidgetItem(label))
        self._nav.setCurrentRow(0)
        self._nav.currentRowChanged.connect(self._on_nav_changed)
        sl.addWidget(self._nav, 1)

        close_btn = QPushButton("Cerrar", sidebar)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        sl.addWidget(close_btn)
        outer.addWidget(sidebar)

        # ---- Right Stacked Content ----
        self._stack = QStackedWidget(self)
        self._stack.addWidget(self._wrap_scroll(self._build_general_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_appearance_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_animations_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_clock_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_multimedia_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_lyrics_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_notifications_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_performance_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_about_page()))
        outer.addWidget(self._stack, 1)

    def _wrap_scroll(self, page: QWidget) -> QScrollArea:
        sc = QScrollArea(self)
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sc.setWidget(page)
        return sc

    def _make_page(self, heading: str, subtitle: str) -> tuple[QWidget, QVBoxLayout]:
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 4, 10, 12)
        lay.setSpacing(12)

        h = QLabel(heading, w)
        h.setProperty("role", "heading")
        s = QLabel(subtitle, w)
        s.setProperty("role", "subtitle")
        s.setWordWrap(True)
        lay.addWidget(h)
        lay.addWidget(s)
        return w, lay

    def _make_card(self, parent: QWidget) -> tuple[QFrame, QVBoxLayout]:
        c = QFrame(parent)
        c.setObjectName("card")
        cl = QVBoxLayout(c)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(10)
        return c, cl

    def _row_label(self, text: str, widget: QWidget, parent: QWidget) -> QHBoxLayout:
        r = QHBoxLayout()
        lbl = QLabel(text, parent)
        r.addWidget(lbl, 1)
        r.addWidget(widget)
        return r

    # ---- Pages ----

    def _build_general_page(self) -> QWidget:
        page, lay = self._make_page(
            "General",
            "Inicio automático, monitor activo y comportamiento base de BentoBar.",
        )
        card, cl = self._make_card(page)

        self._autostart_cb = QCheckBox("Iniciar BentoBar automáticamente con Windows", card)
        self._autostart_cb.setChecked(self._autostart_enabled)
        self._autostart_cb.toggled.connect(self.autostart_toggled.emit)
        cl.addWidget(self._autostart_cb)

        self._start_min_cb = QCheckBox("Iniciar minimizado en el indicador superior", card)
        self._start_min_cb.setChecked(self._cfg.start_minimized)
        self._start_min_cb.toggled.connect(lambda v: self._update_cfg(start_minimized=v))
        cl.addWidget(self._start_min_cb)

        self._pin_cb = QCheckBox("Mantener BentoBar fijado abierto", card)
        self._pin_cb.setChecked(self._cfg.pinned)
        self._pin_cb.toggled.connect(lambda v: self._update_cfg(pinned=v))
        cl.addWidget(self._pin_cb)

        self._mon_combo = QComboBox(card)
        for idx, scr in enumerate(QApplication.screens()):
            g = scr.geometry()
            self._mon_combo.addItem(f"Pantalla {idx + 1} ({g.width()}×{g.height()})", idx)
        cur_mon = max(0, min(self._cfg.monitor_index, max(0, self._mon_combo.count() - 1)))
        self._mon_combo.setCurrentIndex(cur_mon)
        self._mon_combo.currentIndexChanged.connect(
            lambda _: self._update_cfg(monitor_index=int(self._mon_combo.currentData() or 0))
        )
        cl.addLayout(self._row_label("Monitor", self._mon_combo, card))

        self._autohide_combo = QComboBox(card)
        for mins, txt in [(1, "1 minuto"), (2, "2 minutos"), (5, "5 minutos"), (0, "Nunca")]:
            self._autohide_combo.addItem(txt, mins)
        idx_ah = max(0, self._autohide_combo.findData(self._cfg.auto_hide_minutes))
        self._autohide_combo.setCurrentIndex(idx_ah)
        self._autohide_combo.currentIndexChanged.connect(
            lambda _: self._update_cfg(auto_hide_minutes=int(self._autohide_combo.currentData() or 0))
        )
        cl.addLayout(self._row_label("Auto-ocultar por inactividad", self._autohide_combo, card))

        self._browser_hide_cb = QCheckBox("Minimizar si hay pestañas del navegador o Explorador detrás", card)
        self._browser_hide_cb.setChecked(self._cfg.auto_hide_on_browser)
        self._browser_hide_cb.toggled.connect(lambda v: self._update_cfg(auto_hide_on_browser=v))
        cl.addWidget(self._browser_hide_cb)

        lay.addWidget(card)
        lay.addStretch(1)
        return page

    def _build_appearance_page(self) -> QWidget:
        page, lay = self._make_page(
            "Apariencia",
            "Identidad Sakura Nocturna con cambio instantáneo de tema, acento y proporciones.",
        )

        self._preview = _SakuraPreviewCard(page)
        lay.addWidget(self._preview)

        card, cl = self._make_card(page)

        self._theme_combo = QComboBox(card)
        for key, txt in [
            ("SakuraDark", "Sakura Dark (Oscuro)"),
            ("SakuraLight", "Sakura Light (Claro)"),
            ("System", "Seguir configuración de Windows"),
        ]:
            self._theme_combo.addItem(txt, key)
        self._theme_combo.setCurrentIndex(max(0, self._theme_combo.findData(self._cfg.theme_mode)))
        self._theme_combo.currentIndexChanged.connect(
            lambda _: self._update_cfg(theme_mode=str(self._theme_combo.currentData()))
        )
        cl.addLayout(self._row_label("Tema", self._theme_combo, card))

        self._scale_combo = QComboBox(card)
        for key, txt in [
            ("auto", "Auto"),
            ("small", "Small (100%)"),
            ("medium", "Medium (115%)"),
            ("large", "Large (130%)"),
            ("xlarge", "Extra Large (150%)"),
        ]:
            self._scale_combo.addItem(txt, key)
        self._scale_combo.setCurrentIndex(max(0, self._scale_combo.findData(self._cfg.notch_scale)))
        self._scale_combo.currentIndexChanged.connect(
            lambda _: self._update_cfg(notch_scale=str(self._scale_combo.currentData()))
        )
        cl.addLayout(self._row_label("Tamaño del notch", self._scale_combo, card))

        accent_row = QHBoxLayout()
        accent_row.addWidget(QLabel("Color de acento", card), 1)
        self._accent_pick_btn = QPushButton("Elegir color...", card)
        self._accent_pick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._accent_pick_btn.clicked.connect(self._pick_accent_color)
        self._accent_reset_btn = QPushButton("Sakura", card)
        self._accent_reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._accent_reset_btn.clicked.connect(lambda: self._update_cfg(accent_color=""))
        accent_row.addWidget(self._accent_pick_btn)
        accent_row.addWidget(self._accent_reset_btn)
        cl.addLayout(accent_row)

        self._opacity_slider = QSlider(Qt.Orientation.Horizontal, card)
        self._opacity_slider.setRange(70, 100)
        self._opacity_slider.setValue(int(round(self._cfg.bar_opacity * 100)))
        self._opacity_slider.setFixedWidth(180)
        self._opacity_slider.valueChanged.connect(
            lambda v: self._update_cfg(bar_opacity=v / 100.0)
        )
        cl.addLayout(self._row_label("Opacidad de la barra", self._opacity_slider, card))

        self._radius_slider = QSlider(Qt.Orientation.Horizontal, card)
        self._radius_slider.setRange(12, 28)
        self._radius_slider.setValue(int(self._cfg.corner_radius))
        self._radius_slider.setFixedWidth(180)
        self._radius_slider.valueChanged.connect(lambda v: self._update_cfg(corner_radius=v))
        cl.addLayout(self._row_label("Radio de esquinas", self._radius_slider, card))

        self._brand_cb = QCheckBox("Mostrar emblema Sakura en la barra compacta", card)
        self._brand_cb.setChecked(self._cfg.show_brand_icon)
        self._brand_cb.toggled.connect(lambda v: self._update_cfg(show_brand_icon=v))
        cl.addWidget(self._brand_cb)

        self._transp_cb = QCheckBox("Activar efectos de transparencia (Windows 11)", card)
        self._transp_cb.setChecked(self._cfg.enable_transparency)
        self._transp_cb.toggled.connect(lambda v: self._update_cfg(enable_transparency=v))
        cl.addWidget(self._transp_cb)

        lay.addWidget(card)
        lay.addStretch(1)
        return page

    def _build_animations_page(self) -> QWidget:
        page, lay = self._make_page(
            "Animaciones",
            "Transiciones fluidas y efectos sutiles Sakura con mínimo uso de CPU en reposo.",
        )
        card, cl = self._make_card(page)

        self._anim_cb = QCheckBox("Activar animaciones de expansión y cambio de vista", card)
        self._anim_cb.setChecked(self._cfg.animations_enabled)
        self._anim_cb.toggled.connect(lambda v: self._update_cfg(animations_enabled=v))
        cl.addWidget(self._anim_cb)

        self._speed_combo = QComboBox(card)
        for spd, txt in [(0.75, "Suave (0.75×)"), (1.0, "Normal (1.0×)"), (1.4, "Rápida (1.4×)")]:
            self._speed_combo.addItem(txt, spd)
        best_i = min(range(self._speed_combo.count()), key=lambda i: abs(float(self._speed_combo.itemData(i)) - self._cfg.animation_speed))
        self._speed_combo.setCurrentIndex(best_i)
        self._speed_combo.currentIndexChanged.connect(
            lambda _: self._update_cfg(animation_speed=float(self._speed_combo.currentData()))
        )
        cl.addLayout(self._row_label("Velocidad de animaciones", self._speed_combo, card))

        self._petals_cb = QCheckBox("Pétalos Sakura aislados al expandir o cambiar tema", card)
        self._petals_cb.setChecked(self._cfg.sakura_petals)
        self._petals_cb.toggled.connect(lambda v: self._update_cfg(sakura_petals=v))
        cl.addWidget(self._petals_cb)

        self._eq_cb = QCheckBox("Animar las tres barras del emblema Sakura al reproducir música", card)
        self._eq_cb.setChecked(self._cfg.equalizer_enabled)
        self._eq_cb.toggled.connect(lambda v: self._update_cfg(equalizer_enabled=v))
        cl.addWidget(self._eq_cb)

        self._reduced_cb = QCheckBox("Movimiento reducido (sin pétalos ni transiciones bruscas)", card)
        self._reduced_cb.setChecked(self._cfg.reduced_motion)
        self._reduced_cb.toggled.connect(lambda v: self._update_cfg(reduced_motion=v))
        cl.addWidget(self._reduced_cb)

        self._hover_spin = QSpinBox(card)
        self._hover_spin.setRange(0, 600)
        self._hover_spin.setSingleStep(20)
        self._hover_spin.setSuffix(" ms")
        self._hover_spin.setValue(int(self._cfg.hover_delay_ms))
        self._hover_spin.valueChanged.connect(lambda v: self._update_cfg(hover_delay_ms=int(v)))
        cl.addLayout(self._row_label("Retraso antes de expandir al pasar el cursor", self._hover_spin, card))

        lay.addWidget(card)
        lay.addStretch(1)
        return page

    def _build_clock_page(self) -> QWidget:
        page, lay = self._make_page(
            "Reloj",
            "Configura el formato de hora, segundos, fecha y día de la semana.",
        )
        card, cl = self._make_card(page)

        self._c24_cb = QCheckBox("Formato de 24 horas (ej. 21:40)", card)
        self._c24_cb.setChecked(self._cfg.clock_24h)
        self._c24_cb.toggled.connect(lambda v: self._update_cfg(clock_24h=v))
        cl.addWidget(self._c24_cb)

        self._csec_cb = QCheckBox("Mostrar segundos (actualiza cada segundo)", card)
        self._csec_cb.setChecked(self._cfg.clock_show_seconds)
        self._csec_cb.toggled.connect(lambda v: self._update_cfg(clock_show_seconds=v))
        cl.addWidget(self._csec_cb)

        self._cdate_cb = QCheckBox("Mostrar fecha en el encabezado del reproductor", card)
        self._cdate_cb.setChecked(self._cfg.clock_show_date)
        self._cdate_cb.toggled.connect(lambda v: self._update_cfg(clock_show_date=v))
        cl.addWidget(self._cdate_cb)

        self._cday_cb = QCheckBox("Mostrar día de la semana", card)
        self._cday_cb.setChecked(self._cfg.clock_show_weekday)
        self._cday_cb.toggled.connect(lambda v: self._update_cfg(clock_show_weekday=v))
        cl.addWidget(self._cday_cb)

        lay.addWidget(card)
        lay.addStretch(1)
        return page

    def _build_multimedia_page(self) -> QWidget:
        page, lay = self._make_page(
            "Multimedia",
            "Fuentes de reproducción (PC, USB-C, Bluetooth Audio Receiver) y conexiones móviles.",
        )
        card, cl = self._make_card(page)

        self._src_combo = QComboBox(card)
        for key, txt in [
            ("usb_pc", "Celular USB + PC (Recomendado oficina)"),
            ("adb", "Solo Celular por USB / ADB"),
            ("smtc", "Solo Reproductores de PC (SMTC)"),
            ("auto", "Audio Bluetooth / Shazam"),
        ]:
            self._src_combo.addItem(txt, key)
        self._src_combo.setCurrentIndex(max(0, self._src_combo.findData(self._cfg.source_mode)))
        self._src_combo.currentIndexChanged.connect(
            lambda _: self._update_cfg(source_mode=str(self._src_combo.currentData()))
        )
        cl.addLayout(self._row_label("Fuente preferida de metadatos", self._src_combo, card))

        self._audio_combo = QComboBox(card)
        for key, txt in [
            ("usb", "Cable USB-C (Automático)"),
            ("bluetooth", "Receptor Bluetooth integrado (A2DP)"),
            ("off", "Desactivado"),
        ]:
            self._audio_combo.addItem(txt, key)
        self._audio_combo.setCurrentIndex(max(0, self._audio_combo.findData(self._cfg.phone_audio_mode)))
        self._audio_combo.currentIndexChanged.connect(
            lambda _: self._update_cfg(phone_audio_mode=str(self._audio_combo.currentData()))
        )
        cl.addLayout(self._row_label("Audio del celular en PC", self._audio_combo, card))

        btns = QHBoxLayout()
        audio_btn = QPushButton("Configurar receptor de audio...", card)
        audio_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        audio_btn.clicked.connect(self.open_audio_dialog_requested.emit)
        adb_btn = QPushButton("Conexión USB / ADB Wi-Fi...", card)
        adb_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        adb_btn.clicked.connect(self.open_adb_dialog_requested.emit)
        btns.addWidget(audio_btn)
        btns.addWidget(adb_btn)
        btns.addStretch(1)
        cl.addLayout(btns)

        lay.addWidget(card)
        lay.addStretch(1)
        return page

    def _build_lyrics_page(self) -> QWidget:
        page, lay = self._make_page(
            "Letras y Romaji",
            "Personaliza la visualización de letras sincronizadas en japonés, coreano y Romaji.",
        )
        card, cl = self._make_card(page)

        self._lyr_en_cb = QCheckBox("Habilitar botón de letras en el reproductor", card)
        self._lyr_en_cb.setChecked(self._cfg.lyrics_enabled)
        self._lyr_en_cb.toggled.connect(lambda v: self._update_cfg(lyrics_enabled=v))
        cl.addWidget(self._lyr_en_cb)

        self._lyr_mode_combo = QComboBox(card)
        for key, txt in [
            ("both", "Original + Romaji debajo"),
            ("original", "Solo letra original"),
            ("romaji", "Solo Romaji"),
        ]:
            self._lyr_mode_combo.addItem(txt, key)
        self._lyr_mode_combo.setCurrentIndex(max(0, self._lyr_mode_combo.findData(self._cfg.lyrics_display_mode)))
        self._lyr_mode_combo.currentIndexChanged.connect(
            lambda _: self._on_lyrics_mode_changed(str(self._lyr_mode_combo.currentData()))
        )
        cl.addLayout(self._row_label("Modo de visualización", self._lyr_mode_combo, card))

        self._lyr_align_combo = QComboBox(card)
        self._lyr_align_combo.addItem("Centrado", "center")
        self._lyr_align_combo.addItem("Izquierda", "left")
        self._lyr_align_combo.setCurrentIndex(max(0, self._lyr_align_combo.findData(self._cfg.lyrics_alignment)))
        self._lyr_align_combo.currentIndexChanged.connect(
            lambda _: self._update_cfg(lyrics_alignment=str(self._lyr_align_combo.currentData()))
        )
        cl.addLayout(self._row_label("Alineación", self._lyr_align_combo, card))

        self._lyr_size_spin = QSpinBox(card)
        self._lyr_size_spin.setRange(11, 24)
        self._lyr_size_spin.setSuffix(" pt")
        self._lyr_size_spin.setValue(int(self._cfg.lyrics_font_size))
        self._lyr_size_spin.valueChanged.connect(lambda v: self._update_cfg(lyrics_font_size=int(v)))
        cl.addLayout(self._row_label("Tamaño de línea activa", self._lyr_size_spin, card))

        float_btn = QPushButton("Abrir / cerrar ventana de letra flotante", card)
        float_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        float_btn.clicked.connect(self.open_floating_lyrics_requested.emit)
        cl.addWidget(float_btn)

        lay.addWidget(card)
        lay.addStretch(1)
        return page

    def _build_notifications_page(self) -> QWidget:
        page, lay = self._make_page(
            "Notificaciones",
            "Captura de Windows y Microsoft Teams con privacidad y duración configurable.",
        )
        card, cl = self._make_card(page)

        self._cap_cb = QCheckBox("Capturar notificaciones de Windows y Teams en BentoBar", card)
        self._cap_cb.setChecked(self._cfg.capture_notifications)
        self._cap_cb.toggled.connect(lambda v: self._update_cfg(capture_notifications=v))
        cl.addWidget(self._cap_cb)

        self._supp_cb = QCheckBox("Ocultar popups nativos de abajo a la derecha", card)
        self._supp_cb.setChecked(self._cfg.suppress_windows_toasts)
        self._supp_cb.toggled.connect(lambda v: self._update_cfg(suppress_windows_toasts=v))
        cl.addWidget(self._supp_cb)

        self._priv_cb = QCheckBox("Ocultar contenido sensible (mostrar solo nombre de app)", card)
        self._priv_cb.setChecked(self._cfg.notif_hide_content)
        self._priv_cb.toggled.connect(lambda v: self._update_cfg(notif_hide_content=v))
        cl.addWidget(self._priv_cb)

        self._ndur_spin = QSpinBox(card)
        self._ndur_spin.setRange(2, 20)
        self._ndur_spin.setSuffix(" s")
        self._ndur_spin.setValue(int(self._cfg.notif_duration_sec))
        self._ndur_spin.valueChanged.connect(lambda v: self._update_cfg(notif_duration_sec=int(v)))
        cl.addLayout(self._row_label("Duración del banner momentáneo", self._ndur_spin, card))

        self._muted_edit = QLineEdit(card)
        self._muted_edit.setPlaceholderText("Ej: Spotify, Discord, Lightshot (separados por coma)")
        self._muted_edit.setText(", ".join(self._cfg.notif_muted_apps))
        self._muted_edit.editingFinished.connect(self._on_muted_apps_edited)
        cl.addWidget(QLabel("Aplicaciones silenciadas (no mostrar banner):", card))
        cl.addWidget(self._muted_edit)

        dnd_btn = QPushButton("Abrir 'No molestar' de Windows...", card)
        dnd_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        dnd_btn.clicked.connect(self.open_dnd_requested.emit)
        cl.addWidget(dnd_btn)

        lay.addWidget(card)
        lay.addStretch(1)
        return page

    def _build_performance_page(self) -> QWidget:
        page, lay = self._make_page(
            "Rendimiento",
            "Modo de bajo consumo y comportamiento automático durante videojuegos o pantalla completa.",
        )
        card, cl = self._make_card(page)

        self._perf_combo = QComboBox(card)
        self._perf_combo.addItem("Equilibrado (60 FPS en transiciones)", "Balanced")
        self._perf_combo.addItem("Bajo consumo (sin pétalos, menos animaciones)", "LowPower")
        self._perf_combo.setCurrentIndex(max(0, self._perf_combo.findData(self._cfg.performance_mode)))
        self._perf_combo.currentIndexChanged.connect(
            lambda _: self._update_cfg(performance_mode=str(self._perf_combo.currentData()))
        )
        cl.addLayout(self._row_label("Modo de rendimiento", self._perf_combo, card))

        self._fs_hide_cb = QCheckBox("Ocultar automáticamente durante pantalla completa o juegos", card)
        self._fs_hide_cb.setChecked(self._cfg.hide_in_fullscreen)
        self._fs_hide_cb.toggled.connect(lambda v: self._update_cfg(hide_in_fullscreen=v))
        cl.addWidget(self._fs_hide_cb)

        self._game_fx_cb = QCheckBox("Reducir efectos visuales cuando haya juegos activos", card)
        self._game_fx_cb.setChecked(self._cfg.reduce_effects_in_games)
        self._game_fx_cb.toggled.connect(lambda v: self._update_cfg(reduce_effects_in_games=v))
        cl.addWidget(self._game_fx_cb)

        self._pause_hidden_cb = QCheckBox("Pausar animaciones cuando el notch esté oculto", card)
        self._pause_hidden_cb.setChecked(self._cfg.pause_hidden_animations)
        self._pause_hidden_cb.toggled.connect(lambda v: self._update_cfg(pause_hidden_animations=v))
        cl.addWidget(self._pause_hidden_cb)

        lay.addWidget(card)
        lay.addStretch(1)
        return page

    def _build_about_page(self) -> QWidget:
        page, lay = self._make_page(
            "Acerca de",
            "Identidad oficial BentoBar — Sakura Edition.",
        )

        # Official 3:1 Banner preserving exact aspect ratio
        self._banner_lbl = QLabel(page)
        self._banner_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._banner_lbl.setMinimumHeight(170)
        self._banner_lbl.setMaximumHeight(200)
        banner_pm = get_brand_pixmap("Banner.png", max_w=588, max_h=196)
        if not banner_pm.isNull():
            self._banner_lbl.setPixmap(banner_pm)
        lay.addWidget(self._banner_lbl)

        card, cl = self._make_card(page)

        logo_row = QHBoxLayout()
        self._about_logo_lbl = QLabel(card)
        self._about_logo_lbl.setFixedHeight(48)
        logo_row.addWidget(self._about_logo_lbl)
        logo_row.addStretch(1)
        ver_lbl = QLabel(f"v{__version__} · Sakura Edition", card)
        ver_lbl.setFixedHeight(28)
        ver_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ver_lbl.setProperty("role", "accent_badge")
        logo_row.addWidget(ver_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        cl.addLayout(logo_row)

        desc = QLabel(
            "Barra interactiva compacta para Windows 11 inspirada en la estética Sakura nocturna: "
            "reloj digital, reproductor multimedia (PC, USB-C y Bluetooth A2DP nativo), "
            "letras sincronizadas con Romaji automático, mezclador de volumen y notificaciones.",
            card,
        )
        desc.setWordWrap(True)
        cl.addWidget(desc)

        credits_lbl = QLabel(
            f"Desarrollador: Cristhian (crisyov)   ·   Repositorio: https://github.com/{GITHUB_REPO}\n"
            "Créditos: PySide6, LRCLIB, pykakasi, korean-romanizer, PyAudioWPatch, pycaw, scrcpy y ADB.",
            card,
        )
        credits_lbl.setWordWrap(True)
        credits_lbl.setProperty("role", "muted")
        cl.addWidget(credits_lbl)

        btn_row = QHBoxLayout()
        self._about_upd_btn = QPushButton("Buscar actualizaciones", card)
        self._about_upd_btn.setObjectName("primary")
        self._about_upd_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._about_upd_btn.clicked.connect(self.check_updates_requested.emit)
        gh_btn = QPushButton("Abrir GitHub", card)
        gh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        gh_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(f"https://github.com/{GITHUB_REPO}")))
        btn_row.addWidget(self._about_upd_btn)
        btn_row.addWidget(gh_btn)
        btn_row.addStretch(1)
        cl.addLayout(btn_row)

        lay.addWidget(card)
        lay.addStretch(1)
        return page

    # ---- Handlers ----

    def _on_nav_changed(self, row: int) -> None:
        if 0 <= row < self._stack.count():
            self._stack.setCurrentIndex(row)

    def _update_cfg(self, **kwargs) -> None:
        if self._loading:
            return
        for k, v in kwargs.items():
            if hasattr(self._cfg, k):
                setattr(self._cfg, k, v)
        if any(k in kwargs for k in ("theme_mode", "accent_color", "bar_opacity", "corner_radius", "enable_transparency")):
            get_theme_manager().configure(
                mode=self._cfg.theme_mode,
                accent_override=self._cfg.accent_color,
                opacity=self._cfg.bar_opacity,
                corner_radius=self._cfg.corner_radius,
                transparency_enabled=self._cfg.enable_transparency,
                emit=True,
            )
        self.config_changed.emit(self._cfg)

    def _on_lyrics_mode_changed(self, mode: str) -> None:
        self._update_cfg(lyrics_display_mode=mode, romanize_lyrics=(mode != "original"))

    def _on_muted_apps_edited(self) -> None:
        raw = self._muted_edit.text()
        items = [s.strip() for s in raw.split(",") if s.strip()]
        self._update_cfg(notif_muted_apps=items)

    def _pick_accent_color(self) -> None:
        start = QColor(self._cfg.accent_color or SAKURA_PINK)
        color = QColorDialog.getColor(start, self, "Elegir color de acento Sakura")
        if color.isValid():
            self._update_cfg(accent_color=color.name().upper())

    def applyTheme(self, _tokens=None) -> None:
        tok = get_theme_manager().tokens
        extra = f"""
            QListWidget {{
                background: transparent;
                border: none;
                outline: 0;
                font-family: {FONT_CSS_STACK};
                font-size: 12.5px;
            }}
            QListWidget::item {{
                color: {tok.text_secondary};
                padding: 8px 10px;
                border-radius: 9px;
                margin-bottom: 2px;
            }}
            QListWidget::item:hover {{
                background: {tok.surface_hover};
                color: {tok.text_primary};
            }}
            QListWidget::item:selected {{
                background: {tok.surface_selected};
                color: {tok.accent};
                font-weight: 700;
            }}
            QLabel[role="heading"] {{
                color: {tok.text_primary};
                font-size: 20px;
                font-weight: 700;
            }}
            QLabel[role="subtitle"] {{
                color: {tok.text_secondary};
                font-size: 12.5px;
            }}
            QLabel[role="muted"] {{
                color: {tok.text_muted};
                font-size: 11px;
            }}
            QFrame#card QLabel[role="accent_badge"] {{
                background: {rgba_css(tok.accent, 0.18)};
                color: {tok.accent};
                border: 1px solid {rgba_css(tok.accent, 0.42)};
                border-radius: 10px;
                padding: 3px 10px;
                font-size: 11.5px;
                font-weight: 700;
            }}
        """
        self.setStyleSheet(build_dialog_qss(tok) + extra)
        self._side_title.setStyleSheet(f"color: {tok.text_primary}; font-size: 15px; font-weight: 700;")
        self._side_sub.setStyleSheet(f"color: {tok.accent}; font-size: 10.5px; font-weight: 600; padding-left: 2px;")

        logo_name = "Logo_dark.png" if tok.is_dark else "Logo.png"
        logo_pm = get_brand_pixmap(logo_name, max_w=170, max_h=44)
        if not logo_pm.isNull():
            self._about_logo_lbl.setPixmap(logo_pm)

        self._about_upd_btn.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {tok.accent};
                color: {tok.text_on_accent};
                border: none;
                border-radius: 8px;
                padding: 8px 16px;
                font-size: 12px;
                font-weight: 700;
            }}
            QPushButton:hover {{ background-color: {tok.accent_hover}; }}
            QPushButton:pressed {{ background-color: {tok.accent_pressed}; }}
            """
        )
        self._banner_lbl.setStyleSheet(
            f"background: {tok.surface}; border: 1px solid {tok.border_subtle}; border-radius: 14px; padding: 4px;"
        )
        self._preview.update()
        apply_win11_window_style(int(self.winId()), dark=tok.is_dark, mica=True)
