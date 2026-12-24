from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from tests.test_sakura_beat import FakeMedia, FakePhone, track
from src.models import MediaSourceType, PlaybackState
from src.spectrum import make_sample
from src.hard_pulse import REST
from src.ui.sakura_pulse import PulseTestPanel
from src.ui.widgets import SakuraEmblemWidget


class Integration(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.now = 10.
        self.media, self.phone = FakeMedia(), FakePhone()
        self.icon = SakuraEmblemWidget(size=24)
        self.panel = p = PulseTestPanel(self.icon, self.media, self.phone)
        self.addCleanup(p.close)
        self.beat = p.beat
        p.beat.clock = lambda: self.now
        p.beat._time = self.now
        p.show()
        p.origin.setCurrentIndex(3)
        p.reduce.setChecked(False)
        p.bass_enabled.setChecked(True)

    def feed(self, bass, rms=.06, device="pc"):
        self.now += .04
        values = (bass,)*16
        self.media.latest = make_sample(self.now, 48000, 1024, values, values, rms, device)
        self.media.spectrum_updated.emit(list(values), rms)

    def hit(self):
        self.feed(.10)
        self.feed(.28)
        self.now += .015
        self.assertAlmostEqual(self.beat.visual().impact.scale, 1.09)

    def test_shared_input(self):
        p = self.panel
        self.assertEqual(p.variant.currentIndex(), 0)
        with patch.object(self.beat.hard, "feed", wraps=self.beat.hard.feed) as feed:
            self.hit()
            self.assertFalse(self.beat.receive_sample(self.media.latest))
            for i in range(10):
                a = p.beat_frame(0.)
                p.variant.setCurrentIndex(i % 2)
                b = p.beat_frame(0.)
                self.assertEqual(a.bars, b.bars)
                self.assertEqual(a.impact, b.impact)
            self.assertEqual(feed.call_count, 2)
        self.assertEqual(self.beat.hits, 1)
        p.profile.setCurrentIndex(1)
        self.assertEqual(self.beat.visual().impact, REST)

    def test_pause_disconnect_reconnect(self):
        self.media.track = track(MediaSourceType.ADB)
        self.media.track_changed.emit(self.media.track)
        self.hit()
        self.phone.status_changed.emit("usb", "disconnected", "")
        self.assertIsNone(self.beat.hard.last)
        self.phone.status_changed.emit("usb", "connected", "")
        self.hit()
        self.media.track = replace(self.media.track, playback_state=PlaybackState.PAUSED)
        self.media.track_changed.emit(self.media.track)
        self.assertEqual(self.beat.visual().impact, REST)
        self.assertEqual(self.beat.visual_state, "pause")

    def test_no_fft_and_reset(self):
        self.assertEqual(self.beat.visual().impact, REST)
        self.hit()
        self.now += 1
        self.assertEqual(self.beat.visual().impact, REST)
        self.assertIsNone(self.beat.hard.last)
        self.hit()
        self.feed(.3, device="other")
        self.assertEqual(self.beat.visual().impact, REST)
        self.feed(.0, rms=0.)
        self.assertIsNone(self.beat.hard.last)

    def test_accessibility_and_close(self):
        for box in (self.panel.reduce, self.panel.freeze):
            self.hit()
            box.setChecked(True)
            self.assertEqual(self.beat.visual().impact, REST)
            box.setChecked(False)
        self.hit()
        self.panel.close()
        self.assertFalse(self.icon._pulse.enabled)
        self.assertIsNone(self.icon._pulse.animation.music_provider)
        self.assertIsNone(self.beat.hard.last)
