"""Detachable translucent floating synced-lyrics window."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QMouseEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from src.models import LyricsData, TrackInfo
from src.theme import get_theme_manager, qcolor_alpha, rgba_css
from src.ui.lyrics_widget import SyncedLyricsWidget
from src.ui.widgets import NusaIconButton
from src.utils.resources import get_app_icon


class FloatingLyricsWindow(QWidget):
    """Translucent always-on-top draggable & resizable lyrics overlay."""

    dock_requested = Signal()
    closed_signal = Signal()
    offset_changed = Signal(float)
    romanize_toggled = Signal(bool)
    geometry_or_opacity_changed = Signal(int, int, int, int, float)

    _RESIZE_MARGIN = 14

    def __init__(
        self,
        x: int = -1,
        y: int = -1,
        w: int = 460,
        h: int = 220,
        opacity: float = 0.48,
        initial_offset: float = 0.0,
        romanize_enabled: bool = True,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._bg_opacity = max(0.15, min(0.92, float(opacity)))
        self._hovered = False
        self._dragging = False
        self._resizing = False
        self._drag_offset = QPoint()
        self._resize_start_pos = QPoint()
        self._resize_start_geom = QRect()

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setMinimumSize(280, 130)
        self.setWindowIcon(get_app_icon())
        self.setMouseTracking(True)

        w = max(280, w)
        h = max(130, h)
        if x < 0 or y < 0:
            geo = QApplication.primaryScreen().availableGeometry() if QApplication.primaryScreen() else QRect(0, 0, 1920, 1080)
            x = geo.x() + (geo.width() - w) // 2
            y = geo.y() + geo.height() - h - 60
        self.setGeometry(x, y, w, h)

        self._build_ui(initial_offset, romanize_enabled)

        # Reliable hover polling so controls appear cleanly when cursor is inside
        self._hover_timer = QTimer(self)
        self._hover_timer.setInterval(80)
        self._hover_timer.timeout.connect(self._check_hover)
        self._hover_timer.start()

    def _build_ui(self, initial_offset: float, romanize_enabled: bool) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(2)

        # Hover-only top control bar
        self._top_bar = QWidget(self)
        self._top_bar.setFixedHeight(28)
        tl = QHBoxLayout(self._top_bar)
        tl.setContentsMargins(6, 0, 4, 0)
        tl.setSpacing(6)

        self._title_lbl = QLabel("Letra flotante (arrastra para mover)", self._top_bar)
        tl.addWidget(self._title_lbl, 1)

        self._op_lbl = QLabel("Opacidad", self._top_bar)
        tl.addWidget(self._op_lbl)

        self._op_slider = QSlider(Qt.Orientation.Horizontal, self._top_bar)
        self._op_slider.setRange(15, 90)
        self._op_slider.setFixedWidth(64)
        self._op_slider.setValue(int(self._bg_opacity * 100))
        self._op_slider.setToolTip("Ajustar transparencia")
        self._op_slider.valueChanged.connect(self._on_opacity_changed)
        tl.addWidget(self._op_slider)

        self._dock_btn = NusaIconButton("dock", size=24, parent=self._top_bar)
        self._dock_btn.setToolTip("Volver a anclar al notch")
        self._dock_btn.clicked.connect(self._on_dock_clicked)
        tl.addWidget(self._dock_btn)

        self._close_btn = NusaIconButton("close", size=24, parent=self._top_bar)
        self._close_btn.setToolTip("Cerrar letra flotante")
        self._close_btn.clicked.connect(self._on_close_clicked)
        tl.addWidget(self._close_btn)

        root.addWidget(self._top_bar)

        self._lyrics_widget = SyncedLyricsWidget(
            initial_offset, romanize_enabled=romanize_enabled, parent=self
        )
        self._lyrics_widget.setDetachButtonVisible(False)
        self._lyrics_widget._canvas.setShadowEnabled(True)
        self._lyrics_widget._canvas.setFadeEdges(False)
        self._lyrics_widget._canvas.setFontSizes(16, 12)
        self._lyrics_widget.offset_changed.connect(self.offset_changed.emit)
        self._lyrics_widget.romanize_toggled.connect(self.romanize_toggled.emit)
        root.addWidget(self._lyrics_widget, 1)

        self.applyTheme()
        get_theme_manager().theme_changed.connect(self.applyTheme)
        self._set_controls_visible(False)

    def applyTheme(self, _tokens=None) -> None:
        tok = get_theme_manager().tokens
        self._title_lbl.setStyleSheet(
            f"color: {tok.text_primary}; font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: 11.5px; font-weight: 600;"
        )
        self._op_lbl.setStyleSheet(f"color: {tok.text_secondary}; font-size: 10.5px;")
        self._op_slider.setStyleSheet(
            f"""
            QSlider::groove:horizontal {{ height: 4px; background: {rgba_css(tok.lavender, 0.35)}; border-radius: 2px; }}
            QSlider::sub-page:horizontal {{ background: {tok.accent}; border-radius: 2px; }}
            QSlider::handle:horizontal {{ background: {tok.accent}; width: 10px; height: 10px; margin: -3px 0; border-radius: 5px; }}
            """
        )
        self._lyrics_widget._canvas.setShadowEnabled(tok.is_dark)
        self.update()

    def setTrack(self, track: TrackInfo) -> None:
        if track.title:
            artist = f" — {track.artist}" if track.artist else ""
            self._title_lbl.setText(f"{track.title}{artist}")
        else:
            self._title_lbl.setText("Letra flotante (arrastra para mover)")

    def setLyrics(self, lyrics: Optional[LyricsData]) -> None:
        self._lyrics_widget.setLyrics(lyrics)

    def updatePosition(self, pos_sec: float) -> None:
        self._lyrics_widget.updatePosition(pos_sec)

    def setOffsetSeconds(self, offset_sec: float) -> None:
        self._lyrics_widget.setOffsetSeconds(offset_sec)

    def setRomanizeEnabled(self, enabled: bool) -> None:
        self._lyrics_widget.setRomanizeEnabled(enabled)

    def _on_opacity_changed(self, value: int) -> None:
        self._bg_opacity = max(0.15, min(0.92, value / 100.0))
        self.update()
        self._emit_state()

    def _on_dock_clicked(self) -> None:
        self.hide()
        self.dock_requested.emit()

    def _on_close_clicked(self) -> None:
        self.hide()
        self.closed_signal.emit()

    def _emit_state(self) -> None:
        g = self.geometry()
        self.geometry_or_opacity_changed.emit(g.x(), g.y(), g.width(), g.height(), self._bg_opacity)

    def _set_controls_visible(self, visible: bool) -> None:
        self._top_bar.setVisible(visible)
        self._lyrics_widget._minus_btn.parentWidget().setVisible(visible)
        self.update()

    def _check_hover(self) -> None:
        if not self.isVisible():
            return
        inside = self.geometry().contains(QCursor.pos()) or self._dragging or self._resizing
        if inside != self._hovered:
            self._hovered = inside
            self._set_controls_visible(inside)

    def _in_resize_corner(self, pos: QPoint) -> bool:
        return (
            pos.x() >= self.width() - self._RESIZE_MARGIN
            and pos.y() >= self.height() - self._RESIZE_MARGIN
        )

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            if self._in_resize_corner(pos):
                self._resizing = True
                self._resize_start_pos = event.globalPosition().toPoint()
                self._resize_start_geom = self.geometry()
                event.accept()
                return
            self._dragging = True
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position().toPoint()
        if self._resizing:
            delta = event.globalPosition().toPoint() - self._resize_start_pos
            new_w = max(self.minimumWidth(), self._resize_start_geom.width() + delta.x())
            new_h = max(self.minimumHeight(), self._resize_start_geom.height() + delta.y())
            self.resize(new_w, new_h)
            event.accept()
            return
        if self._dragging:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return

        if self._in_resize_corner(pos):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        else:
            self.setCursor(Qt.CursorShape.SizeAllCursor if self._hovered else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._dragging or self._resizing:
            self._dragging = False
            self._resizing = False
            self._emit_state()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        path = QPainterPath()
        path.addRoundedRect(rect, 18.0, 18.0)

        tok = get_theme_manager().tokens
        alpha = self._bg_opacity
        if self._hovered:
            alpha = min(0.94, alpha + 0.14)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(qcolor_alpha(tok.background, alpha))
        painter.drawPath(path)

        painter.setPen(QPen(qcolor_alpha(tok.border if self._hovered else tok.border_subtle, 0.85 if self._hovered else 0.40), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

        if self._hovered:
            pen = QPen(qcolor_alpha(tok.accent, 0.72), 1.5)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            w, h = self.width(), self.height()
            painter.drawLine(w - 13, h - 5, w - 5, h - 13)
            painter.drawLine(w - 9, h - 5, w - 5, h - 9)
