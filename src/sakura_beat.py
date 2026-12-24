"""Opt-in observer of existing media/FFT signals. Never starts capture or recognition."""
from collections import deque
from dataclasses import dataclass
import math
import time

from PySide6.QtCore import QObject, Signal, Slot

from src.hard_pulse import HardPulse, Impact, REST
from src.models import MediaSourceType, PlaybackState, TrackInfo
from src.spectrum import SpectrumSample, finite_unit


@dataclass(frozen=True)
class BeatVisual:
    levels: tuple[float, float, float]
    decorative: float
    scale: float
    mode: str
    impact: Impact = REST


class BassPulse:
    def __init__(self):
        self.enabled = False
        self.maximum = 1.04
        self.sensitivity = 1.
        self.reference = self.previous = 0.
        self.last_sample = None
        self.onset = None

    def feed(self, energy, now):
        dt = max(0., now-self.last_sample) if self.last_sample is not None else .04
        threshold = max(.12/self.sensitivity, self.reference*(1+.7/self.sensitivity))
        if (self.enabled and energy > threshold and energy-self.previous > .06/self.sensitivity
                and (self.onset is None or now-self.onset >= .25)):
            self.onset = now
        self.reference += (1-math.exp(-dt/.6))*(energy-self.reference)
        self.previous, self.last_sample = energy, now

    def scale(self, now):
        if not self.enabled or self.onset is None:
            return 1.
        age = max(0., now-self.onset)
        envelope = (1-math.exp(-age/.035))*math.exp(-max(0., age-.07)/.160)
        return 1.+min(1., envelope)*(min(1.08, max(1., self.maximum))-1.)

    def clear(self, keep_tail=False):
        self.reference = self.previous = 0.
        self.last_sample = None
        if not keep_tail:
            self.onset = None


class SakuraBeatController(QObject):
    state_changed = Signal(str)
    REFERENCE_AMPLITUDE = .08  # fixed linear FS reference, never per-frame max
    SILENCE_ENTER = .0015
    SILENCE_EXIT = .0025

    def __init__(self, parent=None, clock=time.perf_counter):
        super().__init__(parent)
        self.clock = clock
        self._media = self._phone = None
        self._connections = []
        self._spectrum_connected = False
        self.track = TrackInfo()
        self.visual_state = "idle"
        self.connection = "Sin transporte de teléfono"
        self._route_was_connected = self._route_lost = False
        self._transport_connected = False
        self.source = "none"
        self.authority = False
        self.sample = None
        self.received = deque(maxlen=64)
        self.period = .04
        self.accept_after = self.clock()
        self._time = self.clock()
        self._targets = (0.,)*3
        self.levels = (0.,)*3
        self.decorative_weight = 0.
        self.silent = True
        self.fallback = False
        self.attack = (.025, .040, .020)
        self.release = (.150, .180, .120)
        self.smoothing = 1.
        self.bass = BassPulse()
        self.hard = HardPulse()
        self.hits = 0

    @property
    def stale_after(self):
        return max(.5, min(2., self.period*6))

    @property
    def sample_age(self):
        return None if self.sample is None else max(0., self.clock()-self.sample.timestamp)

    @property
    def reception_hz(self):
        if len(self.received) < 2 or self.sample_age is None or self.sample_age > self.stale_after:
            return 0.
        span = self.received[-1]-self.received[0]
        return (len(self.received)-1)/span if span > 0 else 0.

    @property
    def fresh(self):
        age = self.sample_age
        return self.visual_state == "music" and self.authority and self.fft_route_available and not self._route_lost and age is not None and age <= self.stale_after

    @property
    def fft_route_available(self):
        return self.source != "adb" or self._phone is None or self._transport_connected

    def start(self, media, phone=None):
        if self._media is media and self._phone is phone:
            return
        self.stop()
        self._media, self._phone = media, phone
        self.connection = "Observador multimedia · sin transporte de teléfono"
        acquire = getattr(media.audio_recognizer, "acquire_spectrum_metadata", None)
        if acquire is not None:
            acquire(self)
        self.accept_after = self.clock()
        for name in ("track_changed", "position_updated"):
            signal = getattr(media, name, None)
            if signal is not None:
                signal.connect(self.on_media_track)
                self._connections.append((signal, self.on_media_track))
        if phone is not None:
            phone.status_changed.connect(self.on_media_connection)
            self._connections.append((phone.status_changed, self.on_media_connection))
            self.on_connection(phone.mode, phone.state, phone.status_label)
        self.on_track(media.get_active_track())

    def stop(self):
        self._subscribe_spectrum(False)
        if self._media is not None:
            release = getattr(self._media.audio_recognizer, "release_spectrum_metadata", None)
            if release is not None:
                release(self)
        for signal, slot in self._connections:
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        self._connections.clear()
        self._media = self._phone = None
        self.sample = None
        self.received.clear()
        self._targets = (0.,)*3
        self.bass.clear()
        self.hard.clear()
        self.track = TrackInfo()
        self.source = "none"
        self.authority = False
        self.visual_state = "idle"
        self._route_was_connected = self._route_lost = False
        self._transport_connected = False
        self.accept_after = self.clock()
        self.connection = "Observador desconectado"

    @Slot(object)
    def on_media_track(self, _track):
        if self._media is not None:
            # Disconnected or queued old events must not overwrite the current source.
            self.on_track(self._media.get_active_track())

    @Slot(str, str, str)
    def on_media_connection(self, mode, state, label):
        if self._phone is not None:
            self.on_connection(mode, state, label)

    def _subscribe_spectrum(self, enabled):
        enabled = bool(enabled and self._media is not None)
        if enabled == self._spectrum_connected:
            return
        signal = self._media.spectrum_updated
        if enabled:
            signal.connect(self.on_spectrum)
        else:
            try:
                signal.disconnect(self.on_spectrum)
            except (RuntimeError, TypeError):
                pass
        self._spectrum_connected = enabled

    @Slot(str, str, str)
    def on_connection(self, mode, state, label):
        self.connection = f"{mode} · {state} · {label}"
        connected = state == "connected"
        self._transport_connected = connected
        if self.source == "adb" and self._route_was_connected and not connected:
            self._route_lost = True
            self._invalidate()
        if connected:
            self._route_lost = False
        self._route_was_connected = connected
        self._resolve_state()

    def _invalidate(self):
        self._advance(self.clock())
        self.sample = None
        self.received.clear()
        self.accept_after = self.clock()
        self._targets = (0.,)*3
        self.silent = True
        self.hard.clear()
        self.bass.clear(keep_tail=True)

    @Slot(object)
    def on_track(self, track):
        source = getattr(track.source, "value", str(track.source))
        changed = (source, track.source_label, track.identity_key()) != (self.source, self.track.source_label, self.track.identity_key())
        if changed:
            self._invalidate()
            if source != self.source:
                self._route_lost = False
        # Copy: MediaController can mutate position/state on its own snapshot.
        from dataclasses import replace
        self.track = replace(track)
        self.source = source
        self.authority = source in ("adb", "smtc") and track.track_key != "__listening__"
        self._resolve_state()

    def _resolve_state(self):
        state = "idle"
        if self.authority and not self._route_lost:
            if self.track.playback_state == PlaybackState.PLAYING:
                state = "music"
            elif self.track.playback_state == PlaybackState.PAUSED:
                state = "pause"
        self._subscribe_spectrum(state == "music" and self.fft_route_available)
        if state != self.visual_state:
            self._advance(self.clock())
            self.visual_state = state
            if state != "music":
                self._targets = (0.,)*3
                self.hard.clear()
                self.bass.clear(keep_tail=True)
            else:
                self._invalidate()  # Residual pre-resume samples cannot animate a new playback.
            self.state_changed.emit(state)

    @Slot(list, float)
    def on_spectrum(self, _bands, _rms):
        if self._media is not None:
            sample = self._media.audio_recognizer.get_spectrum_sample()
            if sample is not None:
                self.receive_sample(sample)

    def receive_sample(self, sample: SpectrumSample):
        now = self.clock()
        if now-sample.timestamp > self.stale_after:
            self.hard.clear()
        if (self.visual_state != "music" or not self.authority or self._route_lost or not self.fft_route_available
                or len(sample.amplitudes) != 16 or len(sample.edges) != 17
                or not math.isfinite(sample.timestamp) or sample.timestamp < self.accept_after
                or sample.timestamp > now+.01 or now-sample.timestamp > self.stale_after
                or (self.sample is not None and sample.timestamp <= self.sample.timestamp)):
            return False
        self._advance(now)
        if self.sample is not None:
            delta = sample.timestamp-self.sample.timestamp
            if 0 < delta < .5:
                self.period += .1*(delta-self.period)
            if sample.device != self.sample.device:
                self._targets = (0.,)*3
                self.bass.clear()
                self.hard.clear()
        self.sample = sample
        self.received.append(sample.timestamp)
        rms = finite_unit(sample.rms)
        if self.silent:
            self.silent = rms < self.SILENCE_EXIT
        else:
            self.silent = rms <= self.SILENCE_ENTER
        if self.silent or not self.bass.enabled:
            self.hard.clear()
        elif self.hard.feed(sample.three[0], sample.timestamp):
            self.hits += 1
        self._targets = tuple(finite_unit(x/self.REFERENCE_AMPLITUDE) for x in sample.three) if not self.silent else (0.,)*3
        self.bass.feed(self._targets[0]**2, sample.timestamp)
        return True

    def _advance(self, now):
        dt = max(0., now-self._time)
        if dt <= 0:
            return
        deadline = self.sample.timestamp+self.stale_after if self.sample is not None else self._time
        active = self.visual_state == "music" and self.authority and not self._route_lost
        # Split exactly at expiry: results do not depend on render frame spacing.
        fresh_dt = max(0., min(now, deadline)-self._time) if active else 0.
        if now > deadline:
            self.hard.clear()
        stale_dt = dt-fresh_dt
        values = list(self.levels)
        for i in range(3):
            target = self._targets[i] if active else 0.
            tau = self.attack[i] if target > values[i] else self.release[i]
            values[i] += -math.expm1(-fresh_dt/(tau*self.smoothing))*(target-values[i])
            values[i] *= math.exp(-stale_dt/(self.release[i]*self.smoothing))
        self.levels = tuple(finite_unit(x) for x in values)
        fallback_target = 1. if active and now > deadline and self.fallback else 0.
        self.decorative_weight *= math.exp(-fresh_dt/.2)
        self.decorative_weight += -math.expm1(-stale_dt/.2)*(fallback_target-self.decorative_weight)
        self._time = now

    def visual(self):
        now = self.clock()
        self._advance(now)
        if self.visual_state != "music":
            mode = self.visual_state
        elif not self.fresh:
            mode = "simulado · sin FFT" if self.fallback else "sin datos FFT · mínimo"
        elif self.silent:
            mode = "real · silencio"
        else:
            mode = "real · mezcla WASAPI"
        if self.visual_state == "music" and self.fresh and self.decorative_weight > .001:
            mode += " · mezcla transitoria simulada"
        # Silence/staleness stop new onsets; an existing pulse still releases smoothly.
        return BeatVisual(self.levels, self.decorative_weight, self.bass.scale(now), mode,
                          self.hard.frame(now) if self.bass.enabled and self.fresh else REST)
