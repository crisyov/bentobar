"""Notification banner and phone-style notification list widgets for the notch."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.models import NotificationItem
from src.ui.widgets import AppIconBadge, NusaIconButton


class NotificationBannerWidget(QWidget):
    """Wide momentary banner displayed inside the notch when a Windows notification arrives."""

    clicked = Signal()
    clicked_item = Signal(object)
    dismiss_clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._current_item: Optional[NotificationItem] = None
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 8, 4, 6)
        root.setSpacing(6)

        # Header: App icon badge + friendly name + time + close
        hdr = QHBoxLayout()
        hdr.setSpacing(8)

        self._app_icon = AppIconBadge(size=20, parent=self)

        self._app_lbl = QLabel("App", self)
        self._app_lbl.setStyleSheet(
            "color: #ECECF4; font-family: 'Segoe UI'; font-size: 12.5px; font-weight: 700;"
        )

        self._time_lbl = QLabel("", self)
        self._time_lbl.setStyleSheet(
            "color: rgba(255,255,255,0.52); font-family: 'Segoe UI'; font-size: 11.5px;"
        )

        self._close_btn = NusaIconButton("close", size=22, parent=self)
        self._close_btn.setToolTip("Ocultar notificación")
        self._close_btn.clicked.connect(self.dismiss_clicked.emit)

        hdr.addWidget(self._app_icon)
        hdr.addWidget(self._app_lbl)
        hdr.addStretch(1)
        hdr.addWidget(self._time_lbl)
        hdr.addWidget(self._close_btn)
        root.addLayout(hdr)

        # Content row: optional thumbnail + title/body
        body_row = QHBoxLayout()
        body_row.setSpacing(10)

        self._thumb = QLabel(self)
        self._thumb.setFixedSize(44, 44)
        self._thumb.setStyleSheet("border-radius: 10px; background: #1B1B22;")
        self._thumb.hide()
        body_row.addWidget(self._thumb)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)

        self._title_lbl = QLabel("", self)
        self._title_lbl.setStyleSheet(
            "color: #FFFFFF; font-family: 'Segoe UI'; font-size: 14px; font-weight: 700;"
        )
        self._title_lbl.setWordWrap(False)

        self._body_lbl = QLabel("", self)
        self._body_lbl.setStyleSheet(
            "color: #C4C4D0; font-family: 'Segoe UI'; font-size: 12.5px;"
        )
        self._body_lbl.setWordWrap(True)
        self._body_lbl.setMaximumHeight(38)

        text_col.addWidget(self._title_lbl)
        text_col.addWidget(self._body_lbl)
        body_row.addLayout(text_col, 1)
        root.addLayout(body_row)

    def setNotification(self, item: NotificationItem) -> None:
        self._current_item = item
        self._app_icon.setApp(item.app_name, item.app_color, item.app_id)
        self._app_lbl.setText(item.app_name)
        self._time_lbl.setText(item.timestamp_str)

        title = (item.title or "").strip()
        body = (item.body or "").strip()
        if body and title.lower() == item.app_name.strip().lower():
            self._title_lbl.setText(body)
            self._body_lbl.setText("")
            self._body_lbl.hide()
        else:
            self._title_lbl.setText(title or item.app_name)
            self._body_lbl.setText(body)
            self._body_lbl.setVisible(bool(body))

        if item.image_path:
            pm = QPixmap(item.image_path)
            if not pm.isNull():
                self._thumb.setPixmap(
                    pm.scaled(44, 44, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
                )
                self._thumb.show()
                return
        self._thumb.hide()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked_item.emit(self._current_item)
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class _NotificationCard(QFrame):
    """Single card inside the phone-style Notification Center."""

    dismissed = Signal(int)
    clicked = Signal(object)

    def __init__(self, item: NotificationItem, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._notif_id = item.notif_id
        self._item = item
        is_update_card = item.app_id == "BentoBar.Update"
        if is_update_card:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            border_rgba = "rgba(92, 225, 166, 0.38)"
        else:
            border_rgba = "rgba(255, 255, 255, 0.07)"
        self.setStyleSheet(
            f"""
            QFrame {{
                background-color: rgba(255, 255, 255, 0.06);
                border: 1px solid {border_rgba};
                border-radius: 12px;
            }}
            QFrame:hover {{
                background-color: rgba(255, 255, 255, 0.11);
            }}
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 10, 9)
        layout.setSpacing(3)

        top = QHBoxLayout()
        top.setSpacing(8)
        icon_badge = AppIconBadge(size=20, parent=self)
        icon_badge.setApp(item.app_name, item.app_color, item.app_id)

        app_lbl = QLabel(item.app_name, self)
        app_lbl.setStyleSheet(
            "color: #E4E4EE; font-size: 12px; font-weight: 700; border: none; background: transparent;"
        )

        time_lbl = QLabel(item.timestamp_str, self)
        time_lbl.setStyleSheet("color: rgba(255,255,255,0.45); font-size: 10.5px; border: none; background: transparent;")

        close_btn = NusaIconButton("close", size=20, parent=self)
        close_btn.clicked.connect(lambda: self.dismissed.emit(self._notif_id))

        top.addWidget(icon_badge)
        top.addWidget(app_lbl)
        top.addStretch(1)
        top.addWidget(time_lbl)
        top.addWidget(close_btn)
        layout.addLayout(top)

        title_txt = (item.title or "").strip()
        body_txt = (item.body or "").strip()
        if body_txt and title_txt.lower() == item.app_name.strip().lower():
            msg_lbl = QLabel(body_txt, self)
            msg_lbl.setWordWrap(True)
            msg_lbl.setStyleSheet(
                "color: #FFFFFF; font-size: 12.5px; font-weight: 600; border: none; background: transparent;"
            )
            layout.addWidget(msg_lbl)
        else:
            title_lbl = QLabel(title_txt or item.app_name, self)
            title_lbl.setWordWrap(True)
            title_lbl.setStyleSheet("color: #FFFFFF; font-size: 13px; font-weight: 700; border: none; background: transparent;")
            layout.addWidget(title_lbl)

            if body_txt:
                body_lbl = QLabel(body_txt, self)
                body_lbl.setWordWrap(True)
                body_lbl.setStyleSheet("color: #B8B8C4; font-size: 12px; border: none; background: transparent;")
                layout.addWidget(body_lbl)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._item)
            event.accept()
            return
        super().mousePressEvent(event)


class NotificationCenterWidget(QWidget):
    """Phone-style scrollable list of recent Windows notifications."""

    dismiss_one = Signal(int)
    notification_clicked = Signal(object)
    clear_all_requested = Signal()
    suppress_toggled = Signal(bool)
    open_dnd_requested = Signal()
    back_requested = Signal()

    def __init__(self, suppress_enabled: bool = True, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._suppress_enabled = suppress_enabled
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 4, 0, 4)
        root.setSpacing(6)

        # Toolbar
        bar = QHBoxLayout()
        bar.setSpacing(6)

        title = QLabel("Notificaciones", self)
        title.setStyleSheet("color: #FFFFFF; font-size: 14px; font-weight: 700;")
        bar.addWidget(title)
        bar.addStretch(1)

        pill_style = (
            "QPushButton { background: rgba(255,255,255,0.08); color: #D4D4DC; "
            "border: none; border-radius: 7px; padding: 3px 8px; font-size: 10.5px; font-weight: 600; }"
            "QPushButton:hover { background: rgba(255,255,255,0.16); color: #FFFFFF; }"
            "QPushButton:checked { background: rgba(92,225,166,0.22); color: #5CE1A6; }"
        )

        self._supp_btn = QPushButton("Ocultar popups Win", self)
        self._supp_btn.setCheckable(True)
        self._supp_btn.setChecked(self._suppress_enabled)
        self._supp_btn.setStyleSheet(pill_style)
        self._supp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._supp_btn.setToolTip("Oculta los avisos de abajo a la derecha automáticamente")
        self._supp_btn.toggled.connect(self.suppress_toggled.emit)

        self._dnd_btn = QPushButton("No molestar", self)
        self._dnd_btn.setStyleSheet(pill_style)
        self._dnd_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._dnd_btn.setToolTip("Abrir configuración de 'No molestar' en Windows")
        self._dnd_btn.clicked.connect(self.open_dnd_requested.emit)

        self._clear_btn = NusaIconButton("trash", size=24, parent=self)
        self._clear_btn.setToolTip("Limpiar notificaciones")
        self._clear_btn.clicked.connect(self.clear_all_requested.emit)

        bar.addWidget(self._supp_btn)
        bar.addWidget(self._dnd_btn)
        bar.addWidget(self._clear_btn)
        root.addLayout(bar)

        # Scrollable cards list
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

        self._empty_lbl = QLabel("Sin notificaciones recientes.", self._list_host)
        self._empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_lbl.setStyleSheet("color: rgba(255,255,255,0.48); font-size: 12.5px; padding: 36px 0;")
        self._list_layout.addWidget(self._empty_lbl)
        self._list_layout.addStretch(1)

        self._scroll.setWidget(self._list_host)
        root.addWidget(self._scroll, 1)

        tip_lbl = QLabel(
            "Tip: Teams y WhatsApp se capturan aquí. Usa 'No molestar' de Windows para 0 avisos nativos.",
            self,
        )
        tip_lbl.setWordWrap(True)
        tip_lbl.setStyleSheet("color: rgba(255,255,255,0.42); font-size: 10px; padding: 2px 4px;")
        root.addWidget(tip_lbl)

    def setSuppressChecked(self, checked: bool) -> None:
        self._supp_btn.blockSignals(True)
        self._supp_btn.setChecked(checked)
        self._supp_btn.blockSignals(False)

    def setNotifications(self, items: list[NotificationItem]) -> None:
        # Remove existing cards cleanly (keep _empty_lbl and trailing stretch)
        while self._list_layout.count() > 2:
            child = self._list_layout.takeAt(0)
            if child and child.widget():
                child.widget().deleteLater()

        if not items:
            self._empty_lbl.show()
            return

        self._empty_lbl.hide()
        for idx, item in enumerate(items):
            card = _NotificationCard(item, self._list_host)
            card.dismissed.connect(self.dismiss_one.emit)
            card.clicked.connect(self.notification_clicked.emit)
            self._list_layout.insertWidget(idx, card)
