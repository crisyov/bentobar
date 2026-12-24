"""Custom vector-drawn PySide6 widgets for the NUSA-style notch UI."""

from __future__ import annotations

import math
import random
import time
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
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

from src.theme import ThemeTokens, get_theme_manager, qcolor_alpha, rgba_css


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

    def setRadius(self, radius: int) -> None:
        self._radius = max(2, int(radius))
        self.update()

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

        t = get_theme_manager().tokens
        if self._scaled is not None:
            sx = (self._scaled.width() / self._scaled.devicePixelRatioF() - self.width()) / 2.0
            sy = (self._scaled.height() / self._scaled.devicePixelRatioF() - self.height()) / 2.0
            painter.drawPixmap(QPointF(-sx, -sy), self._scaled)
            painter.setClipping(False)
            painter.setPen(QPen(qcolor_alpha(t.border_subtle, 0.85), 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), self._radius, self._radius)
            return

        # Sakura nocturnal placeholder card
        bg_grad = QLinearGradient(0, 0, self.width(), self.height())
        if t.is_dark:
            bg_grad.setColorAt(0.0, QColor("#241536"))
            bg_grad.setColorAt(1.0, QColor("#150E22"))
        else:
            bg_grad.setColorAt(0.0, QColor("#F8ECF4"))
            bg_grad.setColorAt(1.0, QColor("#EDE0F0"))
        painter.fillPath(clip, bg_grad)

        # Delicate 5-petal Sakura silhouette motif
        w = float(self.width())
        h = float(self.height())
        cx, cy = w / 2.0, h / 2.0
        r = min(w, h) * 0.30
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(qcolor_alpha(t.accent, 0.78 if t.is_dark else 0.72))
        _draw_sakura_flower(painter, cx, cy, r)

        # 3 tiny resting equalizer cutouts matching brand emblem
        bar_c = QColor("#190537") if t.is_dark else QColor("#FFFFFF")
        painter.setBrush(bar_c)
        bw = max(1.4, r * 0.23)
        bg = max(1.0, r * 0.14)
        heights = (0.48, 0.86, 0.66)
        tot = 3 * bw + 2 * bg
        bx = cx - tot / 2.0
        for hf in heights:
            bh = max(2.2, r * hf)
            painter.drawRoundedRect(
                QRectF(bx, cy - bh / 2.0 + r * 0.05, bw, bh), bw / 2.0, bw / 2.0
            )
            bx += bw + bg

        painter.setClipping(False)
        painter.setPen(QPen(qcolor_alpha(t.border_subtle, 0.9), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), self._radius, self._radius)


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
        tok = get_theme_manager().tokens

        for i in range(4):
            level = self._bands[i] if self._active else 0.16
            bh = max(3.0, max_h * level)
            x = start_x + i * (bar_w + gap)
            y = (self.height() - bh) / 2.0
            color = QColor(tok.accent) if self._active else qcolor_alpha(tok.text_muted, 0.55)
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
        self._scale = 1.0
        self.setFixedHeight(16)
        self.setMouseTracking(True)

    def setScale(self, scale: float) -> None:
        self._scale = max(0.8, float(scale))
        self.setFixedHeight(int(round(16 * self._scale)))
        self.update()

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

        t = get_theme_manager().tokens
        active_scrubber = self._seekable and (self._hovered or self._dragging)
        s = self._scale
        bar_h = (5.5 if active_scrubber else 3.5) * s
        pad = 4.0 * s
        track_w = max(8.0, float(self.width()) - 2.0 * pad)
        y = (self.height() - bar_h) / 2.0
        track_rect = QRectF(pad, y, track_w, bar_h)
        painter.setBrush(qcolor_alpha(t.lavender, 0.32 if t.is_dark else 0.26))
        painter.drawRoundedRect(track_rect, bar_h * 0.5, bar_h * 0.5)

        if self._progress > 0.0:
            fill_w = max(bar_h, track_w * self._progress)
            fill_rect = QRectF(pad, y, min(track_w, fill_w), bar_h)
            painter.setBrush(QColor(t.accent_hover if active_scrubber else t.accent))
            painter.drawRoundedRect(fill_rect, bar_h * 0.5, bar_h * 0.5)

        if active_scrubber:
            tx = pad + track_w * self._progress
            ty = self.height() / 2.0
            painter.setBrush(QColor(t.accent_hover))
            painter.drawEllipse(QPointF(tx, ty), 5.5 * s, 5.5 * s)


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
        self._dot_color: Optional[QColor] = None
        self._base_size = max(16, int(size))
        self.setFixedSize(self._base_size, self._base_size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFlat(True)

    def setScale(self, scale: float) -> None:
        sz = max(16, int(round(self._base_size * max(0.8, float(scale)))))
        self.setFixedSize(sz, sz)
        self.update()

    def setDotColor(self, hex_color: Optional[str]) -> None:
        c = QColor(hex_color) if hex_color else None
        self._dot_color = c if (c and c.isValid()) else None
        self.update()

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

        t = get_theme_manager().tokens
        w = float(self.width())
        h = float(self.height())
        gs = min(w, h) / float(self._base_size)

        if self._hero_circle:
            hero_bg = QColor(t.accent_hover if self._hovered else t.accent)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(hero_bg)
            painter.drawEllipse(QRectF(1.0, 1.0, w - 2.0, h - 2.0))
        elif self._hovered and self._enabled_visual:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(t.surface_hover))
            painter.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 8.0 * gs, 8.0 * gs)
        elif self._active:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(qcolor_alpha(t.accent, 0.18 if t.is_dark else 0.14))
            painter.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 8.0 * gs, 8.0 * gs)

        if self._hero_circle:
            fg = QColor(t.text_on_accent)
        elif self._active:
            fg = QColor(t.accent)
        elif self._enabled_visual:
            fg = QColor(t.text_primary if self._hovered else t.text_secondary)
        else:
            fg = QColor(t.text_muted)

        cx = w / 2.0
        cy = h / 2.0
        name = self._icon_name

        painter.save()
        painter.translate(cx, cy)
        painter.scale(gs, gs)
        painter.translate(-cx, -cy)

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
            c_play = fg if self._hero_circle else QColor(t.accent_hover if self._hovered else t.text_primary)
            painter.setPen(QPen(c_play, 1.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(c_play)
            tri = QPainterPath()
            tri.moveTo(cx - 3.8, cy - 5.8)
            tri.lineTo(cx + 6.0, cy)
            tri.lineTo(cx - 3.8, cy + 5.8)
            tri.closeSubpath()
            painter.drawPath(tri)

        elif name == "pause":
            c_pause = fg if self._hero_circle else QColor(t.accent_hover if self._hovered else t.text_primary)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(c_pause)
            painter.drawRoundedRect(QRectF(cx - 5.2, cy - 6.4, 3.8, 12.8), 1.9, 1.9)
            painter.drawRoundedRect(QRectF(cx + 1.4, cy - 6.4, 3.8, 12.8), 1.9, 1.9)

        elif name == "prev":
            c_nav = QColor(t.accent if (self._hovered or self._active) else t.text_primary)
            pen = QPen(c_nav, 1.85, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawLine(QPointF(cx - 6.0, cy - 5.8), QPointF(cx - 6.0, cy + 5.8))
            tri = QPainterPath()
            tri.moveTo(cx + 5.4, cy - 5.0)
            tri.lineTo(cx - 2.4, cy)
            tri.lineTo(cx + 5.4, cy + 5.0)
            tri.closeSubpath()
            painter.drawPath(tri)

        elif name == "next":
            c_nav = QColor(t.accent if (self._hovered or self._active) else t.text_primary)
            pen = QPen(c_nav, 1.85, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            tri = QPainterPath()
            tri.moveTo(cx - 5.4, cy - 5.0)
            tri.lineTo(cx + 2.4, cy)
            tri.lineTo(cx - 5.4, cy + 5.0)
            tri.closeSubpath()
            painter.drawPath(tri)
            painter.drawLine(QPointF(cx + 6.0, cy - 5.8), QPointF(cx + 6.0, cy + 5.8))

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
            c_shf = QColor(t.accent if (self._hovered or self._active) else t.text_secondary)
            pen = QPen(c_shf, 1.85, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            p1 = QPainterPath()
            p1.moveTo(cx - 6.4, cy - 3.6)
            p1.cubicTo(cx - 1.2, cy - 3.6, cx + 0.6, cy + 3.6, cx + 6.2, cy + 3.6)
            painter.drawPath(p1)
            p2 = QPainterPath()
            p2.moveTo(cx - 6.4, cy + 3.6)
            p2.cubicTo(cx - 1.2, cy + 3.6, cx + 0.6, cy - 3.6, cx + 6.2, cy - 3.6)
            painter.drawPath(p2)
            painter.drawLine(QPointF(cx + 4.1, cy - 5.5), QPointF(cx + 6.4, cy - 3.6))
            painter.drawLine(QPointF(cx + 4.1, cy - 1.7), QPointF(cx + 6.4, cy - 3.6))
            painter.drawLine(QPointF(cx + 4.1, cy + 1.7), QPointF(cx + 6.4, cy + 3.6))
            painter.drawLine(QPointF(cx + 4.1, cy + 5.5), QPointF(cx + 6.4, cy + 3.6))

        elif name == "repeat":
            c_rep = QColor(t.accent if (self._hovered or self._active) else t.text_secondary)
            pen = QPen(c_rep, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            top = QPainterPath()
            top.moveTo(cx - 6.0, cy - 1.2)
            top.lineTo(cx - 6.0, cy - 2.2)
            top.quadTo(cx - 6.0, cy - 4.4, cx - 3.6, cy - 4.4)
            top.lineTo(cx + 4.8, cy - 4.4)
            painter.drawPath(top)
            bot = QPainterPath()
            bot.moveTo(cx + 6.0, cy + 1.2)
            bot.lineTo(cx + 6.0, cy + 2.2)
            bot.quadTo(cx + 6.0, cy + 4.4, cx + 3.6, cy + 4.4)
            bot.lineTo(cx - 4.8, cy + 4.4)
            painter.drawPath(bot)
            painter.drawLine(QPointF(cx + 2.8, cy - 6.4), QPointF(cx + 5.2, cy - 4.4))
            painter.drawLine(QPointF(cx + 2.8, cy - 2.4), QPointF(cx + 5.2, cy - 4.4))
            painter.drawLine(QPointF(cx - 2.8, cy + 2.4), QPointF(cx - 5.2, cy + 4.4))
            painter.drawLine(QPointF(cx - 2.8, cy + 6.4), QPointF(cx - 5.2, cy + 4.4))
            painter.drawLine(QPointF(cx, cy - 1.6), QPointF(cx, cy + 1.6))

        elif name == "settings":
            pen = QPen(fg, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), 2.5, 2.5)
            for a_deg in range(0, 360, 60):
                rad = math.radians(a_deg)
                painter.drawLine(
                    QPointF(cx + math.cos(rad) * 3.8, cy + math.sin(rad) * 3.8),
                    QPointF(cx + math.cos(rad) * 5.9, cy + math.sin(rad) * 5.9),
                )

        elif name in ("chevron_left", "chevron_right"):
            pen = QPen(fg, 1.8)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            if name == "chevron_left":
                painter.drawLine(QPointF(cx + 2.2, cy - 4.6), QPointF(cx - 2.4, cy))
                painter.drawLine(QPointF(cx - 2.4, cy), QPointF(cx + 2.2, cy + 4.6))
            else:
                painter.drawLine(QPointF(cx - 2.2, cy - 4.6), QPointF(cx + 2.4, cy))
                painter.drawLine(QPointF(cx + 2.4, cy), QPointF(cx - 2.2, cy + 4.6))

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

        painter.restore()

        if self._dot_color is not None:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self._dot_color)
            painter.drawEllipse(QPointF(w - 5.2 * gs, 5.2 * gs), 2.6 * gs, 2.6 * gs)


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
        t = get_theme_manager().tokens
        s = float(self.width())
        rect = QRectF(0.75, 0.75, s - 1.5, s - 1.5)
        painter.setPen(QPen(qcolor_alpha(t.accent, 0.42), 1.0))
        painter.setBrush(qcolor_alpha(t.accent, 0.16 if t.is_dark else 0.12))
        painter.drawEllipse(rect)

        cx = s / 2.0
        cy = s / 2.0
        gs = s / 36.0
        painter.save()
        painter.translate(cx, cy)
        painter.scale(gs, gs)
        painter.translate(-cx, -cy)
        pen = QPen(QColor(t.accent), 1.9)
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
        painter.restore()


class _NotchUpdateProgressBar(QWidget):
    """Sleek rounded sky-blue progress bar for the in-notch updating pill."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._percent = -1
        self._phase = 0.0
        self._scale = 1.0
        self.setFixedSize(166, 14)

        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(33)
        self._pulse_timer.timeout.connect(self._step_pulse)

    def setScale(self, scale: float) -> None:
        self._scale = max(0.8, float(scale))
        self.setFixedSize(int(round(166 * self._scale)), int(round(14 * self._scale)))
        self.update()

    def setPercent(self, percent: int) -> None:
        self._percent = max(-1, min(100, int(percent)))
        if self._percent < 0 and self.isVisible():
            if not self._pulse_timer.isActive():
                self._pulse_timer.start()
        else:
            self._pulse_timer.stop()
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._percent < 0 and not self._pulse_timer.isActive():
            self._pulse_timer.start()

    def hideEvent(self, event) -> None:
        self._pulse_timer.stop()
        super().hideEvent(event)

    def _step_pulse(self) -> None:
        self._phase = (self._phase + 0.14) % (2.0 * math.pi)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)

        tok = get_theme_manager().tokens
        s = self._scale
        bar_h = 6.0 * s
        y = (float(self.height()) - bar_h) / 2.0
        track_w = max(16.0, float(self.width()) - 2.0)
        track = QRectF(1.0, y, track_w, bar_h)
        painter.setBrush(qcolor_alpha(tok.lavender, 0.30))
        painter.drawRoundedRect(track, bar_h * 0.5, bar_h * 0.5)

        min_cap = 8.0 * s
        if self._percent < 0:
            fill_w = min_cap + ((18.0 * s) * (0.5 + 0.5 * math.sin(self._phase)))
        elif self._percent == 0:
            fill_w = min_cap
        else:
            fill_w = max(min_cap, track_w * (self._percent / 100.0))

        fill = QRectF(1.0, y, min(track_w, fill_w), bar_h)
        painter.setBrush(QColor(tok.accent))
        painter.drawRoundedRect(fill, bar_h * 0.5, bar_h * 0.5)


class UpdateBannerWidget(QWidget):
    """Compact NUSA/Apple-style in-notch update banner with prompt, progress, and error modes."""

    later_clicked = Signal()
    update_clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._scale = 1.0
        self._mode = "prompt"
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(4, 8, 4, 4)
        self._row.setSpacing(12)

        self._badge = _UpdateDownloadBadge(size=36, parent=self)
        self._row.addWidget(self._badge, 0, Qt.AlignmentFlag.AlignVCenter)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(1)

        self._title = QLabel("Actualización disponible", self)
        self._subtitle = QLabel("BentoBar está lista", self)
        self._subtitle.setWordWrap(False)

        text_col.addWidget(self._title)
        text_col.addWidget(self._subtitle)
        self._row.addLayout(text_col, 1)

        self._btns_wrap = QWidget(self)
        self._btns_lay = QHBoxLayout(self._btns_wrap)
        self._btns_lay.setContentsMargins(0, 0, 0, 0)
        self._btns_lay.setSpacing(8)

        self._later_btn = QPushButton("Más tarde", self._btns_wrap)
        self._later_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._later_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._later_btn.clicked.connect(self.later_clicked.emit)

        self._update_btn = QPushButton("Actualizar", self._btns_wrap)
        self._update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._update_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._update_btn.clicked.connect(self.update_clicked.emit)

        self._btns_lay.addWidget(self._later_btn)
        self._btns_lay.addWidget(self._update_btn)
        self._row.addWidget(self._btns_wrap, 0, Qt.AlignmentFlag.AlignVCenter)

        self._progress_bar = _NotchUpdateProgressBar(self)
        self._progress_bar.hide()
        self._row.addWidget(self._progress_bar, 0, Qt.AlignmentFlag.AlignVCenter)

        self._close_btn = QPushButton("Cerrar", self)
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._close_btn.clicked.connect(self.later_clicked.emit)
        self._close_btn.hide()
        self._row.addWidget(self._close_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self.setScale(1.0)

    def _apply_banner_styles(self) -> None:
        tok = get_theme_manager().tokens
        s = self._scale
        t_px = round(13.5 * s, 1)
        sub_px = round(11.5 * s, 1)
        btn_h = int(round(34 * s))
        btn_r = btn_h // 2
        btn_px = round(12.0 * s, 1)
        close_h = int(round(32 * s))
        close_r = close_h // 2

        title_color = tok.error if self._mode == "error" else tok.text_primary
        sub_color = tok.text_secondary if self._mode == "error" else tok.text_muted
        self._title.setStyleSheet(
            f"color: {title_color}; font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: {t_px}px; font-weight: 700;"
        )
        self._subtitle.setStyleSheet(
            f"color: {sub_color}; font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: {sub_px}px; font-weight: 400;"
        )
        self._later_btn.setFixedHeight(btn_h)
        self._later_btn.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {tok.surface_elevated};
                color: {tok.text_primary};
                border: 1px solid {tok.border_subtle};
                border-radius: {btn_r}px;
                padding: 0 {int(round(15 * s))}px;
                font-family: 'Segoe UI Variable Text', 'Segoe UI';
                font-size: {btn_px}px;
                font-weight: 600;
            }}
            QPushButton:hover {{ background-color: {tok.surface_hover}; }}
            """
        )
        self._update_btn.setFixedHeight(btn_h)
        self._update_btn.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {tok.accent};
                color: {tok.text_on_accent};
                border: none;
                border-radius: {btn_r}px;
                padding: 0 {int(round(16 * s))}px;
                font-family: 'Segoe UI Variable Text', 'Segoe UI';
                font-size: {btn_px}px;
                font-weight: 700;
            }}
            QPushButton:hover {{ background-color: {tok.accent_hover}; }}
            """
        )
        self._close_btn.setFixedHeight(close_h)
        self._close_btn.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {tok.surface_elevated};
                color: {tok.text_primary};
                border: 1px solid {tok.border_subtle};
                border-radius: {close_r}px;
                padding: 0 {int(round(14 * s))}px;
                font-family: 'Segoe UI Variable Text', 'Segoe UI';
                font-size: {btn_px}px;
                font-weight: 600;
            }}
            QPushButton:hover {{ background-color: {tok.surface_hover}; }}
            """
        )

    def setScale(self, scale: float) -> None:
        self._scale = max(0.8, float(scale))
        s = self._scale
        self._row.setContentsMargins(
            int(round(4 * s)), int(round(8 * s)), int(round(4 * s)), int(round(4 * s))
        )
        self._row.setSpacing(int(round(12 * s)))
        self._btns_lay.setSpacing(int(round(8 * s)))
        bsz = int(round(36 * s))
        self._badge.setFixedSize(bsz, bsz)
        self._progress_bar.setScale(s)
        self._apply_banner_styles()

    def _elide_subtitle(self, text: str, max_chars: int = 44) -> str:
        clean = " ".join((text or "").split())
        if len(clean) > max_chars:
            return clean[: max_chars - 1].rstrip() + "…"
        return clean

    def setVersion(self, version: str) -> None:
        self._mode = "prompt"
        clean = (version or "").strip().lstrip("vV")
        self._title.setText("Actualización disponible")
        if clean:
            self._subtitle.setText(f"BentoBar v{clean} está lista")
        else:
            self._subtitle.setText("Nueva versión lista")
        self._apply_banner_styles()
        self._progress_bar.hide()
        self._close_btn.hide()
        self._btns_wrap.show()

    def setUpdating(self, status_text: str = "Obteniendo actualización...", percent: int = -1) -> None:
        self._mode = "updating"
        self._title.setText("Actualizando BentoBar")
        self._subtitle.setText(self._elide_subtitle(status_text or "Obteniendo actualización...", 38))
        self._apply_banner_styles()
        self._btns_wrap.hide()
        self._close_btn.hide()
        self._progress_bar.show()
        self._progress_bar.setPercent(percent)

    def setError(self, message: str) -> None:
        self._mode = "error"
        self._title.setText("Error al actualizar")
        self._subtitle.setText(self._elide_subtitle(message or "No se pudo completar la actualización.", 46))
        self._apply_banner_styles()
        self._btns_wrap.hide()
        self._progress_bar.hide()
        self._close_btn.show()


class PageDotDockWidget(QWidget):
    """Minimalist page dots that smoothly expand on hover into an icon capsule."""

    page_selected = Signal(int)
    settings_clicked = Signal()

    def __init__(self, num_pages: int = 5, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._num_pages = max(1, int(num_pages))
        self._current_page = 0
        self._expand_t = 0.0
        self._target_expand = 0.0
        self._hovered_slot = -1
        self._last_mono = time.monotonic()
        self._scale = 1.0

        self.setFixedHeight(28)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._tick_anim)

    def setScale(self, scale: float) -> None:
        self._scale = max(0.8, float(scale))
        self.setFixedHeight(int(round(28 * self._scale)))
        self.update()

    def setCurrentPage(self, index: int) -> None:
        idx = max(0, min(self._num_pages - 1, int(index)))
        if idx != self._current_page:
            self._current_page = idx
            self.update()

    def _capsule_rect(self) -> QRectF:
        s = self._scale
        w = (88.0 + (232.0 - 88.0) * self._expand_t) * s
        h = (10.0 + (26.0 - 10.0) * self._expand_t) * s
        x = (float(self.width()) - w) / 2.0
        y = (float(self.height()) - h) / 2.0
        return QRectF(x, y, w, h)

    def _slot_centers(self, cap: QRectF) -> list[float]:
        # 5 page icon slots + thin divider + settings gear slot
        s = self._scale
        left = cap.left() + 18.0 * s
        step = 32.0 * s
        centers = [left + i * step for i in range(self._num_pages)]
        centers.append(left + self._num_pages * step + 14.0 * s)
        return centers

    def _tick_anim(self) -> None:
        now = time.monotonic()
        dt = min(0.05, max(0.004, now - self._last_mono))
        self._last_mono = now
        speed = 18.0 if self._target_expand > self._expand_t else 13.0
        alpha = 1.0 - math.exp(-speed * dt)
        self._expand_t += (self._target_expand - self._expand_t) * alpha
        if abs(self._target_expand - self._expand_t) < 0.01:
            self._expand_t = self._target_expand
            self._anim_timer.stop()
        self.update()

    def _start_anim(self, target: float) -> None:
        self._target_expand = target
        self._last_mono = time.monotonic()
        if not self._anim_timer.isActive():
            self._anim_timer.start()

    def enterEvent(self, event) -> None:
        self._start_anim(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered_slot = -1
        self._start_anim(0.0)
        super().leaveEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._expand_t > 0.35:
            px = event.position().x()
            centers = self._slot_centers(self._capsule_rect())
            best = -1
            best_d = 18.0 * self._scale
            for idx, cx in enumerate(centers):
                d = abs(px - cx)
                if d < best_d:
                    best_d = d
                    best = idx
            if best != self._hovered_slot:
                self._hovered_slot = best
                self.update()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self._expand_t > 0.35:
                px = event.position().x()
                centers = self._slot_centers(self._capsule_rect())
                best = -1
                best_d = 18.0 * self._scale
                for idx, cx in enumerate(centers):
                    d = abs(px - cx)
                    if d < best_d:
                        best_d = d
                        best = idx
                if 0 <= best < self._num_pages:
                    self.page_selected.emit(best)
                    event.accept()
                    return
                if best == self._num_pages:
                    self.settings_clicked.emit()
                    event.accept()
                    return
        super().mousePressEvent(event)

    def _draw_dock_icon(self, painter: QPainter, slot: int, cx: float, cy: float, color: QColor) -> None:
        pen = QPen(color, 1.45, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if slot == 0:
            # Music eighth note
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(QPointF(cx - 2.0, cy + 3.4), 2.3, 1.8)
            painter.setPen(pen)
            painter.drawLine(QPointF(cx + 0.1, cy + 3.2), QPointF(cx + 0.1, cy - 4.4))
            painter.drawLine(QPointF(cx + 0.1, cy - 4.4), QPointF(cx + 3.6, cy - 2.8))
        elif slot == 1:
            # Stopwatch / timer
            painter.drawEllipse(QPointF(cx, cy + 0.8), 4.6, 4.6)
            painter.drawLine(QPointF(cx - 1.8, cy - 5.2), QPointF(cx + 1.8, cy - 5.2))
            painter.drawLine(QPointF(cx, cy + 0.8), QPointF(cx + 2.2, cy - 1.2))
        elif slot == 2:
            # Water droplet / reminders
            drop = QPainterPath()
            drop.moveTo(cx, cy - 5.2)
            drop.cubicTo(cx + 4.8, cy + 0.2, cx + 4.8, cy + 5.2, cx, cy + 5.2)
            drop.cubicTo(cx - 4.8, cy + 5.2, cx - 4.8, cy + 0.2, cx, cy - 5.2)
            painter.drawPath(drop)
        elif slot == 3:
            # Tray / inbox
            box = QPainterPath()
            box.moveTo(cx - 4.8, cy - 1.2)
            box.lineTo(cx - 3.6, cy - 4.4)
            box.lineTo(cx + 3.6, cy - 4.4)
            box.lineTo(cx + 4.8, cy - 1.2)
            box.lineTo(cx + 4.8, cy + 4.0)
            box.lineTo(cx - 4.8, cy + 4.0)
            box.closeSubpath()
            painter.drawPath(box)
            painter.drawLine(QPointF(cx - 4.6, cy + 0.2), QPointF(cx - 1.8, cy + 0.2))
            painter.drawLine(QPointF(cx + 1.8, cy + 0.2), QPointF(cx + 4.6, cy + 0.2))
        elif slot == 4:
            # Checklist / tasks
            painter.drawLine(QPointF(cx - 4.8, cy - 2.6), QPointF(cx - 2.8, cy - 0.8))
            painter.drawLine(QPointF(cx - 2.8, cy - 0.8), QPointF(cx - 0.6, cy - 3.8))
            painter.drawLine(QPointF(cx + 1.2, cy - 2.2), QPointF(cx + 4.8, cy - 2.2))
            painter.drawLine(QPointF(cx - 4.8, cy + 2.6), QPointF(cx - 2.8, cy + 4.2))
            painter.drawLine(QPointF(cx - 2.8, cy + 4.2), QPointF(cx - 0.6, cy + 1.4))
            painter.drawLine(QPointF(cx + 1.2, cy + 2.8), QPointF(cx + 4.8, cy + 2.8))
        else:
            # Settings gear
            painter.drawEllipse(QPointF(cx, cy), 2.2, 2.2)
            for a_deg in range(0, 360, 60):
                rad = math.radians(a_deg)
                x1, y1 = cx + math.cos(rad) * 3.2, cy + math.sin(rad) * 3.2
                x2, y2 = cx + math.cos(rad) * 5.0, cy + math.sin(rad) * 5.0
                painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        tok = get_theme_manager().tokens
        t = self._expand_t
        s = self._scale
        cap = self._capsule_rect()
        cy = float(self.height()) / 2.0

        # Capsule fades in smoothly as it expands on hover
        if t > 0.02:
            painter.setPen(QPen(qcolor_alpha(tok.border, 0.75 * t), 1.0))
            painter.setBrush(qcolor_alpha(tok.surface_elevated, 0.92 * t))
            painter.drawRoundedRect(cap, cap.height() / 2.0, cap.height() / 2.0)

        # Compact dots fade out as icons fade in
        if t < 0.7:
            dot_alpha_scale = max(0.0, 1.0 - t / 0.55)
            dot_h = 4.5 * s
            widths = [(16.0 if i == self._current_page else 4.5) * s for i in range(self._num_pages)]
            gap = 6.0 * s
            total_w = sum(widths) + gap * (self._num_pages - 1)
            x = (float(self.width()) - total_w) / 2.0
            painter.setPen(Qt.PenStyle.NoPen)
            for i, dw in enumerate(widths):
                if i == self._current_page:
                    dc = qcolor_alpha(tok.accent, dot_alpha_scale)
                else:
                    dc = qcolor_alpha(tok.text_muted, 0.52 * dot_alpha_scale)
                painter.setBrush(dc)
                painter.drawRoundedRect(QRectF(x, cy - dot_h / 2.0, dw, dot_h), dot_h / 2.0, dot_h / 2.0)
                x += dw + gap

        # Expanded icons + vertical divider + settings gear
        if t > 0.25:
            icon_alpha = min(1.0, (t - 0.25) / 0.65)
            centers = self._slot_centers(cap)
            div_x = (centers[self._num_pages - 1] + centers[self._num_pages]) / 2.0
            painter.setPen(QPen(qcolor_alpha(tok.border, 0.85 * icon_alpha), 1.0))
            painter.drawLine(QPointF(div_x, cy - 7.0 * s), QPointF(div_x, cy + 7.0 * s))

            for idx, cx in enumerate(centers):
                is_cur = idx == self._current_page
                is_hov = idx == self._hovered_slot
                if is_cur:
                    c = qcolor_alpha(tok.accent, icon_alpha)
                elif is_hov:
                    c = qcolor_alpha(tok.text_primary, icon_alpha)
                else:
                    c = qcolor_alpha(tok.text_secondary, 0.82 * icon_alpha)
                painter.save()
                painter.translate(cx, cy)
                painter.scale(s, s)
                painter.translate(-cx, -cy)
                self._draw_dock_icon(painter, idx, cx, cy, c)
                painter.restore()


class BouncyCarouselWidget(QWidget):
    """Clipped horizontal page container with a crisp damped OutBack bounce transition."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._pages: list[QWidget] = []
        self._current = 0
        self._prev = -1
        self._direction = 1
        self._progress = 1.0
        self._start_mono = 0.0
        self._duration = 0.28

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def addPage(self, widget: QWidget) -> int:
        widget.setParent(self)
        idx = len(self._pages)
        self._pages.append(widget)
        widget.setGeometry(0, 0, self.width(), self.height())
        widget.setVisible(idx == self._current)
        return idx

    def count(self) -> int:
        return len(self._pages)

    def currentIndex(self) -> int:
        return self._current

    def stepPage(self, delta: int) -> int:
        if not self._pages:
            return 0
        nxt = (self._current + int(delta)) % len(self._pages)
        self.setCurrentIndex(nxt, animate=True, direction=1 if delta >= 0 else -1)
        return nxt

    def setCurrentIndex(
        self,
        index: int,
        animate: bool = True,
        direction: Optional[int] = None,
    ) -> None:
        if not self._pages:
            return
        idx = max(0, min(len(self._pages) - 1, int(index)))
        if idx == self._current and self._progress >= 1.0:
            return
        if direction is None:
            direction = 1 if idx > self._current else -1
        self._prev = self._current
        self._current = idx
        self._direction = direction

        if not animate or self.width() <= 10:
            self._timer.stop()
            self._progress = 1.0
            self._prev = -1
            self._layout_pages()
            return

        self._progress = 0.0
        self._start_mono = time.monotonic()
        for i, p in enumerate(self._pages):
            p.setVisible(i in (self._current, self._prev))
        self._layout_pages()
        if not self._timer.isActive():
            self._timer.start()

    @staticmethod
    def _ease_out_back(t: float) -> float:
        c1 = 1.25
        c3 = c1 + 1.0
        u = t - 1.0
        return 1.0 + c3 * u * u * u + c1 * u * u

    def _tick(self) -> None:
        elapsed = time.monotonic() - self._start_mono
        raw_t = min(1.0, max(0.0, elapsed / self._duration))
        self._progress = raw_t
        self._layout_pages()
        if raw_t >= 1.0:
            self._timer.stop()
            self._prev = -1
            self._layout_pages()

    def _layout_pages(self) -> None:
        w = self.width()
        h = self.height()
        if not self._pages or w <= 0 or h <= 0:
            return
        if self._prev < 0 or self._progress >= 1.0:
            for i, p in enumerate(self._pages):
                p.setGeometry(0, 0, w, h)
                p.setVisible(i == self._current)
            return

        eased = self._ease_out_back(self._progress)
        in_x = int(round((1.0 - eased) * w * self._direction))
        out_x = int(round(-eased * w * self._direction))
        self._pages[self._prev].setGeometry(out_x, 0, w, h)
        self._pages[self._current].setGeometry(in_x, 0, w, h)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._layout_pages()


def _draw_sakura_flower(painter: QPainter, cx: float, cy: float, radius: float) -> None:
    """Paint a crisp 5-petal notched Sakura blossom centered at (cx, cy)."""
    for idx in range(5):
        angle_deg = -90.0 + idx * 72.0
        painter.save()
        painter.translate(cx, cy)
        painter.rotate(angle_deg)
        p = QPainterPath()
        p.moveTo(0.0, -radius * 0.06)
        p.cubicTo(-radius * 0.34, -radius * 0.24, -radius * 0.42, -radius * 0.80, -radius * 0.12, -radius * 1.00)
        p.lineTo(0.0, -radius * 0.82)
        p.lineTo(radius * 0.12, -radius * 1.00)
        p.cubicTo(radius * 0.42, -radius * 0.80, radius * 0.34, -radius * 0.24, 0.0, -radius * 0.06)
        painter.drawPath(p)
        painter.restore()


class SakuraEmblemWidget(QWidget):
    """Signature 5-petal Sakura blossom emblem with 3 smoothly animated inner equalizer bars."""

    _REST_LEVELS = (0.48, 0.90, 0.68)

    def __init__(self, size: int = 20, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._base_size = max(14, int(size))
        self._levels: list[float] = list(self._REST_LEVELS)
        self._playing = False
        self._eq_enabled = True
        self._pulse = None
        self.setFixedSize(self._base_size, self._base_size)

    def setPulsePreview(self, enabled: bool, state: str = "idle",
                        frozen: bool = False, reduced: bool = False,
                        rate: float = 1.) -> None:
        from src.ui.sakura_pulse import PulseRenderer
        if self._pulse is None:
            self._pulse = PulseRenderer(self)
        self._pulse.configure(enabled, state, frozen, reduced, rate)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._pulse is not None:
            self._pulse.sync_visibility()

    def hideEvent(self, event) -> None:
        if self._pulse is not None:
            self._pulse.suspend()
        super().hideEvent(event)

    def setScale(self, scale: float) -> None:
        sz = max(14, int(round(self._base_size * max(0.8, float(scale)))))
        self.setFixedSize(sz, sz)
        self.update()

    def setEqualizerEnabled(self, enabled: bool) -> None:
        self._eq_enabled = bool(enabled)
        if not self._eq_enabled:
            self._levels = list(self._REST_LEVELS)
        self.update()

    def setLevels(self, bands: list[float], playing: bool) -> None:
        self._playing = bool(playing)
        if not self._eq_enabled or not self._playing:
            self._levels = list(self._REST_LEVELS)
        elif bands and len(bands) >= 3:
            step = max(1, len(bands) // 3)
            out: list[float] = []
            for i in range(3):
                chunk = bands[i * step : min(len(bands), (i + 1) * step)]
                avg = sum(float(v) for v in chunk) / max(1, len(chunk))
                out.append(max(0.24, min(0.98, avg)))
            self._levels = out
        if self._pulse is None or not self._pulse.enabled:
            self.update()  # Legacy spectrum ticks must not bypass Pulse's adaptive clock.

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        tok = get_theme_manager().tokens
        w, h = float(self.width()), float(self.height())
        if self._pulse is not None and self._pulse.enabled:
            self._pulse.paint(painter, w, h)
            return
        cx, cy = w / 2.0, h / 2.0
        r = min(w, h) * 0.45

        # Subtle soft glow only when actively playing
        if self._playing and self._eq_enabled:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(qcolor_alpha(tok.accent, 0.16))
            painter.drawEllipse(QPointF(cx, cy), r * 1.08, r * 1.08)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(tok.accent))
        _draw_sakura_flower(painter, cx, cy, r)

        # 3 vertical rounded equalizer bars centered inside the flower
        bar_color = QColor(tok.text_on_accent)
        painter.setBrush(bar_color)
        bar_w = max(1.3, r * 0.24)
        gap = max(0.85, r * 0.14)
        total_w = 3.0 * bar_w + 2.0 * gap
        start_x = cx - total_w / 2.0
        max_h = r * 0.94
        base_cy = cy + r * 0.06
        for i in range(3):
            lv = self._levels[i]
            bh = max(bar_w * 1.2, max_h * lv)
            x = start_x + i * (bar_w + gap)
            y = base_cy - bh / 2.0
            painter.drawRoundedRect(QRectF(x, y, bar_w, bh), bar_w * 0.5, bar_w * 0.5)


class _Petal:
    __slots__ = ("x", "y", "vx", "vy", "rot", "vrot", "size", "age", "life")

    def __init__(self, x: float, y: float, vx: float, vy: float, rot: float, vrot: float, size: float, life: float) -> None:
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.rot = rot
        self.vrot = vrot
        self.size = size
        self.age = 0.0
        self.life = life


class SakuraPetalOverlay(QWidget):
    """Click-through transient overlay spawning 2-4 drifting Sakura petals (0% idle CPU)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._petals: list[_Petal] = []
        self._last_mono = 0.0
        self._enabled = True

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def setEnabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        if not self._enabled:
            self.clear()

    def clear(self) -> None:
        self._petals.clear()
        self._timer.stop()
        self.hide()

    def trigger(self, origin_x: float, origin_y: float, count: int = 3) -> None:
        """Spawn 2-4 subtle drifting petals near origin; stops automatically within ~950 ms."""
        if not self._enabled:
            return
        n = max(1, min(4, int(count)))
        if len(self._petals) >= 4:
            return
        room = 4 - len(self._petals)
        for i in range(min(n, room)):
            dx = (i - (n - 1) / 2.0) * 56.0 + random.uniform(-18.0, 18.0)
            p = _Petal(
                x=origin_x + dx,
                y=origin_y + random.uniform(-4.0, 8.0),
                vx=random.uniform(-22.0, 26.0),
                vy=random.uniform(28.0, 48.0),
                rot=random.uniform(0.0, 360.0),
                vrot=random.uniform(-110.0, 110.0),
                size=random.uniform(5.0, 7.5),
                life=random.uniform(0.68, 0.96),
            )
            self._petals.append(p)
        self._last_mono = time.monotonic()
        self.show()
        self.raise_()
        if not self._timer.isActive():
            self._timer.start()

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.05, max(0.004, now - self._last_mono))
        self._last_mono = now
        alive: list[_Petal] = []
        for p in self._petals:
            p.age += dt
            if p.age >= p.life:
                continue
            p.x += p.vx * dt + math.sin(p.age * 7.5) * 14.0 * dt
            p.y += p.vy * dt
            p.rot += p.vrot * dt
            alive.append(p)
        self._petals = alive
        if not self._petals:
            self._timer.stop()
            self.hide()
        else:
            self.update()

    def paintEvent(self, event) -> None:
        if not self._petals:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        tok = get_theme_manager().tokens
        for p in self._petals:
            progress = p.age / max(0.01, p.life)
            alpha = 0.42 * (1.0 - progress) * min(1.0, progress / 0.15)
            if alpha <= 0.01:
                continue
            painter.save()
            painter.translate(p.x, p.y)
            painter.rotate(p.rot)
            painter.setBrush(qcolor_alpha(tok.accent_hover if tok.is_dark else tok.accent, alpha))
            s = p.size
            path = QPainterPath()
            path.moveTo(0.0, s * 0.5)
            path.cubicTo(-s * 0.65, s * 0.1, -s * 0.6, -s * 0.7, -s * 0.16, -s * 0.75)
            path.lineTo(0.0, -s * 0.55)
            path.lineTo(s * 0.16, -s * 0.75)
            path.cubicTo(s * 0.6, -s * 0.7, s * 0.65, s * 0.1, 0.0, s * 0.5)
            painter.drawPath(path)
            painter.restore()
