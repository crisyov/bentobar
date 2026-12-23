"""Core data models for NusaMusic Notch."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class PlaybackState(str, Enum):
    """Unified playback state across all detection sources."""

    IDLE = "idle"
    PLAYING = "playing"
    PAUSED = "paused"


class MediaSourceType(str, Enum):
    """Media source providing current playback metadata."""

    NONE = "none"
    ADB = "adb"
    SMTC = "smtc"
    BT_AUDIO = "bt_audio"


@dataclass(slots=True)
class LyricLine:
    """Single line of time-synced lyrics."""

    time_sec: float
    text: str


@dataclass(slots=True)
class LyricsData:
    """Fetched lyrics payload (synced LRC, plain fallback, or instrumental)."""

    artist: str
    title: str
    synced_lines: list[LyricLine] = field(default_factory=list)
    plain_text: str = ""
    instrumental: bool = False
    duration_sec: Optional[float] = None
    source: str = ""
    status_message: str = ""

    @property
    def has_synced(self) -> bool:
        return len(self.synced_lines) > 0

    @property
    def has_plain(self) -> bool:
        return bool(self.plain_text.strip())


@dataclass(slots=True)
class TrackInfo:
    """Metadata and timing snapshot for the active track."""

    title: str = ""
    artist: str = ""
    album: str = ""
    duration_sec: float = 0.0
    position_sec: float = 0.0
    playback_state: PlaybackState = PlaybackState.IDLE
    source: MediaSourceType = MediaSourceType.NONE
    source_label: str = ""
    cover_url: str = ""
    cover_bytes: Optional[bytes] = None
    fallback_lyrics: str = ""
    can_control: bool = False
    can_like: bool = False
    is_liked: bool = False
    can_seek: bool = False
    can_shuffle: bool = False
    can_repeat: bool = False
    has_queue: bool = False
    track_key: str = ""

    def identity_key(self) -> str:
        """Return a normalized key used to detect track changes."""
        if self.track_key:
            return self.track_key
        return f"{self.artist.strip().lower()}::{self.title.strip().lower()}"


@dataclass(slots=True)
class QueueTrackItem:
    """Single item in the connected phone's Up Next media queue."""

    queue_id: int
    title: str
    artist: str = ""
    is_active: bool = False


@dataclass(slots=True)
class NotificationItem:
    """Single captured Windows toast notification."""

    notif_id: int
    app_id: str
    app_name: str
    app_color: str
    title: str
    body: str
    timestamp_str: str
    image_path: str = ""
    is_read: bool = False
