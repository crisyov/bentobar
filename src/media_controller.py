"""Unified media controller coordinating ADB, SMTC, BT audio recognition, and lyrics."""

from __future__ import annotations

import asyncio
import threading
import time
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from src.lyrics.lrclib_client import LrcLibClient
from src.models import LyricsData, MediaSourceType, PlaybackState, TrackInfo
from src.sources.adb_source import AdbSource
from src.sources.audio_recognizer import AudioLoopbackRecognizer
from src.sources.smtc_source import SmtcSource


class MediaController(QObject):
    """Coordinates media sources, fetches lyrics & covers, and emits UI-safe Qt signals."""

    track_changed = Signal(object)       # TrackInfo
    position_updated = Signal(object)    # TrackInfo
    lyrics_updated = Signal(object)      # LyricsData
    cover_updated = Signal(bytes)        # PNG/JPEG bytes
    spectrum_updated = Signal(list, float)
    status_changed = Signal(str)
    phone_connected = Signal()
    queue_updated = Signal(list)
    _poll_soon_requested = Signal()
    _queue_refresh_soon = Signal()

    def __init__(self, source_mode: str = "auto", parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._source_mode = source_mode
        self._adb = AdbSource()
        self._smtc = SmtcSource()
        self._lrclib = LrcLibClient()
        self._audio = AudioLoopbackRecognizer(
            on_track_detected=self._on_bt_track_detected,
            on_spectrum=self._on_bt_spectrum,
            on_status=self._on_bt_status,
        )

        self._active_track: TrackInfo = TrackInfo()
        self._active_identity: str = ""
        self._current_lyrics: Optional[LyricsData] = None
        self._last_status_hint: str = ""
        self._last_adb_conn_state: str = "disconnected"
        self._poll_lock = threading.Lock()
        self._poll_busy = False
        self._running = False

        # Fast 100ms tick for smooth timeline interpolation & live spectrum refresh
        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(100)
        self._tick_timer.timeout.connect(self._on_fast_tick)

        # Slower 1000ms poll for ADB / SMTC metadata updates in background thread
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(1000)
        self._poll_timer.timeout.connect(self._trigger_background_poll)
        self._poll_soon_requested.connect(
            lambda: QTimer.singleShot(450, self._trigger_background_poll)
        )
        self._queue_refresh_soon.connect(
            lambda: QTimer.singleShot(650, self.refresh_queue)
        )

        self._smtc_loop = asyncio.new_event_loop()
        self._smtc_thread = threading.Thread(
            target=self._run_smtc_loop, name="SmtcLoop", daemon=True
        )
        self._smtc_thread.start()

    def _run_smtc_loop(self) -> None:
        asyncio.set_event_loop(self._smtc_loop)
        self._smtc_loop.run_forever()

    @property
    def adb_source(self) -> AdbSource:
        return self._adb

    def get_active_track(self) -> TrackInfo:
        """Copy of the latest snapshot for optional observers; never starts services."""
        from dataclasses import replace
        with self._poll_lock:
            return replace(self._active_track)

    @property
    def audio_recognizer(self) -> AudioLoopbackRecognizer:
        return self._audio

    def set_source_mode(self, mode: str) -> None:
        self._source_mode = mode
        use_shazam = mode in ("auto", "bt_audio")
        self._audio.set_enabled(True)
        self._audio.set_recognition_enabled(use_shazam)
        self._active_identity = ""
        self._active_track = TrackInfo()
        self._last_status_hint = ""
        self.track_changed.emit(self._active_track)
        self._trigger_background_poll()

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._audio.set_enabled(True)
        self._audio.set_recognition_enabled(self._source_mode in ("auto", "bt_audio"))
        self._audio.start()
        self._tick_timer.start()
        self._poll_timer.start()
        self._trigger_background_poll()

    def stop(self) -> None:
        self._running = False
        self._tick_timer.stop()
        self._poll_timer.stop()
        self._audio.stop()
        try:
            self._smtc_loop.call_soon_threadsafe(self._smtc_loop.stop)
        except Exception:
            pass

    def trigger_detect_now(self) -> None:
        """Trigger Shazam in BT mode, or refresh ADB/SMTC immediately in USB/PC modes."""
        if self._source_mode in ("auto", "bt_audio"):
            self._audio.trigger_manual_recognize()
        else:
            self._adb._last_device_check = 0.0
            self._trigger_background_poll()
        if (
            self._active_track.title
            and self._active_track.track_key != "__listening__"
            and not self._active_track.cover_bytes
        ):
            threading.Thread(
                target=self._fetch_cover_worker,
                args=(self._active_track,),
                daemon=True,
            ).start()

    def send_playback_command(self, action: str) -> None:
        """Dispatch play_pause / next / prev to the active controllable source."""
        source = self._active_track.source
        if source == MediaSourceType.ADB:
            threading.Thread(target=self._adb.send_command, args=(action,), daemon=True).start()
            QTimer.singleShot(350, self._trigger_background_poll)
        elif source == MediaSourceType.SMTC:
            asyncio.run_coroutine_threadsafe(self._smtc.send_command(action), self._smtc_loop)
            QTimer.singleShot(250, self._trigger_background_poll)

    def toggle_like(self) -> None:
        """Toggle Like/Save on the active Android ADB track (Spotify / YouTube Music)."""
        if self._active_track.source != MediaSourceType.ADB or not self._active_track.can_like:
            return
        expected_id = self._active_identity

        def _worker() -> None:
            ok, new_liked, _msg = self._adb.toggle_like()
            if ok and new_liked is not None and self._active_identity == expected_id:
                self._active_track.is_liked = new_liked
                self.track_changed.emit(self._active_track)
            self._poll_soon_requested.emit()

        threading.Thread(target=_worker, name="ToggleLikeWorker", daemon=True).start()

    def seek_to(self, position_sec: float) -> None:
        """Seek the active ADB media session to an absolute timestamp."""
        if self._active_track.source != MediaSourceType.ADB or not self._active_track.can_seek:
            return
        dur = self._active_track.duration_sec
        target = max(0.0, float(position_sec))
        if dur > 0:
            target = min(dur, target)
        self._active_track.position_sec = target
        self.position_updated.emit(self._active_track)

        def _worker() -> None:
            self._adb.seek_to(target)
            self._poll_soon_requested.emit()

        threading.Thread(target=_worker, name="SeekWorker", daemon=True).start()

    def seek_relative(self, delta_sec: float) -> None:
        """Jump forward or backward relative to the current playback timestamp."""
        if self._active_track.source != MediaSourceType.ADB or not self._active_track.can_seek:
            return
        self.seek_to(self._active_track.position_sec + delta_sec)

    def toggle_shuffle(self) -> None:
        if self._active_track.source != MediaSourceType.ADB:
            return

        def _worker() -> None:
            self._adb.toggle_shuffle()
            self._poll_soon_requested.emit()

        threading.Thread(target=_worker, name="ShuffleWorker", daemon=True).start()

    def toggle_repeat(self) -> None:
        if self._active_track.source != MediaSourceType.ADB:
            return

        def _worker() -> None:
            self._adb.toggle_repeat()
            self._poll_soon_requested.emit()

        threading.Thread(target=_worker, name="RepeatWorker", daemon=True).start()

    def refresh_queue(self) -> None:
        """Fetch the active Android session's Up Next queue in the background."""
        def _worker() -> None:
            items = self._adb.get_queue()
            self.queue_updated.emit(items)

        threading.Thread(target=_worker, name="QueueFetchWorker", daemon=True).start()

    def play_queue_item(self, queue_id: int) -> None:
        """Jump directly to a queue item ID on the connected phone."""
        def _worker() -> None:
            self._adb.play_queue_item(queue_id)
            self._poll_soon_requested.emit()
            self._queue_refresh_soon.emit()

        threading.Thread(target=_worker, name="QueuePlayWorker", daemon=True).start()

    def _on_bt_spectrum(self, bands: list[float], rms: float) -> None:
        # Emitted safely via Qt queued connection to main thread
        self.spectrum_updated.emit(bands, rms)

    def _on_bt_status(self, message: str) -> None:
        self.status_changed.emit(message)

    def _on_bt_track_detected(self, bt_track: TrackInfo) -> None:
        # Only adopt BT audio if we aren't locked exclusively to ADB/SMTC
        if self._source_mode not in ("auto", "bt_audio"):
            return
        if self._source_mode == "auto" and self._active_track.source in (
            MediaSourceType.ADB,
            MediaSourceType.SMTC,
        ):
            if self._active_track.playback_state == PlaybackState.PLAYING:
                return
        self._apply_track_snapshot(bt_track)

    def _on_fast_tick(self) -> None:
        if not self._running:
            return
        # Update live interpolated position for active track
        if self._active_track.source == MediaSourceType.BT_AUDIO:
            snap = self._audio.get_live_snapshot()
            if snap is not None:
                # Preserve enriched duration & cover
                if self._active_track.duration_sec > 0:
                    snap.duration_sec = self._active_track.duration_sec
                if self._active_track.cover_bytes:
                    snap.cover_bytes = self._active_track.cover_bytes
                self._active_track = snap
                self.position_updated.emit(snap)
        elif (
            self._active_track.source in (MediaSourceType.ADB, MediaSourceType.SMTC)
            and self._active_track.playback_state == PlaybackState.PLAYING
        ):
            self._active_track.position_sec += 0.1
            if self._active_track.duration_sec > 0:
                self._active_track.position_sec = min(
                    self._active_track.position_sec, self._active_track.duration_sec
                )
            self.position_updated.emit(self._active_track)

    def _trigger_background_poll(self) -> None:
        if not self._running or self._poll_busy:
            return
        self._poll_busy = True
        threading.Thread(target=self._poll_sources_worker, daemon=True).start()

    def _poll_sources_worker(self) -> None:
        try:
            track: Optional[TrackInfo] = None
            mode = self._source_mode

            if mode in ("usb_pc", "auto", "adb"):
                track = self._adb.get_current_track()

            if track is None and mode in ("usb_pc", "auto", "smtc"):
                try:
                    fut = asyncio.run_coroutine_threadsafe(
                        self._smtc.get_current_track(), self._smtc_loop
                    )
                    track = fut.result(timeout=1.5)
                except Exception:
                    track = None

            if track is None and mode in ("auto", "bt_audio"):
                track = self._audio.get_live_snapshot()
                # If no song yet but audio is actively streaming, reflect listening state
                if track is None and self._audio.is_audio_active():
                    status_lbl = (
                        "Identificando canción..."
                        if self._audio.is_recognizing
                        else "Escuchando audio..."
                    )
                    track = TrackInfo(
                        title=status_lbl,
                        artist="Bluetooth Audio Receiver",
                        playback_state=PlaybackState.PLAYING,
                        source=MediaSourceType.BT_AUDIO,
                        source_label="Audio BT",
                        track_key="__listening__",
                    )

            hint = ""
            if mode in ("usb_pc", "auto", "adb"):
                conn_state, _ = self._adb.get_connection_status()
                if conn_state in ("connected", "unauthorized") and self._last_adb_conn_state in (
                    "disconnected",
                    "no_adb",
                ):
                    self.phone_connected.emit()
                self._last_adb_conn_state = conn_state
            else:
                conn_state = "disconnected"

            if track is None:
                track = TrackInfo()
                if mode in ("usb_pc", "adb"):
                    if conn_state == "unauthorized":
                        hint = "Autoriza Depuración USB en tu celular"
                    elif conn_state == "disconnected":
                        hint = "Conecta tu celular por USB (Depuración USB)"
                    elif conn_state == "connected":
                        hint = "Celular conectado · Reproduce música"

            if hint != self._last_status_hint:
                self._last_status_hint = hint
                self.status_changed.emit(hint)

            # Preserve duration & cover if same song in BT mode
            if (
                track.source == MediaSourceType.BT_AUDIO
                and self._active_track.source == MediaSourceType.BT_AUDIO
                and track.identity_key() == self._active_identity
            ):
                if self._active_track.duration_sec > 0 and track.duration_sec <= 0:
                    track.duration_sec = self._active_track.duration_sec
                if self._active_track.cover_bytes and not track.cover_bytes:
                    track.cover_bytes = self._active_track.cover_bytes

            self._apply_track_snapshot(track)
        finally:
            self._poll_busy = False

    def _apply_track_snapshot(self, track: TrackInfo) -> None:
        with self._poll_lock:
            new_id = track.identity_key()
            prev_id = self._active_identity
            prev_state = self._active_track.playback_state
            prev_liked = self._active_track.is_liked
            prev_can_like = self._active_track.can_like
            prev_caps = (
                self._active_track.can_seek,
                self._active_track.can_shuffle,
                self._active_track.can_repeat,
                self._active_track.has_queue,
            )

            # Preserve cover/duration if same track
            if new_id and new_id == prev_id:
                if not track.cover_bytes and self._active_track.cover_bytes:
                    track.cover_bytes = self._active_track.cover_bytes
                if track.duration_sec <= 0 and self._active_track.duration_sec > 0:
                    track.duration_sec = self._active_track.duration_sec

            self._active_track = track
            new_caps = (track.can_seek, track.can_shuffle, track.can_repeat, track.has_queue)
            changed = (
                new_id != prev_id
                or track.playback_state != prev_state
                or track.is_liked != prev_liked
                or track.can_like != prev_can_like
                or new_caps != prev_caps
            )

            if new_id != prev_id:
                self._active_identity = new_id
                self._current_lyrics = None
                self.track_changed.emit(track)
                if track.title and track.track_key != "__listening__":
                    if not track.cover_bytes:
                        threading.Thread(
                            target=self._fetch_cover_worker,
                            args=(track,),
                            daemon=True,
                        ).start()
                    threading.Thread(
                        target=self._fetch_enrichment_worker,
                        args=(track,),
                        daemon=True,
                    ).start()
                else:
                    self.lyrics_updated.emit(
                        LyricsData(
                            artist="",
                            title="",
                            status_message="Reproduce música en tu celular para ver la letra.",
                        )
                    )
            else:
                if changed:
                    self.track_changed.emit(track)
                else:
                    self.position_updated.emit(track)

    def _fetch_cover_worker(self, track: TrackInfo) -> None:
        """Fetch and emit album cover art independently so MUSIC_PEEK updates fast."""
        if track.cover_bytes:
            return
        identity = track.identity_key()
        cover_data: Optional[bytes] = None
        if track.cover_url:
            cover_data = self._lrclib.fetch_cover_bytes(track.cover_url)
        if not cover_data:
            cover_data = self._lrclib.fetch_cover_by_metadata(
                artist=track.artist,
                title=track.title,
                album=track.album,
            )
        if cover_data and self._active_identity == identity:
            self._active_track.cover_bytes = cover_data
            with self._audio._lock:
                if self._audio._current_track and self._audio._current_track.identity_key() == identity:
                    self._audio._current_track.cover_bytes = cover_data
            self.cover_updated.emit(cover_data)

    def _fetch_enrichment_worker(self, track: TrackInfo) -> None:
        """Fetch synced lyrics and duration in background."""
        identity = track.identity_key()

        lyrics = self._lrclib.fetch_lyrics(
            artist=track.artist,
            title=track.title,
            album=track.album,
            duration_sec=track.duration_sec if track.duration_sec > 0 else None,
            fallback_plain=track.fallback_lyrics,
        )

        if self._active_identity != identity:
            return

        self._current_lyrics = lyrics
        # Enrich duration from LRCLIB when BT Shazam didn't report track length!
        if lyrics.duration_sec and lyrics.duration_sec > 0 and self._active_track.duration_sec <= 0:
            self._active_track.duration_sec = lyrics.duration_sec
            with self._audio._lock:
                if self._audio._current_track and self._audio._current_track.identity_key() == identity:
                    self._audio._current_track.duration_sec = lyrics.duration_sec
            self.position_updated.emit(self._active_track)

        self.lyrics_updated.emit(lyrics)
