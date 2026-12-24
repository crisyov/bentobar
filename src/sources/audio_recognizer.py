"""WASAPI loopback audio capture + ShazamIO track & offset recognition."""

from __future__ import annotations

import asyncio
from collections import deque
import io
import threading
import time
from typing import Callable, Optional
import wave
import weakref

import numpy as np

from src.models import MediaSourceType, PlaybackState, TrackInfo
from src.spectrum import SpectrumSample, make_sample, spectrum_edges

try:
    import pyaudiowpatch as pyaudio

    _PYAUDIO_AVAILABLE = True
except Exception:
    _PYAUDIO_AVAILABLE = False

try:
    from shazamio import Shazam, Serialize

    _SHAZAM_AVAILABLE = True
except Exception:
    _SHAZAM_AVAILABLE = False


class AudioLoopbackRecognizer:
    """Captures Windows speaker loopback audio and identifies tracks via ShazamIO."""

    ACTIVE_RMS_THRESHOLD = 0.0022
    SILENCE_PAUSE_SEC = 1.2
    CLIP_SECONDS = 5.0
    MIN_MANUAL_SECONDS = 2.5
    AUTO_PERIODIC_RECHECK_SEC = 26.0
    MIN_AUTO_INTERVAL_SEC = 8.0
    NO_MATCH_COOLDOWN_SEC = 14.0

    def __init__(
        self,
        on_track_detected: Optional[Callable[[TrackInfo], None]] = None,
        on_spectrum: Optional[Callable[[list[float], float], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.on_track_detected = on_track_detected
        self.on_spectrum = on_spectrum
        self.on_status = on_status

        self._running = False
        self._enabled = True
        self._recog_enabled = _SHAZAM_AVAILABLE
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        self._ring: deque[np.ndarray] = deque()
        self._ring_frames = 0
        self._max_ring_frames = 48000 * 7
        self._sample_rate = 48000
        self._channels = 2

        self._rms = 0.0
        self._bands = [0.0] * 16
        self._last_active_mono = 0.0
        self._active_streak_start = 0.0
        self._was_silent = True
        self._manual_event = threading.Event()

        # Current identified track state
        self._current_track: Optional[TrackInfo] = None
        self._track_start_mono: float = 0.0
        self._paused_at_mono: Optional[float] = None
        self._total_paused_sec: float = 0.0
        self._last_recog_attempt_mono: float = 0.0
        self._last_recog_success_mono: float = 0.0
        self._last_no_match_mono: float = 0.0
        self._recognizing = False
        self._need_fresh_recog = True
        self._device_name = ""
        self._spectrum_sample: Optional[SpectrumSample] = None
        self._spectrum_times = deque(maxlen=64)
        self._spectrum_metadata_owners = weakref.WeakSet()

    @property
    def available(self) -> bool:
        return _PYAUDIO_AVAILABLE and _SHAZAM_AVAILABLE

    @property
    def device_name(self) -> str:
        return self._device_name

    @property
    def is_recognizing(self) -> bool:
        return self._recognizing

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        if not enabled:
            with self._lock:
                self._current_track = None

    def set_recognition_enabled(self, enabled: bool) -> None:
        """Enable/disable Shazam network calls while keeping local loopback equalizer running."""
        self._recog_enabled = bool(enabled and _SHAZAM_AVAILABLE)
        if not self._recog_enabled:
            with self._lock:
                self._current_track = None
                self._ring.clear()
                self._ring_frames = 0

    def start(self) -> None:
        if self._running or not _PYAUDIO_AVAILABLE:
            return
        self._running = True
        self._thread = threading.Thread(target=self._worker_main, name="AudioLoopbackWorker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        self._manual_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.5)
        self._thread = None

    def trigger_manual_recognize(self) -> None:
        """Request immediate recognition from the already-buffered loopback audio."""
        self._manual_event.set()

    def clear_track(self) -> None:
        with self._lock:
            self._current_track = None
            self._need_fresh_recog = True

    def get_live_snapshot(self) -> Optional[TrackInfo]:
        """Return current recognized TrackInfo with live interpolated position."""
        with self._lock:
            if self._current_track is None:
                return None

            now = time.monotonic()
            silent_for = now - self._last_active_mono if self._last_active_mono > 0 else 999.0
            is_paused = silent_for >= self.SILENCE_PAUSE_SEC

            if is_paused:
                if self._paused_at_mono is None:
                    self._paused_at_mono = now
                pos = max(0.0, self._paused_at_mono - self._track_start_mono - self._total_paused_sec)
                state = PlaybackState.PAUSED
            else:
                if self._paused_at_mono is not None:
                    self._total_paused_sec += max(0.0, now - self._paused_at_mono)
                    self._paused_at_mono = None
                pos = max(0.0, now - self._track_start_mono - self._total_paused_sec)
                state = PlaybackState.PLAYING

            t = self._current_track
            if t.duration_sec > 0:
                pos = min(pos, t.duration_sec)

            return TrackInfo(
                title=t.title,
                artist=t.artist,
                album=t.album,
                duration_sec=t.duration_sec,
                position_sec=pos,
                playback_state=state,
                source=MediaSourceType.BT_AUDIO,
                source_label=t.source_label or "Audio BT",
                cover_url=t.cover_url,
                cover_bytes=t.cover_bytes,
                fallback_lyrics=t.fallback_lyrics,
                can_control=False,
                track_key=t.track_key,
            )

    def get_spectrum(self) -> tuple[list[float], float]:
        with self._lock:
            return list(self._bands), self._rms

    def get_spectrum_sample(self) -> Optional[SpectrumSample]:
        """Latest immutable sample, stamped in the audio callback, not on UI delivery."""
        with self._lock:
            return self._spectrum_sample

    def acquire_spectrum_metadata(self, owner) -> None:
        """Request numeric metadata only; does not open audio or enable recognition."""
        with self._lock:
            self._spectrum_metadata_owners.add(owner)

    def release_spectrum_metadata(self, owner) -> None:
        with self._lock:
            self._spectrum_metadata_owners.discard(owner)
            if not self._spectrum_metadata_owners:
                self._spectrum_sample = None
                self._spectrum_times.clear()

    def is_audio_active(self) -> bool:
        with self._lock:
            if self._last_active_mono <= 0:
                return False
            return (time.monotonic() - self._last_active_mono) < self.SILENCE_PAUSE_SEC

    def _find_default_loopback(self, pa: "pyaudio.PyAudio") -> Optional[dict]:
        try:
            wasapi_info = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
            default_idx = wasapi_info["defaultOutputDevice"]
            if default_idx < 0:
                return None
            default_spk = pa.get_device_info_by_index(default_idx)
            if default_spk.get("isLoopbackDevice"):
                return default_spk

            spk_name = default_spk["name"]
            for loopback in pa.get_loopback_device_info_generator():
                if spk_name in loopback["name"]:
                    return loopback

            # Fallback to first available loopback
            for loopback in pa.get_loopback_device_info_generator():
                return loopback
        except Exception:
            return None
        return None

    def _open_stream(self, pa: "pyaudio.PyAudio"):
        loopback = self._find_default_loopback(pa)
        if not loopback:
            return None, None

        rate = max(16000, int(loopback.get("defaultSampleRate", 48000)))
        channels = max(1, min(2, int(loopback.get("maxInputChannels", 2))))
        self._sample_rate = rate
        self._channels = channels
        self._max_ring_frames = int(rate * 7.0)
        self._device_name = loopback.get("name", "Altavoces")

        with self._lock:
            self._ring.clear()
            self._ring_frames = 0
            self._spectrum_sample = None
            self._spectrum_times.clear()

        frames_per_buffer = max(512, int(rate * 0.04))  # ~40ms chunks

        def callback(in_data, frame_count, time_info, status_flags):
            if not self._running:
                return (None, pyaudio.paComplete)
            self._handle_audio_chunk(in_data, frame_count, channels, is_float=False)
            return (None, pyaudio.paContinue)

        try:
            stream = pa.open(
                format=pyaudio.paInt16,
                channels=channels,
                rate=rate,
                input=True,
                input_device_index=loopback["index"],
                frames_per_buffer=frames_per_buffer,
                stream_callback=callback,
            )
            return stream, loopback
        except Exception:
            # Fallback to float32 if driver rejects int16
            def callback_f32(in_data, frame_count, time_info, status_flags):
                if not self._running:
                    return (None, pyaudio.paComplete)
                self._handle_audio_chunk(in_data, frame_count, channels, is_float=True)
                return (None, pyaudio.paContinue)

            try:
                stream = pa.open(
                    format=pyaudio.paFloat32,
                    channels=channels,
                    rate=rate,
                    input=True,
                    input_device_index=loopback["index"],
                    frames_per_buffer=frames_per_buffer,
                    stream_callback=callback_f32,
                )
                return stream, loopback
            except Exception:
                return None, None

    def _handle_audio_chunk(
        self,
        raw_bytes: bytes,
        frame_count: int,
        channels: int,
        is_float: bool,
    ) -> None:
        if not raw_bytes:
            return

        if is_float:
            arr_f = np.frombuffer(raw_bytes, dtype=np.float32)
            arr_i16 = np.clip(arr_f * 32767.0, -32768.0, 32767.0).astype(np.int16)
            mono = arr_f.reshape(-1, channels).mean(axis=1)
        else:
            arr_i16 = np.frombuffer(raw_bytes, dtype=np.int16)
            mono = arr_i16.reshape(-1, channels).mean(axis=1).astype(np.float32) / 32768.0

        rms = float(np.sqrt(np.mean(mono * mono))) if mono.size else 0.0
        bands, amplitudes = self._analyze_spectrum(mono, self._sample_rate, 16,
                                                   include_linear=bool(self._spectrum_metadata_owners))
        now = time.monotonic()

        with self._lock:
            if self._recog_enabled:
                self._ring.append(arr_i16.copy())
                self._ring_frames += len(arr_i16) // channels
                while self._ring_frames > self._max_ring_frames and self._ring:
                    dropped = self._ring.popleft()
                    self._ring_frames -= len(dropped) // channels

            self._rms = rms
            # Crisp fast-attack / gentle-release smoothing across 16 bands
            self._bands = [
                (0.58 * new + 0.42 * old) if new > old else (0.30 * new + 0.70 * old)
                for old, new in zip(self._bands, bands)
            ]

            if rms >= self.ACTIVE_RMS_THRESHOLD:
                if self._was_silent:
                    self._active_streak_start = now
                    if (now - self._last_active_mono) >= self.SILENCE_PAUSE_SEC:
                        self._need_fresh_recog = True
                self._was_silent = False
                self._last_active_mono = now
            else:
                if self._last_active_mono > 0 and (now - self._last_active_mono) >= self.SILENCE_PAUSE_SEC:
                    self._was_silent = True

            bands_copy = list(self._bands)
            if self._spectrum_metadata_owners and len(amplitudes) == 16:
                stamp = time.perf_counter()
                self._spectrum_times.append(stamp)
                span = self._spectrum_times[-1]-self._spectrum_times[0]
                producer_hz = (len(self._spectrum_times)-1)/span if span > 0 else 0.
                self._spectrum_sample = make_sample(
                    stamp, self._sample_rate, min(1024, mono.size),
                    amplitudes, bands_copy, rms, self._device_name, producer_hz,
                )

        if self.on_spectrum:
            self.on_spectrum(bands_copy, rms)

    @staticmethod
    def _compute_spectrum_bands(
        mono: np.ndarray,
        sample_rate: int,
        num_bands: int = 16,
    ) -> list[float]:
        return AudioLoopbackRecognizer._analyze_spectrum(mono, sample_rate, num_bands, include_linear=False)[0]

    @staticmethod
    def _analyze_spectrum(mono, sample_rate, num_bands=16, include_linear=True):
        if mono.size < 128 or num_bands <= 0:
            zeros = [0.0] * max(0, num_bands)
            return zeros, list(zeros)

        n = min(1024, mono.size)
        seg = mono[-n:]
        window = np.hanning(n)
        fft_mag = np.abs(np.fft.rfft(seg * window))
        freqs = np.fft.rfftfreq(n, d=1.0 / sample_rate)

        edges = spectrum_edges(sample_rate, num_bands)
        out: list[float] = []
        amplitudes: list[float] = []
        amplitude_denominator = max(1., float(window.sum())) if include_linear else 1.
        for i in range(num_bands):
            low = float(edges[i])
            high = float(edges[i + 1])
            mask = (freqs >= low) & (freqs < high)
            if np.any(mask):
                val = float(np.mean(fft_mag[mask]))
            else:
                nearest = int(np.argmin(np.abs(freqs - 0.5 * (low + high))))
                val = float(fft_mag[nearest])
            norm = min(1.0, max(0.0, np.log1p(val * 2.1) / 3.3))
            out.append(norm)
            # Fixed full-scale amplitude reference; same FFT, no second transform.
            if include_linear:
                amplitudes.append(min(1., max(0., 2.*val/amplitude_denominator)))
        return out, amplitudes

    @staticmethod
    def _compute_4band_spectrum(mono: np.ndarray, sample_rate: int) -> list[float]:
        return AudioLoopbackRecognizer._compute_spectrum_bands(mono, sample_rate, num_bands=4)

    def _snapshot_wav_bytes(self, target_seconds: float) -> Optional[tuple[bytes, float, float]]:
        """Capture the latest buffered audio into an in-memory 16-bit PCM WAV byte string."""
        with self._lock:
            if not self._ring or self._ring_frames == 0:
                return None
            rate = self._sample_rate
            channels = self._channels
            needed_frames = int(rate * target_seconds)
            if self._ring_frames < int(rate * self.MIN_MANUAL_SECONDS):
                return None
            all_pcm = np.concatenate(list(self._ring))
            snap_mono_time = time.monotonic()

        total_frames = len(all_pcm) // channels
        take_frames = min(total_frames, needed_frames)
        clip_pcm = all_pcm[-(take_frames * channels) :]
        actual_duration = take_frames / float(rate)

        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(channels)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            wf.writeframes(clip_pcm.tobytes())

        return buf.getvalue(), actual_duration, snap_mono_time

    def _worker_main(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        pa = pyaudio.PyAudio()
        stream = None
        last_device_poll = 0.0
        current_default_name = ""

        try:
            while self._running:
                now = time.monotonic()

                # Re-check default speaker every 5s in case Bluetooth headset/output changed
                if stream is None or (now - last_device_poll >= 5.0):
                    last_device_poll = now
                    try:
                        wasapi = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
                        spk = pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
                        new_name = spk.get("name", "")
                    except Exception:
                        new_name = ""

                    if stream is None or (new_name and new_name != current_default_name):
                        if stream is not None:
                            try:
                                stream.stop_stream()
                                stream.close()
                            except Exception:
                                pass
                            stream = None
                        stream, loopback = self._open_stream(pa)
                        if stream is not None and loopback is not None:
                            current_default_name = new_name
                            stream.start_stream()

                if not self._enabled or not self._recog_enabled or stream is None:
                    self._manual_event.wait(timeout=0.35)
                    self._manual_event.clear()
                    continue

                manual = self._manual_event.is_set()
                if manual:
                    self._manual_event.clear()

                should_recognize = False
                if manual:
                    should_recognize = True
                else:
                    should_recognize = self._should_auto_recognize(now)

                if should_recognize and not self._recognizing:
                    clip = self._snapshot_wav_bytes(self.CLIP_SECONDS)
                    if clip is not None:
                        wav_bytes, clip_dur, snap_mono = clip
                        self._run_shazam(loop, wav_bytes, clip_dur, snap_mono, manual)
                    elif manual and self.on_status:
                        self.on_status("Reproduce música unos segundos e intenta de nuevo.")

                self._manual_event.wait(timeout=0.35)
        finally:
            if stream is not None:
                try:
                    stream.stop_stream()
                    stream.close()
                except Exception:
                    pass
            try:
                pa.terminate()
            except Exception:
                pass
            try:
                loop.close()
            except Exception:
                pass

    def _should_auto_recognize(self, now: float) -> bool:
        with self._lock:
            active_now = (
                self._last_active_mono > 0
                and (now - self._last_active_mono) < self.SILENCE_PAUSE_SEC
                and not self._was_silent
            )
            if not active_now:
                return False

            streak = now - self._active_streak_start
            if streak < 4.3:
                return False

            if (now - self._last_recog_attempt_mono) < self.MIN_AUTO_INTERVAL_SEC:
                return False

            if (now - self._last_no_match_mono) < self.NO_MATCH_COOLDOWN_SEC and not self._need_fresh_recog:
                return False

            if self._need_fresh_recog:
                return True

            if self._current_track is None:
                return True

            # Re-verify near estimated end of song or periodically every ~26s
            if self._current_track.duration_sec > 15:
                est_pos = now - self._track_start_mono - self._total_paused_sec
                if est_pos >= (self._current_track.duration_sec - 1.0) and streak >= 4.5:
                    return True

            if (now - self._last_recog_success_mono) >= self.AUTO_PERIODIC_RECHECK_SEC:
                return True

        return False

    def _run_shazam(
        self,
        loop: asyncio.AbstractEventLoop,
        wav_bytes: bytes,
        clip_dur: float,
        snap_mono: float,
        manual: bool,
    ) -> None:
        self._recognizing = True
        self._last_recog_attempt_mono = time.monotonic()
        if self.on_status and (manual or self._current_track is None):
            self.on_status("Identificando canción...")

        try:
            out = loop.run_until_complete(self._recognize_async(wav_bytes))
            track = self._parse_shazam_response(out)
            if track is None:
                self._last_no_match_mono = time.monotonic()
                self._need_fresh_recog = False
                if manual and self.on_status:
                    self.on_status("No se pudo identificar la canción.")
                return

            offset_sec, parsed_track = track
            clip_start_mono = snap_mono - clip_dur
            new_track_start = clip_start_mono - offset_sec

            with self._lock:
                same_song = (
                    self._current_track is not None
                    and self._current_track.identity_key() == parsed_track.identity_key()
                )
                if same_song and self._current_track is not None:
                    # Keep existing cover/duration if already enriched, just refine clock sync
                    if self._current_track.duration_sec > 0 and parsed_track.duration_sec <= 0:
                        parsed_track.duration_sec = self._current_track.duration_sec
                    if self._current_track.cover_bytes and not parsed_track.cover_bytes:
                        parsed_track.cover_bytes = self._current_track.cover_bytes

                self._current_track = parsed_track
                self._track_start_mono = new_track_start
                self._paused_at_mono = None
                self._total_paused_sec = 0.0
                self._need_fresh_recog = False
                self._last_recog_success_mono = time.monotonic()

            live = self.get_live_snapshot()
            if live and self.on_track_detected:
                self.on_track_detected(live)
            if self.on_status:
                self.on_status("")
        except Exception:
            self._last_no_match_mono = time.monotonic()
            if manual and self.on_status:
                self.on_status("Error de red al identificar.")
        finally:
            self._recognizing = False

    async def _recognize_async(self, wav_bytes: bytes) -> dict:
        async with Shazam() as shazam:
            return await shazam.recognize(wav_bytes)

    def _parse_shazam_response(self, out: dict) -> Optional[tuple[float, TrackInfo]]:
        if not isinstance(out, dict):
            return None

        raw_track = out.get("track")
        if not isinstance(raw_track, dict):
            return None

        title = str(raw_track.get("title") or "").strip()
        artist = str(raw_track.get("subtitle") or "").strip()
        if not title:
            return None

        offset_sec = 0.0
        matches = out.get("matches")
        if isinstance(matches, list) and matches:
            first = matches[0]
            if isinstance(first, dict) and first.get("offset") is not None:
                try:
                    offset_sec = max(0.0, float(first["offset"]))
                except Exception:
                    offset_sec = 0.0

        # Also attempt Serialize.full_track as backup for offset
        if offset_sec == 0.0:
            try:
                parsed = Serialize.full_track(out)
                if getattr(parsed, "matches", None):
                    off = getattr(parsed.matches[0], "offset", None)
                    if off is not None:
                        offset_sec = max(0.0, float(off))
            except Exception:
                pass

        cover_url = ""
        images = raw_track.get("images")
        if isinstance(images, dict):
            cover_url = str(images.get("coverarthq") or images.get("coverart") or "").strip()

        album = ""
        fallback_lyrics = ""
        sections = raw_track.get("sections")
        if isinstance(sections, list):
            for sec in sections:
                if not isinstance(sec, dict):
                    continue
                sec_type = str(sec.get("type") or "").upper()
                if sec_type == "SONG":
                    for meta in sec.get("metadata") or []:
                        if isinstance(meta, dict) and str(meta.get("title") or "").lower() == "album":
                            album = str(meta.get("text") or "").strip()
                elif sec_type == "LYRICS":
                    text_lines = sec.get("text")
                    if isinstance(text_lines, list):
                        fallback_lyrics = "\n".join(str(line) for line in text_lines)

        track_key = str(raw_track.get("key") or "")
        info = TrackInfo(
            title=title,
            artist=artist,
            album=album,
            duration_sec=0.0,
            position_sec=offset_sec,
            playback_state=PlaybackState.PLAYING,
            source=MediaSourceType.BT_AUDIO,
            source_label="Audio BT",
            cover_url=cover_url,
            fallback_lyrics=fallback_lyrics,
            can_control=False,
            track_key=f"shazam:{track_key}" if track_key else "",
        )
        return offset_sec, info
