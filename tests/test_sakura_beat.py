"""Numeric spectra only: no audio generation, playback, capture or network."""
from dataclasses import replace
import math
import unittest

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from src.models import MediaSourceType, PlaybackState, TrackInfo
from src.sakura_beat import BassPulse, BeatVisual, SakuraBeatController
from src.spectrum import aggregate_three, make_sample, spectrum_edges
from src.ui.sakura_pulse import FLOWER_PATH, PulseTestPanel, beat_music_frame
from src.ui.widgets import SakuraEmblemWidget


def track(source=MediaSourceType.SMTC, state=PlaybackState.PLAYING, key="song"):
    return TrackInfo(title=key, track_key=key, source=source, playback_state=state)


class FakeMedia(QObject):
    track_changed = Signal(object)
    position_updated = Signal(object)
    spectrum_updated = Signal(list, float)

    def __init__(self):
        super().__init__()
        self.track = track()
        self.latest = None
        self.audio_recognizer = self

    def get_active_track(self):
        return replace(self.track)

    def get_spectrum_sample(self):
        return self.latest


class FakePhone(QObject):
    status_changed = Signal(str, str, str)
    mode, state, status_label = "usb", "connected", "Conectado"


class BeatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.now = [100.]
        self.beat = SakuraBeatController(clock=lambda: self.now[0])
        self.beat.on_track(track())

    def sample(self, amplitudes=None, rms=.03, age=0., device="test"):
        values = (.05,)*16 if amplitudes is None else tuple(amplitudes)
        return make_sample(self.now[0]-age, 48000, 1024, values, values, rms, device)

    def advance(self, dt):
        self.now[0] += dt
        return self.beat.visual()

    def test_frequency_mapping_and_invalid_values(self):
        edges = spectrum_edges(48000)
        self.assertAlmostEqual(edges[0], 45.)
        self.assertAlmostEqual(edges[-1], 11000.)
        for band, (low, high) in enumerate(((45, 250), (250, 4000), (4000, 11001))):
            values = [0.08 if low <= math.sqrt(a*b) < high else 0.
                      for a, b in zip(edges, edges[1:])]
            reduced = aggregate_three(values, edges)
            self.assertEqual(max(range(3), key=lambda i: reduced[i]), band)
        for values in ([], [0.]*16, [1.]*16, [-1., 9., float('nan'), float('inf')]*4):
            result = aggregate_three(values, spectrum_edges(48000, len(values)))
            self.assertTrue(all(math.isfinite(x) and 0 <= x <= 1 for x in result))
        self.assertEqual(aggregate_three([1.], (0., 0.)), (0.,)*3)

    def test_empty_zero_and_corrupt_spectra(self):
        self.assertFalse(self.beat.receive_sample(self.sample([])))
        self.assertIsNone(self.beat.sample)
        self.assertTrue(self.beat.receive_sample(self.sample([0.]*16, 0)))
        self.assertEqual(self.advance(.2).levels, (0.,)*3)
        self.now[0] += .01
        bad = self.sample([-1., 2., float('nan'), float('inf')]*4, float('nan'))
        self.assertTrue(self.beat.receive_sample(bad))
        self.assertEqual(self.advance(.2).levels, (0.,)*3)
        self.now[0] += .01
        self.assertFalse(self.beat.receive_sample(replace(bad, timestamp=float('nan'))))
        self.assertFalse(self.beat.receive_sample(replace(bad, timestamp=self.now[0]+2)))

    def test_silence_hysteresis_does_not_pause(self):
        self.beat.receive_sample(self.sample())
        active = self.advance(.2).levels
        self.assertGreater(max(active), .1)
        self.beat.receive_sample(self.sample(rms=.0020))
        self.assertFalse(self.beat.silent)
        self.now[0] += .04
        self.beat.receive_sample(self.sample(rms=0.))
        self.assertTrue(self.beat.silent)
        self.assertEqual(self.beat.visual_state, "music")
        silent = self.advance(.2)
        self.assertTrue(all(b < a for a,b in zip(active,silent.levels)))
        self.assertEqual(silent.mode, "real · silencio")
        self.now[0] += .04
        self.beat.receive_sample(self.sample(rms=.0020))
        self.assertTrue(self.beat.silent)
        self.now[0] += .04
        self.beat.receive_sample(self.sample(rms=.0030))
        self.assertFalse(self.beat.silent)

    def test_stale_data_fallback_and_recovery(self):
        self.beat.fallback = True
        self.beat.receive_sample(self.sample())
        self.advance(.2)
        stale = self.advance(2.)
        self.assertIn("simulado", stale.mode)
        self.assertTrue(all(x < .001 for x in stale.levels))
        self.assertGreater(stale.decorative, .99)
        before = stale.levels
        self.beat.receive_sample(self.sample())
        self.assertEqual(self.beat.visual().levels, before)
        recovered = self.advance(.1)
        self.assertGreater(max(recovered.levels), .1)
        self.assertLess(recovered.decorative, stale.decorative)
        self.assertFalse(self.beat.receive_sample(self.sample(age=2.)))

    def test_pause_stop_source_change_and_residual(self):
        self.beat.receive_sample(self.sample())
        self.advance(.2)
        old_sample = self.sample()
        self.now[0] += .01
        prior = self.beat.visual().levels
        self.beat.on_track(track(key="next"))
        self.assertEqual(self.beat.visual().levels, prior)
        self.assertFalse(self.beat.receive_sample(old_sample))
        self.beat.on_track(track(state=PlaybackState.PAUSED))
        self.assertEqual(self.beat.visual_state, "pause")
        self.assertFalse(self.beat.receive_sample(self.sample()))
        self.assertFalse(self.beat.fresh)
        self.beat.on_track(track(state=PlaybackState.IDLE))
        self.assertEqual(self.beat.visual_state, "idle")
        self.beat.on_track(TrackInfo())
        self.assertEqual(self.beat.source, "none")
        self.assertFalse(self.beat.receive_sample(self.sample()))

    def test_rms_and_bt_placeholder_cannot_start_playback(self):
        self.beat.on_track(TrackInfo())
        self.assertFalse(self.beat.receive_sample(self.sample(rms=1.)))
        self.assertEqual(self.beat.visual_state, "idle")
        self.beat.on_track(track(MediaSourceType.BT_AUDIO, key="__listening__"))
        self.assertEqual(self.beat.visual_state, "idle")
        self.beat.on_track(track(MediaSourceType.BT_AUDIO, key="recognized-but-amplitude-state"))
        self.assertEqual(self.beat.visual_state, "idle")

    def test_time_independent_smoothing_and_bass(self):
        def run(step):
            now = [10.]
            beat = SakuraBeatController(clock=lambda: now[0])
            beat.on_track(track())
            beat.receive_sample(make_sample(10., 48000, 1024, [.04]*16, [.5]*16, .02, "x"))
            for i in range(1, round(.4/step)+1):
                now[0] = 10.+i*step
                beat.visual()
            return beat.levels
        for a,b in zip(run(.01), run(.1)):
            self.assertAlmostEqual(a,b,places=12)
        for enabled in (False, True):
            pulse = BassPulse()
            pulse.enabled = enabled
            pulse.maximum = 1.08
            pulse.feed(1., 10.)
            peak = pulse.scale(10.07)
            self.assertTrue(1 <= peak <= 1.08)
            self.assertEqual(peak > 1, enabled)
            onset = pulse.onset
            for i in range(1, 101):
                pulse.feed(1.,10.+i*.04)
            self.assertEqual(pulse.onset, onset)  # Sustained bass is not a series of beats.
            self.assertAlmostEqual(pulse.scale(14.), 1., places=8)
            pulse.enabled = False
            self.assertEqual(pulse.scale(10.07),1.)

    def test_geometry_and_max_bass_scale(self):
        frame = beat_music_frame(BeatVisual((1.,1.,1.),0.,1.08,"real"),0.)
        self.assertEqual(frame.scale, 1.08)
        for i,(x,y,w,h,alpha) in enumerate(frame.bars):
            self.assertEqual(x,(420,569,717)[i])
            self.assertEqual(w,113)
            self.assertEqual(y+h,837)
        bounds = FLOWER_PATH.boundingRect()
        for value in (bounds.left(), bounds.right(), bounds.top(), bounds.bottom()):
            self.assertTrue(0 < 627+(value-627)*1.08 < 1254)

    def test_connections_disconnect_and_panel_reopen(self):
        class CountingBeat(SakuraBeatController):
            calls = 0
            def on_spectrum(self,*args):
                self.calls += 1
                super().on_spectrum(*args)
        media = FakeMedia()
        observer = CountingBeat(clock=lambda:self.now[0])
        for _ in range(20):
            observer.start(media)
        media.latest = self.sample()
        media.spectrum_updated.emit([0.]*16,.03)
        self.assertEqual(observer.calls,1)
        observer.stop()
        media.spectrum_updated.emit([0.]*16,.03)
        self.assertEqual(observer.calls,1)
        emblem = SakuraEmblemWidget(size=24)
        panel = PulseTestPanel(emblem,media)
        panel.show()
        panel.origin.setCurrentIndex(3)
        self.assertTrue(panel.beat._spectrum_connected)
        panel.close()
        self.assertFalse(panel.beat._spectrum_connected)
        self.assertFalse(panel.diagnostic_timer.isActive())
        panel.show()
        self.assertTrue(panel.beat._spectrum_connected)
        panel.bass_enabled.setChecked(True)
        panel.reduce.setChecked(True)
        self.assertFalse(panel.beat.bass.enabled)
        self.assertFalse(panel.hero._pulse.timer.isActive())
        panel.close()

    def test_disconnected_phone_stops_visual_updates(self):
        media, phone = FakeMedia(),FakePhone()
        media.track = track(MediaSourceType.ADB)
        self.beat.start(media,phone)
        self.assertEqual(self.beat.visual_state,"music")
        phone.status_changed.emit("usb","disconnected","Desconectado")
        self.assertEqual(self.beat.visual_state,"idle")
        self.assertFalse(self.beat._spectrum_connected)
        media.track_changed.emit(media.track)
        self.assertEqual(self.beat.visual_state,"idle")
        phone.status_changed.emit("usb","connected","Conectado")
        self.assertEqual(self.beat.visual_state,"music")
        self.beat.stop()

    def test_adaptive_timer_preserves_phase(self):
        widget = SakuraEmblemWidget(size=32)
        widget.show()
        widget.setPulsePreview(True)
        renderer = widget._pulse
        self.assertEqual(renderer.timer.interval(),50)
        renderer.clock = lambda:self.now[0]
        renderer._wall = self.now[0]
        widget.setPulsePreview(True,"music")
        self.assertEqual(renderer.timer.interval(),16)
        self.now[0] += .3
        renderer.tick()
        widget.setPulsePreview(True,"idle")
        self.assertEqual(renderer.timer.interval(),16)
        self.now[0] += .41
        renderer.tick()
        self.assertEqual(renderer.timer.interval(),50)
        phase = renderer.elapsed
        renderer.sync_visibility()
        self.assertEqual(renderer.elapsed,phase)
        widget.setPulsePreview(True,"pause")
        self.now[0] += .31
        renderer.tick()
        self.assertFalse(renderer.timer.isActive())
        widget.close()

    def test_producer_keeps_one_fft_and_linear_reference(self):
        # A numeric FFT response, not generated or played audio.
        from unittest.mock import patch
        import numpy as np
        from src.sources.audio_recognizer import AudioLoopbackRecognizer
        with patch("src.sources.audio_recognizer.np.fft.rfft", return_value=np.ones(513)) as fft:
            compressed, amplitudes = AudioLoopbackRecognizer._analyze_spectrum(np.zeros(1024),48000)
            fft.assert_called_once()
        self.assertEqual(len(amplitudes),16)
        for value in amplitudes:
            self.assertAlmostEqual(value,2./np.hanning(1024).sum())
        for value in compressed:
            self.assertAlmostEqual(value,math.log1p(2.1)/3.3)

    def test_capture_capability_does_not_require_shazam(self):
        from unittest.mock import patch
        from src.sources.audio_recognizer import AudioLoopbackRecognizer
        with patch("src.sources.audio_recognizer._PYAUDIO_AVAILABLE",True), \
             patch("src.sources.audio_recognizer._SHAZAM_AVAILABLE",False), \
             patch("src.sources.audio_recognizer.threading.Thread") as thread:
            producer = AudioLoopbackRecognizer()
            producer.set_recognition_enabled(False)
            producer.start()
            thread.return_value.start.assert_called_once()
            self.assertTrue(producer._running)
            self.assertEqual(producer._ring_frames,0)
            producer.stop()

    def test_adb_without_audio_transport_does_not_use_pc_spectrum(self):
        media, phone = FakeMedia(), FakePhone()
        media.track = track(MediaSourceType.ADB)
        phone.state = "off"
        self.beat.start(media,phone)
        self.assertEqual(self.beat.visual_state,"music")
        self.assertFalse(self.beat._spectrum_connected)
        self.assertFalse(self.beat.receive_sample(self.sample()))
        self.beat.stop()

    def test_legacy_levels_do_not_bypass_adaptive_painting(self):
        from unittest.mock import Mock
        widget = SakuraEmblemWidget(size=24)
        widget.setPulsePreview(True)
        widget.update = Mock()
        widget.setLevels([.5,.7,.9],True)
        widget.update.assert_not_called()
        widget.setPulsePreview(False)
        widget.update.reset_mock()
        widget.setLevels([.5,.7,.9],True)
        widget.update.assert_called_once()

    def test_worker_signal_is_consumed_on_ui_thread(self):
        import threading
        media = FakeMedia()
        self.beat.start(media)
        media.latest = self.sample()
        calls=[]
        def snapshot():
            calls.append(threading.get_ident())
            return media.latest
        media.get_spectrum_sample = snapshot
        worker=threading.Thread(target=lambda:media.spectrum_updated.emit([0.]*16,.03))
        worker.start()
        worker.join(timeout=1.)
        self.app.processEvents()
        self.assertEqual(calls,[threading.get_ident()])
        self.beat.stop()

    def test_numeric_metadata_is_opt_in_and_reference_counted(self):
        from src.sources.audio_recognizer import AudioLoopbackRecognizer
        class Owner:
            pass
        producer=AudioLoopbackRecognizer()
        producer.set_recognition_enabled(False)
        first,second=Owner(),Owner()
        self.assertFalse(producer._spectrum_metadata_owners)
        producer.acquire_spectrum_metadata(first)
        producer.acquire_spectrum_metadata(second)
        producer._spectrum_sample=self.sample()
        producer.release_spectrum_metadata(first)
        self.assertIsNotNone(producer.get_spectrum_sample())
        producer.release_spectrum_metadata(second)
        self.assertIsNone(producer.get_spectrum_sample())
        self.assertFalse(producer._running)
        self.assertFalse(producer._recog_enabled)

    def test_bass_tail_is_continuous_across_track_and_pause(self):
        self.beat.bass.enabled=True
        self.beat.bass.maximum=1.08
        self.beat.receive_sample(self.sample([.08]*16))
        before=self.advance(.07).scale
        self.assertGreater(before,1.)
        self.beat.on_track(track(key="next"))
        self.assertEqual(self.beat.visual().scale,before)
        self.beat.on_track(track(state=PlaybackState.PAUSED,key="next"))
        self.assertEqual(self.beat.visual().scale,before)
        self.assertLess(self.advance(.5).scale,before)


if __name__ == "__main__":
    unittest.main()
