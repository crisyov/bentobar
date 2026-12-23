"""Windows-style per-app volume mixer drawer widget for BentoBar."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QFileInfo, Qt, Signal
from PySide6.QtGui import QFontMetrics, QPixmap
from PySide6.QtWidgets import (
    QFileIconProvider,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from src.theme import FONT_CSS_STACK, get_theme_manager, rgba_css
from src.ui.widgets import AppIconBadge, NusaIconButton
from src.utils.volume import AppAudioSession, SystemVolumeController


def _slider_styles() -> tuple[str, str, str]:
    tok = get_theme_manager().tokens
    active = f"""
        QSlider::groove:horizontal {{ height: 4px; background: {rgba_css(tok.lavender, 0.30)}; border-radius: 2px; }}
        QSlider::sub-page:horizontal {{ background: {tok.text_primary}; border-radius: 2px; }}
        QSlider::handle:horizontal {{ background: {tok.text_primary}; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; }}
    """
    muted = f"""
        QSlider::groove:horizontal {{ height: 4px; background: {rgba_css(tok.lavender, 0.20)}; border-radius: 2px; }}
        QSlider::sub-page:horizontal {{ background: {tok.text_muted}; border-radius: 2px; }}
        QSlider::handle:horizontal {{ background: {tok.text_muted}; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; }}
    """
    master = f"""
        QSlider::groove:horizontal {{ height: 5px; background: {rgba_css(tok.lavender, 0.35)}; border-radius: 2px; }}
        QSlider::sub-page:horizontal {{ background: {tok.accent}; border-radius: 2px; }}
        QSlider::handle:horizontal {{ background: {tok.accent}; width: 13px; height: 13px; margin: -4px 0; border-radius: 6px; }}
    """
    return active, muted, master


def _elide_label(lbl: QLabel, text: str, max_px: int) -> None:
    fm = QFontMetrics(lbl.font())
    lbl.setText(fm.elidedText(text, Qt.TextElideMode.ElideRight, max_px))


class _AppVolumeRow(QFrame):
    """Single compact row representing one app's audio volume and mute toggle."""

    _icon_provider: Optional[QFileIconProvider] = None
    _icon_cache: dict[str, Optional[QPixmap]] = {}

    volume_changed = Signal(str, int)
    mute_clicked = Signal(str)

    def __init__(self, session: AppAudioSession, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.session_key = session.session_key
        self._build_ui(session)
        self.syncState(session)

    @classmethod
    def _load_exe_pixmap(cls, exe_path: str) -> Optional[QPixmap]:
        if not exe_path:
            return None
        key = exe_path.lower()
        if key in cls._icon_cache:
            return cls._icon_cache[key]
        try:
            fi = QFileInfo(exe_path)
            if not fi.exists():
                cls._icon_cache[key] = None
                return None
            if cls._icon_provider is None:
                cls._icon_provider = QFileIconProvider()
            icon = cls._icon_provider.icon(fi)
            pm = icon.pixmap(22, 22)
            res = pm if not pm.isNull() else None
        except Exception:
            res = None
        cls._icon_cache[key] = res
        return res

    def _build_ui(self, session: AppAudioSession) -> None:
        self.setFixedHeight(44)
        self._muted_visual = False

        row = QHBoxLayout(self)
        row.setContentsMargins(10, 4, 10, 4)
        row.setSpacing(8)

        # App icon (real Windows EXE icon or vector AppIconBadge fallback)
        use_exe = (not session.is_system) and session.process_name.lower() != "svchost.exe"
        exe_pm = self._load_exe_pixmap(session.exe_path) if use_exe else None
        if exe_pm is not None:
            icon_lbl = QLabel(self)
            icon_lbl.setFixedSize(24, 24)
            icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon_lbl.setStyleSheet("background: transparent;")
            icon_lbl.setPixmap(exe_pm)
            row.addWidget(icon_lbl)
        else:
            badge = AppIconBadge(size=22, parent=self)
            badge.setApp(session.display_name, session.accent_color, session.process_name)
            row.addWidget(badge)

        # Name + active mint indicator dot
        name_wrap = QWidget(self)
        name_wrap.setStyleSheet("background: transparent;")
        name_wrap.setFixedWidth(134)
        name_lay = QHBoxLayout(name_wrap)
        name_lay.setContentsMargins(0, 0, 0, 0)
        name_lay.setSpacing(5)

        self._name_lbl = QLabel(self)
        self._name_lbl.setStyleSheet(
            "background: transparent; color: #ECECF3; font-family: 'Segoe UI'; "
            "font-size: 12px; font-weight: 600;"
        )
        self._name_lbl.setToolTip(session.display_name)
        _elide_label(self._name_lbl, session.display_name, 120)

        self._active_dot = QLabel(name_wrap)
        self._active_dot.setFixedSize(6, 6)
        self._active_dot.setStyleSheet("background-color: #5CE1A6; border-radius: 3px;")
        self._active_dot.setToolTip("Reproduciendo audio ahora")

        name_lay.addWidget(self._name_lbl)
        name_lay.addWidget(self._active_dot)
        name_lay.addStretch(1)
        row.addWidget(name_wrap)

        self._mute_btn = NusaIconButton("volume", size=24, parent=self)
        self._mute_btn.setToolTip("Silenciar / activar aplicación")
        self._mute_btn.clicked.connect(lambda: self.mute_clicked.emit(self.session_key))
        row.addWidget(self._mute_btn)

        self._slider = QSlider(Qt.Orientation.Horizontal, self)
        self._slider.setRange(0, 100)
        self._slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self._slider.valueChanged.connect(self._on_slider_changed)
        row.addWidget(self._slider, 1)

        self._pct_lbl = QLabel("100%", self)
        self._pct_lbl.setFixedWidth(34)
        self._pct_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self._pct_lbl)
        self.applyTheme()

    def applyTheme(self) -> None:
        tok = get_theme_manager().tokens
        active_s, muted_s, _ = _slider_styles()
        self.setStyleSheet(
            f"QFrame {{ background: {tok.surface_elevated}; border-radius: 10px; border: 1px solid {tok.border_subtle}; }}"
            f"QFrame:hover {{ background: {tok.surface_hover}; }}"
        )
        self._name_lbl.setStyleSheet(
            f"background: transparent; border: none; color: {tok.text_primary}; font-family: {FONT_CSS_STACK}; font-size: 12px; font-weight: 600;"
        )
        self._active_dot.setStyleSheet(f"background-color: {tok.accent}; border-radius: 3px; border: none;")
        self._pct_lbl.setStyleSheet(
            f"background: transparent; border: none; color: {tok.text_secondary}; font-family: {FONT_CSS_STACK}; font-size: 11px; font-weight: 600;"
        )
        self._slider.setStyleSheet(muted_s if self._muted_visual else active_s)

    def _on_slider_changed(self, value: int) -> None:
        self._pct_lbl.setText(f"{value}%")
        self._muted_visual = value == 0
        active_s, muted_s, _ = _slider_styles()
        self._mute_btn.setIconName("muted" if self._muted_visual else "volume")
        self._slider.setStyleSheet(muted_s if self._muted_visual else active_s)
        self.volume_changed.emit(self.session_key, value)

    def syncState(self, session: AppAudioSession) -> None:
        self._active_dot.setVisible(session.is_active)
        self._name_lbl.setToolTip(session.display_name)
        _elide_label(self._name_lbl, session.display_name, 120 if session.is_active else 130)

        if self._slider.isSliderDown():
            return

        val = max(0, min(100, int(round(session.volume * 100))))
        self._muted_visual = session.muted or val == 0
        active_s, muted_s, _ = _slider_styles()
        self._slider.blockSignals(True)
        self._slider.setValue(val)
        self._slider.setStyleSheet(muted_s if self._muted_visual else active_s)
        self._slider.blockSignals(False)
        self._mute_btn.setIconName("muted" if self._muted_visual else "volume")
        self._pct_lbl.setText(f"{val}%")


class VolumeMixerWidget(QWidget):
    """Master volume + per-app Windows Volume Mixer drawer inside the notch."""

    master_mute_changed = Signal(bool)
    master_volume_changed = Signal(int)

    def __init__(
        self,
        volume_ctrl: SystemVolumeController,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._ctrl = volume_ctrl
        self._rows: dict[str, _AppVolumeRow] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 4, 0, 4)
        root.setSpacing(6)

        # Header row: title + output device + refresh
        hdr = QHBoxLayout()
        hdr.setSpacing(6)

        self._title_lbl = QLabel("Mezclador de volumen", self)
        self._device_lbl = QLabel("", self)

        self._refresh_btn = NusaIconButton("detect", size=22, parent=self)
        self._refresh_btn.setToolTip("Actualizar lista de aplicaciones")
        self._refresh_btn.clicked.connect(self.refresh)

        hdr.addWidget(self._title_lbl)
        hdr.addSpacing(4)
        hdr.addWidget(self._device_lbl, 1)
        hdr.addWidget(self._refresh_btn)
        root.addLayout(hdr)

        # Master volume card
        self._master_card = QFrame(self)
        self._master_card.setFixedHeight(48)
        ml = QHBoxLayout(self._master_card)
        ml.setContentsMargins(10, 4, 10, 4)
        ml.setSpacing(8)

        self._master_mute_btn = NusaIconButton("volume", size=26, parent=self._master_card)
        self._master_mute_btn.setToolTip("Silenciar / activar volumen principal")
        self._master_mute_btn.clicked.connect(self._on_master_mute_clicked)

        self._master_lbl = QLabel("Volumen principal", self._master_card)
        self._master_lbl.setFixedWidth(116)

        self._master_slider = QSlider(Qt.Orientation.Horizontal, self._master_card)
        self._master_slider.setRange(0, 100)
        self._master_slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self._master_slider.valueChanged.connect(self._on_master_slider_changed)

        self._master_pct_lbl = QLabel("100%", self._master_card)
        self._master_pct_lbl.setFixedWidth(36)
        self._master_pct_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        ml.addWidget(self._master_mute_btn)
        ml.addWidget(self._master_lbl)
        ml.addWidget(self._master_slider, 1)
        ml.addWidget(self._master_pct_lbl)
        root.addWidget(self._master_card)

        self._div = QWidget(self)
        self._div.setFixedHeight(1)
        root.addWidget(self._div)

        # Scrollable per-app list
        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._list_host = QWidget()
        self._list_host.setStyleSheet("background: transparent;")
        self._list_layout = QVBoxLayout(self._list_host)
        self._list_layout.setContentsMargins(0, 2, 4, 2)
        self._list_layout.setSpacing(6)

        self._empty_lbl = QLabel("No hay aplicaciones con audio activo.", self._list_host)
        self._empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._list_layout.addWidget(self._empty_lbl)
        self._list_layout.addStretch(1)

        self._scroll.setWidget(self._list_host)
        root.addWidget(self._scroll, 1)
        self._master_muted_visual = False
        self.applyTheme()
        get_theme_manager().theme_changed.connect(self.applyTheme)

    def applyTheme(self, _tokens=None) -> None:
        tok = get_theme_manager().tokens
        _, muted_s, master_s = _slider_styles()
        self._title_lbl.setStyleSheet(f"color: {tok.text_primary}; font-family: {FONT_CSS_STACK}; font-size: 13px; font-weight: 700;")
        self._device_lbl.setStyleSheet(f"color: {tok.text_muted}; font-family: {FONT_CSS_STACK}; font-size: 11px;")
        self._master_card.setStyleSheet(
            f"QFrame {{ background: {rgba_css(tok.accent, 0.12)}; border: 1px solid {rgba_css(tok.accent, 0.34)}; border-radius: 12px; }}"
        )
        self._master_lbl.setStyleSheet(f"background: transparent; border: none; color: {tok.text_primary}; font-family: {FONT_CSS_STACK}; font-size: 12px; font-weight: 700;")
        self._master_pct_lbl.setStyleSheet(f"background: transparent; border: none; color: {tok.accent}; font-family: {FONT_CSS_STACK}; font-size: 11.5px; font-weight: 700;")
        self._master_slider.setStyleSheet(muted_s if self._master_muted_visual else master_s)
        self._div.setStyleSheet(f"background-color: {tok.border_subtle};")
        self._scroll.setStyleSheet(
            f"""
            QScrollArea {{ background: transparent; }}
            QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px 0; }}
            QScrollBar::handle:vertical {{ background: {rgba_css(tok.lavender, 0.38)}; border-radius: 3px; min-height: 24px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
            """
        )
        self._empty_lbl.setStyleSheet(f"color: {tok.text_muted}; font-size: 12px; padding: 36px 0;")
        for row in self._rows.values():
            row.applyTheme()

    def _on_master_slider_changed(self, value: int) -> None:
        self._ctrl.set_volume(value / 100.0)
        if value > 0 and self._ctrl.is_muted():
            self._ctrl.set_muted(False)
        self._master_muted_visual = value == 0
        _, muted_s, master_s = _slider_styles()
        self._master_mute_btn.setIconName("muted" if self._master_muted_visual else "volume")
        self._master_slider.setStyleSheet(muted_s if self._master_muted_visual else master_s)
        self._master_pct_lbl.setText(f"{value}%")
        self.master_volume_changed.emit(value)
        self.master_mute_changed.emit(self._master_muted_visual)

    def _on_master_mute_clicked(self) -> None:
        muted = self._ctrl.toggle_mute()
        if muted is None:
            return
        self._master_muted_visual = muted
        _, muted_s, master_s = _slider_styles()
        self._master_mute_btn.setIconName("muted" if muted else "volume")
        self._master_slider.setStyleSheet(muted_s if muted else master_s)
        self.master_mute_changed.emit(muted)

    def _on_app_volume_changed(self, session_key: str, value: int) -> None:
        self._ctrl.set_app_volume(session_key, value / 100.0)

    def _on_app_mute_clicked(self, session_key: str) -> None:
        new_muted = self._ctrl.toggle_app_mute(session_key)
        if new_muted is None:
            return
        self.refresh()

    def refresh(self) -> None:
        """Refresh output device name, master volume, and individual app sessions."""
        self._ctrl.refresh_endpoint()
        dev_name = self._ctrl.get_output_device_name()
        _elide_label(self._device_lbl, dev_name, 190)
        self._device_lbl.setToolTip(dev_name)

        if not self._master_slider.isSliderDown():
            m_val = max(0, min(100, int(round(self._ctrl.get_volume() * 100))))
            m_muted = self._ctrl.is_muted() or m_val == 0
            self._master_muted_visual = m_muted
            _, muted_s, master_s = _slider_styles()
            self._master_slider.blockSignals(True)
            self._master_slider.setValue(m_val)
            self._master_slider.setStyleSheet(muted_s if m_muted else master_s)
            self._master_slider.blockSignals(False)
            self._master_mute_btn.setIconName("muted" if m_muted else "volume")
            self._master_pct_lbl.setText(f"{m_val}%")

        sessions = self._ctrl.list_app_sessions()
        active_keys = {s.session_key for s in sessions}

        # Remove rows that disappeared
        for stale_key in list(self._rows.keys()):
            if stale_key not in active_keys:
                row = self._rows.pop(stale_key)
                self._list_layout.removeWidget(row)
                row.deleteLater()

        if not sessions:
            self._empty_lbl.show()
            return

        self._empty_lbl.hide()

        # Reuse existing rows and reorder to match sort order
        for idx, session in enumerate(sessions):
            row = self._rows.get(session.session_key)
            if row is None:
                row = _AppVolumeRow(session, self._list_host)
                row.volume_changed.connect(self._on_app_volume_changed)
                row.mute_clicked.connect(self._on_app_mute_clicked)
                self._rows[session.session_key] = row
                self._list_layout.insertWidget(idx, row)
            else:
                row.syncState(session)
                cur_idx = self._list_layout.indexOf(row)
                if cur_idx != idx:
                    self._list_layout.removeWidget(row)
                    self._list_layout.insertWidget(idx, row)
