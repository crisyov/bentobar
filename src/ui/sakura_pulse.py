"""Sakura Pulse native rendering and opt-in Sakura Beat v0.3 diagnostics."""
from __future__ import annotations

import math
import re
import time
from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from src.hard_pulse import Impact, REST

from PySide6.QtCore import QObject, QTimer, Qt, QRectF, QEasingCurve, QPointF, Signal, QEvent
from PySide6.QtGui import QColor, QPainterPath, QPainter, QImage, QPen
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QVBoxLayout,
    QWidget, QTabWidget, QDoubleSpinBox, QGridLayout,
)

from src.theme import build_dialog_qss, get_theme_manager, is_windows_reduced_motion

# Exact geometry from SakuraPulse/Sakura.svg; preserve the 1254-square viewBox.
FLOWER_D = "M627 203L570 124Q390 253 445 410Q305 306 123 445L184 521L93 556Q150 755 329 753Q184 855 252 1054L350 1012L344 1121Q560 1113 624 934Q690 1110 913 1120L902 1017L999 1050Q1066 849 918 751Q1096 762 1159 557L1061 519L1130 445Q955 300 805 410Q856 246 684 124Z"


def flower_path() -> QPainterPath:
    path = QPainterPath()
    for command, numbers in re.findall(r"([MLQZ])([^MLQZ]*)", FLOWER_D):
        points = [float(v) for v in numbers.split()]
        if command == "M":
            path.moveTo(*points)
        elif command == "L":
            path.lineTo(*points)
        elif command == "Q":
            path.quadTo(*points)
        else:
            path.closeSubpath()
    return path


FLOWER_PATH = flower_path()


def pulse_frame(state: str, seconds: float):
    """Return scale and independent (x, y, width, height) bars in SVG units."""
    if state not in ("idle", "music", "pause"):
        raise ValueError(f"Unknown Pulse state: {state}")
    if state == "pause":
        return 1.0, ((476., 460., 113., 340.), (665., 460., 113., 340.))
    heights = (235., 403., 293.)
    if state == "music":
        heights = tuple(h + 115 * math.sin((6 + 2*i)*seconds)
                        * math.cos(3*seconds+i) for i, h in enumerate(heights))
    scale = 1 + .018 * math.sin(math.pi * seconds / 2) if state == "idle" else 1.
    return scale, tuple((x, 837-h, 113., h) for x, h in zip((420., 569., 717.), heights))


@dataclass(frozen=True)
class VisualFrame:
    scale: float
    lavender: float
    # Always three bars, including the invisible central bar in pause.
    bars: tuple[tuple[float, float, float, float, float], ...]

    impact: Impact = REST

    def values(self):
        return (self.scale, self.lavender, *(v for bar in self.bars for v in bar))

    @classmethod
    def from_values(cls, values):
        values = list(values)
        values[0] = min(1.018, max(.982, values[0]))
        values[1] = min(1., max(0., values[1]))
        bars = []
        for start in (2, 7, 12):
            x, y, w, h, opacity = values[start:start+5]
            bars.append((x, y, w, max(0., h), min(1., max(0., opacity))))
        return cls(values[0], values[1], tuple(bars))


def state_frame(state, seconds):
    scale, bars = pulse_frame(state, seconds)
    if state == "pause":
        return VisualFrame(scale, 1., (bars[0]+(1.,), (569., 800., 113., 0., 0.), bars[1]+(1.,)))
    return VisualFrame(scale, 0., tuple(bar+(1.,) for bar in bars))


class PulseAnimation:
    """A single transition, sampled by elapsed time. No Qt timers or frame counting.

    Capture both the visible values and their local velocity on interruption. The
    outgoing tangent decays to zero while the live destination fades in. This
    preserves continuity and lets the music settle rather than freezing abruptly.
    """
    DURATIONS = {"pause": .300, "music": .250, "idle": .400}

    def __init__(self, state="idle"):
        self.music_provider = None
        self.curve = QEasingCurve(QEasingCurve.Type.BezierSpline)
        self.curve.addCubicBezierSegment(QPointF(.4, 0), QPointF(.2, 1), QPointF(1, 1))
        self.reset(state, 0.)

    def reset(self, state, now):
        pulse_frame(state, 0.)
        self.state = state
        self.since = now
        self.duration = 0.
        self.source = state_frame(state, 0.)
        self.velocity = (0.,)*17
        self.previous_state = state

    def is_transitioning(self, now):
        return self.duration > 0 and now < self.since + self.duration

    def frame(self, now):
        elapsed = max(0., now-self.since)
        target = (self.music_provider(elapsed) if self.state == "music" and self.music_provider
                  else state_frame(self.state, elapsed))
        if not self.is_transitioning(now):
            return target
        amount = self.curve.valueForProgress(min(1., elapsed/self.duration))
        inertia = elapsed*(1-amount)**2
        result = VisualFrame.from_values(
            a+(b-a)*amount+velocity*inertia
            for a, b, velocity in zip(self.source.values(), target.values(), self.velocity)
        )
        if self.music_provider is not None or self.source.scale > 1.018:
            scale = self.source.scale+(target.scale-self.source.scale)*amount
            result = VisualFrame(min(1.08, max(.982, scale)), result.lavender, result.bars,
                                 Impact(1+(target.impact.scale-1)*amount,
                                        target.impact.glow*amount, target.impact.opening*amount))
        return result

    def transition_to(self, state, now):
        pulse_frame(state, 0.)
        if state == self.state:
            return
        current = self.frame(now)
        delta = min(.001, max(0., now-self.since))
        before = self.frame(now-delta)
        velocity = tuple((a-b)/delta if delta else 0.
                         for a, b in zip(current.values(), before.values()))
        self.previous_state = self.state
        self.state = state
        self.since = now
        self.duration = self.DURATIONS[state]
        self.source = current
        # Pause must converge monotonically, especially the disappearing bar.
        self.velocity = (0.,)*17 if state == "pause" else velocity


@lru_cache(maxsize=8)
def pink_halo(color):
    image = QImage(512, 512, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(512/1254, 512/1254)
    for width in range(80, 0, -8):
        pen = QPen(QColor(color), width)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setOpacity(.17)
        painter.setPen(pen)
        painter.drawPath(FLOWER_PATH)
    painter.end()
    return image


class PulseRenderer(QObject):
    comparison = False
    use_hard = False
    peak = 1.
    last_scale = 1.

    @property
    def p95_ms(self):
        times = list(self._paint_times)
        intervals = sorted((b-a)*1000 for a, b in zip(times, times[1:]))
        return intervals[math.ceil(.95*len(intervals))-1] if intervals else 0.

    painted = Signal()

    def __init__(self, widget, clock=time.perf_counter):
        super().__init__(widget)
        self.widget = widget
        self.clock = clock
        self.enabled = False
        self.frozen = self.reduced = False
        self.rate = 1.
        self.animation = PulseAnimation()
        self.elapsed = 0.
        self._wall = clock()
        self._advancing = False
        self._paint_times = deque(maxlen=240)
        self.paint_count = 0
        self._last_idle_scale = None
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.tick)
        self.widget.window().installEventFilter(self)

    @property
    def state(self):
        return self.animation.state

    @property
    def measured_fps(self):
        if not self.timer.isActive() or len(self._paint_times) < 2:
            return None
        elapsed = self._paint_times[-1]-self._paint_times[0]
        return (len(self._paint_times)-1)/elapsed if elapsed > 0 else None

    def _advance_clock(self):
        now = self.clock()
        if self._advancing:
            self.elapsed += max(0., now-self._wall)*self.rate
        self._wall = now

    def configure(self, enabled, state, frozen, reduced, rate=1.):
        pulse_frame(state, 0.)
        if rate not in (.25, 1.):
            raise ValueError("Pulse speed must be 0.25 or 1.0")
        self._advance_clock()
        static_changed = self.frozen != bool(frozen) or self.reduced != bool(reduced)
        if not self.enabled or static_changed or frozen or reduced:
            self.animation.reset(state, self.elapsed)
        else:
            self.animation.transition_to(state, self.elapsed)
        self.enabled, self.frozen, self.reduced = bool(enabled), bool(frozen), bool(reduced)
        self.rate = rate
        self._update_running()
        self.widget.update()

    def _update_running(self):
        active = (self.enabled and self.widget.isVisible() and not self.widget.window().isMinimized()
                  and not self.frozen and not self.reduced
                  and (self.state != "pause" or self.animation.is_transitioning(self.elapsed)))
        self._advancing = active
        if active:
            interval = 50 if self.state == "idle" and not self.animation.is_transitioning(self.elapsed) else 16
            if self.timer.interval() != interval:
                self.timer.setInterval(interval)  # Never reset the animation clock.
            if not self.timer.isActive():
                self._paint_times.clear()
                self.timer.start()
        else:
            self.timer.stop()

    def sync_visibility(self):
        self._advance_clock()
        self._update_running()

    def suspend(self):
        self._advance_clock()
        self._advancing = False
        self.timer.stop()
        self._paint_times.clear()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.WindowStateChange:
            self.sync_visibility()
        return False

    def current_frame(self):
        self._advance_clock()
        if self.frozen or self.reduced:
            return state_frame(self.state, 0.)
        return self.animation.frame(self.elapsed)

    def set_music_provider(self, provider):
        if self.animation.music_provider == provider:
            return
        self._advance_clock()
        previous = self.animation.frame(self.elapsed)
        self.animation.music_provider = provider
        if self.enabled and self.state == "music" and not (self.frozen or self.reduced):
            self.animation.source = previous
            self.animation.velocity = (0.,)*17
            self.animation.since = self.elapsed
            self.animation.duration = .25
        self._update_running()
        self.widget.update()

    def tick(self):
        self._advance_clock()
        self._update_running()
        if (self.state == "idle" and not self.animation.is_transitioning(self.elapsed)
                and min(self.widget.width(), self.widget.height()) <= 40):
            scale = self.animation.frame(self.elapsed).scale
            if (self._last_idle_scale is not None
                    and abs(scale-self._last_idle_scale)*min(self.widget.width(), self.widget.height())*.45 < .025):
                return  # Below 0.025 logical pixels: keep clock/tick, avoid an imperceptible paint.
        self.widget.update()  # Include the final frame after stopping in pause.

    def paint(self, painter, width, height):
        frame = self.current_frame()
        self._last_idle_scale = frame.scale if self.state == "idle" else None
        # One paint, one transition clock and one spectrum snapshot for the pair.
        if self.comparison:
            self.draw(painter, width/2, height, frame, False)
            painter.save()
            painter.translate(width/2, 0)
            self.draw(painter, width/2, height, frame, True)
            painter.restore()
        else:
            self.draw(painter, width, height, frame, self.use_hard)
        now = self.clock()
        self._paint_times.append(now)
        while len(self._paint_times) > 2 and self._paint_times[0] < now-1.:
            self._paint_times.popleft()
        self.paint_count += 1
        self.painted.emit()

    def draw(self, painter, width, height, frame, hard):
        tokens = get_theme_manager().tokens
        pink, lavender = QColor(tokens.pulse_flower), QColor(tokens.pulse_pause)
        flower = QColor.fromRgbF(*(
            a+(b-a)*frame.lavender for a, b in zip(pink.getRgbF(), lavender.getRgbF())
        ))
        ink = tokens.pulse_bars
        if tokens.is_high_contrast:
            flower, ink = QColor(tokens.accent), tokens.text_on_accent
        painter.save()
        painter.translate(width/2, height/2)
        # Preserve idle breathing and manual states. B replaces A during live music.
        live = hard and self.animation.music_provider is not None
        factor = min(width, height)/1254 * (1. if live and (self.state != "idle" or self.animation.is_transitioning(self.elapsed)) else frame.scale)
        impact = frame.impact if live and not (self.frozen or self.reduced) else REST
        painter.scale(factor, factor)
        painter.translate(-627, -627)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.save()
        painter.translate(627, 627)
        scale = min(impact.scale, 627/534)
        self.last_scale = scale
        self.peak = max(self.peak, scale)
        painter.scale(scale, scale)
        painter.translate(-627, -627)
        if impact.glow and min(width, height) >= 24 and not tokens.is_high_contrast:
            painter.save()
            painter.setOpacity(painter.opacity()*impact.glow)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(QRectF(0, 0, 1254, 1254), pink_halo(flower.name()))
            painter.restore()
        painter.setBrush(flower)
        painter.drawPath(FLOWER_PATH)
        painter.restore()
        painter.setBrush(QColor(ink))
        opacity = painter.opacity()
        for x, y, w, h, alpha in frame.bars:
            if h > 0 and alpha > 0:
                painter.setOpacity(opacity*alpha)
                painter.drawRoundedRect(QRectF(x, y, w, h), 56, 56)
        painter.restore()


def beat_music_frame(visual, seconds):
    decoration = state_frame("music", seconds)
    bars = []
    for i, (x, _y, w, _h, alpha) in enumerate(decoration.bars):
        height = 113.+visual.levels[i]*((350., 518., 408.)[i]-113.)
        height += (decoration.bars[i][3]-height)*visual.decorative
        bars.append((x, 837.-height, w, height, alpha))
    return VisualFrame(visual.scale, 0., tuple(bars), visual.impact)


class SpectrumMeter(QWidget):
    def __init__(self, count, parent=None):
        super().__init__(parent)
        self.values = (0.,)*count
        self.setMinimumSize(280, 70)

    def setLevels(self, values):
        from src.spectrum import finite_unit
        values = tuple(finite_unit(v) for v in values)
        if values != self.values:
            self.values = values
            self.update()

    def paintEvent(self, event):
        from PySide6.QtGui import QPainter
        painter = QPainter(self)
        tokens = get_theme_manager().tokens
        painter.fillRect(self.rect(), QColor(tokens.surface_elevated))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(tokens.accent))
        spacing = self.width()/max(1, len(self.values))
        for i, value in enumerate(self.values):
            height = value*(self.height()-6)
            painter.drawRect(QRectF(i*spacing+2, self.height()-3-height, max(1., spacing-4), height))


class PulseTestPanel(QDialog):
    """External debug controls. Closing restores the existing bar renderer."""
    def __init__(self, emblem, media=None, phone=None):
        super().__init__()
        from src.sakura_beat import SakuraBeatController
        from src.ui.widgets import SakuraEmblemWidget
        self.emblem = emblem
        self.media, self.phone = media, phone
        self.beat = SakuraBeatController(self)
        self._applying = False
        self.setWindowTitle("Sakura Beat v0.3 · Hard Pulse · Diagnóstico experimental")
        self.setMinimumWidth(880)
        outer = QHBoxLayout(self)
        left = QWidget(self)
        outer.addWidget(left, 3)
        layout = QVBoxLayout(left)
        layout.addWidget(QLabel("Sakura Beat v0.3 · Hard Pulse · BentoBar 2.0.0"))
        self.origin = QComboBox()
        self.origin.addItems(["Manual", "Música simulada", "Multimedia real", "Espectro real (sin decoración)"])
        layout.addWidget(self.origin)
        row = QHBoxLayout()
        self.variant, self.profile = QComboBox(), QComboBox()
        self.variant.addItems(["A · v0.2", "B · v0.3"])
        self.profile.addItems(["Hard", "Balanced", "Soft"])
        for item in (QLabel("Barra"), self.variant, QLabel("Perfil B"), self.profile):
            row.addWidget(item)
        layout.addLayout(row)
        labels = QHBoxLayout()
        for title in ("A · Bass Pulse", "B · Hard Pulse"):
            labels.addWidget(QLabel(title), 1, Qt.AlignmentFlag.AlignCenter)
        layout.addLayout(labels)
        self.hero = SakuraEmblemWidget(size=170)
        self.hero.setFixedSize(360, 170)
        layout.addWidget(self.hero, alignment=Qt.AlignmentFlag.AlignCenter)
        self.state = QComboBox()
        for label, value in (("Reposo", "idle"), ("Música simulada", "music"), ("Pausa", "pause")):
            self.state.addItem(label, value)
        layout.addWidget(QLabel("Estado manual · solo se aplica al origen Manual"))
        layout.addWidget(self.state)
        self.enabled = QCheckBox("Activar Sakura Pulse en la barra compacta")
        self.enabled.setChecked(True)
        layout.addWidget(self.enabled)
        self.freeze = QCheckBox("Fotograma fijo (t = 0)")
        self.reduce = QCheckBox("Movimiento reducido")
        self.reduce.setChecked(is_windows_reduced_motion())
        layout.addWidget(self.freeze)
        layout.addWidget(self.reduce)
        self.slow = QCheckBox("Cámara lenta al 25%")
        self.auto = QCheckBox("Ciclo automático · cada 3 segundos reales")
        layout.addWidget(self.slow)
        layout.addWidget(self.auto)
        self.auto_timer = QTimer(self)
        self.auto_timer.setInterval(3000)
        self.auto_timer.timeout.connect(self.next_state)
        row = QHBoxLayout()
        row.addWidget(QLabel("Tamaño de comparación (unidades lógicas):"))
        self.size = QComboBox()
        self.size.addItems(["16", "20", "24", "32", "40"])
        self.size.setCurrentText("32")
        row.addWidget(self.size)
        self.mini = SakuraEmblemWidget(size=32)
        row.addWidget(self.mini)
        layout.addLayout(row)
        self.status = QLabel()
        self.status.setMinimumWidth(450)
        self.status.setMinimumHeight(54)
        layout.addWidget(self.status)
        layout.addWidget(QLabel("El tamaño de la barra conserva su escala original.\n"
                                "Desmarcar la activación o cerrar restaura el emblema anterior."))
        self.previews = (self.hero, self.mini)
        self._make_diagnostics(outer)
        self.diagnostic_timer = QTimer(self)
        self.diagnostic_timer.setInterval(250)
        self.diagnostic_timer.timeout.connect(self.refresh_diagnostics)
        for control in (self.enabled, self.freeze, self.reduce, self.slow):
            control.toggled.connect(self.apply)
        self.auto.toggled.connect(self.sync_auto)
        self.variant.currentIndexChanged.connect(self.apply)
        self.profile.currentTextChanged.connect(self.change_profile)
        self.state.currentIndexChanged.connect(self.apply)
        self.size.currentIndexChanged.connect(self.apply)
        self.origin.currentIndexChanged.connect(self.beat.hard.clear)
        self.origin.currentIndexChanged.connect(self.apply)
        self.beat.state_changed.connect(self.apply)
        get_theme_manager().theme_changed.connect(self.refresh_theme)
        self.refresh_theme()
        self.apply()
        self._last_status = 0.
        self.hero._pulse.painted.connect(self.on_painted, Qt.ConnectionType.QueuedConnection)

    def _make_diagnostics(self, outer):
        tabs = QTabWidget()
        tabs.setObjectName("beatTabs")
        tabs.setMinimumWidth(330)
        outer.addWidget(tabs, 2)
        details, tuning = QWidget(), QWidget()
        details.setObjectName("beatPage")
        tuning.setObjectName("beatPage")
        tabs.addTab(details, "Diagnóstico")
        tabs.addTab(tuning, "Ajustes temporales")
        info = QVBoxLayout(details)
        self.diagnostics = QLabel("Sin servicios conectados · modo manual")
        self.diagnostics.setTextFormat(Qt.TextFormat.PlainText)
        self.diagnostics.setWordWrap(True)
        info.addWidget(self.diagnostics)
        info.addWidget(QLabel("16 bandas existentes (visualización comprimida)"))
        self.fft_meter = SpectrumMeter(16)
        info.addWidget(self.fft_meter)
        info.addWidget(QLabel("Graves / medios / agudos · niveles suavizados"))
        self.three_meter = SpectrumMeter(3)
        info.addWidget(self.three_meter)
        note = QLabel("FFT de la mezcla de salida de Windows.\nNo identifica el audio exclusivo de una app.\n"
                      "BT sin estado SMTC/ADB verificable permanece en reposo.")
        note.setWordWrap(True)
        info.addWidget(note)
        info.addStretch()
        controls = QVBoxLayout(tuning)
        self.bass_enabled = QCheckBox("Bass Pulse experimental")
        self.decorative = QCheckBox("Decoración si no hay FFT (SIMULADO)")
        controls.addWidget(self.bass_enabled)
        controls.addWidget(self.decorative)
        grid = QGridLayout()
        self.intensity = self._spin(1., 1.08, 1.04, .005, 3)
        self.sensitivity = self._spin(.25, 3., 1., .1, 2)
        self.smoothing = self._spin(.25, 4., 1., .25, 2)
        for row, (name, control) in enumerate((("A · Escala máxima", self.intensity),
                                              ("A · Sensibilidad", self.sensitivity),
                                              ("Factor de suavizado", self.smoothing))):
            grid.addWidget(QLabel(name), row, 0)
            grid.addWidget(control, row, 1, 1, 2)
        grid.addWidget(QLabel("Banda"), 3, 0)
        grid.addWidget(QLabel("Attack ms"), 3, 1)
        grid.addWidget(QLabel("Release ms"), 3, 2)
        self.attacks, self.releases = [], []
        for row, (name, attack, release) in enumerate((("Graves", 25, 150), ("Medios", 40, 180), ("Agudos", 20, 120)), 4):
            a, r = self._spin(1, 2000, attack, 5, 0), self._spin(1, 2000, release, 5, 0)
            self.attacks.append(a)
            self.releases.append(r)
            grid.addWidget(QLabel(name), row, 0)
            grid.addWidget(a, row, 1)
            grid.addWidget(r, row, 2)
        controls.addLayout(grid)
        controls.addWidget(QLabel("A · Bass Pulse: attack 35 ms, release 160 ms.\n"
                                 "Sincronización por energía; no calcula BPM.\n"
                                 "Cámara lenta: transiciones y simulación.\nLa FFT conserva su tiempo real."))
        controls.addStretch()
        for control in (self.bass_enabled, self.decorative):
            control.toggled.connect(self.apply)
        for control in (self.intensity, self.sensitivity, self.smoothing, *self.attacks, *self.releases):
            control.valueChanged.connect(self.apply)

    @staticmethod
    def _spin(low, high, value, step, decimals):
        control = QDoubleSpinBox()
        control.setRange(low, high)
        control.setDecimals(decimals)
        control.setSingleStep(step)
        control.setValue(value)
        return control

    def refresh_theme(self, *_):
        tokens = get_theme_manager().tokens
        self.setStyleSheet(build_dialog_qss(tokens)+f"""
            QWidget#beatPage {{ background-color: {tokens.background}; }}
            QTabWidget#beatTabs::pane {{ border: 1px solid {tokens.border}; background: {tokens.background}; }}
            QTabWidget#beatTabs QTabBar::tab {{ background: {tokens.surface_elevated}; color: {tokens.text_secondary}; padding: 8px; }}
            QTabWidget#beatTabs QTabBar::tab:selected {{ background: {tokens.surface_selected}; color: {tokens.text_primary}; }}
            QDoubleSpinBox {{ background: {tokens.surface_elevated}; color: {tokens.text_primary}; border: 1px solid {tokens.border}; padding: 4px; }}
        """)
        self.update()
        for widget in self.previews:
            widget.update()

    def change_profile(self, name):
        self.beat.hard.set_profile(name)
        self.beat.hits = 0
        self.hero._pulse.peak = 1.
        self.apply()

    def apply(self, *_):
        if self._applying:
            return
        self._applying = True
        try:
            real = self.origin.currentIndex() >= 2
            if real and self.media is not None and self.isVisible() and not self.isMinimized():
                self.beat.start(self.media, self.phone)
            elif self.beat._media is not None:
                self.beat.stop()
            self.beat.attack = tuple(x.value()/1000 for x in self.attacks)
            self.beat.release = tuple(x.value()/1000 for x in self.releases)
            self.beat.smoothing = self.smoothing.value()
            self.beat.fallback = self.decorative.isChecked() and self.origin.currentIndex() == 2
            self.beat.bass.enabled = self.bass_enabled.isChecked() and not self.reduce.isChecked() and not self.freeze.isChecked() and real
            if not self.beat.bass.enabled:
                self.beat.bass.clear()
                self.beat.hard.clear()
            self.beat.bass.maximum = self.intensity.value()
            self.beat.bass.sensitivity = self.sensitivity.value()
            state = self.beat.visual_state if real else ("music" if self.origin.currentIndex() == 1 else self.state.currentData())
            self.state.setEnabled(self.origin.currentIndex() == 0)
            self.auto.setEnabled(self.origin.currentIndex() == 0)
            args = (state, self.freeze.isChecked(), self.reduce.isChecked(), .25 if self.slow.isChecked() else 1.)
            self.mini.setFixedSize(int(self.size.currentText()), int(self.size.currentText()))
            for widget in (self.emblem, *self.previews):
                if widget._pulse is None:
                    widget.setPulsePreview(False)
                widget._pulse.comparison = widget is self.hero
                widget._pulse.use_hard = widget is not self.hero and self.variant.currentIndex() == 1
                widget._pulse.set_music_provider(self.beat_frame if real else None)
                widget.setPulsePreview(widget is not self.emblem or (self.enabled.isChecked() and self.isVisible()), *args)
            if real and self.isVisible() and not self.isMinimized():
                if not self.diagnostic_timer.isActive():
                    self.diagnostic_timer.start()
            else:
                self.diagnostic_timer.stop()
            self.sync_auto()
            self.refresh_status()
            self.refresh_diagnostics()
        finally:
            self._applying = False

    def beat_frame(self, seconds):
        return beat_music_frame(self.beat.visual(), seconds)

    def refresh_diagnostics(self):
        beat = self.beat
        visual = beat.visual()
        sample = beat.sample
        # Diagnostics can observe the producer while the emblem correctly stays idle/paused.
        if self.media is not None and self.origin.currentIndex() >= 2:
            sample = self.media.audio_recognizer.get_spectrum_sample() or sample
        age = beat.sample_age
        if sample is not None:
            age = max(0., beat.clock()-sample.timestamp)
        renderer = self.hero._pulse
        mode = visual.mode if self.origin.currentIndex() >= 2 else "SIMULADO / manual"
        self.diagnostics.setText(
            f"Fuente: {beat.source} · {beat.track.source_label or 'ninguna'}\n"
            f"Playback: {getattr(beat.track.playback_state, 'value', beat.track.playback_state)}\n"
            f"Conexión: {beat.connection}\nEstado verificable: {beat.authority}\n"
            f"Modo: {mode}\nFFT utilizable por Beat: {beat.fresh} · bandas: {len(sample.amplitudes) if sample else 0}\n"
            f"Productor: {sample.producer_hz if sample and age <= beat.stale_after else 0:.1f} muestras/s\n"
            f"Recepción Beat: {beat.reception_hz:.1f} muestras/s\nRMS FS: {sample.rms if sample else 0:.6f}\n"
            f"Edad: {f'{age:.3f} s' if age is not None else 'sin muestras'}\n"
            f"Graves/medios/agudos: {' / '.join(f'{x:.3f}' for x in visual.levels)}\n"
            f"Timer: {'activo' if renderer.timer.isActive() else 'detenido'} · {renderer.timer.interval()} ms\n"
            f"Pinturas/s: {renderer.measured_fps or 0:.1f}\n"
            f"FFT: {sample.fft_size if sample else 0} · Fs {sample.sample_rate if sample else 0} Hz\n"
            f"Bass Pulse: {beat.bass.enabled} · A ×{visual.scale:.4f}\n"
            f"B · flujo {beat.hard.flux:.3f} / umbral {beat.hard.threshold:.3f}\n"
            f"{beat.hits} golpes · pico ×{renderer.peak:.4f} · p95 {renderer.p95_ms:.1f} ms"
        )
        self.fft_meter.setLevels(sample.display_bands if sample else (0.,)*16)
        self.three_meter.setLevels(visual.levels)

    def refresh_status(self):
        renderer = self.hero._pulse
        animation = renderer.animation
        labels = {"idle": "Reposo", "music": "Música", "pause": "Pausa"}
        moving = animation.is_transitioning(renderer.elapsed) and not (renderer.frozen or renderer.reduced)
        name = labels[renderer.state]
        if moving:
            name = f"{labels[animation.previous_state]} → {name}"
        duration = animation.duration*1000
        fps = renderer.measured_fps
        frequency = f"{fps:.1f}" if fps is not None else "detenido / sin muestra"
        self.status.setText(f"Estado: {name}\n"
                            f"Transición: {duration:.0f} ms · a esta velocidad: {duration/renderer.rate:.0f} ms\n"
                            f"FPS de pintura (ventana ~1 s): {frequency}")

    def on_painted(self):
        now = time.perf_counter()
        if now-self._last_status >= .25 or not self.hero._pulse.timer.isActive():
            self._last_status = now
            self.refresh_status()

    def next_state(self):
        self.state.setCurrentIndex((self.state.currentIndex()+1) % self.state.count())

    def sync_auto(self, *_):
        if self.auto.isChecked() and self.origin.currentIndex() == 0 and self.isVisible() and not self.isMinimized():
            if not self.auto_timer.isActive():
                self.auto_timer.start()
        else:
            self.auto_timer.stop()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self.sync_auto()
            self.apply()

    def showEvent(self, event):
        super().showEvent(event)
        self.apply()
        self.sync_auto()

    def hideEvent(self, event):
        self.emblem.setPulsePreview(False)
        self.emblem._pulse.set_music_provider(None)
        self.auto_timer.stop()
        self.diagnostic_timer.stop()
        self.beat.stop()
        self.variant.blockSignals(True)
        self.variant.setCurrentIndex(0)
        self.variant.blockSignals(False)
        super().hideEvent(event)
