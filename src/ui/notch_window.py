"""Main NUSA-style Dynamic Island / Notch window with 60fps fluid animation, auto-hide, and notifications."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from datetime import datetime
from enum import Enum
import math
import os
import time
from typing import Optional

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.config import AppConfig
from src.models import LyricsData, NotificationItem, PlaybackState, TrackInfo
from src.theme import (
    FONT_CSS_STACK,
    get_theme_manager,
    is_windows_reduced_motion,
    make_font,
    qcolor_alpha,
    rgba_css,
)
from src.ui.lyrics_widget import SyncedLyricsWidget
from src.ui.notifications_widget import NotificationBannerWidget, NotificationCenterWidget
from src.ui.queue_widget import QueueWidget
from src.ui.volume_mixer_widget import VolumeMixerWidget
from src.ui.widgets import (
    BouncyCarouselWidget,
    EqualizerWidget,
    MarqueeLabel,
    MusicVisualizerWidget,
    NotchProgressBar,
    NusaIconButton,
    PageDotDockWidget,
    RoundedCoverLabel,
    SakuraEmblemWidget,
    SakuraPetalOverlay,
    UnreadNotifPill,
    UpdateBannerWidget,
)
from src.utils.volume import SystemVolumeController
from src.utils.window_detector import TabOverlapWatcher, is_fullscreen_app_active

_DAYS_ES = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
_MONTHS_ES = [
    "Ene", "Feb", "Mar", "Abr", "May", "Jun",
    "Jul", "Ago", "Sep", "Oct", "Nov", "Dic",
]


class NotchState(str, Enum):
    HIDDEN_STUB = "hidden_stub"
    COLLAPSED = "collapsed"
    MUSIC_PEEK = "music_peek"
    NOTIFICATION_TOAST = "notification_toast"
    UPDATE_BANNER = "update_banner"
    EXPANDED = "expanded"
    LYRICS = "lyrics"
    QUEUE = "queue"
    NOTIFICATIONS = "notifications"
    VOLUME_MIXER = "volume_mixer"


def _fmt_mmss(seconds: float) -> str:
    sec = max(0, int(seconds))
    m, s = divmod(sec, 60)
    return f"{m:02d}:{s:02d}"


def resolve_notch_scale(mode: str, screen_width: int) -> float:
    """Resolve user notch size preset ('auto'|'small'|'medium'|'large'|'xlarge') to a scale factor."""
    key = (mode or "auto").strip().lower()
    fixed = {
        "small": 1.00,
        "medium": 1.15,
        "large": 1.30,
        "xlarge": 1.50,
    }
    if key in fixed:
        return fixed[key]
    sw = max(800, int(screen_width or 1920))
    if sw <= 1600:
        return 1.00
    if sw <= 2000:
        return 1.08
    if sw <= 2800:
        return 1.18
    return 1.30


class _PlaceholderPage(QWidget):
    """Minimalist future-feature placeholder page inside the notch carousel."""

    def __init__(self, title: str, subtitle: str = "Próximamente", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setStyleSheet("background: transparent;")
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(16, 10, 16, 10)
        self._lay.setSpacing(6)
        self._lay.addStretch(1)

        self._card = QFrame(self)
        self._card_lay = QVBoxLayout(self._card)
        self._card_lay.setContentsMargins(18, 20, 18, 20)
        self._card_lay.setSpacing(4)

        self._t_lbl = QLabel(title, self._card)
        self._t_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._s_lbl = QLabel(subtitle, self._card)
        self._s_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._card_lay.addWidget(self._t_lbl)
        self._card_lay.addWidget(self._s_lbl)
        self._lay.addWidget(self._card)
        self._lay.addStretch(1)
        self.setScale(1.0)

    def setScale(self, scale: float) -> None:
        s = max(0.8, float(scale))
        self._lay.setContentsMargins(int(round(16 * s)), int(round(10 * s)), int(round(16 * s)), int(round(10 * s)))
        self._card.setStyleSheet(
            f"QFrame {{ background: rgba(255,255,255,0.035); "
            f"border: 1px dashed rgba(255,255,255,0.12); border-radius: {int(round(16 * s))}px; }}"
        )
        self._card_lay.setContentsMargins(int(round(18 * s)), int(round(20 * s)), int(round(18 * s)), int(round(20 * s)))
        self._t_lbl.setStyleSheet(
            "background: transparent; border: none; color: #E4E4EE; "
            f"font-family: 'Segoe UI'; font-size: {round(14.0 * s, 1)}px; font-weight: 700;"
        )
        self._s_lbl.setStyleSheet(
            "background: transparent; border: none; color: #7C7C8E; "
            f"font-family: 'Segoe UI'; font-size: {round(11.5 * s, 1)}px; font-weight: 500;"
        )


class NusaNotchWindow(QWidget):
    """Frameless fixed-canvas NUSA notch with fluid 60fps animation, auto-hide, music, lyrics & notifications."""

    detect_requested = Signal()
    playback_command = Signal(str)
    like_toggled = Signal()
    seek_requested = Signal(float)
    seek_relative_requested = Signal(float)
    shuffle_toggled = Signal()
    repeat_toggled = Signal()
    queue_refresh_requested = Signal()
    queue_item_selected = Signal(int)
    pin_changed = Signal(bool)
    lyrics_offset_changed = Signal(float)
    romanize_toggled = Signal(bool)
    detach_lyrics_requested = Signal()
    notifications_opened = Signal()
    notification_dismissed = Signal(int)
    notifications_cleared = Signal()
    suppress_toasts_toggled = Signal(bool)
    open_dnd_requested = Signal()
    update_notification_clicked = Signal()
    update_now_requested = Signal()
    audio_bridge_requested = Signal()
    settings_requested = Signal()

    BASE_CANVAS_W = 540
    BASE_CANVAS_H = 512

    BASE_EAR_W = 14
    BASE_STUB_W = 68
    BASE_STUB_H = 8
    BASE_STUB_MUSIC_W = 86
    BASE_STUB_MUSIC_H = 14
    BASE_COLLAPSED_IDLE_W = 192
    BASE_COLLAPSED_ACTIVE_W = 254
    BASE_COLLAPSED_H = 38
    BASE_PEEK_W = 368
    BASE_PEEK_H = 74
    BASE_UPDATE_W = 468
    BASE_UPDATE_H = 68
    BASE_TOAST_W = 516
    BASE_TOAST_H = 114
    BASE_EXPANDED_W = 486
    BASE_EXPANDED_H = 190
    BASE_CAROUSEL_H = 152
    BASE_DRAWER_H = 472

    CANVAS_W = BASE_CANVAS_W
    CANVAS_H = BASE_CANVAS_H
    EAR_W = BASE_EAR_W
    STUB_W = BASE_STUB_W
    STUB_H = BASE_STUB_H
    STUB_MUSIC_W = BASE_STUB_MUSIC_W
    STUB_MUSIC_H = BASE_STUB_MUSIC_H
    COLLAPSED_IDLE_W = BASE_COLLAPSED_IDLE_W
    COLLAPSED_ACTIVE_W = BASE_COLLAPSED_ACTIVE_W
    COLLAPSED_H = BASE_COLLAPSED_H
    PEEK_W = BASE_PEEK_W
    PEEK_H = BASE_PEEK_H
    UPDATE_W = BASE_UPDATE_W
    UPDATE_H = BASE_UPDATE_H
    TOAST_W = BASE_TOAST_W
    TOAST_H = BASE_TOAST_H
    EXPANDED_W = BASE_EXPANDED_W
    EXPANDED_H = BASE_EXPANDED_H
    DRAWER_H = BASE_DRAWER_H

    def __init__(
        self,
        clock_24h: bool = False,
        monitor_index: int = 0,
        pinned: bool = False,
        lyrics_offset: float = 0.0,
        romanize_lyrics: bool = True,
        auto_hide_minutes: int = 2,
        suppress_toasts: bool = True,
        auto_hide_on_browser: bool = True,
        notch_scale: str = "auto",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._clock_24h = clock_24h
        self._monitor_index = monitor_index
        self._notch_scale_mode = notch_scale or "auto"
        self._scale = 1.0
        self._pinned = pinned
        self._auto_hide_minutes = auto_hide_minutes
        self._auto_hide_on_browser = auto_hide_on_browser
        self._source_mode = "usb_pc"
        self._state = NotchState.COLLAPSED
        self._track = TrackInfo()
        self._lyrics_open = False
        self._status_hint = ""
        self._unread_count = 0
        self._unread_accent_color = "#F69BCC"
        self._update_in_progress = False
        self._hdr_dot_bg = "#191321"
        self._hdr_dot_border = "#F69BCC"
        self._placeholder_pages: list[_PlaceholderPage] = []
        self._volume_ctrl = SystemVolumeController()

        # Sakura Edition preferences state
        self._show_brand_icon = True
        self._animations_enabled = True
        self._animation_speed = 1.0
        self._sakura_petals_enabled = True
        self._equalizer_enabled = True
        self._reduced_motion = False
        self._clock_show_seconds = False
        self._clock_show_date = True
        self._clock_show_weekday = True
        self._lyrics_enabled = True
        self._notif_duration_sec = 6
        self._notif_muted_apps: set[str] = set()
        self._performance_mode = "Balanced"
        self._hide_in_fullscreen = True
        self._reduce_effects_in_games = True
        self._pause_hidden_animations = True
        self._hidden_by_fullscreen = False
        self._fullscreen_active = False

        # Activity / auto-hide / browser-overlap / peek tracking
        self._last_activity_mono = time.monotonic()
        self._last_clock_hour = datetime.now().hour
        self._cursor_inside = False
        self._browser_overlap_active = False
        self._hidden_by_browser = False
        self._last_peeked_track_key = ""
        self._was_playing_for_peek = False
        self._mouse_btn_was_down = False
        self._get_async_key_state = self._init_async_key_state()

        # 60fps fluid physics state
        self._cur_w = float(self.COLLAPSED_IDLE_W)
        self._cur_h = float(self.COLLAPSED_H)
        self._cur_br = 17.0
        self._cur_ear = 11.0
        self._target_w = float(self.COLLAPSED_IDLE_W)
        self._target_h = float(self.COLLAPSED_H)
        self._target_br = 17.0
        self._target_ear = 11.0
        self._last_anim_mono = time.monotonic()

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(self.CANVAS_W, self.CANVAS_H)

        self._build_ui(lyrics_offset, romanize_lyrics, suppress_toasts)
        self._setup_timers()
        self._tab_watcher = TabOverlapWatcher(enabled=auto_hide_on_browser, parent=self)
        self._tab_watcher.overlap_changed.connect(
            self._on_tab_overlap_changed,
            Qt.ConnectionType.QueuedConnection,
        )
        self._apply_scale_metrics(immediate=True)
        self.apply_theme()
        get_theme_manager().theme_changed.connect(self._on_theme_changed)
        self._update_clock()
        self._apply_state_immediate(NotchState.COLLAPSED)
        self._sync_tab_watcher_params()
        self._tab_watcher.start()

    def _build_ui(self, lyrics_offset: float, romanize_lyrics: bool, suppress_toasts: bool) -> None:
        # Positioned dynamically inside the animated pill bounds
        self._pill_host = QWidget(self)
        self._pill_host.setStyleSheet("background: transparent;")
        root = QVBoxLayout(self._pill_host)
        self._root_layout = root
        root.setContentsMargins(14, 0, 14, 8)
        root.setSpacing(0)

        self._host_opacity = QGraphicsOpacityEffect(self._pill_host)
        self._host_opacity.setOpacity(1.0)
        self._pill_host.setGraphicsEffect(self._host_opacity)

        # ---- 1. COLLAPSED BAR ----
        self._collapsed_bar = QWidget(self._pill_host)
        self._collapsed_bar.setFixedHeight(self.COLLAPSED_H)
        cl = QHBoxLayout(self._collapsed_bar)
        cl.setContentsMargins(2, 0, 2, 0)
        cl.setSpacing(8)

        self._mini_dot = SakuraEmblemWidget(size=18, parent=self._collapsed_bar)

        self._mini_cover = RoundedCoverLabel(radius=5, parent=self._collapsed_bar)
        self._mini_cover.setFixedSize(21, 21)
        self._mini_cover.hide()

        self._mini_clock = QLabel("9:50 AM", self._collapsed_bar)
        self._mini_clock.setStyleSheet(
            "color: #FFFFFF; font-family: 'Segoe UI'; font-size: 14.5px; font-weight: 700;"
        )
        self._mini_clock.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._mini_eq = EqualizerWidget(self._collapsed_bar)
        self._mini_eq.hide()

        self._mini_unread_badge = UnreadNotifPill(self._collapsed_bar)
        self._mini_unread_badge.clicked.connect(self.open_notifications)

        cl.addStretch(1)
        cl.addWidget(self._mini_dot)
        cl.addWidget(self._mini_cover)
        cl.addWidget(self._mini_clock)
        cl.addWidget(self._mini_eq)
        cl.addWidget(self._mini_unread_badge)
        cl.addStretch(1)
        root.addWidget(self._collapsed_bar)

        # ---- 1b. MOMENTARY NOW PLAYING PEEK ----
        self._music_peek_bar = QWidget(self._pill_host)
        self._music_peek_bar.setFixedHeight(self.PEEK_H - 10)
        pl = QHBoxLayout(self._music_peek_bar)
        pl.setContentsMargins(2, 6, 4, 2)
        pl.setSpacing(12)

        self._peek_cover = RoundedCoverLabel(radius=10, parent=self._music_peek_bar)
        self._peek_cover.setFixedSize(48, 48)

        peek_meta = QVBoxLayout()
        peek_meta.setContentsMargins(0, 2, 0, 2)
        peek_meta.setSpacing(2)

        self._peek_title = MarqueeLabel(self._music_peek_bar)
        self._peek_title.setMinimumHeight(22)
        self._peek_title.setCustomFont(QFont("Segoe UI", 13.0, QFont.Weight.Bold))
        self._peek_title.setTextColor(QColor("#FFFFFF"))

        self._peek_artist = MarqueeLabel(self._music_peek_bar)
        self._peek_artist.setMinimumHeight(18)
        self._peek_artist.setCustomFont(QFont("Segoe UI", 10.5, QFont.Weight.Normal))
        self._peek_artist.setTextColor(QColor("#A8A8B6"))

        peek_meta.addWidget(self._peek_title)
        peek_meta.addWidget(self._peek_artist)

        self._peek_eq = EqualizerWidget(self._music_peek_bar)
        self._peek_eq.setFixedSize(22, 16)

        pl.addWidget(self._peek_cover)
        pl.addLayout(peek_meta, 1)
        pl.addWidget(self._peek_eq)
        self._music_peek_bar.hide()
        root.addWidget(self._music_peek_bar)

        # ---- 2. MOMENTARY NOTIFICATION TOAST ----
        self._toast_banner = NotificationBannerWidget(self._pill_host)
        self._toast_banner.clicked_item.connect(self._on_toast_clicked)
        self._toast_banner.dismiss_clicked.connect(self._on_toast_dismissed)
        self._toast_banner.hide()
        root.addWidget(self._toast_banner)

        # ---- 2b. COMPACT NUSA-STYLE UPDATE BANNER ----
        self._update_banner = UpdateBannerWidget(self._pill_host)
        self._update_banner.setFixedHeight(self.UPDATE_H - 10)
        self._update_banner.later_clicked.connect(self._on_update_later_clicked)
        self._update_banner.update_clicked.connect(self._on_update_now_clicked)
        self._update_banner.hide()
        root.addWidget(self._update_banner)

        # ---- 3. SHARED TOP CLOCK HEADER (for EXPANDED, LYRICS, NOTIFICATIONS) ----
        self._header_bar = QWidget(self._pill_host)
        self._header_bar.setFixedHeight(32)
        hl = QHBoxLayout(self._header_bar)
        hl.setContentsMargins(2, 8, 2, 0)
        hl.setSpacing(6)

        self._hdr_dot = QLabel(self._header_bar)
        self._hdr_dot.setFixedSize(11, 11)
        self._hdr_dot.setStyleSheet(
            "background-color: #1B2838; border: 2px solid #4C88D0; border-radius: 5px;"
        )

        self._hdr_datetime = QLabel("", self._header_bar)
        self._hdr_datetime.setStyleSheet(
            "color: #ECECF3; font-family: 'Segoe UI'; font-size: 13px; font-weight: 600;"
        )

        self._source_badge = QLabel("", self._header_bar)
        self._source_badge.setStyleSheet(
            "background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.08); "
            "color: #C8C8D6; border-radius: 7px; padding: 2px 8px; font-size: 10px; font-weight: 600;"
        )
        self._source_badge.hide()

        util_capsule = QFrame(self._header_bar)
        util_capsule.setStyleSheet(
            "QFrame { background: rgba(255,255,255,0.05); "
            "border: 1px solid rgba(255,255,255,0.06); border-radius: 12px; }"
        )
        ul = QHBoxLayout(util_capsule)
        ul.setContentsMargins(4, 1, 4, 1)
        ul.setSpacing(2)

        self._bell_btn = NusaIconButton("bell", size=24, parent=util_capsule)
        self._bell_btn.setToolTip("Ver notificaciones de Windows")
        self._bell_btn.clicked.connect(self._toggle_notifications_panel)

        self._detect_btn = NusaIconButton("detect", size=24, parent=util_capsule)
        self._detect_btn.setToolTip("Actualizar estado de música")
        self._detect_btn.clicked.connect(self.detect_requested.emit)

        self._pin_btn = NusaIconButton("pin", size=24, parent=util_capsule)
        self._pin_btn.setToolTip("Fijar notch abierto")
        self._pin_btn.setActive(self._pinned)
        self._pin_btn.clicked.connect(self._toggle_pin)

        ul.addWidget(self._bell_btn)
        ul.addWidget(self._detect_btn)
        ul.addWidget(self._pin_btn)

        hl.addWidget(self._hdr_dot)
        hl.addWidget(self._hdr_datetime)
        hl.addStretch(1)
        hl.addWidget(self._source_badge)
        hl.addWidget(util_capsule)
        self._header_bar.hide()
        root.addWidget(self._header_bar)

        # ---- 4. EXPANDED CAROUSEL (Page 0 = Music Player, Pages 1-4 = Future Placeholders) ----
        self._carousel_wrap = QWidget(self._pill_host)
        cw_lay = QVBoxLayout(self._carousel_wrap)
        cw_lay.setContentsMargins(0, 0, 0, 0)
        cw_lay.setSpacing(0)

        carousel_row = QHBoxLayout()
        self._carousel_row = carousel_row
        carousel_row.setContentsMargins(0, 0, 0, 0)
        carousel_row.setSpacing(2)

        self._page_prev_btn = NusaIconButton("chevron_left", size=22, parent=self._carousel_wrap)
        self._page_prev_btn.setToolTip("Página anterior")
        self._page_prev_btn.clicked.connect(lambda: self._switch_carousel_page(-1))

        self._carousel = BouncyCarouselWidget(self._carousel_wrap)
        self._carousel.setFixedHeight(self.BASE_CAROUSEL_H)

        self._page_next_btn = NusaIconButton("chevron_right", size=22, parent=self._carousel_wrap)
        self._page_next_btn.setToolTip("Siguiente página")
        self._page_next_btn.clicked.connect(lambda: self._switch_carousel_page(1))

        carousel_row.addWidget(self._page_prev_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        carousel_row.addWidget(self._carousel, 1)
        carousel_row.addWidget(self._page_next_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        cw_lay.addLayout(carousel_row)

        self._player_body = QWidget(self._carousel)
        el = QVBoxLayout(self._player_body)
        self._player_layout = el
        el.setContentsMargins(6, 10, 6, 2)
        el.setSpacing(9)

        # Zone A: Compact NUSA-style Cover + Inline Clock/Actions + Title/Artist
        top_row = QHBoxLayout()
        self._top_row = top_row
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(12)

        self._cover = RoundedCoverLabel(radius=14, parent=self._player_body)
        self._cover.setFixedSize(64, 64)
        top_row.addWidget(self._cover, 0, Qt.AlignmentFlag.AlignVCenter)

        info_col = QVBoxLayout()
        self._info_col = info_col
        info_col.setContentsMargins(0, 0, 0, 0)
        info_col.setSpacing(2)

        # Row 1: Inline clock dot + date/time + compact utility icons
        hdr_inline = QHBoxLayout()
        self._hdr_inline = hdr_inline
        hdr_inline.setContentsMargins(0, 0, 0, 0)
        hdr_inline.setSpacing(5)

        self._player_hdr_dot = QLabel(self._player_body)
        self._player_hdr_dot.setFixedSize(10, 10)
        self._player_hdr_dot.setStyleSheet(
            "background-color: #1B2838; border: 2px solid #4C88D0; border-radius: 5px;"
        )

        self._player_hdr_datetime = QLabel("", self._player_body)
        self._player_hdr_datetime.setStyleSheet(
            "color: #ECECF3; font-family: 'Segoe UI'; font-size: 12.5px; font-weight: 500;"
        )

        self._player_source_badge = QLabel("", self._player_body)
        self._player_source_badge.hide()

        self._player_bell_btn = NusaIconButton("bell", size=22, parent=self._player_body)
        self._player_bell_btn.setToolTip("Ver notificaciones de Windows")
        self._player_bell_btn.clicked.connect(self._toggle_notifications_panel)

        self._audio_btn = NusaIconButton("headphones", size=22, parent=self._player_body)
        self._audio_btn.setToolTip("Audio del celular en PC (USB-C / Bluetooth)")
        self._audio_btn.clicked.connect(self.audio_bridge_requested.emit)

        self._player_detect_btn = NusaIconButton("detect", size=22, parent=self._player_body)
        self._player_detect_btn.setToolTip("Actualizar estado de música")
        self._player_detect_btn.clicked.connect(self.detect_requested.emit)

        self._player_pin_btn = NusaIconButton("pin", size=22, parent=self._player_body)
        self._player_pin_btn.setToolTip("Fijar notch abierto")
        self._player_pin_btn.setActive(self._pinned)
        self._player_pin_btn.clicked.connect(self._toggle_pin)

        self._player_settings_btn = NusaIconButton("settings", size=22, parent=self._player_body)
        self._player_settings_btn.setToolTip("Configuración y Acerca de BentoBar")
        self._player_settings_btn.clicked.connect(self.settings_requested.emit)

        hdr_inline.addWidget(self._player_hdr_dot)
        hdr_inline.addWidget(self._player_hdr_datetime)
        hdr_inline.addStretch(1)
        hdr_inline.addWidget(self._player_bell_btn)
        hdr_inline.addWidget(self._audio_btn)
        hdr_inline.addWidget(self._player_detect_btn)
        hdr_inline.addWidget(self._player_settings_btn)
        hdr_inline.addWidget(self._player_pin_btn)
        info_col.addLayout(hdr_inline)

        # Row 2: Title + Like heart
        title_row = QHBoxLayout()
        self._title_row = title_row
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(6)

        self._title_lbl = MarqueeLabel(self._player_body)
        self._title_lbl.setMinimumHeight(23)
        tf = QFont("Segoe UI")
        tf.setPointSizeF(14.0)
        tf.setWeight(QFont.Weight.Bold)
        self._title_lbl.setCustomFont(tf)
        self._title_lbl.setTextColor(QColor("#FFFFFF"))
        self._title_lbl.setText("Sin reproducción")

        self._like_btn = NusaIconButton("heart", size=26, parent=self._player_body)
        self._like_btn.setToolTip("Agregar a Me gusta")
        self._like_btn.clicked.connect(self._on_like_clicked)
        self._like_btn.hide()

        title_row.addWidget(self._title_lbl, 1)
        title_row.addWidget(self._like_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        info_col.addLayout(title_row)

        # Row 3: Artist
        self._artist_lbl = MarqueeLabel(self._player_body)
        self._artist_lbl.setMinimumHeight(18)
        af = QFont("Segoe UI")
        af.setPointSizeF(11.0)
        self._artist_lbl.setCustomFont(af)
        self._artist_lbl.setTextColor(QColor("#9A9AA8"))
        self._artist_lbl.setText("Conecta tu celular por USB o reproduce música")
        info_col.addWidget(self._artist_lbl)

        top_row.addLayout(info_col, 1)
        top_row.setAlignment(info_col, Qt.AlignmentFlag.AlignVCenter)
        el.addLayout(top_row)

        # Off-screen spectrum engine (bars render ONLY in minimized HIDDEN_STUB)
        self._visualizer = MusicVisualizerWidget(num_bars=32, parent=self)
        self._visualizer.hide()

        # Zone B: Interactive Apple-style scrubber row
        prog_row = QHBoxLayout()
        self._prog_row = prog_row
        prog_row.setSpacing(8)

        time_style = "color: #8E8E9E; font-family: 'Segoe UI'; font-size: 11px; font-weight: 600;"
        self._elapsed_lbl = QLabel("00:00", self._player_body)
        self._elapsed_lbl.setStyleSheet(time_style)
        self._elapsed_lbl.setFixedWidth(38)

        self._progress_bar = NotchProgressBar(self._player_body)
        self._progress_bar.scrub_preview.connect(self._on_scrub_preview)
        self._progress_bar.seek_requested.connect(self._on_seek_requested)

        self._rem_lbl = QLabel("-00:00", self._player_body)
        self._rem_lbl.setStyleSheet(time_style)
        self._rem_lbl.setFixedWidth(44)
        self._rem_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        prog_row.addWidget(self._elapsed_lbl)
        prog_row.addWidget(self._progress_bar, 1)
        prog_row.addWidget(self._rem_lbl)
        el.addLayout(prog_row)

        # Zone C: Single clean Controls row ([Lyrics] [Queue]  [Shuffle][-10][Prev][Play][Next][+10][Repeat]  [Volume])
        ctrl_row = QHBoxLayout()
        self._ctrl_row = ctrl_row
        ctrl_row.setContentsMargins(0, 0, 0, 0)
        ctrl_row.setSpacing(6)

        self._lyrics_btn = NusaIconButton("lyrics", size=28, parent=self._player_body)
        self._lyrics_btn.setToolTip("Mostrar / ocultar letra sincronizada")
        self._lyrics_btn.clicked.connect(self._toggle_lyrics)

        self._queue_btn = NusaIconButton("queue", size=26, parent=self._player_body)
        self._queue_btn.setToolTip("Ver cola de reproducción del celular")
        self._queue_btn.clicked.connect(self._toggle_queue)

        self._shuffle_btn = NusaIconButton("shuffle", size=26, parent=self._player_body)
        self._shuffle_btn.setToolTip("Aleatorio")
        self._shuffle_btn.clicked.connect(self.shuffle_toggled.emit)
        self._shuffle_btn.hide()

        self._back10_btn = NusaIconButton("back10", size=26, parent=self._player_body)
        self._back10_btn.setToolTip("Retroceder 10 segundos")
        self._back10_btn.clicked.connect(lambda: self.seek_relative_requested.emit(-10.0))
        self._back10_btn.hide()

        self._prev_btn = NusaIconButton("prev", size=28, parent=self._player_body)
        self._prev_btn.clicked.connect(lambda: self.playback_command.emit("prev"))

        self._play_btn = NusaIconButton(
            "play", size=36, parent=self._player_body, hero_circle=True
        )
        self._play_btn.clicked.connect(lambda: self.playback_command.emit("play_pause"))

        self._next_btn = NusaIconButton("next", size=28, parent=self._player_body)
        self._next_btn.clicked.connect(lambda: self.playback_command.emit("next"))

        self._fwd10_btn = NusaIconButton("fwd10", size=26, parent=self._player_body)
        self._fwd10_btn.setToolTip("Adelantar 10 segundos")
        self._fwd10_btn.clicked.connect(lambda: self.seek_relative_requested.emit(10.0))
        self._fwd10_btn.hide()

        self._repeat_btn = NusaIconButton("repeat", size=26, parent=self._player_body)
        self._repeat_btn.setToolTip("Repetir")
        self._repeat_btn.clicked.connect(self.repeat_toggled.emit)
        self._repeat_btn.hide()

        self._detect_pill = QPushButton("Actualizar", self._player_body)
        self._detect_pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self._detect_pill.setFixedHeight(26)
        self._detect_pill.setStyleSheet(
            """
            QPushButton {
                background-color: rgba(255, 255, 255, 0.08);
                color: #DCDCE6;
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 13px;
                padding: 0 13px;
                font-family: 'Segoe UI';
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 0.16);
                color: #FFFFFF;
            }
            """
        )
        self._detect_pill.clicked.connect(self.detect_requested.emit)

        self._vol_btn = NusaIconButton("volume", size=28, parent=self._player_body)
        self._vol_btn.setToolTip("Mezclador de volumen (clic derecho para silenciar)")
        self._vol_btn.clicked.connect(self._toggle_volume_mixer)
        self._vol_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._vol_btn.customContextMenuRequested.connect(self._toggle_mute)

        ctrl_row.addWidget(self._lyrics_btn)
        ctrl_row.addWidget(self._queue_btn)
        ctrl_row.addStretch(1)
        ctrl_row.addWidget(self._shuffle_btn)
        ctrl_row.addWidget(self._back10_btn)
        ctrl_row.addWidget(self._prev_btn)
        ctrl_row.addWidget(self._play_btn)
        ctrl_row.addWidget(self._next_btn)
        ctrl_row.addWidget(self._fwd10_btn)
        ctrl_row.addWidget(self._repeat_btn)
        ctrl_row.addWidget(self._detect_pill)
        ctrl_row.addStretch(1)
        ctrl_row.addWidget(self._vol_btn)
        el.addLayout(ctrl_row)

        # Populate carousel: Page 0 = Music Player, Pages 1-4 = future placeholders
        self._carousel.addPage(self._player_body)
        for p_title in ("Temporizador", "Recordatorios", "Bandeja rápida", "Tareas"):
            page = _PlaceholderPage(p_title, "Próximamente")
            self._placeholder_pages.append(page)
            self._carousel.addPage(page)

        # Hover-expanding bottom page indicator pill (dots -> icons)
        self._page_dock = PageDotDockWidget(num_pages=5, parent=self._carousel_wrap)
        self._page_dock.page_selected.connect(self._select_carousel_page)
        self._page_dock.settings_clicked.connect(self.settings_requested.emit)
        cw_lay.addWidget(self._page_dock)

        # Transient click-through Sakura petal overlay (0% CPU at rest)
        self._petal_overlay = SakuraPetalOverlay(self)
        self._petal_overlay.setGeometry(self.rect())
        self._petal_overlay.hide()

        self._carousel_wrap.hide()
        root.addWidget(self._carousel_wrap)

        # ---- 5. LYRICS DRAWER ----
        self._lyrics_container = QWidget(self._pill_host)
        ll = QVBoxLayout(self._lyrics_container)
        ll.setContentsMargins(0, 6, 0, 0)
        ll.setSpacing(4)

        div_l = QWidget(self._lyrics_container)
        div_l.setFixedHeight(1)
        div_l.setStyleSheet("background-color: rgba(255, 255, 255, 0.09);")
        ll.addWidget(div_l)

        self._lyrics_widget = SyncedLyricsWidget(
            lyrics_offset, romanize_enabled=romanize_lyrics, parent=self._lyrics_container
        )
        self._lyrics_widget.offset_changed.connect(self.lyrics_offset_changed.emit)
        self._lyrics_widget.romanize_toggled.connect(self.romanize_toggled.emit)
        self._lyrics_widget.detach_requested.connect(self._on_detach_lyrics)
        ll.addWidget(self._lyrics_widget, 1)

        self._lyrics_container.hide()
        root.addWidget(self._lyrics_container, 1)

        # ---- 6. NOTIFICATION CENTER LIST ----
        self._notif_container = QWidget(self._pill_host)
        nl = QVBoxLayout(self._notif_container)
        nl.setContentsMargins(0, 6, 0, 0)
        nl.setSpacing(4)

        div_n = QWidget(self._notif_container)
        div_n.setFixedHeight(1)
        div_n.setStyleSheet("background-color: rgba(255, 255, 255, 0.09);")
        nl.addWidget(div_n)

        self._notif_center = NotificationCenterWidget(suppress_toasts, self._notif_container)
        self._notif_center.dismiss_one.connect(self.notification_dismissed.emit)
        self._notif_center.notification_clicked.connect(self._on_notif_card_clicked)
        self._notif_center.clear_all_requested.connect(self.notifications_cleared.emit)
        self._notif_center.suppress_toggled.connect(self.suppress_toasts_toggled.emit)
        self._notif_center.open_dnd_requested.connect(self.open_dnd_requested.emit)
        nl.addWidget(self._notif_center, 1)

        self._notif_container.hide()
        root.addWidget(self._notif_container, 1)

        # ---- 7. PER-APP VOLUME MIXER ----
        self._mixer_container = QWidget(self._pill_host)
        ml = QVBoxLayout(self._mixer_container)
        ml.setContentsMargins(0, 6, 0, 0)
        ml.setSpacing(4)

        div_m = QWidget(self._mixer_container)
        div_m.setFixedHeight(1)
        div_m.setStyleSheet("background-color: rgba(255, 255, 255, 0.09);")
        ml.addWidget(div_m)

        self._volume_mixer = VolumeMixerWidget(self._volume_ctrl, self._mixer_container)
        self._volume_mixer.master_mute_changed.connect(self._on_master_mute_changed)
        self._volume_mixer.master_volume_changed.connect(
            lambda val: self._on_master_mute_changed(val == 0)
        )
        ml.addWidget(self._volume_mixer, 1)

        self._mixer_container.hide()
        root.addWidget(self._mixer_container, 1)

        # ---- 8. UP NEXT QUEUE DRAWER ----
        self._queue_container = QWidget(self._pill_host)
        ql = QVBoxLayout(self._queue_container)
        ql.setContentsMargins(0, 6, 0, 0)
        ql.setSpacing(4)

        div_q = QWidget(self._queue_container)
        div_q.setFixedHeight(1)
        div_q.setStyleSheet("background-color: rgba(255, 255, 255, 0.09);")
        ql.addWidget(div_q)

        self._queue_widget = QueueWidget(self._queue_container)
        self._queue_widget.refresh_requested.connect(self.queue_refresh_requested.emit)
        self._queue_widget.track_selected.connect(self.queue_item_selected.emit)
        ql.addWidget(self._queue_widget, 1)

        self._queue_container.hide()
        root.addWidget(self._queue_container, 1)

        self._sync_transport_visibility()

    def _setup_timers(self) -> None:
        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(1000)
        self._clock_timer.timeout.connect(self._update_clock)
        self._clock_timer.start()

        # 60fps physics interpolation timer
        self._physics_timer = QTimer(self)
        self._physics_timer.setInterval(16)
        self._physics_timer.timeout.connect(self._tick_physics)

        # Reliable cursor hit-test timer for smooth hover expand/collapse
        self._cursor_timer = QTimer(self)
        self._cursor_timer.setInterval(45)
        self._cursor_timer.timeout.connect(self._poll_cursor_hover)
        self._cursor_timer.start()

        self._hover_expand_timer = QTimer(self)
        self._hover_expand_timer.setSingleShot(True)
        self._hover_expand_timer.setInterval(80)
        self._hover_expand_timer.timeout.connect(self.expand)

        self._hover_collapse_timer = QTimer(self)
        self._hover_collapse_timer.setSingleShot(True)
        self._hover_collapse_timer.setInterval(440)
        self._hover_collapse_timer.timeout.connect(self._auto_collapse_if_allowed)

        self._toast_hide_timer = QTimer(self)
        self._toast_hide_timer.setSingleShot(True)
        self._toast_hide_timer.setInterval(5500)
        self._toast_hide_timer.timeout.connect(self._on_toast_timeout)

        self._music_peek_timer = QTimer(self)
        self._music_peek_timer.setSingleShot(True)
        self._music_peek_timer.setInterval(4000)
        self._music_peek_timer.timeout.connect(self._on_music_peek_timeout)

        self._update_banner_timer = QTimer(self)
        self._update_banner_timer.setSingleShot(True)
        self._update_banner_timer.setInterval(15000)
        self._update_banner_timer.timeout.connect(self._on_update_banner_timeout)

        # 30fps visualizer animation timer (auto-stops when idle)
        self._viz_timer = QTimer(self)
        self._viz_timer.setInterval(33)
        self._viz_timer.timeout.connect(self._tick_visualizer)

        # Refresh active Windows audio sessions only while mixer drawer is open
        self._mixer_refresh_timer = QTimer(self)
        self._mixer_refresh_timer.setInterval(1500)
        self._mixer_refresh_timer.timeout.connect(self._refresh_mixer_if_open)

        # Low-frequency fullscreen / gaming watcher (documented Win32 API, no hooks)
        self._fs_timer = QTimer(self)
        self._fs_timer.setInterval(1500)
        self._fs_timer.timeout.connect(self._check_fullscreen_state)
        self._fs_timer.start()

    # ---- Public API ----

    def stop_watchers(self) -> None:
        self._tab_watcher.stop()

    def set_clock_24h(self, is_24h: bool) -> None:
        self._clock_24h = is_24h
        self._update_clock()

    def set_monitor_index(self, idx: int) -> None:
        self._monitor_index = idx
        self._apply_scale_metrics(immediate=True)
        self._sync_tab_watcher_params()

    def set_notch_scale(self, mode: str) -> None:
        self._notch_scale_mode = (mode or "auto").strip().lower()
        self._apply_scale_metrics(immediate=False)
        self._sync_tab_watcher_params()

    def _apply_dot_styles(self) -> None:
        s = self._scale
        d_hdr = max(8, int(round(11 * s)))
        d_p = max(8, int(round(10 * s)))
        bw = max(1.5, round(2.0 * s, 1))
        self._hdr_dot.setFixedSize(d_hdr, d_hdr)
        self._hdr_dot.setStyleSheet(
            f"background-color: {self._hdr_dot_bg}; border: {bw}px solid {self._hdr_dot_border}; "
            f"border-radius: {d_hdr // 2}px;"
        )
        self._player_hdr_dot.setFixedSize(d_p, d_p)
        self._player_hdr_dot.setStyleSheet(
            f"background-color: {self._hdr_dot_bg}; border: {bw}px solid {self._hdr_dot_border}; "
            f"border-radius: {d_p // 2}px;"
        )
        self._mini_dot.setScale(s)

    def _apply_scale_metrics(self, immediate: bool = False) -> None:
        geo = self._target_screen_geometry()
        raw_s = resolve_notch_scale(self._notch_scale_mode, geo.width())
        max_w_s = max(0.85, (geo.width() - 24) / float(self.BASE_CANVAS_W))
        max_h_s = max(0.85, (geo.height() - 48) / float(self.BASE_CANVAS_H))
        s = min(raw_s, max_w_s, max_h_s)
        self._scale = s

        stub_s = min(1.15, s)
        self.CANVAS_W = int(round(self.BASE_CANVAS_W * s))
        self.CANVAS_H = int(round(self.BASE_CANVAS_H * s))
        self.EAR_W = int(round(self.BASE_EAR_W * min(1.25, s)))
        self.STUB_W = int(round(self.BASE_STUB_W * stub_s))
        self.STUB_H = int(round(self.BASE_STUB_H * stub_s))
        self.STUB_MUSIC_W = int(round(self.BASE_STUB_MUSIC_W * stub_s))
        self.STUB_MUSIC_H = int(round(self.BASE_STUB_MUSIC_H * stub_s))
        self.COLLAPSED_IDLE_W = int(round(self.BASE_COLLAPSED_IDLE_W * s))
        self.COLLAPSED_ACTIVE_W = int(round(self.BASE_COLLAPSED_ACTIVE_W * s))
        self.COLLAPSED_H = int(round(self.BASE_COLLAPSED_H * s))
        self.PEEK_W = int(round(self.BASE_PEEK_W * s))
        self.PEEK_H = int(round(self.BASE_PEEK_H * s))
        self.UPDATE_W = int(round(self.BASE_UPDATE_W * s))
        self.UPDATE_H = int(round(self.BASE_UPDATE_H * s))
        self.TOAST_W = int(round(self.BASE_TOAST_W * s))
        self.TOAST_H = int(round(self.BASE_TOAST_H * s))
        self.EXPANDED_W = int(round(self.BASE_EXPANDED_W * s))
        self.EXPANDED_H = int(round(self.BASE_EXPANDED_H * s))
        self.DRAWER_H = int(round(self.BASE_DRAWER_H * s))

        # Root margins
        pad_x = int(round(14 * s))
        pad_bot = int(round(8 * s))
        self._root_layout.setContentsMargins(pad_x, 0, pad_x, pad_bot)

        # Collapsed bar
        tok = get_theme_manager().tokens
        self._collapsed_bar.setFixedHeight(self.COLLAPSED_H)
        mini_cov = int(round(21 * s))
        self._mini_cover.setFixedSize(mini_cov, mini_cov)
        self._mini_cover.setRadius(int(round(5 * s)))
        self._mini_clock.setStyleSheet(
            f"color: {tok.text_primary}; font-family: {FONT_CSS_STACK}; font-size: {round(14.5 * s, 1)}px; font-weight: 700;"
        )
        self._mini_eq.setFixedSize(int(round(18 * s)), int(round(14 * s)))

        # Music peek bar
        self._music_peek_bar.setFixedHeight(self.PEEK_H - pad_bot)
        peek_cov = int(round(48 * s))
        self._peek_cover.setFixedSize(peek_cov, peek_cov)
        self._peek_cover.setRadius(int(round(10 * s)))
        pf_t = make_font(13.0 * s, QFont.Weight.Bold)
        self._peek_title.setCustomFont(pf_t)
        self._peek_title.setTextColor(QColor(tok.text_primary))
        self._peek_title.setMinimumHeight(int(round(22 * s)))
        pf_a = make_font(10.5 * s, QFont.Weight.Normal)
        self._peek_artist.setCustomFont(pf_a)
        self._peek_artist.setTextColor(QColor(tok.text_secondary))
        self._peek_artist.setMinimumHeight(int(round(18 * s)))
        self._peek_eq.setFixedSize(int(round(22 * s)), int(round(16 * s)))

        # Update banner
        self._update_banner.setFixedHeight(self.UPDATE_H - pad_bot)
        self._update_banner.setScale(s)

        # Standalone notifications header
        self._header_bar.setFixedHeight(int(round(32 * s)))
        self._hdr_datetime.setStyleSheet(
            f"color: {tok.text_primary}; font-family: {FONT_CSS_STACK}; font-size: {round(13.0 * s, 1)}px; font-weight: 600;"
        )
        for btn in (self._bell_btn, self._detect_btn, self._pin_btn):
            btn.setScale(s)

        # Carousel & player layout
        self._carousel_row.setSpacing(int(round(2 * s)))
        self._page_prev_btn.setScale(s)
        self._page_next_btn.setScale(s)
        self._carousel.setFixedHeight(int(round(self.BASE_CAROUSEL_H * s)))
        self._page_dock.setScale(s)

        self._player_layout.setContentsMargins(
            int(round(6 * s)), int(round(10 * s)), int(round(6 * s)), int(round(2 * s))
        )
        self._player_layout.setSpacing(int(round(9 * s)))
        self._top_row.setSpacing(int(round(12 * s)))
        self._info_col.setSpacing(int(round(2 * s)))
        self._hdr_inline.setSpacing(int(round(4 * s)))
        self._title_row.setSpacing(int(round(6 * s)))
        self._prog_row.setSpacing(int(round(8 * s)))
        self._ctrl_row.setSpacing(int(round(6 * s)))

        cov_sz = int(round(64 * s))
        self._cover.setFixedSize(cov_sz, cov_sz)
        self._cover.setRadius(int(round(14 * s)))

        self._player_hdr_datetime.setStyleSheet(
            f"color: {tok.text_primary}; font-family: {FONT_CSS_STACK}; font-size: {round(12.0 * s, 1)}px; font-weight: 500;"
        )
        for btn in (
            self._player_bell_btn,
            self._audio_btn,
            self._player_detect_btn,
            self._player_settings_btn,
            self._player_pin_btn,
            self._like_btn,
        ):
            btn.setScale(s)

        tf = make_font(14.0 * s, QFont.Weight.Bold)
        self._title_lbl.setCustomFont(tf)
        self._title_lbl.setTextColor(QColor(tok.text_primary))
        self._title_lbl.setMinimumHeight(int(round(23 * s)))

        af = make_font(11.0 * s, QFont.Weight.Normal)
        self._artist_lbl.setCustomFont(af)
        self._artist_lbl.setTextColor(QColor(tok.text_secondary))
        self._artist_lbl.setMinimumHeight(int(round(18 * s)))

        t_style = (
            f"color: {tok.text_muted}; font-family: {FONT_CSS_STACK}; font-size: {round(11.0 * s, 1)}px; font-weight: 600;"
        )
        self._elapsed_lbl.setStyleSheet(t_style)
        self._elapsed_lbl.setFixedWidth(int(round(38 * s)))
        self._rem_lbl.setStyleSheet(t_style)
        self._rem_lbl.setFixedWidth(int(round(44 * s)))
        self._progress_bar.setScale(s)

        for btn in (
            self._lyrics_btn,
            self._queue_btn,
            self._shuffle_btn,
            self._back10_btn,
            self._prev_btn,
            self._play_btn,
            self._next_btn,
            self._fwd10_btn,
            self._repeat_btn,
            self._vol_btn,
        ):
            btn.setScale(s)

        pill_h = int(round(26 * s))
        self._detect_pill.setFixedHeight(pill_h)
        self._detect_pill.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {tok.surface_elevated};
                color: {tok.text_primary};
                border: 1px solid {tok.border_subtle};
                border-radius: {pill_h // 2}px;
                padding: 0 {int(round(13 * s))}px;
                font-family: {FONT_CSS_STACK};
                font-size: {round(11.0 * s, 1)}px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: {tok.surface_hover};
                border-color: {tok.border};
            }}
            """
        )

        for page in self._placeholder_pages:
            page.setScale(s)

        self._apply_dot_styles()

        self.setFixedSize(self.CANVAS_W, self.CANVAS_H)
        self._petal_overlay.setGeometry(0, 0, self.CANVAS_W, self.CANVAS_H)
        self._place_fixed_canvas()
        if immediate:
            self._apply_state_immediate(self._state)
        else:
            self._set_targets_for_state(self._state)

    def _switch_carousel_page(self, delta: int) -> None:
        self._mark_activity()
        idx = self._carousel.stepPage(delta)
        self._page_dock.setCurrentPage(idx)
        if idx != 0 and self._state in (NotchState.LYRICS, NotchState.QUEUE, NotchState.VOLUME_MIXER):
            self.set_state(NotchState.EXPANDED)

    def _select_carousel_page(self, idx: int) -> None:
        self._mark_activity()
        self._carousel.setCurrentIndex(idx, animate=True)
        self._page_dock.setCurrentPage(idx)
        if idx != 0 and self._state in (NotchState.LYRICS, NotchState.QUEUE, NotchState.VOLUME_MIXER):
            self.set_state(NotchState.EXPANDED)

    def set_auto_hide_minutes(self, minutes: int) -> None:
        self._auto_hide_minutes = max(0, int(minutes))
        self._mark_activity()
        if self._auto_hide_minutes == 0 and self._state == NotchState.HIDDEN_STUB:
            if not (self._auto_hide_on_browser and self._browser_overlap_active):
                self.set_state(NotchState.COLLAPSED)

    def set_auto_hide_on_browser(self, enabled: bool) -> None:
        self._auto_hide_on_browser = bool(enabled)
        self._tab_watcher.set_enabled(self._auto_hide_on_browser)
        self._sync_tab_watcher_params()
        if not self._auto_hide_on_browser:
            self._browser_overlap_active = False
            if self._state == NotchState.HIDDEN_STUB and self._hidden_by_browser:
                self._hidden_by_browser = False
                self._mark_activity()
                self.set_state(NotchState.COLLAPSED)

    def set_source_mode(self, mode: str) -> None:
        self._source_mode = mode
        is_shazam = mode in ("auto", "bt_audio")
        tip = "Detectar canción ahora" if is_shazam else "Actualizar estado de música"
        self._detect_btn.setToolTip(tip)
        self._player_detect_btn.setToolTip(tip)
        self._detect_pill.setText("Detectar canción" if is_shazam else "Actualizar")

    def set_pinned(self, pinned: bool) -> None:
        self._pinned = pinned
        self._pin_btn.setActive(pinned)
        self._player_pin_btn.setActive(pinned)
        self._mark_activity()
        if pinned and self._state == NotchState.HIDDEN_STUB:
            self.set_state(NotchState.EXPANDED)
        elif not pinned and not self._cursor_inside and self._state == NotchState.EXPANDED:
            self._hover_collapse_timer.start()
        elif not pinned and not self._cursor_inside and self._state == NotchState.COLLAPSED:
            self._sync_browser_hide_state()

    def set_lyrics_offset(self, offset_sec: float) -> None:
        self._lyrics_widget.setOffsetSeconds(offset_sec)

    def set_romanize_enabled(self, enabled: bool) -> None:
        self._lyrics_widget.setRomanizeEnabled(enabled)

    def set_suppress_toasts_checked(self, checked: bool) -> None:
        self._notif_center.setSuppressChecked(checked)

    def _on_theme_changed(self, _tokens=None) -> None:
        self.apply_theme()
        if self._should_spawn_petals():
            self._petal_overlay.trigger(self.CANVAS_W / 2.0, min(self._cur_h, 48.0), count=3)

    def apply_theme(self) -> None:
        tok = get_theme_manager().tokens
        self._apply_scale_metrics(immediate=False)
        self._update_banner.setScale(self._scale)
        self._mini_dot.update()
        self._cover.update()
        self._mini_cover.update()
        self._peek_cover.update()
        self._progress_bar.update()
        self._page_dock.update()
        self._update_track_ui()
        self.update()

    def _should_spawn_petals(self) -> bool:
        return (
            self._sakura_petals_enabled
            and self._animations_enabled
            and not self._reduced_motion
            and not is_windows_reduced_motion()
            and self._performance_mode != "LowPower"
            and not (self._reduce_effects_in_games and self._fullscreen_active)
            and self.isVisible()
        )

    def apply_app_config(self, cfg: AppConfig) -> None:
        """Apply persisted Sakura Edition settings live without restarting."""
        self._clock_24h = cfg.clock_24h
        self._clock_show_seconds = cfg.clock_show_seconds
        self._clock_show_date = cfg.clock_show_date
        self._clock_show_weekday = cfg.clock_show_weekday
        self._clock_timer.setInterval(1000 if self._clock_show_seconds else 2000)
        self._show_brand_icon = bool(cfg.show_brand_icon)
        self._animations_enabled = bool(cfg.animations_enabled)
        self._animation_speed = max(0.5, min(2.0, float(cfg.animation_speed)))
        self._sakura_petals_enabled = bool(cfg.sakura_petals)
        self._equalizer_enabled = bool(cfg.equalizer_enabled)
        self._reduced_motion = bool(cfg.reduced_motion)
        self._hover_expand_timer.setInterval(max(0, min(600, int(cfg.hover_delay_ms))))
        self._lyrics_enabled = bool(cfg.lyrics_enabled)
        self._lyrics_btn.setVisible(self._lyrics_enabled)
        self._lyrics_widget.setDisplayMode(cfg.lyrics_display_mode)
        self._lyrics_widget.setAlignmentMode(cfg.lyrics_alignment)
        self._lyrics_widget.setFontSizePx(cfg.lyrics_font_size)
        self._notif_duration_sec = max(2, min(20, int(cfg.notif_duration_sec)))
        self._toast_hide_timer.setInterval(self._notif_duration_sec * 1000)
        self._toast_banner.setHideContent(cfg.notif_hide_content)
        self._notif_center.setHideContent(cfg.notif_hide_content)
        self._notif_muted_apps = {a.lower() for a in cfg.notif_muted_apps if a.strip()}
        self._performance_mode = cfg.performance_mode
        self._hide_in_fullscreen = bool(cfg.hide_in_fullscreen)
        self._reduce_effects_in_games = bool(cfg.reduce_effects_in_games)
        self._pause_hidden_animations = bool(cfg.pause_hidden_animations)
        self._mini_dot.setEqualizerEnabled(self._equalizer_enabled)
        self._petal_overlay.setEnabled(self._should_spawn_petals())
        self.set_notch_scale(cfg.notch_scale)
        self.set_monitor_index(cfg.monitor_index)
        self.set_auto_hide_minutes(cfg.auto_hide_minutes)
        self.set_auto_hide_on_browser(cfg.auto_hide_on_browser)
        self.set_pinned(cfg.pinned)
        self._update_visible_panels()
        self._update_clock()

    def _check_fullscreen_state(self) -> None:
        if not self._hide_in_fullscreen and not self._reduce_effects_in_games:
            self._fullscreen_active = False
            if self._hidden_by_fullscreen:
                self._hidden_by_fullscreen = False
                self.show()
            return
        geo = self._target_screen_geometry()
        try:
            hwnd = int(self.winId())
        except Exception:
            hwnd = 0
        fs = is_fullscreen_app_active(
            (geo.x(), geo.y(), geo.x() + geo.width(), geo.y() + geo.height()), own_hwnd=hwnd
        )
        self._fullscreen_active = fs
        if self._hide_in_fullscreen:
            if fs and self.isVisible() and not self._hidden_by_fullscreen:
                self._hidden_by_fullscreen = True
                self._viz_timer.stop()
                self.hide()
            elif not fs and self._hidden_by_fullscreen:
                self._hidden_by_fullscreen = False
                self.show()
                self._ensure_viz_timer()

    def set_phone_audio_status(self, mode: str, state: str, label: str) -> None:
        tok = get_theme_manager().tokens
        self._audio_btn.setDotColor(tok.success if state == "connected" else None)
        mode_txt = {"usb": "USB-C", "bluetooth": "Bluetooth", "off": "Desactivado"}.get(mode, mode)
        self._audio_btn.setToolTip(f"Audio del celular ({mode_txt}): {label}")

    def set_queue_items(self, items: list) -> None:
        self._queue_widget.setItems(items)

    def on_phone_connected(self) -> None:
        """Auto-wake notch from hidden stub when phone connects via USB."""
        self._mark_activity()
        if self._state == NotchState.HIDDEN_STUB:
            if not (self._auto_hide_on_browser and self._browser_overlap_active):
                self.set_state(NotchState.COLLAPSED)

    def set_track(self, track: TrackInfo) -> None:
        was_playing = self._has_active_track()
        self._track = track
        self._update_track_ui()
        now_playing = self._has_active_track()
        is_actively_playing = (
            bool(track.title)
            and track.track_key != "__listening__"
            and track.playback_state == PlaybackState.PLAYING
        )
        self._visualizer.setPlaying(is_actively_playing)
        self._ensure_viz_timer()

        if is_actively_playing:
            self._mark_activity()
            self._sync_tab_watcher_params()
            track_key = track.identity_key()
            if track_key != self._last_peeked_track_key or not self._was_playing_for_peek:
                self._last_peeked_track_key = track_key
                self._was_playing_for_peek = True
                if self._state in (
                    NotchState.HIDDEN_STUB,
                    NotchState.COLLAPSED,
                    NotchState.MUSIC_PEEK,
                ):
                    self._hidden_by_browser = False
                    self.set_state(NotchState.MUSIC_PEEK)
                    self._music_peek_timer.start(4000)
                    return
            if self._state == NotchState.HIDDEN_STUB:
                if not (self._auto_hide_on_browser and self._browser_overlap_active):
                    self.set_state(NotchState.COLLAPSED)
                else:
                    self._set_targets_for_state(NotchState.HIDDEN_STUB)
        else:
            self._was_playing_for_peek = False
            self._sync_tab_watcher_params()
            if self._state == NotchState.MUSIC_PEEK:
                self._music_peek_timer.stop()
                self.set_state(self._collapse_target_state())
                return
            if self._state == NotchState.HIDDEN_STUB:
                self._set_targets_for_state(NotchState.HIDDEN_STUB)

        if now_playing and self._state == NotchState.HIDDEN_STUB:
            if not (self._auto_hide_on_browser and self._browser_overlap_active):
                self.set_state(NotchState.COLLAPSED)
        if self._state == NotchState.COLLAPSED and was_playing != now_playing:
            self._set_targets_for_state(NotchState.COLLAPSED)

    def update_position(self, track: TrackInfo) -> None:
        self._track = track
        self._update_progress_labels()
        self._lyrics_widget.updatePosition(track.position_sec)

    def set_cover_bytes(self, cover_bytes: bytes) -> None:
        self._track.cover_bytes = cover_bytes
        self._cover.setPixmapBytes(cover_bytes)
        self._mini_cover.setPixmapBytes(cover_bytes)
        self._peek_cover.setPixmapBytes(cover_bytes)

    def set_lyrics(self, lyrics: LyricsData) -> None:
        self._lyrics_widget.setLyrics(lyrics)

    def update_spectrum(self, bands: list[float], rms: float) -> None:
        playing = self._is_music_playing()
        levels_active = playing or rms > 0.0022
        self._visualizer.setSpectrum(bands, rms, playing)
        self._ensure_viz_timer()
        self._mini_eq.setLevels(bands, levels_active)
        self._peek_eq.setLevels(bands, levels_active)

    def set_status_hint(self, text: str) -> None:
        self._status_hint = text
        if not self._has_active_track():
            self._artist_lbl.setText(text or "Conecta tu celular por USB o reproduce música")
        if self._source_mode in ("auto", "bt_audio"):
            self._detect_pill.setText(text or "Detectar canción")
        else:
            self._detect_pill.setText("Actualizar")

    def show_update_banner(self, version: str) -> None:
        """Display the compact NUSA/Apple-style update available pill inside the notch."""
        if self._update_in_progress:
            return
        self._update_banner.setVersion(version)
        self._music_peek_timer.stop()
        self._toast_hide_timer.stop()
        if self._state in (
            NotchState.EXPANDED,
            NotchState.LYRICS,
            NotchState.QUEUE,
            NotchState.NOTIFICATIONS,
            NotchState.VOLUME_MIXER,
        ):
            return
        self.set_state(NotchState.UPDATE_BANNER)
        self._update_banner_timer.start(12000)

    def show_update_progress(self, status_text: str, percent: int = -1) -> None:
        """Switch the notch into the live updating progress pill without stealing focus."""
        self._update_in_progress = True
        self._update_banner.setUpdating(status_text, percent)
        self._music_peek_timer.stop()
        self._toast_hide_timer.stop()
        self._update_banner_timer.stop()
        self.set_state(NotchState.UPDATE_BANNER)

    def show_update_error(self, message: str) -> None:
        """Display an in-notch update error with a close pill and auto-dismiss."""
        self._update_in_progress = False
        self._update_banner.setError(message)
        self._music_peek_timer.stop()
        self._toast_hide_timer.stop()
        self.set_state(NotchState.UPDATE_BANNER)
        self._update_banner_timer.start(10000)

    def show_notification_toast(self, item: NotificationItem) -> None:
        """Pop open a wide momentary banner when a Windows notification arrives."""
        if item.app_id != "BentoBar.Update" and self._notif_muted_apps:
            hay = f"{item.app_name} {item.app_id}".lower()
            if any(m in hay for m in self._notif_muted_apps):
                return
        self._mark_activity()
        self._music_peek_timer.stop()
        self._toast_banner.setNotification(item)
        # If user already has Expanded / Lyrics / Queue / Notifications / Mixer / Update open, only update badge
        if self._state in (
            NotchState.EXPANDED,
            NotchState.LYRICS,
            NotchState.QUEUE,
            NotchState.NOTIFICATIONS,
            NotchState.VOLUME_MIXER,
            NotchState.UPDATE_BANNER,
        ):
            return
        self.set_state(NotchState.NOTIFICATION_TOAST)
        self._toast_hide_timer.start(self._notif_duration_sec * 1000)

    def set_notifications(self, items: list[NotificationItem], unread_count: int) -> None:
        self._unread_count = unread_count
        self._bell_btn.setBadgeCount(unread_count)
        self._player_bell_btn.setBadgeCount(unread_count)

        latest_unread = next((it for it in items if not it.is_read), None)
        if unread_count > 0 and latest_unread is not None:
            app_unread = sum(
                1 for it in items if not it.is_read and it.app_name == latest_unread.app_name
            )
            shown_count = app_unread if app_unread > 0 else unread_count
            tip = f"{latest_unread.app_name}: {shown_count} sin leer"
            if unread_count > shown_count:
                tip += f" (Total: {unread_count})"
            self._unread_accent_color = latest_unread.app_color
            self._mini_unread_badge.setUnread(
                shown_count,
                latest_unread.app_name,
                latest_unread.app_color,
                latest_unread.app_id,
                tip,
            )
        elif unread_count > 0:
            self._unread_accent_color = "#FF5A5F"
            self._mini_unread_badge.setUnread(
                unread_count,
                "Notificaciones",
                "#FF5A5F",
                "",
                f"{unread_count} sin leer",
            )
        else:
            self._unread_accent_color = "#FF5A5F"
            self._mini_unread_badge.setUnread(0)

        self._notif_center.setNotifications(items)
        self._sync_tab_watcher_params()
        if self._state == NotchState.COLLAPSED:
            self._set_targets_for_state(NotchState.COLLAPSED)
        elif self._state == NotchState.HIDDEN_STUB:
            self.update()

    def open_notifications(self) -> None:
        self._toast_hide_timer.stop()
        self._music_peek_timer.stop()
        self._mark_activity()
        self.set_state(NotchState.NOTIFICATIONS)
        self.notifications_opened.emit()

    def open_volume_mixer(self) -> None:
        self._toast_hide_timer.stop()
        self._music_peek_timer.stop()
        self._mark_activity()
        self.set_state(NotchState.VOLUME_MIXER)

    def set_state(self, state: NotchState) -> None:
        if state != NotchState.MUSIC_PEEK:
            self._music_peek_timer.stop()
        if state != NotchState.UPDATE_BANNER:
            self._update_banner_timer.stop()
        if state == NotchState.LYRICS:
            self._lyrics_open = True
        else:
            self._lyrics_open = False
        self._state = state
        self._lyrics_btn.setActive(self._lyrics_open)
        self._queue_btn.setActive(state == NotchState.QUEUE)
        self._bell_btn.setActive(state == NotchState.NOTIFICATIONS)
        self._player_bell_btn.setActive(state == NotchState.NOTIFICATIONS)
        self._vol_btn.setActive(state == NotchState.VOLUME_MIXER)
        if state == NotchState.VOLUME_MIXER:
            self._volume_mixer.refresh()
            if not self._mixer_refresh_timer.isActive():
                self._mixer_refresh_timer.start()
        else:
            self._mixer_refresh_timer.stop()
        if state == NotchState.QUEUE:
            self.queue_refresh_requested.emit()
        self._update_visible_panels()
        self._set_targets_for_state(state)
        self._ensure_viz_timer()

    def expand(self) -> None:
        self._mark_activity()
        self._music_peek_timer.stop()
        self._hidden_by_browser = False
        if self._state in (NotchState.HIDDEN_STUB, NotchState.COLLAPSED, NotchState.MUSIC_PEEK):
            self.set_state(NotchState.EXPANDED)
            if self._should_spawn_petals():
                self._petal_overlay.trigger(self.CANVAS_W / 2.0, 26.0, count=2)

    def collapse(self) -> None:
        self._toast_hide_timer.stop()
        self._music_peek_timer.stop()
        self._update_banner_timer.stop()
        self._mixer_refresh_timer.stop()
        self._mark_activity()
        self.set_state(self._collapse_target_state())

    # ---- Internals ----

    def _mark_activity(self) -> None:
        self._last_activity_mono = time.monotonic()

    def _has_active_track(self) -> bool:
        return bool(self._track.title) and self._track.playback_state != PlaybackState.IDLE

    def _is_music_playing(self) -> bool:
        return self._has_active_track() and self._track.playback_state == PlaybackState.PLAYING

    def _ensure_viz_timer(self) -> None:
        if self._pause_hidden_animations and not self.isVisible():
            return
        if not self._equalizer_enabled and self._state != NotchState.HIDDEN_STUB:
            return
        if self._visualizer.isAnimating() and not self._viz_timer.isActive():
            self._viz_timer.start()

    def _tick_visualizer(self) -> None:
        if self._pause_hidden_animations and not self.isVisible():
            self._viz_timer.stop()
            return
        self._visualizer.stepFrame()
        playing = self._is_music_playing()
        anim_active = self._equalizer_enabled and (playing or self._visualizer._rms > 0.0022)
        bars4 = self._visualizer.sampleBars(4)
        self._mini_eq.setLevels(bars4, anim_active)
        self._peek_eq.setLevels(bars4, anim_active)
        self._mini_dot.setLevels(bars4, playing and self._equalizer_enabled)
        if self._state == NotchState.HIDDEN_STUB:
            self.update()
        if not self._visualizer.isAnimating():
            self._viz_timer.stop()
            if self._state == NotchState.HIDDEN_STUB:
                self._set_targets_for_state(NotchState.HIDDEN_STUB)
                self.update()

    def _target_screen_geometry(self) -> QRect:
        screens = QApplication.screens()
        if not screens:
            return QRect(0, 0, 1920, 1080)
        idx = max(0, min(self._monitor_index, len(screens) - 1))
        return screens[idx].geometry()

    def _place_fixed_canvas(self) -> None:
        geo = self._target_screen_geometry()
        x = geo.x() + (geo.width() - self.CANVAS_W) // 2
        y = geo.y()
        self.move(x, y)

    def _init_async_key_state(self):
        if os.name != "nt":
            return None
        try:
            fn = ctypes.windll.user32.GetAsyncKeyState
            fn.argtypes = [ctypes.c_int]
            fn.restype = ctypes.c_short
            return fn
        except Exception:
            return None

    def _collapse_target_state(self) -> NotchState:
        overlap = self._auto_hide_on_browser and self._tab_watcher.current_overlap
        self._browser_overlap_active = overlap
        if overlap and not self._pinned:
            self._hidden_by_browser = True
            return NotchState.HIDDEN_STUB
        self._hidden_by_browser = False
        return NotchState.COLLAPSED

    def _collapsed_target_width_px(self) -> int:
        if self._show_brand_icon:
            w = self.COLLAPSED_IDLE_W
        else:
            w = self.COLLAPSED_ACTIVE_W if self._has_active_track() else self.COLLAPSED_IDLE_W
        if self._unread_count > 0:
            w += 54 if self._unread_count >= 10 else 46
        return int(w)

    def _sync_tab_watcher_params(self) -> None:
        try:
            hwnd = int(self.winId())
        except Exception:
            hwnd = 0
        dpr = max(1.0, float(self.devicePixelRatioF()))
        phys_w = int(round(self._collapsed_target_width_px() * dpr))
        self._tab_watcher.set_notch_params(hwnd, phys_w)

    def _sync_browser_hide_state(self) -> None:
        if not self._auto_hide_on_browser:
            self._browser_overlap_active = False
            return

        overlap = self._tab_watcher.current_overlap
        self._browser_overlap_active = overlap
        if (
            overlap
            and self._state == NotchState.COLLAPSED
            and not self._pinned
            and not self._cursor_inside
            and self.isVisible()
        ):
            self._hidden_by_browser = True
            self.set_state(NotchState.HIDDEN_STUB)
        elif (
            not overlap
            and self._state == NotchState.HIDDEN_STUB
            and self._hidden_by_browser
        ):
            self._hidden_by_browser = False
            self._mark_activity()
            self.set_state(NotchState.COLLAPSED)

    def _on_tab_overlap_changed(self, overlap: bool) -> None:
        self._browser_overlap_active = bool(overlap) if self._auto_hide_on_browser else False
        self._sync_browser_hide_state()

    def _target_metrics_for_state(self, state: NotchState) -> tuple[float, float, float, float]:
        if state == NotchState.HIDDEN_STUB:
            if self._is_music_playing():
                return (float(self.STUB_MUSIC_W), float(self.STUB_MUSIC_H), 6.0, 6.0)
            return (float(self.STUB_W), float(self.STUB_H), 4.0, 5.0)
        if state == NotchState.COLLAPSED:
            return (float(self._collapsed_target_width_px()), float(self.COLLAPSED_H), 17.0, 11.0)
        if state == NotchState.MUSIC_PEEK:
            return (float(self.PEEK_W), float(self.PEEK_H), 20.0, 13.0)
        if state == NotchState.UPDATE_BANNER:
            return (float(self.UPDATE_W), float(self.UPDATE_H), 20.0, 13.0)
        if state == NotchState.NOTIFICATION_TOAST:
            return (float(self.TOAST_W), float(self.TOAST_H), 22.0, float(self.EAR_W))
        if state in (
            NotchState.LYRICS,
            NotchState.QUEUE,
            NotchState.NOTIFICATIONS,
            NotchState.VOLUME_MIXER,
        ):
            return (float(self.EXPANDED_W), float(self.DRAWER_H), 26.0, float(self.EAR_W))
        return (float(self.EXPANDED_W), float(self.EXPANDED_H), 24.0, float(self.EAR_W))

    def _update_visible_panels(self) -> None:
        s = self._state
        is_stub = s == NotchState.HIDDEN_STUB
        is_collapsed = s == NotchState.COLLAPSED
        is_peek = s == NotchState.MUSIC_PEEK
        is_update = s == NotchState.UPDATE_BANNER
        is_toast = s == NotchState.NOTIFICATION_TOAST
        is_header = s == NotchState.NOTIFICATIONS
        is_player = s in (
            NotchState.EXPANDED,
            NotchState.LYRICS,
            NotchState.QUEUE,
            NotchState.VOLUME_MIXER,
        )

        self._pill_host.setVisible(not is_stub)
        self._collapsed_bar.setVisible(is_collapsed)
        self._music_peek_bar.setVisible(is_peek)
        self._update_banner.setVisible(is_update)
        self._toast_banner.setVisible(is_toast)
        self._header_bar.setVisible(is_header)
        self._carousel_wrap.setVisible(is_player)
        self._lyrics_container.setVisible(s == NotchState.LYRICS)
        self._queue_container.setVisible(s == NotchState.QUEUE)
        self._notif_container.setVisible(s == NotchState.NOTIFICATIONS)
        self._mixer_container.setVisible(s == NotchState.VOLUME_MIXER)

        active = self._has_active_track()
        self._mini_dot.setVisible(self._show_brand_icon or not active)
        self._mini_cover.setVisible(active and not self._show_brand_icon)
        self._mini_eq.setVisible(active and self._equalizer_enabled and not self._show_brand_icon)

    def _apply_state_immediate(self, state: NotchState) -> None:
        self._state = state
        self._update_visible_panels()
        w, h, br, ear = self._target_metrics_for_state(state)
        self._cur_w, self._cur_h, self._cur_br, self._cur_ear = w, h, br, ear
        self._target_w, self._target_h, self._target_br, self._target_ear = w, h, br, ear
        self._sync_pill_host_rect()
        self.update()

    def _set_targets_for_state(self, state: NotchState) -> None:
        self._target_w, self._target_h, self._target_br, self._target_ear = self._target_metrics_for_state(state)
        if (
            not self._animations_enabled
            or self._reduced_motion
            or is_windows_reduced_motion()
            or self._performance_mode == "LowPower"
        ):
            self._physics_timer.stop()
            self._cur_w, self._cur_h, self._cur_br, self._cur_ear = (
                self._target_w,
                self._target_h,
                self._target_br,
                self._target_ear,
            )
            self._sync_pill_host_rect()
            self.update()
            return
        self._last_anim_mono = time.monotonic()
        if not self._physics_timer.isActive():
            self._physics_timer.start()

    def _tick_physics(self) -> None:
        now = time.monotonic()
        dt = min(0.05, max(0.004, now - self._last_anim_mono))
        self._last_anim_mono = now

        expanding = (self._target_w * self._target_h) > (self._cur_w * self._cur_h)
        speed = (16.5 if expanding else 13.5) * self._animation_speed
        alpha = 1.0 - math.exp(-speed * dt)

        self._cur_w += (self._target_w - self._cur_w) * alpha
        self._cur_h += (self._target_h - self._cur_h) * alpha
        self._cur_br += (self._target_br - self._cur_br) * alpha
        self._cur_ear += (self._target_ear - self._cur_ear) * alpha

        done = (
            abs(self._target_w - self._cur_w) < 0.35
            and abs(self._target_h - self._cur_h) < 0.35
            and abs(self._target_br - self._cur_br) < 0.25
        )
        if done:
            self._cur_w = self._target_w
            self._cur_h = self._target_h
            self._cur_br = self._target_br
            self._cur_ear = self._target_ear
            self._physics_timer.stop()

        self._sync_pill_host_rect()
        self.update()

    def _sync_pill_host_rect(self) -> None:
        w = int(round(self._cur_w))
        h = int(round(self._cur_h))
        ear = int(round(self._cur_ear))
        left = (self.CANVAS_W - w) // 2 + ear
        inner_w = max(20, w - 2 * ear)
        self._pill_host.setGeometry(left, 0, inner_w, max(8, h))

        # Smooth fade-in as the pill opens so text never looks squished mid-flight
        if self._state == NotchState.HIDDEN_STUB:
            self._host_opacity.setOpacity(0.0)
        elif self._target_w > 0:
            width_ratio = min(1.0, max(0.0, (self._cur_w - self.STUB_W) / max(1.0, self._target_w - self.STUB_W)))
            height_ratio = min(1.0, max(0.0, self._cur_h / max(1.0, self._target_h)))
            vis = min(width_ratio, height_ratio)
            # Ramp smoothly between 45% and 95% completion
            op = min(1.0, max(0.0, (vis - 0.35) / 0.55))
            self._host_opacity.setOpacity(1.0 if vis >= 0.92 else op)

    def _poll_cursor_hover(self) -> None:
        if not self.isVisible():
            return
        local = self.mapFromGlobal(QCursor.pos())
        w = self._cur_w
        h = self._cur_h
        left = (self.CANVAS_W - w) / 2.0
        # Slight top-edge forgiveness in hidden stub so touching top-center wakes smoothly
        hit_h = max(16.0, h) if self._state == NotchState.HIDDEN_STUB else h
        inside = (left - 6.0 <= local.x() <= left + w + 6.0) and (0.0 <= local.y() <= hit_h + 4.0)

        if inside and not self._cursor_inside:
            self._cursor_inside = True
            self._hover_collapse_timer.stop()
            if self._state == NotchState.NOTIFICATION_TOAST:
                self._toast_hide_timer.stop()
            elif self._state == NotchState.UPDATE_BANNER:
                self._update_banner_timer.stop()
            elif self._state == NotchState.MUSIC_PEEK:
                self._music_peek_timer.stop()
                self._hover_expand_timer.start()
            elif self._state in (NotchState.HIDDEN_STUB, NotchState.COLLAPSED):
                self._hover_expand_timer.start()
        elif not inside and self._cursor_inside:
            self._cursor_inside = False
            self._hover_expand_timer.stop()
            if self._state == NotchState.NOTIFICATION_TOAST:
                self._toast_hide_timer.start(2600)
            elif self._state == NotchState.UPDATE_BANNER:
                if not self._update_in_progress:
                    self._update_banner_timer.start(4500)
            elif self._state == NotchState.MUSIC_PEEK:
                self._music_peek_timer.start(1600)
            elif self._state == NotchState.EXPANDED and not self._pinned:
                self._hover_collapse_timer.start()
            elif self._state == NotchState.COLLAPSED and not self._pinned:
                self._sync_browser_hide_state()

        # Global outside-click detection so Notification list / Toast dismisses cleanly on outside click
        if self._get_async_key_state is not None:
            btn_down = bool(
                (self._get_async_key_state(0x01) & 0x8000)
                or (self._get_async_key_state(0x02) & 0x8000)
            )
            clicked_edge = btn_down and not self._mouse_btn_was_down
            self._mouse_btn_was_down = btn_down
            if (
                clicked_edge
                and not inside
                and not (self._state == NotchState.UPDATE_BANNER and self._update_in_progress)
                and (
                    self._state in (
                        NotchState.NOTIFICATIONS,
                        NotchState.NOTIFICATION_TOAST,
                        NotchState.UPDATE_BANNER,
                    )
                    or (
                        self._state in (NotchState.VOLUME_MIXER, NotchState.QUEUE)
                        and not self._pinned
                    )
                )
            ):
                self.collapse()

    def _update_clock(self) -> None:
        now = datetime.now()
        if self._clock_24h:
            time_str = now.strftime("%H:%M:%S" if self._clock_show_seconds else "%H:%M")
        else:
            hour = now.hour % 12 or 12
            ampm = "AM" if now.hour < 12 else "PM"
            if self._clock_show_seconds:
                time_str = f"{hour}:{now.minute:02d}:{now.second:02d} {ampm}"
            else:
                time_str = f"{hour}:{now.minute:02d} {ampm}"

        self._mini_clock.setText(time_str)
        day_name = _DAYS_ES[now.weekday()]
        month_name = _MONTHS_ES[now.month - 1]
        date_parts: list[str] = []
        if self._clock_show_weekday:
            date_parts.append(day_name)
        if self._clock_show_date:
            date_parts.append(f"{now.day} {month_name}")
        prefix = " ".join(date_parts)
        full_dt = f"{prefix} {now.year}  {time_str}".strip()
        self._hdr_datetime.setText(full_dt)
        self._player_hdr_datetime.setText(
            f"{prefix}  <b>{time_str}</b>".strip()
        )

        # Auto-wake from hidden stub when hour changes (unless browser tabs sit behind notch)
        if now.hour != self._last_clock_hour:
            self._last_clock_hour = now.hour
            if self._state == NotchState.HIDDEN_STUB:
                if not (self._auto_hide_on_browser and self._browser_overlap_active):
                    self._mark_activity()
                    self.set_state(NotchState.COLLAPSED)

        # Auto-hide into minimal stub after inactivity when no music is playing
        if (
            self._state == NotchState.COLLAPSED
            and self._auto_hide_minutes > 0
            and not self._has_active_track()
            and not self._pinned
            and not self._cursor_inside
            and (time.monotonic() - self._last_activity_mono) >= (self._auto_hide_minutes * 60.0)
        ):
            self.set_state(NotchState.HIDDEN_STUB)

        self._sync_browser_hide_state()

    def _update_track_ui(self) -> None:
        t = self._track
        has_track = self._has_active_track()

        if has_track:
            self._title_lbl.setText(t.title)
            self._artist_lbl.setText(t.artist or "Artista desconocido")
            self._cover.setPixmapBytes(t.cover_bytes)
            self._mini_cover.setPixmapBytes(t.cover_bytes)
            self._peek_cover.setPixmapBytes(t.cover_bytes)
            self._peek_title.setText(t.title)
            self._peek_artist.setText(t.artist or "Artista desconocido")
            self._source_badge.setText(t.source_label or "")
            self._source_badge.setVisible(bool(t.source_label))
            self._player_source_badge.setText(t.source_label or "")
            self._cover.setToolTip(t.source_label or "")
            tok = get_theme_manager().tokens
            self._hdr_dot_bg = tok.surface_elevated
            self._hdr_dot_border = tok.success if t.playback_state == PlaybackState.PLAYING else tok.warning
            self._apply_dot_styles()
            self._play_btn.setIconName(
                "pause" if t.playback_state == PlaybackState.PLAYING else "play"
            )
            self._like_btn.setVisible(t.can_like)
            if t.can_like:
                self._like_btn.setIconName("heart_filled" if t.is_liked else "heart")
                self._like_btn.setToolTip(
                    "Quitar de Me gusta" if t.is_liked else "Agregar a Me gusta"
                )
        else:
            self._title_lbl.setText("Sin reproducción")
            self._artist_lbl.setText(self._status_hint or "Conecta tu celular por USB o reproduce música")
            self._cover.setPixmapBytes(None)
            self._mini_cover.setPixmapBytes(None)
            self._peek_cover.setPixmapBytes(None)
            self._peek_title.setText("Sin reproducción")
            self._peek_artist.setText("")
            self._source_badge.hide()
            self._player_source_badge.setText("")
            self._cover.setToolTip("")
            tok = get_theme_manager().tokens
            self._hdr_dot_bg = tok.surface_elevated
            self._hdr_dot_border = tok.accent
            self._apply_dot_styles()
            self._play_btn.setIconName("play")
            self._like_btn.hide()

        self._sync_transport_visibility()
        self._update_progress_labels()

    def _sync_transport_visibility(self) -> None:
        t = self._track
        has = self._has_active_track()
        can_ctrl = t.can_control and has
        self._prev_btn.setVisible(can_ctrl)
        self._play_btn.setVisible(can_ctrl)
        self._next_btn.setVisible(can_ctrl)
        self._detect_pill.setVisible(not can_ctrl)
        self._shuffle_btn.setVisible(can_ctrl and t.can_shuffle)
        self._repeat_btn.setVisible(can_ctrl and t.can_repeat)
        self._back10_btn.setVisible(can_ctrl and t.can_seek)
        self._fwd10_btn.setVisible(can_ctrl and t.can_seek)
        self._progress_bar.setSeekable(can_ctrl and t.can_seek and t.duration_sec > 0)

    def _on_scrub_preview(self, ratio: float) -> None:
        dur = max(0.0, self._track.duration_sec)
        if dur <= 0:
            return
        pos = dur * max(0.0, min(1.0, ratio))
        self._elapsed_lbl.setText(_fmt_mmss(pos))
        self._rem_lbl.setText(f"-{_fmt_mmss(max(0.0, dur - pos))}")

    def _on_seek_requested(self, ratio: float) -> None:
        dur = max(0.0, self._track.duration_sec)
        if dur <= 0:
            return
        self._mark_activity()
        target_sec = dur * max(0.0, min(1.0, ratio))
        self.seek_requested.emit(target_sec)

    def _update_progress_labels(self) -> None:
        t = self._track
        if not self._has_active_track() or t.track_key == "__listening__":
            self._elapsed_lbl.setText("00:00")
            self._rem_lbl.setText("-00:00")
            self._progress_bar.setProgress(0.0)
            return

        pos = max(0.0, t.position_sec)
        dur = max(0.0, t.duration_sec)
        self._elapsed_lbl.setText(_fmt_mmss(pos))
        if dur > 0:
            rem = max(0.0, dur - pos)
            self._rem_lbl.setText(f"-{_fmt_mmss(rem)}")
            self._progress_bar.setProgress(pos / dur)
        else:
            self._rem_lbl.setText("--:--")
            self._progress_bar.setProgress(0.0)

    def _toggle_lyrics(self) -> None:
        self._mark_activity()
        if self._state == NotchState.LYRICS:
            self.set_state(NotchState.EXPANDED)
        else:
            self.set_state(NotchState.LYRICS)

    def _toggle_queue(self) -> None:
        self._mark_activity()
        if self._state == NotchState.QUEUE:
            self.set_state(NotchState.EXPANDED)
        else:
            self.set_state(NotchState.QUEUE)

    def _on_like_clicked(self) -> None:
        if not self._track.can_like:
            return
        self._mark_activity()
        self._track.is_liked = not self._track.is_liked
        self._like_btn.setIconName("heart_filled" if self._track.is_liked else "heart")
        self._like_btn.setToolTip(
            "Quitar de Me gusta" if self._track.is_liked else "Agregar a Me gusta"
        )
        self.like_toggled.emit()

    def _toggle_notifications_panel(self) -> None:
        self._mark_activity()
        if self._state == NotchState.NOTIFICATIONS:
            self.set_state(NotchState.EXPANDED)
        else:
            self.open_notifications()

    def _on_detach_lyrics(self) -> None:
        self.detach_lyrics_requested.emit()
        self.set_state(NotchState.EXPANDED)

    def _on_toast_dismissed(self) -> None:
        self._toast_hide_timer.stop()
        self.set_state(self._collapse_target_state())

    def _on_toast_clicked(self, item: Optional[NotificationItem]) -> None:
        self._toast_hide_timer.stop()
        if item and item.app_id == "BentoBar.Update":
            self.update_notification_clicked.emit()
            return
        self.open_notifications()

    def _on_notif_card_clicked(self, item: Optional[NotificationItem]) -> None:
        if item and item.app_id == "BentoBar.Update":
            self.update_notification_clicked.emit()

    def _on_toast_timeout(self) -> None:
        if self._state == NotchState.NOTIFICATION_TOAST and not self._cursor_inside:
            self.set_state(self._collapse_target_state())

    def _on_music_peek_timeout(self) -> None:
        if self._state == NotchState.MUSIC_PEEK and not self._cursor_inside:
            self.set_state(self._collapse_target_state())

    def _on_update_later_clicked(self) -> None:
        self._update_banner_timer.stop()
        self._update_in_progress = False
        self.set_state(self._collapse_target_state())

    def _on_update_now_clicked(self) -> None:
        self._update_banner_timer.stop()
        self.update_now_requested.emit()

    def _on_update_banner_timeout(self) -> None:
        if (
            self._state == NotchState.UPDATE_BANNER
            and not self._cursor_inside
            and not self._update_in_progress
        ):
            self.set_state(self._collapse_target_state())

    def _toggle_pin(self) -> None:
        self._pinned = not self._pinned
        self._pin_btn.setActive(self._pinned)
        self._player_pin_btn.setActive(self._pinned)
        self._mark_activity()
        self.pin_changed.emit(self._pinned)
        if not self._pinned and not self._cursor_inside and self._state == NotchState.COLLAPSED:
            self._sync_browser_hide_state()

    def _on_master_mute_changed(self, muted: bool) -> None:
        is_muted = bool(muted)
        self._vol_btn.setIconName("muted" if is_muted else "volume")
        self._vol_btn.setDotColor("#FF5A5F" if is_muted else None)

    def _toggle_volume_mixer(self) -> None:
        self._mark_activity()
        if self._state == NotchState.VOLUME_MIXER:
            self.set_state(NotchState.EXPANDED)
        else:
            self.open_volume_mixer()

    def _refresh_mixer_if_open(self) -> None:
        if self._state == NotchState.VOLUME_MIXER and self.isVisible():
            self._volume_mixer.refresh()

    def _toggle_mute(self, _pos) -> None:
        muted = self._volume_ctrl.toggle_mute()
        if muted is not None:
            self._on_master_mute_changed(muted)
            if self._state == NotchState.VOLUME_MIXER:
                self._volume_mixer.refresh()

    def _auto_collapse_if_allowed(self) -> None:
        if (
            self._pinned
            or self._state
            in (
                NotchState.LYRICS,
                NotchState.QUEUE,
                NotchState.NOTIFICATIONS,
                NotchState.VOLUME_MIXER,
            )
            or self._cursor_inside
        ):
            return
        self.collapse()

    # ---- Mouse / Keyboard / Window Events ----

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if os.name == "nt":
            try:
                hwnd = int(self.winId())
                user32 = ctypes.windll.user32
                get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
                set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
                get_long.restype = ctypes.c_ssize_t
                get_long.argtypes = [wintypes.HWND, ctypes.c_int]
                set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
                ex_style = int(get_long(hwnd, -20))  # GWL_EXSTYLE
                WS_EX_NOACTIVATE = 0x08000000
                if not (ex_style & WS_EX_NOACTIVATE):
                    set_long(hwnd, -20, ex_style | WS_EX_NOACTIVATE)
            except Exception:
                pass
        self._sync_tab_watcher_params()

    def nativeEvent(self, eventType, message):
        if os.name == "nt":
            try:
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == 0x0021:  # WM_MOUSEACTIVATE
                    return True, 3  # MA_NOACTIVATE
            except Exception:
                pass
        return super().nativeEvent(eventType, message)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            left = (self.CANVAS_W - self._cur_w) / 2.0
            if left <= pos.x() <= left + self._cur_w and pos.y() <= self._cur_h:
                if self._state in (NotchState.HIDDEN_STUB, NotchState.COLLAPSED, NotchState.MUSIC_PEEK):
                    self._hover_expand_timer.stop()
                    self.expand()
                    event.accept()
                    return
                if pos.y() <= 34:
                    self.collapse()
                    event.accept()
                    return
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:
        if (
            event.key() == Qt.Key.Key_Escape
            and self._state not in (NotchState.COLLAPSED, NotchState.HIDDEN_STUB)
            and not (self._state == NotchState.UPDATE_BANNER and self._update_in_progress)
        ):
            self.collapse()
            return
        super().keyPressEvent(event)

    # ---- Signature Sakura Edition Notch Painting ----

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        tm = get_theme_manager()
        tok = tm.tokens
        opacity = tm.opacity

        w = self._cur_w
        h = self._cur_h
        ear = self._cur_ear
        target_br = float(tm.corner_radius) if self._state not in (NotchState.HIDDEN_STUB, NotchState.COLLAPSED) else self._cur_br
        br = min(target_br, max(2.0, (h - 2.0) * 0.65))
        left = (self.CANVAS_W - w) / 2.0
        right = left + w

        path = QPainterPath()
        path.moveTo(left, 0.0)
        if ear > 0.5:
            path.quadTo(left + ear, 0.0, left + ear, min(ear, h * 0.6))
        path.lineTo(left + ear, h - br)
        path.quadTo(left + ear, h, left + ear + br, h)
        path.lineTo(right - ear - br, h)
        path.quadTo(right - ear, h, right - ear, h - br)
        if ear > 0.5:
            path.lineTo(right - ear, min(ear, h * 0.6))
            path.quadTo(right - ear, 0.0, right, 0.0)
        else:
            path.lineTo(right, 0.0)
        path.closeSubpath()

        painter.setPen(Qt.PenStyle.NoPen)
        bg_grad = QLinearGradient(0.0, 0.0, 0.0, max(1.0, h))
        bg_grad.setColorAt(0.0, qcolor_alpha(tok.surface if tok.is_dark else tok.background, opacity))
        bg_grad.setColorAt(1.0, qcolor_alpha(tok.background, opacity))
        painter.setBrush(bg_grad)
        painter.drawPath(path)

        # Delicate hairline glass rim tinted by theme border token
        border = QPainterPath()
        start_y = min(ear, h * 0.6)
        border.moveTo(left + ear + 0.5, start_y)
        border.lineTo(left + ear + 0.5, h - br)
        border.quadTo(left + ear + 0.5, h - 0.5, left + ear + br, h - 0.5)
        border.lineTo(right - ear - br, h - 0.5)
        border.quadTo(right - ear - 0.5, h - 0.5, right - ear - 0.5, h - br)
        border.lineTo(right - ear - 0.5, start_y)
        rim_alpha = 0.85 if tok.is_high_contrast else (0.55 if tok.is_dark else 0.90)
        painter.setPen(QPen(qcolor_alpha(tok.border if self._state == NotchState.HIDDEN_STUB else tok.border_subtle, rim_alpha), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(border)

        # Tiny Sakura indicator line OR minimalist wave inside the hidden stub
        if self._state == NotchState.HIDDEN_STUB or h <= 16.0:
            if self._is_music_playing() or (self._state == NotchState.HIDDEN_STUB and self._visualizer.isAnimating()):
                mini_bars = self._visualizer.sampleBars(11)
                n_bars = len(mini_bars)
                bar_w = 2.0
                gap = 2.0
                total_w = n_bars * bar_w + (n_bars - 1) * gap
                start_x = (self.CANVAS_W - total_w) / 2.0
                base_y = h - 2.6
                max_bh = max(3.5, h - 5.2)

                painter.setPen(Qt.PenStyle.NoPen)
                for i, level in enumerate(mini_bars):
                    clamped = max(0.0, min(1.0, float(level)))
                    bh = max(2.0, max_bh * clamped)
                    x = start_x + i * (bar_w + gap)
                    y = base_y - bh
                    painter.setBrush(qcolor_alpha(tok.accent, 0.72 + 0.28 * clamped))
                    painter.drawRoundedRect(QRectF(x, y, bar_w, bh), 1.0, 1.0)

                if self._unread_count > 0:
                    dot_x = start_x + total_w + 5.0
                    dot_y = (h - 4.5) / 2.0
                    painter.setBrush(QColor(self._unread_accent_color))
                    painter.drawEllipse(QRectF(dot_x, dot_y, 4.5, 4.5))
            else:
                pill_w = min(26.0, max(12.0, (w - 2 * ear) * 0.45))
                px = (self.CANVAS_W - pill_w) / 2.0
                py = max(2.0, h - 4.0)
                ind_color = (
                    QColor(self._unread_accent_color)
                    if self._unread_count > 0
                    else qcolor_alpha(tok.accent, 0.72)
                )
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(ind_color)
                painter.drawRoundedRect(QRectF(px, py, pill_w, 2.2), 1.1, 1.1)
