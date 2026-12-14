"""Windows SMTC (GlobalSystemMediaTransportControls) media source."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Optional

from src.models import MediaSourceType, PlaybackState, TrackInfo

try:
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as MediaManager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
    )
    from winrt.windows.storage.streams import DataReader

    _WINRT_AVAILABLE = True
except Exception:
    _WINRT_AVAILABLE = False


class SmtcSource:
    """Queries and controls active Windows SMTC media sessions."""

    def __init__(self) -> None:
        self._manager = None

    @property
    def available(self) -> bool:
        return _WINRT_AVAILABLE

    async def _ensure_manager(self):
        if not _WINRT_AVAILABLE:
            return None
        if self._manager is None:
            try:
                self._manager = await MediaManager.request_async()
            except Exception:
                self._manager = None
        return self._manager

    async def get_current_track(self) -> Optional[TrackInfo]:
        """Return active SMTC TrackInfo if a session is playing or paused with metadata."""
        manager = await self._ensure_manager()
        if manager is None:
            return None

        try:
            session = manager.get_current_session()
            if session is None:
                return None

            playback_info = session.get_playback_info()
            status_val = playback_info.playback_status
            if status_val == PlaybackStatus.PLAYING:
                state = PlaybackState.PLAYING
            elif status_val == PlaybackStatus.PAUSED:
                state = PlaybackState.PAUSED
            else:
                return None

            props = await session.try_get_media_properties_async()
            if props is None:
                return None

            title = (props.title or "").strip()
            artist = (props.artist or "").strip()
            album = (props.album_title or "").strip()
            if not title:
                return None

            timeline = session.get_timeline_properties()
            duration_sec = 0.0
            position_sec = 0.0
            if timeline is not None:
                try:
                    end_td = timeline.end_time
                    pos_td = timeline.position
                    duration_sec = max(0.0, end_td.total_seconds())
                    position_sec = max(0.0, pos_td.total_seconds())

                    if state == PlaybackState.PLAYING and hasattr(timeline, "last_updated_time"):
                        updated = timeline.last_updated_time
                        if updated is not None:
                            now = datetime.now(timezone.utc)
                            elapsed = max(0.0, (now - updated).total_seconds())
                            if elapsed < 3600:
                                position_sec += elapsed
                except Exception:
                    pass

            if duration_sec > 0:
                position_sec = min(position_sec, duration_sec)

            cover_bytes: Optional[bytes] = None
            try:
                if props.thumbnail is not None:
                    stream = await props.thumbnail.open_read_async()
                    size = stream.size
                    if size > 0:
                        reader = DataReader(stream.get_input_stream_at(0))
                        await reader.load_async(size)
                        buf = bytearray(size)
                        reader.read_bytes(buf)
                        cover_bytes = bytes(buf)
                        reader.close()
                    stream.close()
            except Exception:
                cover_bytes = None

            app_id = (session.source_app_user_model_id or "").strip()
            label = "PC"
            if "spotify" in app_id.lower():
                label = "Spotify PC"
            elif "chrome" in app_id.lower() or "msedge" in app_id.lower():
                label = "Navegador PC"
            elif "kdeconnect" in app_id.lower():
                label = "KDE Connect"

            return TrackInfo(
                title=title,
                artist=artist,
                album=album,
                duration_sec=duration_sec,
                position_sec=position_sec,
                playback_state=state,
                source=MediaSourceType.SMTC,
                source_label=label,
                cover_bytes=cover_bytes,
                can_control=True,
            )
        except Exception:
            self._manager = None
            return None

    async def send_command(self, action: str) -> bool:
        """Send 'play_pause', 'next', or 'prev' to the current SMTC session."""
        manager = await self._ensure_manager()
        if manager is None:
            return False
        try:
            session = manager.get_current_session()
            if session is None:
                return False
            if action == "play_pause":
                return bool(await session.try_toggle_play_pause_async())
            if action == "next":
                return bool(await session.try_skip_next_async())
            if action == "prev":
                return bool(await session.try_skip_previous_async())
        except Exception:
            return False
        return False


def get_smtc_track_sync(source: SmtcSource) -> Optional[TrackInfo]:
    """Helper for synchronous test scripts."""
    return asyncio.run(source.get_current_track())
