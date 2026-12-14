"""Custom vector-drawn PySide6 widgets for the NUSA-style notch UI."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QPushButton, QWidget


class MarqueeLabel(QWidget):
    """Single-line label that smoothly scrolls horizontally when text overflows."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._text = ""
        self._color = QColor("#FFFFFF")
        self._font = QFont("Segoe UI", 11, QFont.Weight.DemiBold)
        self._offset = 0.0
        self._pause_ticks = 20
        self._gap = 40

        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._step)
        self.setMinimumHeight(20)

    def setText(self, text: str) -> None:
        if text == self._text:
            return
        self._text = text
        self._offset = 0.0
        self._pause_ticks = 25
        self._update_timer()
        self.update()

    def text(self) -> str:
        return self._text

    def setTextColor(self, color: QColor) -> None:
        self._color = color
        self.update()

    def setCustomFont(self, font: QFont) -> None:
        self._font = font
        self._update_timer()
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_timer()

    def _update_timer(self) -> None:
        fm = QFontMetrics(self._font)
        text_w = fm.horizontalAdvance(self._text)
        if text_w > max(10, self.width() - 2):
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
            self._offset = 0.0

    def _step(self) -> None:
        if self._pause_ticks > 0:
            self._pause_ticks -= 1
            return
        fm = QFontMetrics(self._font)
        text_w = fm.horizontalAdvance(self._text)
        cycle = text_w + self._gap
        self._offset += 0.9
        if self._offset >= cycle:
            self._offset = 0.0
            self._pause_ticks = 30
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(self._font)
        painter.setPen(self._color)

        fm = QFontMetrics(self._font)
        text_w = fm.horizontalAdvance(self._text)
        y = (self.height() + fm.ascent() - fm.descent()) // 2

        if text_w <= self.width():
            painter.drawText(0, y, self._text)
        else:
            x = -int(self._offset)
            painter.drawText(x, y, self._text)
            painter.drawText(x + text_w + self._gap, y, self._text)


class RoundedCoverLabel(QWidget):
    """Displays rounded album art or a clean dark music-note placeholder."""

    def __init__(self, radius: int = 12, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._radius = radius
        self._pixmap: Optional[QPixmap] = None
        self._scaled: Optional[QPixmap] = None

    def setPixmapBytes(self, data: Optional[bytes]) -> None:
        if not data:
            self._pixmap = None
            self._scaled = None
            self.update()
            return
        pm = QPixmap()
        if pm.loadFromData(data):
            self._pixmap = pm
            self._rescale()
        else:
            self._pixmap = None
            self._scaled = None
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._rescale()

    def _rescale(self) -> None:
        if self._pixmap is None or self.width() <= 0 or self.height() <= 0:
            self._scaled = None
            return
        dpr = self.devicePixelRatioF()
        target = QSize(int(self.width() * dpr), int(self.height() * dpr))
        scaled = self._pixmap.scaled(
            target,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        scaled.setDevicePixelRatio(dpr)
        self._scaled = scaled

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0, 0, self.width(), self.height())

        clip = QPainterPath()
        clip.addRoundedRect(rect, self._radius, self._radius)
        painter.setClipPath(clip)

        if self._scaled is not None:
            sx = (self._scaled.width() / self._scaled.devicePixelRatioF() - self.width()) / 2.0
            sy = (self._scaled.height() / self._scaled.devicePixelRatioF() - self.height()) / 2.0
            painter.drawPixmap(QPointF(-sx, -sy), self._scaled)
            return

        # Dark placeholder matching NUSA screenshot
        painter.fillPath(clip, QColor("#212126"))

        # Crisp vector eighth-note pair
        w = self.width()
        h = self.height()
        note_color = QColor("#8A8A94")
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(note_color)

        cx1 = w * 0.36
        cx2 = w * 0.64
        cy1 = h * 0.68
        cy2 = h * 0.62
        rx = max(2.0, w * 0.085)
        ry = max(1.6, h * 0.068)

        painter.drawEllipse(QPointF(cx1, cy1), rx, ry)
        painter.drawEllipse(QPointF(cx2, cy2), rx, ry)

        pen = QPen(note_color, max(1.6, w * 0.055))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        stem_top_y1 = h * 0.32
        stem_top_y2 = h * 0.27
        painter.drawLine(QPointF(cx1 + rx * 0.8, cy1), QPointF(cx1 + rx * 0.8, stem_top_y1))
        painter.drawLine(QPointF(cx2 + rx * 0.8, cy2), QPointF(cx2 + rx * 0.8, stem_top_y2))

        beam_pen = QPen(note_color, max(2.2, w * 0.09))
        beam_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(beam_pen)
        painter.drawLine(QPointF(cx1 + rx * 0.8, stem_top_y1), QPointF(cx2 + rx * 0.8, stem_top_y2))


class EqualizerWidget(QWidget):
    """4-bar animated equalizer shown inside the collapsed NUSA notch when active."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._bands = [0.2, 0.4, 0.3, 0.2]
        self._active = False
        self._accent = QColor("#5CE1A6")
        self.setFixedSize(18, 14)

    def setLevels(self, bands: list[float], active: bool) -> None:
        if len(bands) >= 4:
            self._bands = [max(0.08, min(1.0, float(b))) for b in bands[:4]]
        self._active = active
        self.update()

    def setAccentColor(self, color: QColor) -> None:
        self._accent = color
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)

        bar_w = 2.6
        gap = 2.0
        total_w = 4 * bar_w + 3 * gap
        start_x = (self.width() - total_w) / 2.0
        max_h = self.height() - 2.0

        for i in range(4):
            level = self._bands[i] if self._active else 0.16
            bh = max(3.0, max_h * level)
            x = start_x + i * (bar_w + gap)
            y = (self.height() - bh) / 2.0
            color = self._accent if self._active else QColor(150, 150, 160, 140)
            painter.setBrush(color)
            painter.drawRoundedRect(QRectF(x, y, bar_w, bh), 1.3, 1.3)


class NotchProgressBar(QWidget):
    """Minimal rounded track progress bar matching NUSA."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._progress = 0.0
        self.setFixedHeight(10)

    def setProgress(self, ratio: float) -> None:
        clamped = max(0.0, min(1.0, float(ratio)))
        if abs(clamped - self._progress) > 0.001:
            self._progress = clamped
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)

        bar_h = 4.0
        y = (self.height() - bar_h) / 2.0
        track_rect = QRectF(0, y, self.width(), bar_h)
        painter.setBrush(QColor("#2A2A30"))
        painter.drawRoundedRect(track_rect, 2.0, 2.0)

        if self._progress > 0.0:
            fill_w = max(4.0, self.width() * self._progress)
            fill_rect = QRectF(0, y, min(self.width(), fill_w), bar_h)
            painter.setBrush(QColor("#ECECF1"))
            painter.drawRoundedRect(fill_rect, 2.0, 2.0)


class NusaIconButton(QPushButton):
    """Vector-painted icon button for crisp rendering on any Windows DPI."""

    def __init__(self, icon_name: str, size: int = 28, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._active = False
        self._enabled_visual = True
        self._hovered = False
        self._badge_count = 0
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFlat(True)

    def setBadgeCount(self, count: int) -> None:
        if count != self._badge_count:
            self._badge_count = max(0, int(count))
            self.update()

    def setIconName(self, name: str) -> None:
        self._icon_name = name
        self.update()

    def setActive(self, active: bool) -> None:
        self._active = active
        self.update()

    def setEnabledVisual(self, enabled: bool) -> None:
        self._enabled_visual = enabled
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor
        )
        self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())

        if self._hovered and self._enabled_visual:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 26))
            painter.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 8, 8)
        elif self._active:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 20))
            painter.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 8, 8)

        if self._active:
            fg = QColor("#5CE1A6")
        elif self._enabled_visual:
            fg = QColor("#F2F2F7") if self._hovered else QColor("#B4B4BE")
        else:
            fg = QColor("#4A4A52")

        cx = w / 2.0
        cy = h / 2.0
        name = self._icon_name

        if name == "lyrics":
            # Speech bubble with quote marks like NUSA screenshot
            pen = QPen(fg, 1.5)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            bubble = QPainterPath()
            r = QRectF(cx - 7.5, cy - 6.5, 15, 11.5)
            bubble.addRoundedRect(r, 3.2, 3.2)
            painter.drawPath(bubble)
            # Little tail
            painter.drawLine(QPointF(cx - 4.0, cy + 5.0), QPointF(cx - 5.5, cy + 7.5))
            painter.drawLine(QPointF(cx - 5.5, cy + 7.5), QPointF(cx - 1.5, cy + 5.0))
            # Quote dots
            painter.setBrush(fg)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(cx - 2.5, cy - 0.8), 1.3, 1.3)
            painter.drawEllipse(QPointF(cx + 2.5, cy - 0.8), 1.3, 1.3)

        elif name == "play":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fg)
            tri = QPainterPath()
            tri.moveTo(cx - 4.5, cy - 6.5)
            tri.lineTo(cx + 6.5, cy)
            tri.lineTo(cx - 4.5, cy + 6.5)
            tri.closeSubpath()
            painter.drawPath(tri)

        elif name == "pause":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fg)
            painter.drawRoundedRect(QRectF(cx - 5.0, cy - 6.0, 3.4, 12.0), 1.2, 1.2)
            painter.drawRoundedRect(QRectF(cx + 1.6, cy - 6.0, 3.4, 12.0), 1.2, 1.2)

        elif name == "prev":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fg)
            t1 = QPainterPath()
            t1.moveTo(cx + 1.0, cy - 5.0)
            t1.lineTo(cx - 5.5, cy)
            t1.lineTo(cx + 1.0, cy + 5.0)
            t1.closeSubpath()
            t2 = QPainterPath()
            t2.moveTo(cx + 7.0, cy - 5.0)
            t2.lineTo(cx + 0.5, cy)
            t2.lineTo(cx + 7.0, cy + 5.0)
            t2.closeSubpath()
            painter.drawPath(t1)
            painter.drawPath(t2)

        elif name == "next":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fg)
            t1 = QPainterPath()
            t1.moveTo(cx - 7.0, cy - 5.0)
            t1.lineTo(cx - 0.5, cy)
            t1.lineTo(cx - 7.0, cy + 5.0)
            t1.closeSubpath()
            t2 = QPainterPath()
            t2.moveTo(cx - 1.0, cy - 5.0)
            t2.lineTo(cx + 5.5, cy)
            t2.lineTo(cx - 1.0, cy + 5.0)
            t2.closeSubpath()
            painter.drawPath(t1)
            painter.drawPath(t2)

        elif name in ("volume", "muted"):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fg)
            spk = QPainterPath()
            spk.moveTo(cx - 6.5, cy - 2.5)
            spk.lineTo(cx - 3.2, cy - 2.5)
            spk.lineTo(cx + 1.0, cy - 6.0)
            spk.lineTo(cx + 1.0, cy + 6.0)
            spk.lineTo(cx - 3.2, cy + 2.5)
            spk.lineTo(cx - 6.5, cy + 2.5)
            spk.closeSubpath()
            painter.drawPath(spk)

            pen = QPen(fg, 1.6)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            if name == "volume":
                painter.drawArc(QRectF(cx - 0.5, cy - 3.5, 5.5, 7.0), -55 * 16, 110 * 16)
                painter.drawArc(QRectF(cx - 0.5, cy - 6.0, 9.0, 12.0), -55 * 16, 110 * 16)
            else:
                painter.drawLine(QPointF(cx + 3.0, cy - 2.8), QPointF(cx + 7.5, cy + 2.8))
                painter.drawLine(QPointF(cx + 7.5, cy - 2.8), QPointF(cx + 3.0, cy + 2.8))

        elif name == "detect":
            pen = QPen(fg, 1.6)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            r = 5.5
            painter.drawArc(QRectF(cx - r, cy - r, r * 2, r * 2), 40 * 16, 290 * 16)
            # Arrow head
            painter.setBrush(fg)
            painter.setPen(Qt.PenStyle.NoPen)
            arr = QPainterPath()
            arr.moveTo(cx + 4.8, cy - 6.2)
            arr.lineTo(cx + 6.8, cy - 1.8)
            arr.lineTo(cx + 2.2, cy - 2.6)
            arr.closeSubpath()
            painter.drawPath(arr)

        elif name == "pin":
            pen = QPen(fg, 1.5)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            if self._active:
                painter.setBrush(fg)
            else:
                painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx, cy - 2.5), 3.3, 3.3)
            painter.drawLine(QPointF(cx, cy + 0.8), QPointF(cx, cy + 6.5))

        elif name == "bell":
            pen = QPen(fg, 1.5)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            bell = QPainterPath()
            bell.moveTo(cx - 5.2, cy + 2.6)
            bell.lineTo(cx - 4.2, cy - 2.2)
            bell.quadTo(cx - 3.6, cy - 6.0, cx, cy - 6.0)
            bell.quadTo(cx + 3.6, cy - 6.0, cx + 4.2, cy - 2.2)
            bell.lineTo(cx + 5.2, cy + 2.6)
            bell.closeSubpath()
            painter.drawPath(bell)
            painter.drawLine(QPointF(cx - 6.2, cy + 2.8), QPointF(cx + 6.2, cy + 2.8))
            painter.drawArc(QRectF(cx - 2.0, cy + 2.2, 4.0, 3.8), 180 * 16, 180 * 16)
            if self._badge_count > 0:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#FF5A5F"))
                painter.drawEllipse(QPointF(cx + 5.0, cy - 5.2), 3.2, 3.2)

        elif name == "detach":
            pen = QPen(fg, 1.5)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            # Small box + outward top-right arrow
            box = QPainterPath()
            box.moveTo(cx + 0.5, cy - 5.2)
            box.lineTo(cx - 5.5, cy - 5.2)
            box.lineTo(cx - 5.5, cy + 5.2)
            box.lineTo(cx + 5.0, cy + 5.2)
            box.lineTo(cx + 5.0, cy - 0.5)
            painter.drawPath(box)
            painter.drawLine(QPointF(cx - 0.5, cy + 0.5), QPointF(cx + 5.8, cy - 5.8))
            painter.drawLine(QPointF(cx + 2.0, cy - 5.8), QPointF(cx + 5.8, cy - 5.8))
            painter.drawLine(QPointF(cx + 5.8, cy - 5.8), QPointF(cx + 5.8, cy - 2.0))

        elif name == "dock":
            pen = QPen(fg, 1.5)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(cx - 5.5, cy - 5.5, 11.0, 11.0), 2.5, 2.5)
            painter.drawLine(QPointF(cx, cy + 2.5), QPointF(cx, cy - 3.0))
            painter.drawLine(QPointF(cx - 2.8, cy - 0.4), QPointF(cx, cy - 3.0))
            painter.drawLine(QPointF(cx + 2.8, cy - 0.4), QPointF(cx, cy - 3.0))

        elif name == "close":
            pen = QPen(fg, 1.6)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(QPointF(cx - 4.2, cy - 4.2), QPointF(cx + 4.2, cy + 4.2))
            painter.drawLine(QPointF(cx + 4.2, cy - 4.2), QPointF(cx - 4.2, cy + 4.2))

        elif name == "trash":
            pen = QPen(fg, 1.45)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawLine(QPointF(cx - 5.2, cy - 3.5), QPointF(cx + 5.2, cy - 3.5))
            painter.drawLine(QPointF(cx - 2.0, cy - 5.5), QPointF(cx + 2.0, cy - 5.5))
            painter.drawRoundedRect(QRectF(cx - 4.0, cy - 3.5, 8.0, 9.0), 1.5, 1.5)
