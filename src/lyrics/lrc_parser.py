"""LRC time-synced lyrics parser and active-line lookup."""

from __future__ import annotations

from bisect import bisect_right
import re

from src.models import LyricLine

_TIMESTAMP_RE = re.compile(r"\[(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?\]")
_META_TAG_RE = re.compile(r"^\[[a-zA-Z]+:.*\]$")


def parse_lrc(lrc_text: str) -> list[LyricLine]:
    """Parse LRC text into a chronologically sorted list of LyricLine items.

    Supports ``[mm:ss.xx]``, ``[mm:ss.xxx]``, ``[mm:ss]``, and multiple
    timestamps on a single line. Skips metadata header tags like ``[ar:...]``.
    """
    if not lrc_text:
        return []

    lines: list[LyricLine] = []
    for raw_line in lrc_text.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue

        matches = list(_TIMESTAMP_RE.finditer(stripped))
        if not matches:
            if _META_TAG_RE.match(stripped):
                continue
            continue

        text = _TIMESTAMP_RE.sub("", stripped).strip()
        # Keep instrumental/pause indicator dots cleanly or normalize empty vocal breaks
        display_text = text if text else "♪"

        for m in matches:
            minutes = int(m.group(1))
            seconds = int(m.group(2))
            frac_raw = m.group(3)
            if frac_raw is None:
                frac_sec = 0.0
            elif len(frac_raw) == 1:
                frac_sec = int(frac_raw) / 10.0
            elif len(frac_raw) == 2:
                frac_sec = int(frac_raw) / 100.0
            else:
                frac_sec = int(frac_raw[:3]) / 1000.0

            total_sec = minutes * 60.0 + seconds + frac_sec
            lines.append(LyricLine(time_sec=total_sec, text=display_text))

    lines.sort(key=lambda item: item.time_sec)
    return lines


def find_active_line_index(
    lines: list[LyricLine],
    position_sec: float,
    offset_sec: float = 0.0,
) -> int:
    """Return index of the currently active lyric line, or -1 if before first line."""
    if not lines:
        return -1

    effective_pos = position_sec + offset_sec
    timestamps = [line.time_sec for line in lines]
    idx = bisect_right(timestamps, effective_pos) - 1
    return idx if idx >= 0 else -1
