"""Smooth-scrolling time-synced lyrics drawer widget."""

from __future__ import annotations

import time
from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QWheelEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from src.lyrics.lrc_parser import find_active_line_index
from src.lyrics.romanizer import romanize_line
from src.models import LyricsData
from src.theme import FONT_CSS_STACK, get_theme_manager, make_font, qcolor_alpha, rgba_css


class _SyncedLyricsCanvas(QWidget):
    """Custom-painted smooth-scrolling synced lyrics area with Sakura theming and idle timer stop."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._lyrics: Optional[LyricsData] = None
        self._active_idx = -1
        self._position_sec = 0.0
        self._offset_sec = 0.0

        self._scroll_y = 0.0
        self._target_scroll_y = 0.0
        self._manual_scroll_until = 0.0
        # (y, total_h, primary_text, primary_h, sub_text, sub_h)
        self._line_rects: list[tuple[float, float, str, float, str, float]] = []
        self._total_height = 0.0

        self._active_font = make_font(15.0, QFont.Weight.DemiBold)
        self._inactive_font = make_font(11.5, QFont.Weight.Medium)
        self._plain_font = make_font(11.5, QFont.Weight.Normal)
        self._sub_font = make_font(10.5, QFont.Weight.Normal)
        self._romanize_enabled = True
        self._display_mode = "both"  # "both" | "original" | "romaji"
        self._align_mode = Qt.AlignmentFlag.AlignHCenter
        self._shadow_enabled = False
        self._fade_edges = True

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._tick_scroll)

    def _ensure_scroll_anim(self) -> None:
        if abs(self._target_scroll_y - self._scroll_y) > 0.3:
            if not self._anim_timer.isActive():
                self._anim_timer.start()

    def setShadowEnabled(self, enabled: bool) -> None:
        self._shadow_enabled = enabled
        self.update()

    def setFadeEdges(self, enabled: bool) -> None:
        self._fade_edges = enabled
        self.update()

    def setAlignmentMode(self, alignment: str) -> None:
        self._align_mode = (
            Qt.AlignmentFlag.AlignLeft
            if (alignment or "").strip().lower() == "left"
            else Qt.AlignmentFlag.AlignHCenter
        )
        self._relayout_lines()
        self.update()

    def setDisplayMode(self, mode: str) -> None:
        clean = (mode or "both").strip().lower()
        if clean not in ("both", "original", "romaji"):
            clean = "both"
        if clean != self._display_mode:
            self._display_mode = clean
            self._romanize_enabled = clean != "original"
            self._relayout_lines()
            if time.monotonic() > self._manual_scroll_until:
                self._center_on_active()
            self._ensure_scroll_anim()
            self.update()

    def setFontSizes(self, active_pt: int, inactive_pt: int) -> None:
        self._active_font = make_font(float(active_pt), QFont.Weight.DemiBold)
        self._inactive_font = make_font(float(inactive_pt), QFont.Weight.Medium)
        self._plain_font = make_font(float(inactive_pt), QFont.Weight.Normal)
        self._sub_font = make_font(max(9.0, float(active_pt) - 3.5), QFont.Weight.Normal)
        self._relayout_lines()
        self.update()

    def setRomanizeEnabled(self, enabled: bool) -> None:
        new_mode = "both" if enabled else "original"
        if enabled != self._romanize_enabled or new_mode != self._display_mode:
            self._romanize_enabled = enabled
            self._display_mode = new_mode
            self._relayout_lines()
            if time.monotonic() > self._manual_scroll_until:
                self._center_on_active()
            self._ensure_scroll_anim()
            self.update()

    def setLyrics(self, lyrics: Optional[LyricsData]) -> None:
        self._lyrics = lyrics
        self._active_idx = -1
        self._scroll_y = 0.0
        self._target_scroll_y = 0.0
        self._manual_scroll_until = 0.0
        self._anim_timer.stop()
        self._relayout_lines()
        self.update()

    def setOffsetSeconds(self, offset_sec: float) -> None:
        self._offset_sec = offset_sec
        self.updatePosition(self._position_sec)

    def updatePosition(self, position_sec: float) -> None:
        self._position_sec = position_sec
        if not self._lyrics or not self._lyrics.has_synced:
            return
        idx = find_active_line_index(self._lyrics.synced_lines, position_sec, self._offset_sec)
        if idx != self._active_idx:
            self._active_idx = idx
            if time.monotonic() > self._manual_scroll_until:
                self._center_on_active()
                self._ensure_scroll_anim()
            self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._relayout_lines()
        if time.monotonic() > self._manual_scroll_until:
            self._center_on_active()
            self._ensure_scroll_anim()

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta != 0:
            self._manual_scroll_until = time.monotonic() + 4.0
            max_scroll = max(0.0, self._total_height - self.height() * 0.65)
            self._target_scroll_y = max(-self.height() * 0.25, min(max_scroll, self._target_scroll_y - delta * 0.45))
            self._ensure_scroll_anim()
            self.update()
        event.accept()

    def _relayout_lines(self) -> None:
        self._line_rects.clear()
        w = max(120, self.width() - 32)
        y = 14.0

        if not self._lyrics:
            self._total_height = 0.0
            return

        fm_sub = QFontMetrics(self._sub_font)
        align_flags = Qt.TextFlag.TextWordWrap | self._align_mode

        def append_entry(raw_text: str, primary_fm: QFontMetrics, base_pad: float, gap: float) -> float:
            nonlocal y
            if self._display_mode == "original":
                primary = raw_text
                sub = ""
            else:
                rom = romanize_line(raw_text)
                if self._display_mode == "romaji" and rom:
                    primary = rom
                    sub = ""
                else:
                    # Sakura spec: original Japanese/Korean on top, Romaji softly underneath
                    primary = raw_text
                    sub = rom

            rect_p = primary_fm.boundingRect(0, 0, w, 1000, align_flags, primary)
            p_h = max(24.0, float(rect_p.height()) + base_pad)
            s_h = 0.0
            if sub:
                rect_s = fm_sub.boundingRect(0, 0, w, 1000, align_flags, sub)
                s_h = max(18.0, float(rect_s.height()) + 2.0)

            total_h = p_h + (s_h + 2.0 if s_h > 0 else 0.0)
            self._line_rects.append((y, total_h, primary, p_h, sub, s_h))
            y += total_h + gap
            return total_h

        if self._lyrics.has_synced:
            fm = QFontMetrics(self._active_font)
            for line in self._lyrics.synced_lines:
                append_entry(line.text, fm, 8.0, 8.0)
        elif self._lyrics.has_plain:
            fm = QFontMetrics(self._plain_font)
            for raw in self._lyrics.plain_text.splitlines():
                txt = raw.strip()
                if not txt:
                    y += 12.0
                    continue
                append_entry(txt, fm, 4.0, 6.0)

        self._total_height = y + 24.0

    def _center_on_active(self) -> None:
        if self._active_idx < 0 or self._active_idx >= len(self._line_rects):
            self._target_scroll_y = 0.0
            return
        line_y, line_h, *_ = self._line_rects[self._active_idx]
        center_offset = self.height() * 0.40
        self._target_scroll_y = max(0.0, line_y + line_h / 2.0 - center_offset)

    def _tick_scroll(self) -> None:
        diff = self._target_scroll_y - self._scroll_y
        if abs(diff) > 0.3:
            self._scroll_y += diff * 0.20
            self.update()
        else:
            self._scroll_y = self._target_scroll_y
            self._anim_timer.stop()
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        tok = get_theme_manager().tokens

        if not self._lyrics:
            painter.setFont(self._inactive_font)
            painter.setPen(QColor(tok.text_muted))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                "Reproduce música para ver la letra.",
            )
            return

        if not self._line_rects:
            msg = self._lyrics.status_message or "No se encontró letra para esta canción."
            painter.setFont(self._inactive_font)
            painter.setPen(QColor(tok.text_muted))
            painter.drawText(
                self.rect().adjusted(24, 16, -24, -16),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                msg,
            )
            return

        is_synced = self._lyrics.has_synced
        x_pad = 16
        w = self.width() - 2 * x_pad
        draw_flags = self._align_mode | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap

        for i, (line_y, line_h, primary_text, primary_h, sub_text, sub_h) in enumerate(self._line_rects):
            draw_y = line_y - self._scroll_y
            if draw_y + line_h < -10 or draw_y > self.height() + 10:
                continue

            center_y = draw_y + line_h / 2.0
            edge_alpha = 1.0
            if center_y < 26.0:
                edge_alpha = max(0.18, center_y / 26.0)
            elif center_y > self.height() - 26.0:
                edge_alpha = max(0.18, (self.height() - center_y) / 26.0)

            if is_synced:
                if i == self._active_idx:
                    painter.setFont(self._active_font)
                    color = qcolor_alpha(tok.accent, edge_alpha)
                    sub_color = qcolor_alpha(tok.text_primary, 0.90 * edge_alpha)
                elif i < self._active_idx:
                    painter.setFont(self._inactive_font)
                    color = qcolor_alpha(tok.text_muted, 0.56 * edge_alpha)
                    sub_color = qcolor_alpha(tok.text_muted, 0.42 * edge_alpha)
                else:
                    painter.setFont(self._inactive_font)
                    color = qcolor_alpha(tok.text_secondary, 0.78 * edge_alpha)
                    sub_color = qcolor_alpha(tok.text_muted, 0.58 * edge_alpha)
            else:
                painter.setFont(self._plain_font)
                color = qcolor_alpha(tok.text_primary, 0.88 * edge_alpha)
                sub_color = qcolor_alpha(tok.text_secondary, 0.72 * edge_alpha)

            if self._shadow_enabled:
                painter.setPen(QColor(0, 0, 0, int(190 * edge_alpha)))
                painter.drawText(int(x_pad) + 1, int(draw_y) + 1, int(w), int(primary_h), draw_flags, primary_text)

            painter.setPen(color)
            painter.drawText(int(x_pad), int(draw_y), int(w), int(primary_h), draw_flags, primary_text)

            if sub_text and sub_h > 0:
                sub_y = draw_y + primary_h + 1.0
                painter.setFont(self._sub_font)
                if self._shadow_enabled:
                    painter.setPen(QColor(0, 0, 0, int(160 * edge_alpha)))
                    painter.drawText(int(x_pad) + 1, int(sub_y) + 1, int(w), int(sub_h), draw_flags, sub_text)
                painter.setPen(sub_color)
                painter.drawText(int(x_pad), int(sub_y), int(w), int(sub_h), draw_flags, sub_text)

        if self._fade_edges:
            bg_top = qcolor_alpha(tok.background, 0.94)
            bg_clear = qcolor_alpha(tok.background, 0.0)
            top_grad = QLinearGradient(0, 0, 0, 22)
            top_grad.setColorAt(0.0, bg_top)
            top_grad.setColorAt(1.0, bg_clear)
            painter.fillRect(0, 0, self.width(), 22, top_grad)

            bot_grad = QLinearGradient(0, self.height() - 22, 0, self.height())
            bot_grad.setColorAt(0.0, bg_clear)
            bot_grad.setColorAt(1.0, bg_top)
            painter.fillRect(0, self.height() - 22, self.width(), 22, bot_grad)


class SyncedLyricsWidget(QWidget):
    """Full lyrics drawer body with synced canvas, sync-offset nudge bar, and detach button."""

    offset_changed = Signal(float)
    detach_requested = Signal()
    romanize_toggled = Signal(bool)

    def __init__(
        self,
        initial_offset: float = 0.0,
        romanize_enabled: bool = True,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._offset_sec = initial_offset

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 6)
        layout.setSpacing(4)

        self._canvas = _SyncedLyricsCanvas(self)
        self._canvas.setRomanizeEnabled(romanize_enabled)
        layout.addWidget(self._canvas, 1)

        # Compact sync footer bar
        footer = QWidget(self)
        footer.setFixedHeight(26)
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(16, 0, 16, 0)
        fl.setSpacing(6)

        self._source_lbl = QLabel("LRCLIB", footer)
        fl.addWidget(self._source_lbl)
        fl.addStretch(1)

        self._romaji_btn = QPushButton("Romaji", footer)
        self._romaji_btn.setCheckable(True)
        self._romaji_btn.setChecked(romanize_enabled)
        self._romaji_btn.setToolTip("Convertir Japonés (Kanji/Kana) y Coreano (Hangul) a Romaji")
        self._romaji_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._romaji_btn.toggled.connect(self._on_romaji_toggled)

        self._minus_btn = QPushButton("-0.5s", footer)
        self._minus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._minus_btn.clicked.connect(lambda: self._nudge(-0.5))

        self._offset_lbl = QLabel(self._format_offset(), footer)
        self._offset_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._plus_btn = QPushButton("+0.5s", footer)
        self._plus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._plus_btn.clicked.connect(lambda: self._nudge(0.5))

        self._detach_btn = QPushButton("Flotar ↗", footer)
        self._detach_btn.setToolTip("Desanclar letra a una ventana transparente movible")
        self._detach_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._detach_btn.clicked.connect(self.detach_requested.emit)

        fl.addWidget(self._romaji_btn)
        fl.addWidget(self._minus_btn)
        fl.addWidget(self._offset_lbl)
        fl.addWidget(self._plus_btn)
        fl.addWidget(self._detach_btn)

        layout.addWidget(footer)
        self._canvas.setOffsetSeconds(self._offset_sec)
        self.applyTheme()
        get_theme_manager().theme_changed.connect(self.applyTheme)

    def applyTheme(self, _tokens=None) -> None:
        tok = get_theme_manager().tokens
        self._source_lbl.setStyleSheet(f"color: {tok.text_muted}; font-family: {FONT_CSS_STACK}; font-size: 11px;")
        self._offset_lbl.setStyleSheet(f"color: {tok.text_secondary}; font-family: {FONT_CSS_STACK}; font-size: 11px; min-width: 48px;")
        btn_style = (
            f"QPushButton {{ background: {tok.surface_elevated}; color: {tok.text_secondary}; "
            f"border: 1px solid {tok.border_subtle}; border-radius: 8px; padding: 3px 8px; font-size: 11px; font-weight: 500; }}"
            f"QPushButton:hover {{ background: {tok.surface_hover}; color: {tok.text_primary}; }}"
            f"QPushButton:checked {{ background: {rgba_css(tok.accent, 0.22)}; color: {tok.accent}; "
            f"border-color: {rgba_css(tok.accent, 0.45)}; font-weight: 600; }}"
        )
        for btn in (self._romaji_btn, self._minus_btn, self._plus_btn, self._detach_btn):
            btn.setStyleSheet(btn_style)
        self._canvas.update()

    def setDisplayMode(self, mode: str) -> None:
        self._canvas.setDisplayMode(mode)
        self._romaji_btn.blockSignals(True)
        self._romaji_btn.setChecked(mode != "original")
        self._romaji_btn.blockSignals(False)

    def setAlignmentMode(self, alignment: str) -> None:
        self._canvas.setAlignmentMode(alignment)

    def setFontSizePx(self, active_pt: int) -> None:
        ap = max(11, min(24, int(active_pt)))
        self._canvas.setFontSizes(ap, max(10, ap - 3))

    def _on_romaji_toggled(self, checked: bool) -> None:
        self._canvas.setRomanizeEnabled(checked)
        self.romanize_toggled.emit(checked)

    def setRomanizeEnabled(self, enabled: bool) -> None:
        self._romaji_btn.blockSignals(True)
        self._romaji_btn.setChecked(enabled)
        self._romaji_btn.blockSignals(False)
        self._canvas.setRomanizeEnabled(enabled)

    def setDetachButtonVisible(self, visible: bool) -> None:
        self._detach_btn.setVisible(visible)

    def setOffsetSeconds(self, offset_sec: float) -> None:
        self._offset_sec = round(max(-15.0, min(15.0, offset_sec)), 1)
        self._offset_lbl.setText(self._format_offset())
        self._canvas.setOffsetSeconds(self._offset_sec)

    def _format_offset(self) -> str:
        if abs(self._offset_sec) < 0.05:
            return "Sync 0s"
        sign = "+" if self._offset_sec > 0 else ""
        return f"{sign}{self._offset_sec:.1f}s"

    def _nudge(self, delta: float) -> None:
        self._offset_sec = round(max(-15.0, min(15.0, self._offset_sec + delta)), 1)
        self._offset_lbl.setText(self._format_offset())
        self._canvas.setOffsetSeconds(self._offset_sec)
        self.offset_changed.emit(self._offset_sec)

    def setLyrics(self, lyrics: Optional[LyricsData]) -> None:
        self._canvas.setLyrics(lyrics)
        if lyrics is None:
            self._source_lbl.setText("")
        elif lyrics.has_synced:
            self._source_lbl.setText(f"{lyrics.source} • Sincronizada")
        elif lyrics.has_plain:
            self._source_lbl.setText(f"{lyrics.source} • Sin sincronizar")
        else:
            self._source_lbl.setText(lyrics.source or "")

    def updatePosition(self, position_sec: float) -> None:
        self._canvas.updatePosition(position_sec)
