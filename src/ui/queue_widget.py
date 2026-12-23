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
from src.ui.widgets import NusaIconButton


class _QueueRow(QFrame):
    """Clickable glass row representing one track in the phone's Up Next queue."""

    clicked = Signal(int)

    def __init__(self, item: QueueTrackItem, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._queue_id = item.queue_id
        self.setFixedHeight(44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        if item.is_active:
            self.setStyleSheet(
                "QFrame { background: rgba(92,225,166,0.10); "
                "border: 1px solid rgba(92,225,166,0.24); border-radius: 10px; }"
                "QFrame:hover { background: rgba(92,225,166,0.15); }"
            )
        else:
            self.setStyleSheet(
                "QFrame { background: rgba(255,255,255,0.045); border: none; border-radius: 10px; }"
                "QFrame:hover { background: rgba(255,255,255,0.09); }"
            )

        row = QHBoxLayout(self)
        row.setContentsMargins(10, 4, 10, 4)
        row.setSpacing(8)

        dot = QLabel(self)
        dot.setFixedSize(7, 7)
        if item.is_active:
            dot.setStyleSheet("background: #5CE1A6; border-radius: 3px; border: none;")
        else:
            dot.setStyleSheet("background: rgba(255,255,255,0.18); border-radius: 3px; border: none;")
        row.addWidget(dot)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(1)

        title_lbl = QLabel(self)
        title_lbl.setStyleSheet(
            "background: transparent; border: none; color: #FFFFFF; "
            "font-family: 'Segoe UI'; font-size: 12px; font-weight: 600;"
        )
        t_fm = QFontMetrics(title_lbl.font())
        title_lbl.setText(t_fm.elidedText(item.title, Qt.TextElideMode.ElideRight, 320))
        title_lbl.setToolTip(item.title)

        artist_lbl = QLabel(self)
        artist_lbl.setStyleSheet(
            "background: transparent; border: none; color: #8E8E9E; "
            "font-family: 'Segoe UI'; font-size: 10.5px;"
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
                "background: rgba(92,225,166,0.20); border: none; color: #5CE1A6; "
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
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 4, 0, 4)
        root.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setSpacing(6)

        title = QLabel("A continuación", self)
        title.setStyleSheet(
            "color: #FFFFFF; font-family: 'Segoe UI'; font-size: 13px; font-weight: 700;"
        )

        self._count_lbl = QLabel("", self)
        self._count_lbl.setStyleSheet(
            "background: rgba(255,255,255,0.08); color: #B4B4C4; "
            "border-radius: 7px; padding: 1px 7px; font-size: 10px; font-weight: 600;"
        )
        self._count_lbl.hide()

        self._refresh_btn = NusaIconButton("detect", size=22, parent=self)
        self._refresh_btn.setToolTip("Actualizar cola de reproducción")
        self._refresh_btn.clicked.connect(self.refresh_requested.emit)

        hdr.addWidget(title)
        hdr.addWidget(self._count_lbl)
        hdr.addStretch(1)
        hdr.addWidget(self._refresh_btn)
        root.addLayout(hdr)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(
            """
            QScrollArea { background: transparent; }
            QScrollBar:vertical { background: transparent; width: 6px; margin: 2px 0; }
            QScrollBar::handle:vertical { background: rgba(255,255,255,0.18); border-radius: 3px; min-height: 24px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
            """
        )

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
        self._empty_lbl.setStyleSheet(
            "color: rgba(255,255,255,0.48); font-size: 12px; padding: 36px 12px;"
        )
        self._list_layout.addWidget(self._empty_lbl)
        self._list_layout.addStretch(1)

        self._scroll.setWidget(self._list_host)
        root.addWidget(self._scroll, 1)

    def setItems(self, items: list[QueueTrackItem]) -> None:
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
