"""Up Next media queue drawer widget for BentoBar."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.models import QueueTrackItem
from src.theme import FONT_CSS_STACK, get_theme_manager, rgba_css
from src.ui.widgets import NusaIconButton


class _QueueRow(QFrame):
    """Clickable Sakura glass row representing one track in the phone's Up Next queue."""

    clicked = Signal(int)

    def __init__(self, item: QueueTrackItem, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._queue_id = item.queue_id
        self.setFixedHeight(44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        tok = get_theme_manager().tokens

        if item.is_active:
            self.setStyleSheet(
                f"QFrame {{ background: {rgba_css(tok.accent, 0.14)}; "
                f"border: 1px solid {rgba_css(tok.accent, 0.42)}; border-radius: 10px; }}"
                f"QFrame:hover {{ background: {rgba_css(tok.accent, 0.22)}; }}"
            )
        else:
            self.setStyleSheet(
                f"QFrame {{ background: {tok.surface_elevated}; border: 1px solid {tok.border_subtle}; border-radius: 10px; }}"
                f"QFrame:hover {{ background: {tok.surface_hover}; }}"
            )

        row = QHBoxLayout(self)
        row.setContentsMargins(10, 4, 10, 4)
        row.setSpacing(8)

        dot = QLabel(self)
        dot.setFixedSize(7, 7)
        dot.setStyleSheet(
            f"background: {tok.accent if item.is_active else tok.text_muted}; border-radius: 3px; border: none;"
        )
        row.addWidget(dot)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(1)

        title_lbl = QLabel(self)
        title_lbl.setStyleSheet(
            f"background: transparent; border: none; color: {tok.text_primary}; "
            f"font-family: {FONT_CSS_STACK}; font-size: 12px; font-weight: 600;"
        )
        t_fm = QFontMetrics(title_lbl.font())
        title_lbl.setText(t_fm.elidedText(item.title, Qt.TextElideMode.ElideRight, 320))
        title_lbl.setToolTip(item.title)

        artist_lbl = QLabel(self)
        artist_lbl.setStyleSheet(
            f"background: transparent; border: none; color: {tok.text_muted}; "
            f"font-family: {FONT_CSS_STACK}; font-size: 10.5px;"
        )
        a_fm = QFontMetrics(artist_lbl.font())
        artist_lbl.setText(a_fm.elidedText(item.artist or "", Qt.TextElideMode.ElideRight, 320))
        artist_lbl.setVisible(bool(item.artist))

        text_col.addWidget(title_lbl)
        text_col.addWidget(artist_lbl)
        row.addLayout(text_col, 1)

        if item.is_active:
            badge = QLabel("Sonando", self)
            badge.setStyleSheet(
                f"background: {rgba_css(tok.accent, 0.22)}; border: none; color: {tok.accent}; "
                "border-radius: 6px; padding: 2px 7px; font-size: 9.5px; font-weight: 700;"
            )
            row.addWidget(badge)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._queue_id)
            event.accept()
            return
        super().mousePressEvent(event)


class QueueWidget(QWidget):
    """Displays the phone's upcoming playback queue and lets user jump to any track."""

    track_selected = Signal(int)
    refresh_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        self._last_items: list[QueueTrackItem] = []
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 4, 0, 4)
        root.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setSpacing(6)

        self._title_lbl = QLabel("A continuación", self)
        self._count_lbl = QLabel("", self)
        self._count_lbl.hide()

        self._refresh_btn = NusaIconButton("detect", size=22, parent=self)
        self._refresh_btn.setToolTip("Actualizar cola de reproducción")
        self._refresh_btn.clicked.connect(self.refresh_requested.emit)

        hdr.addWidget(self._title_lbl)
        hdr.addWidget(self._count_lbl)
        hdr.addStretch(1)
        hdr.addWidget(self._refresh_btn)
        root.addLayout(hdr)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._list_host = QWidget()
        self._list_host.setStyleSheet("background: transparent;")
        self._list_layout = QVBoxLayout(self._list_host)
        self._list_layout.setContentsMargins(0, 2, 4, 2)
        self._list_layout.setSpacing(6)

        self._empty_lbl = QLabel(
            "Cola de reproducción no disponible para esta sesión.",
            self._list_host,
        )
        self._empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_lbl.setWordWrap(True)
        self._list_layout.addWidget(self._empty_lbl)
        self._list_layout.addStretch(1)

        self._scroll.setWidget(self._list_host)
        root.addWidget(self._scroll, 1)
        self.applyTheme()
        get_theme_manager().theme_changed.connect(self.applyTheme)

    def applyTheme(self, _tokens=None) -> None:
        tok = get_theme_manager().tokens
        self._title_lbl.setStyleSheet(f"color: {tok.text_primary}; font-family: {FONT_CSS_STACK}; font-size: 13px; font-weight: 700;")
        self._count_lbl.setStyleSheet(
            f"background: {tok.surface_elevated}; color: {tok.text_secondary}; border: 1px solid {tok.border_subtle}; border-radius: 7px; padding: 1px 7px; font-size: 10px; font-weight: 600;"
        )
        self._scroll.setStyleSheet(
            f"""
            QScrollArea {{ background: transparent; }}
            QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px 0; }}
            QScrollBar::handle:vertical {{ background: {rgba_css(tok.lavender, 0.38)}; border-radius: 3px; min-height: 24px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
            """
        )
        self._empty_lbl.setStyleSheet(f"color: {tok.text_muted}; font-size: 12px; padding: 36px 12px;")
        if self._last_items:
            self.setItems(self._last_items)

    def setItems(self, items: list[QueueTrackItem]) -> None:
        self._last_items = list(items)
        while self._list_layout.count() > 2:
            child = self._list_layout.takeAt(0)
            if child and child.widget():
                child.widget().deleteLater()

        if not items:
            self._count_lbl.hide()
            self._empty_lbl.show()
            return

        self._empty_lbl.hide()
        self._count_lbl.setText(f"{len(items)}")
        self._count_lbl.show()
        for idx, item in enumerate(items):
            row = _QueueRow(item, self._list_host)
            row.clicked.connect(self.track_selected.emit)
            self._list_layout.insertWidget(idx, row)
