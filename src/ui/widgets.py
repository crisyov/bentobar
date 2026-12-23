"""Custom vector-drawn PySide6 widgets for the NUSA-style notch UI."""

from __future__ import annotations

import math
import time
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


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
            painter.setClipping(False)
            painter.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), self._radius, self._radius)
            return

        # Dark placeholder matching refined dark glass card
        painter.fillPath(clip, QColor("#1E1E26"))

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
        n = len(bands)
        if n >= 8:
            step = n / 4.0
            reduced: list[float] = []
            for i in range(4):
                start = int(i * step)
                end = max(start + 1, int((i + 1) * step))
                chunk = bands[start:end]
                avg = sum(float(v) for v in chunk) / max(1, len(chunk))
                reduced.append(max(0.08, min(1.0, avg)))
            self._bands = reduced
        elif n >= 4:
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


class MusicVisualizerWidget(QWidget):
    """Minimalist 32-bar symmetric white spectrum visualizer with soft glow."""

    def __init__(self, num_bars: int = 32, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._num_bars = max(8, int(num_bars))
        self._raw_bands: list[float] = [0.0] * 16
        self._rms: float = 0.0
        self._playing: bool = False
        self._bars: list[float] = [0.0] * self._num_bars
        self._last_tick: float = time.monotonic()
        self.setFixedHeight(30)

    def setSpectrum(self, bands: list[float], rms: float, playing: bool) -> None:
        if bands:
            self._raw_bands = [max(0.0, min(1.0, float(v))) for v in bands]
        self._rms = max(0.0, float(rms))
        self._playing = bool(playing)

    def setPlaying(self, playing: bool) -> None:
        self._playing = bool(playing)

    def isAnimating(self) -> bool:
        return self._playing or self._rms > 0.0022 or max(self._bars, default=0.0) > 0.02

    def stepFrame(self) -> list[float]:
        now = time.monotonic()
        dt = min(0.08, max(0.004, now - self._last_tick))
        self._last_tick = now

        n = self._num_bars
        half = (n + 1) // 2
        targets = [0.0] * n

        if self._rms > 0.0022 and self._raw_bands:
            m = len(self._raw_bands)
            for j in range(half):
                pos = (j / max(1, half - 1)) * max(0, m - 1)
                idx0 = int(pos)
                idx1 = min(m - 1, idx0 + 1)
                frac = pos - idx0
                raw_val = self._raw_bands[idx0] * (1.0 - frac) + self._raw_bands[idx1] * frac
                edge_boost = 1.15 - 0.30 * (j / max(1, half - 1))
                v = min(1.0, max(0.06, raw_val * edge_boost))
                targets[j] = v
                targets[n - 1 - j] = v
        elif self._playing:
            t = now
            for j in range(half):
                u = j / max(1, half - 1)
                w1 = 0.5 + 0.5 * math.sin(t * 4.2 + u * 6.4)
                w2 = 0.5 + 0.5 * math.sin(t * 2.7 - u * 4.1 + 1.1)
                w3 = 0.5 + 0.5 * math.sin(t * 6.1 + u * 9.0 + 0.5)
                shape = 1.0 - 0.35 * math.sin(u * math.pi)
                v = (0.16 + 0.60 * (0.45 * w1 + 0.35 * w2 + 0.20 * w3)) * shape
                v = min(0.84, max(0.14, v))
                targets[j] = v
                targets[n - 1 - j] = v

        rise_alpha = 1.0 - math.exp(-18.0 * dt)
        fall_alpha = 1.0 - math.exp(-9.5 * dt)
        for i in range(n):
            cur = self._bars[i]
            tgt = targets[i]
            alpha = rise_alpha if tgt > cur else fall_alpha
            nxt = cur + (tgt - cur) * alpha
            self._bars[i] = 0.0 if (tgt == 0.0 and nxt < 0.008) else nxt

        self.update()
        return list(self._bars)

    def sampleBars(self, count: int) -> list[float]:
        """Resample current smoothed bars down to `count` symmetric bars."""
        if count <= 0:
            return []
        src_n = len(self._bars)
        if src_n == 0:
            return [0.0] * count
        if count == src_n:
            return list(self._bars)
        out: list[float] = []
        step = src_n / float(count)
        for i in range(count):
            start = int(i * step)
            end = max(start + 1, int((i + 1) * step))
            chunk = self._bars[start:end]
            out.append(sum(chunk) / len(chunk))
        return out

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        if w <= 16.0 or h <= 6.0:
            return

        base_y = h - 2.0
        max_bar_h = max(4.0, base_y - 3.0)
        pad_x = 8.0
        avail_w = max(20.0, w - 2.0 * pad_x)

        n = self._num_bars
        unit = avail_w / max(1, 2 * n - 1)
        bar_w = max(2.2, min(4.0, unit))
        gap = max(2.0, (avail_w - n * bar_w) / max(1, n - 1))
        total_w = n * bar_w + (n - 1) * gap
        start_x = (w - total_w) / 2.0

        # Subtle monochrome baseline
        painter.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        painter.drawLine(QPointF(start_x, base_y), QPointF(start_x + total_w, base_y))
        painter.setPen(Qt.PenStyle.NoPen)

        active = self._playing or self._rms > 0.0022
        for i, level in enumerate(self._bars):
            bh = max(2.2, max_bar_h * max(0.0, min(1.0, level)))
            x = start_x + i * (bar_w + gap)
            y = base_y - bh
            radius = bar_w * 0.5

            if level > 0.25:
                painter.setBrush(QColor(255, 255, 255, 26))
                painter.drawRoundedRect(
                    QRectF(x - 1.2, max(0.5, y - 1.2), bar_w + 2.4, bh + 1.8),
                    radius + 0.8,
                    radius + 0.8,
                )

            grad = QLinearGradient(x, y, x, base_y)
            top_alpha = 235 if active else 65
            bot_alpha = 115 if active else 35
            grad.setColorAt(0.0, QColor(255, 255, 255, top_alpha))
            grad.setColorAt(1.0, QColor(255, 255, 255, bot_alpha))
            painter.setBrush(grad)
            painter.drawRoundedRect(QRectF(x, y, bar_w, bh), radius, radius)


class NotchProgressBar(QWidget):
    """Minimal interactive Apple-style scrubber progress bar."""

    seek_requested = Signal(float)
    scrub_preview = Signal(float)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._progress = 0.0
        self._seekable = False
        self._hovered = False
        self._dragging = False
        self.setFixedHeight(16)
        self.setMouseTracking(True)

    def setSeekable(self, seekable: bool) -> None:
        self._seekable = bool(seekable)
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if self._seekable else Qt.CursorShape.ArrowCursor
        )
        self.update()

    def setProgress(self, ratio: float) -> None:
        if self._dragging:
            return
        clamped = max(0.0, min(1.0, float(ratio)))
        if abs(clamped - self._progress) > 0.001:
            self._progress = clamped
            self.update()

    def _ratio_from_x(self, x: float) -> float:
        pad = 4.0
        span = max(1.0, float(self.width()) - 2.0 * pad)
        return max(0.0, min(1.0, (x - pad) / span))

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._seekable:
            self._dragging = True
            self._progress = self._ratio_from_x(event.position().x())
            self.scrub_preview.emit(self._progress)
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._dragging and self._seekable:
            self._progress = self._ratio_from_x(event.position().x())
            self.scrub_preview.emit(self._progress)
            self.update()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            self._progress = self._ratio_from_x(event.position().x())
            self.seek_requested.emit(self._progress)
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)

        active_scrubber = self._seekable and (self._hovered or self._dragging)
        bar_h = 6.0 if active_scrubber else 4.0
        pad = 4.0
        track_w = max(8.0, float(self.width()) - 2.0 * pad)
        y = (self.height() - bar_h) / 2.0
        track_rect = QRectF(pad, y, track_w, bar_h)
        painter.setBrush(QColor(255, 255, 255, 34))
        painter.drawRoundedRect(track_rect, bar_h * 0.5, bar_h * 0.5)

        if self._progress > 0.0:
            fill_w = max(bar_h, track_w * self._progress)
            fill_rect = QRectF(pad, y, min(track_w, fill_w), bar_h)
            painter.setBrush(QColor("#FFFFFF") if active_scrubber else QColor("#ECECF2"))
            painter.drawRoundedRect(fill_rect, bar_h * 0.5, bar_h * 0.5)

        if active_scrubber:
            tx = pad + track_w * self._progress
            ty = self.height() / 2.0
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawEllipse(QPointF(tx, ty), 5.5, 5.5)


class NusaIconButton(QPushButton):
    """Vector-painted icon button for crisp rendering on any Windows DPI."""

    def __init__(
        self,
        icon_name: str,
        size: int = 28,
        parent: Optional[QWidget] = None,
        hero_circle: bool = False,
    ) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._hero_circle = bool(hero_circle)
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

        if self._hero_circle:
            painter.setPen(QPen(QColor(255, 255, 255, 36 if self._hovered else 22), 1.0))
            painter.setBrush(
                QColor(255, 255, 255, 58 if self._hovered else 38)
            )
            painter.drawEllipse(QRectF(1.0, 1.0, w - 2.0, h - 2.0))
        elif self._hovered and self._enabled_visual:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 26))
            painter.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 8, 8)
        elif self._active:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 20))
            painter.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 8, 8)

        if self._active:
            fg = QColor("#5CE1A6")
        elif self._hero_circle:
            fg = QColor("#FFFFFF")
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

        elif name == "headphones":
            pen = QPen(fg, 1.55)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            arch = QPainterPath()
            arch.arcMoveTo(QRectF(cx - 6.0, cy - 6.0, 12.0, 12.0), 180.0)
            arch.arcTo(QRectF(cx - 6.0, cy - 6.0, 12.0, 12.0), 180.0, -180.0)
            painter.drawPath(arch)
            painter.setBrush(fg)
            painter.drawRoundedRect(QRectF(cx - 7.0, cy - 0.5, 2.8, 5.8), 1.2, 1.2)
            painter.drawRoundedRect(QRectF(cx + 4.2, cy - 0.5, 2.8, 5.8), 1.2, 1.2)

        elif name in ("heart", "heart_filled"):
            heart = QPainterPath()
            heart.moveTo(cx, cy + 5.8)
            heart.cubicTo(cx - 7.4, cy + 1.0, cx - 7.6, cy - 5.4, cx - 3.6, cy - 5.4)
            heart.cubicTo(cx - 1.5, cy - 5.4, cx - 0.3, cy - 3.8, cx, cy - 2.6)
            heart.cubicTo(cx + 0.3, cy - 3.8, cx + 1.5, cy - 5.4, cx + 3.6, cy - 5.4)
            heart.cubicTo(cx + 7.6, cy - 5.4, cx + 7.4, cy + 1.0, cx, cy + 5.8)
            if name == "heart_filled":
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#FF4D6D"))
                painter.drawPath(heart)
            else:
                pen = QPen(fg, 1.55)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(heart)

        elif name == "shuffle":
            pen = QPen(fg, 1.5)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            p1 = QPainterPath()
            p1.moveTo(cx - 6.2, cy - 3.6)
            p1.lineTo(cx - 2.6, cy - 3.6)
            p1.lineTo(cx + 2.4, cy + 3.6)
            p1.lineTo(cx + 6.0, cy + 3.6)
            painter.drawPath(p1)
            p2 = QPainterPath()
            p2.moveTo(cx - 6.2, cy + 3.6)
            p2.lineTo(cx - 2.6, cy + 3.6)
            p2.lineTo(cx + 2.4, cy - 3.6)
            p2.lineTo(cx + 6.0, cy - 3.6)
            painter.drawPath(p2)
            painter.drawLine(QPointF(cx + 4.3, cy - 5.3), QPointF(cx + 6.2, cy - 3.6))
            painter.drawLine(QPointF(cx + 4.3, cy - 1.9), QPointF(cx + 6.2, cy - 3.6))
            painter.drawLine(QPointF(cx + 4.3, cy + 1.9), QPointF(cx + 6.2, cy + 3.6))
            painter.drawLine(QPointF(cx + 4.3, cy + 5.3), QPointF(cx + 6.2, cy + 3.6))

        elif name == "repeat":
            pen = QPen(fg, 1.5)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            loop = QPainterPath()
            loop.moveTo(cx - 3.8, cy - 3.6)
            loop.lineTo(cx + 3.8, cy - 3.6)
            loop.quadTo(cx + 6.2, cy - 3.6, cx + 6.2, cy - 1.2)
            loop.lineTo(cx + 6.2, cy + 1.2)
            loop.quadTo(cx + 6.2, cy + 3.6, cx + 3.8, cy + 3.6)
            loop.lineTo(cx - 3.8, cy + 3.6)
            loop.quadTo(cx - 6.2, cy + 3.6, cx - 6.2, cy + 1.2)
            loop.lineTo(cx - 6.2, cy - 1.2)
            loop.quadTo(cx - 6.2, cy - 3.6, cx - 3.8, cy - 3.6)
            painter.drawPath(loop)
            painter.drawLine(QPointF(cx + 1.8, cy - 5.3), QPointF(cx + 3.8, cy - 3.6))
            painter.drawLine(QPointF(cx + 1.8, cy - 1.9), QPointF(cx + 3.8, cy - 3.6))
            painter.drawLine(QPointF(cx - 1.8, cy + 1.9), QPointF(cx - 3.8, cy + 3.6))
            painter.drawLine(QPointF(cx - 1.8, cy + 5.3), QPointF(cx - 3.8, cy + 3.6))

        elif name in ("back10", "fwd10"):
            is_fwd = name == "fwd10"
            pen = QPen(fg, 1.45)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            arc_path = QPainterPath()
            r = QRectF(cx - 6.4, cy - 6.4, 12.8, 12.8)
            if is_fwd:
                arc_path.arcMoveTo(r, 115.0)
                arc_path.arcTo(r, 115.0, -305.0)
                painter.drawPath(arc_path)
                painter.drawLine(QPointF(cx + 2.8, cy - 7.8), QPointF(cx + 4.8, cy - 5.2))
                painter.drawLine(QPointF(cx + 1.8, cy - 3.9), QPointF(cx + 4.8, cy - 5.2))
            else:
                arc_path.arcMoveTo(r, 65.0)
                arc_path.arcTo(r, 65.0, 305.0)
                painter.drawPath(arc_path)
                painter.drawLine(QPointF(cx - 2.8, cy - 7.8), QPointF(cx - 4.8, cy - 5.2))
                painter.drawLine(QPointF(cx - 1.8, cy - 3.9), QPointF(cx - 4.8, cy - 5.2))
            f = QFont("Segoe UI", 6, QFont.Weight.Bold)
            painter.setFont(f)
            painter.setPen(fg)
            painter.drawText(QRectF(cx - 7, cy - 5, 14, 12), Qt.AlignmentFlag.AlignCenter, "10")

        elif name == "queue":
            pen = QPen(fg, 1.55)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(QPointF(cx - 6.0, cy - 4.2), QPointF(cx + 6.0, cy - 4.2))
            painter.drawLine(QPointF(cx - 6.0, cy), QPointF(cx + 6.0, cy))
            painter.drawLine(QPointF(cx - 6.0, cy + 4.2), QPointF(cx + 2.8, cy + 4.2))


class DockTabButton(QPushButton):
    """Calm Apple-style segmented dock pill button with optional status dot."""

    def __init__(self, label: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(label, parent)
        self._active = False
        self._hovered = False
        self._dot_color: Optional[QColor] = None
        self.setFixedHeight(28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFlat(True)

    def setActive(self, active: bool) -> None:
        if bool(active) != self._active:
            self._active = bool(active)
            self.update()

    def setDotColor(self, hex_color: Optional[str]) -> None:
        c = QColor(hex_color) if hex_color else None
        self._dot_color = c if (c and c.isValid()) else None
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
        rect = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)

        if self._active:
            painter.setPen(QPen(QColor(255, 255, 255, 28), 0.9))
            painter.setBrush(QColor(255, 255, 255, 36))
            painter.drawRoundedRect(rect, 9.0, 9.0)
        elif self._hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 20))
            painter.drawRoundedRect(rect, 9.0, 9.0)

        f = QFont("Segoe UI", 9, QFont.Weight.DemiBold if self._active else QFont.Weight.Medium)
        painter.setFont(f)
        painter.setPen(QColor("#FFFFFF") if (self._active or self._hovered) else QColor("#A6A6B6"))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.text())

        if self._dot_color is not None:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self._dot_color)
            painter.drawEllipse(QPointF(self.width() - 10.0, self.height() / 2.0), 2.8, 2.8)


class AppIconBadge(QWidget):
    """Vector-rendered app badge icon for notifications and unread counters."""

    def __init__(self, size: int = 20, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._size = max(12, int(size))
        self._app_name = "App"
        self._app_id = ""
        self._color = QColor("#5CE1A6")
        self.setFixedSize(self._size, self._size)

    def setApp(self, app_name: str, app_color: str = "#5CE1A6", app_id: str = "") -> None:
        """Update app metadata and repaint the vector icon."""
        self._app_name = (app_name or "App").strip() or "App"
        self._app_id = (app_id or "").strip()
        c = QColor(app_color)
        self._color = c if c.isValid() else QColor("#5CE1A6")
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        s = float(self.width())
        r = max(3.5, s * 0.28)
        rect = QRectF(0.5, 0.5, s - 1.0, s - 1.0)

        painter.setPen(QPen(QColor(255, 255, 255, 36), 0.9))
        painter.setBrush(self._color)
        painter.drawRoundedRect(rect, r, r)

        key = f"{self._app_name} {self._app_id}".lower()
        cx = s / 2.0
        cy = s / 2.0
        fg = QColor("#FFFFFF")

        if "whatsapp" in key:
            pen = QPen(fg, max(1.3, s * 0.10))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            rad = s * 0.28
            painter.drawEllipse(QPointF(cx + s * 0.02, cy - s * 0.02), rad, rad)
            tail = QPainterPath()
            tail.moveTo(cx - rad * 0.55, cy + rad * 0.55)
            tail.lineTo(cx - rad * 1.05, cy + rad * 1.02)
            tail.lineTo(cx - rad * 0.05, cy + rad * 0.88)
            painter.drawPath(tail)
        elif "teams" in key:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fg)
            painter.drawEllipse(QPointF(cx + s * 0.20, cy - s * 0.20), s * 0.08, s * 0.08)
            pen = QPen(fg, max(1.6, s * 0.13))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(QPointF(cx - s * 0.24, cy - s * 0.16), QPointF(cx + s * 0.16, cy - s * 0.16))
            painter.drawLine(QPointF(cx - s * 0.04, cy - s * 0.16), QPointF(cx - s * 0.04, cy + s * 0.24))
        elif "outlook" in key or "correo" in key or "mail" in key:
            pen = QPen(fg, max(1.2, s * 0.09))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            ew = s * 0.56
            eh = s * 0.40
            ex = cx - ew / 2.0
            ey = cy - eh / 2.0
            painter.drawRoundedRect(QRectF(ex, ey, ew, eh), 1.6, 1.6)
            painter.drawLine(QPointF(ex + 0.8, ey + 0.8), QPointF(cx, cy + eh * 0.12))
            painter.drawLine(QPointF(cx, cy + eh * 0.12), QPointF(ex + ew - 0.8, ey + 0.8))
        elif "lightshot" in key or "recorte" in key or "snip" in key:
            pen = QPen(fg, max(1.3, s * 0.095))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            d = s * 0.25
            painter.drawLine(QPointF(cx - d, cy - d * 0.35), QPointF(cx + d, cy - d * 0.35))
            painter.drawLine(QPointF(cx - d * 0.35, cy - d), QPointF(cx - d * 0.35, cy + d))
            painter.drawLine(QPointF(cx - d * 0.35, cy + d * 0.4), QPointF(cx + d, cy + d * 0.4))
            painter.drawLine(QPointF(cx + d * 0.4, cy - d * 0.35), QPointF(cx + d * 0.4, cy + d))
        elif "spotify" in key:
            pen = QPen(fg, max(1.3, s * 0.10))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for idx, dy in enumerate((-s * 0.12, s * 0.02, s * 0.16)):
                half = s * (0.24 - idx * 0.04)
                arc = QPainterPath()
                arc.moveTo(cx - half, cy + dy)
                arc.quadTo(cx, cy + dy - s * 0.10, cx + half, cy + dy)
                painter.drawPath(arc)
        elif "telegram" in key:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fg)
            tri = QPainterPath()
            tri.moveTo(cx + s * 0.27, cy - s * 0.22)
            tri.lineTo(cx - s * 0.26, cy - s * 0.02)
            tri.lineTo(cx - s * 0.03, cy + s * 0.08)
            tri.lineTo(cx + s * 0.10, cy + s * 0.24)
            tri.closeSubpath()
            painter.drawPath(tri)
        elif "discord" in key:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fg)
            visor = QRectF(cx - s * 0.27, cy - s * 0.18, s * 0.54, s * 0.36)
            painter.drawRoundedRect(visor, s * 0.14, s * 0.14)
            painter.setBrush(self._color)
            painter.drawEllipse(QPointF(cx - s * 0.11, cy), s * 0.06, s * 0.06)
            painter.drawEllipse(QPointF(cx + s * 0.11, cy), s * 0.06, s * 0.06)
        elif any(b in key for b in ("edge", "chrome", "firefox", "brave")):
            pen = QPen(fg, max(1.2, s * 0.095))
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            rad = s * 0.26
            painter.drawEllipse(QPointF(cx, cy), rad, rad)
            painter.drawLine(QPointF(cx - rad, cy), QPointF(cx + rad, cy))
            painter.drawEllipse(QPointF(cx, cy), rad * 0.48, rad)
        elif "bentobar" in key:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fg)
            painter.drawEllipse(QPointF(cx - s * 0.06, cy + s * 0.17), s * 0.11, s * 0.085)
            pen = QPen(fg, max(1.4, s * 0.10))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(QPointF(cx + s * 0.03, cy + s * 0.16), QPointF(cx + s * 0.03, cy - s * 0.22))
            painter.drawLine(QPointF(cx + s * 0.03, cy - s * 0.22), QPointF(cx + s * 0.20, cy - s * 0.14))
        elif "windows" in key or "usb" in key:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fg)
            cell = s * 0.20
            gap = s * 0.07
            ox = cx - cell - gap / 2.0
            oy = cy - cell - gap / 2.0
            for gx in (0, 1):
                for gy in (0, 1):
                    painter.drawRoundedRect(
                        QRectF(ox + gx * (cell + gap), oy + gy * (cell + gap), cell, cell),
                        0.8,
                        0.8,
                    )
        else:
            initial = self._app_name[0].upper()
            font = QFont("Segoe UI", max(7, int(round(s * 0.48))), QFont.Weight.Bold)
            painter.setFont(font)
            painter.setPen(fg)
            painter.drawText(QRectF(0, 0, s, s), Qt.AlignmentFlag.AlignCenter, initial)


class UnreadNotifPill(QWidget):
    """Compact pill in the collapsed notch showing unread app icon + count."""

    clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._bg_rgba = "rgba(255, 90, 95, 0.24)"
        self._border_rgba = "rgba(255, 90, 95, 0.55)"
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(22)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 2, 6, 2)
        lay.setSpacing(4)

        self._icon = AppIconBadge(size=16, parent=self)
        self._count_lbl = QLabel("0", self)
        self._count_lbl.setStyleSheet(
            "color: #FFFFFF; font-family: 'Segoe UI'; font-size: 11.5px; "
            "font-weight: 700; background: transparent; border: none;"
        )

        lay.addWidget(self._icon)
        lay.addWidget(self._count_lbl)
        self.hide()

    def setUnread(
        self,
        count: int,
        app_name: str = "",
        app_color: str = "#FF5A5F",
        app_id: str = "",
        tooltip: str = "",
    ) -> None:
        """Update icon, count and visibility; hides when count <= 0."""
        cnt = max(0, int(count))
        if cnt <= 0:
            self.hide()
            return

        self._icon.setApp(app_name or "Notificaciones", app_color, app_id)
        self._count_lbl.setText("99+" if cnt > 99 else str(cnt))

        c = QColor(app_color)
        if not c.isValid():
            c = QColor("#FF5A5F")
        self._bg_rgba = f"rgba({c.red()}, {c.green()}, {c.blue()}, 0.24)"
        self._border_rgba = f"rgba({c.red()}, {c.green()}, {c.blue()}, 0.52)"
        self.setStyleSheet(
            f"UnreadNotifPill {{ background-color: {self._bg_rgba}; "
            f"border: 1px solid {self._border_rgba}; border-radius: 10px; }}"
        )
        self.setToolTip(tooltip or f"{cnt} notificaciones sin leer")
        self.adjustSize()
        self.show()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class _UpdateDownloadBadge(QWidget):
    """Deep Apple-blue circular download icon badge for the in-notch update banner."""

    def __init__(self, size: int = 36, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = float(self.width())
        rect = QRectF(0.75, 0.75, s - 1.5, s - 1.5)
        painter.setPen(QPen(QColor(98, 186, 255, 56), 1.0))
        painter.setBrush(QColor("#0D2F59"))
        painter.drawEllipse(rect)

        cx = s / 2.0
        cy = s / 2.0
        pen = QPen(QColor("#5CC2FF"), 1.9)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        # Downward arrow
        painter.drawLine(QPointF(cx, cy - 6.8), QPointF(cx, cy + 2.8))
        painter.drawLine(QPointF(cx - 4.0, cy - 1.0), QPointF(cx, cy + 3.0))
        painter.drawLine(QPointF(cx + 4.0, cy - 1.0), QPointF(cx, cy + 3.0))
        # Tray baseline
        painter.drawLine(QPointF(cx - 5.4, cy + 6.4), QPointF(cx + 5.4, cy + 6.4))


class UpdateBannerWidget(QWidget):
    """Compact NUSA/Apple-style in-notch update banner with Later and Update pills."""

    later_clicked = Signal()
    update_clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 8, 4, 4)
        row.setSpacing(12)

        badge = _UpdateDownloadBadge(size=36, parent=self)
        row.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(1)

        title = QLabel("Actualización disponible", self)
        title.setStyleSheet(
            "color: #FFFFFF; font-family: 'Segoe UI'; font-size: 13.5px; font-weight: 700;"
        )

        self._subtitle = QLabel("BentoBar está lista", self)
        self._subtitle.setStyleSheet(
            "color: #8E8E9E; font-family: 'Segoe UI'; font-size: 11.5px; font-weight: 400;"
        )

        text_col.addWidget(title)
        text_col.addWidget(self._subtitle)
        row.addLayout(text_col, 1)

        btns = QHBoxLayout()
        btns.setContentsMargins(0, 0, 0, 0)
        btns.setSpacing(8)

        later_btn = QPushButton("Más tarde", self)
        later_btn.setFixedHeight(34)
        later_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        later_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        later_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #23242A;
                color: #FFFFFF;
                border: none;
                border-radius: 17px;
                padding: 0 15px;
                font-family: 'Segoe UI';
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton:hover { background-color: #2F3139; }
            """
        )
        later_btn.clicked.connect(self.later_clicked.emit)

        update_btn = QPushButton("Actualizar", self)
        update_btn.setFixedHeight(34)
        update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        update_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        update_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #103766;
                color: #6BC6FF;
                border: none;
                border-radius: 17px;
                padding: 0 16px;
                font-family: 'Segoe UI';
                font-size: 12px;
                font-weight: 700;
            }
            QPushButton:hover { background-color: #184B8A; }
            """
        )
        update_btn.clicked.connect(self.update_clicked.emit)

        btns.addWidget(later_btn)
        btns.addWidget(update_btn)
        row.addLayout(btns)

    def setVersion(self, version: str) -> None:
        clean = (version or "").strip().lstrip("vV")
        if clean:
            self._subtitle.setText(f"BentoBar v{clean} está lista")
        else:
            self._subtitle.setText("Nueva versión lista")
