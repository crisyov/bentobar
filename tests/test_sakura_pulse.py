"""Deterministic SVG fidelity, lifecycle and opt-in integration checks."""
import math
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

from src.ui.sakura_pulse import (
    FLOWER_D, PulseTestPanel, PulseAnimation, PulseRenderer, pulse_frame, state_frame,
)
from src.ui.widgets import SakuraEmblemWidget


class PulseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_reference_geometry_and_math(self):
        svg = ET.parse(Path(__file__).resolve().parents[1] / "SakuraPulse/Sakura.svg")
        ns = {"s": "http://www.w3.org/2000/svg"}
        self.assertEqual(svg.find(".//s:path", ns).attrib["d"], FLOWER_D)
        self.assertAlmostEqual(pulse_frame("idle", 1)[0], 1.018)
        self.assertAlmostEqual(pulse_frame("idle", 3)[0], .982)
        for t in (0, .25, 1, 4):
            scale, bars = pulse_frame("music", t)
            self.assertEqual(scale, 1)
            for i, (x, y, w, h) in enumerate(bars):
                self.assertAlmostEqual(y+h, 837)
                self.assertAlmostEqual(h, (235, 403, 293)[i] +
                                       115*math.sin((6+2*i)*t)*math.cos(3*t+i))
        self.assertEqual(pulse_frame("pause", 100)[1],
                         ((476, 460, 113, 340), (665, 460, 113, 340)))

    def test_svg_raster_comparison(self):
        # Same logical size and DPR for SVG reference and native drawing.
        source = (Path(__file__).resolve().parents[1] / "SakuraPulse/Sakura.svg").read_text()
        for state in ("idle", "music", "pause"):
            root = ET.fromstring(source)
            ns = {"s": "http://www.w3.org/2000/svg"}
            if state == "pause":
                root.find(".//s:path", ns).set("fill", "#D2A4D7")
                rects = root.findall(".//s:rect", ns)
                rects[1].set("height", "0")
                for rect, x in ((rects[0], 476), (rects[2], 665)):
                    rect.attrib.update(x=str(x), y="460", height="340")
            renderer = QSvgRenderer(ET.tostring(root))
            for size in (16, 20, 24, 32, 40):
                widget = SakuraEmblemWidget(size=size)
                widget.setPulsePreview(True, state, True)
                native = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
                native.fill(Qt.GlobalColor.transparent)
                painter = QPainter(native)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                widget._pulse.paint(painter, size, size)
                painter.end()
                reference = QImage(native.size(), native.format())
                reference.fill(Qt.GlobalColor.transparent)
                painter = QPainter(reference)
                renderer.render(painter, QRectF(0, 0, size, size))
                painter.end()
                errors = [abs(native.pixelColor(x,y).getRgb()[c] -
                              reference.pixelColor(x,y).getRgb()[c])
                          for y in range(size) for x in range(size) for c in range(4)]
                self.assertLess(sum(errors)/len(errors), 2.0, (state, size))

    def test_twenty_cycles_lifecycle_and_restore(self):
        emblem = SakuraEmblemWidget(size=24)
        emblem.show()
        self.assertIsNone(emblem._pulse)
        panel = PulseTestPanel(emblem)
        panel.reduce.setChecked(False)
        panel.show()
        self.app.processEvents()
        geometry = emblem.geometry()
        timer = emblem._pulse.timer
        now = [0.]
        for widget in (emblem, *panel.previews):
            renderer = widget._pulse
            renderer.clock = lambda: now[0]
            renderer._wall = 0.
        for _ in range(20):
            for index in (1, 2, 0):
                panel.state.setCurrentIndex(index)
                self.app.processEvents()
                self.assertTrue(timer.isActive(), "Pause must finish its transition first")
                now[0] += .5
                for widget in (emblem, *panel.previews):
                    widget._pulse.tick()
                self.assertEqual(timer.isActive(), index != 2)
                self.assertEqual(emblem.geometry(), geometry)
                self.assertIs(emblem._pulse.timer, timer)
        self.assertEqual(len(emblem._pulse.findChildren(QTimer)), 1)
        panel.freeze.setChecked(True)
        self.assertFalse(timer.isActive())
        panel.freeze.setChecked(False)
        panel.reduce.setChecked(True)
        self.assertFalse(timer.isActive())
        panel.reduce.setChecked(False)
        emblem.hide()
        self.assertFalse(timer.isActive())
        emblem.show()
        self.assertTrue(timer.isActive())
        panel.enabled.setChecked(False)
        self.assertFalse(emblem._pulse.enabled)
        panel.enabled.setChecked(True)
        panel.close()
        self.app.processEvents()
        self.assertFalse(emblem._pulse.enabled)
        for widget in panel.previews:
            self.assertFalse(widget._pulse.timer.isActive())
        emblem.close()

    def test_timing_easing_and_monotonic_pause(self):
        engine = PulseAnimation("music")
        engine.transition_to("pause", 1.)
        self.assertEqual(engine.duration, .300)
        first = engine.frame(1.)
        middle = engine.frame(1.15)
        self.assertGreater(middle.lavender, .5)  # Actual Bezier, not a linear blend.
        previous = first
        for step in range(1, 31):
            current = engine.frame(1.+step/100)
            self.assertLessEqual(current.bars[1][3], previous.bars[1][3]+1e-8)
            self.assertLessEqual(current.bars[1][4], previous.bars[1][4]+1e-8)
            self.assertGreaterEqual(current.lavender, previous.lavender-1e-8)
            previous = current
        self.assertEqual(engine.frame(1.3), state_frame("pause", .3))
        self.assertFalse(engine.is_transitioning(1.3))
        engine.transition_to("music", 2.)
        self.assertEqual(engine.duration, .250)
        self.assertEqual(engine.frame(2.), state_frame("pause", 0))
        self.assertEqual(engine.frame(2.25), state_frame("music", .25))
        # No jump at the handoff back to the moving equalizer.
        near_end, after = engine.frame(2.25-1e-6), engine.frame(2.25+1e-6)
        self.assertLess(max(abs(a-b) for a,b in zip(near_end.values(), after.values())), .01)
        engine.transition_to("idle", 3.)
        self.assertEqual(engine.duration, .400)
        self.assertEqual(engine.frame(3.4), state_frame("idle", .4))

    def test_rapid_interruptions_are_continuous_and_bounded(self):
        engine = PulseAnimation()
        now = 1.
        for _ in range(20):
            for state in ("music", "pause", "idle"):
                before = engine.frame(now)
                engine.transition_to(state, now)
                self.assertEqual(engine.frame(now), before)
                for offset in (.001, .01, .02):
                    frame = engine.frame(now+offset)
                    self.assertTrue(all(math.isfinite(x) for x in frame.values()))
                    self.assertTrue(.982 <= frame.scale <= 1.018)
                    for x, y, w, h, alpha in frame.bars:
                        self.assertEqual(w, 113)
                        self.assertTrue(0 <= alpha <= 1)
                        self.assertTrue(0 <= h < 1254)
                        self.assertTrue(0 < x < 1254-w)
                        self.assertTrue(0 < y <= 1254-h)
                now += .025

    def test_clock_speed_visibility_and_static_modes(self):
        now = [0.]
        widget = SakuraEmblemWidget(size=32)
        widget._pulse = renderer = PulseRenderer(widget, clock=lambda: now[0])
        widget.show()
        renderer.configure(True, "music", False, False)
        now[0] = 1.
        before = renderer.current_frame()
        renderer.configure(True, "music", False, False, .25)
        self.assertEqual(renderer.current_frame(), before)
        now[0] = 2.
        renderer.current_frame()
        self.assertAlmostEqual(renderer.elapsed, 1.25)
        renderer.configure(True, "pause", False, False, .25)
        now[0] = 3.199
        renderer.tick()
        self.assertTrue(renderer.timer.isActive())
        now[0] = 3.201
        renderer.tick()
        self.assertFalse(renderer.timer.isActive())
        renderer.configure(True, "music", False, False)
        now[0] += .1
        before = renderer.current_frame()
        widget.hide()
        now[0] += 60
        self.assertEqual(renderer.current_frame(), before)
        widget.show()
        self.assertEqual(renderer.current_frame(), before)
        widget.showMinimized()
        self.app.processEvents()
        self.assertFalse(renderer.timer.isActive())
        before = renderer.current_frame()
        now[0] += 60
        widget.showNormal()
        self.app.processEvents()
        self.assertEqual(renderer.current_frame(), before)
        self.assertTrue(renderer.timer.isActive())
        renderer.configure(True, "idle", False, True)
        self.assertFalse(renderer.timer.isActive())
        self.assertEqual(renderer.current_frame(), state_frame("idle", 0))
        renderer.configure(True, "music", True, False)
        self.assertFalse(renderer.timer.isActive())
        self.assertEqual(renderer.current_frame(), state_frame("music", 0))
        widget.close()

    def test_panel_controls_do_not_restart_and_auto_stops_hidden(self):
        emblem = SakuraEmblemWidget(size=24)
        panel = PulseTestPanel(emblem)
        panel.reduce.setChecked(False)
        panel.show()
        self.app.processEvents()
        engine = panel.hero._pulse.animation
        panel.state.setCurrentIndex(1)
        started = engine.since
        for size in ("16", "20", "24", "32", "40"):
            panel.size.setCurrentText(size)
            self.assertEqual(engine.since, started)
            self.assertEqual(panel.mini.width(), int(size))
        panel.slow.setChecked(True)
        self.assertEqual(engine.since, started)
        self.assertEqual(panel.hero._pulse.rate, .25)
        panel.auto.setChecked(True)
        self.assertTrue(panel.auto_timer.isActive())
        self.assertEqual(panel.auto_timer.interval(), 3000)
        panel.next_state()
        self.assertEqual(panel.state.currentData(), "pause")
        panel.hide()
        self.assertFalse(panel.auto_timer.isActive())
        panel.show()
        self.assertTrue(panel.auto_timer.isActive())
        panel.close()
        self.assertFalse(panel.auto_timer.isActive())


if __name__ == "__main__":
    unittest.main()
