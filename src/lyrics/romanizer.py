"""Offline Japanese (Kanji/Kana -> Romaji) and Korean (Hangul -> Romanization) converter."""

from __future__ import annotations

from functools import lru_cache
import re
from typing import Optional

try:
    import pykakasi

    _KAKASI_INSTANCE: Optional["pykakasi.Kakasi"] = pykakasi.kakasi()
except Exception:
    _KAKASI_INSTANCE = None

try:
    from korean_romanizer.romanizer import Romanizer as _KoreanRomanizer

    _KR_AVAILABLE = True
except Exception:
    _KR_AVAILABLE = False

_JP_CHAR_RE = re.compile(r"[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF]")
_KANA_RE = re.compile(r"[\u3040-\u309F\u30A0-\u30FF]")
_KR_CHAR_RE = re.compile(r"[\uAC00-\uD7A3\u1100-\u11FF\u3130-\u318F]")
_KR_RUN_RE = re.compile(r"[\uAC00-\uD7A3]+")
_JP_PUNCT_MAP = str.maketrans({
    "\u3000": " ",
    "\u3001": ", ",
    "\u3002": ". ",
    "\uFF01": "! ",
    "\uFF1F": "? ",
    "\u300C": '"',
    "\u300D": '"',
    "\uFF08": "(",
    "\uFF09": ")",
    "\u30FB": " ",
    "\u30FC": "",
})
_SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+([,.!?;:\)\]])")
_MULTI_SPACE_RE = re.compile(r"\s{2,}")


def has_japanese(text: str) -> bool:
    """Return True if text contains Japanese Kana or Kanji characters."""
    return bool(_JP_CHAR_RE.search(text))


def has_korean(text: str) -> bool:
    """Return True if text contains Korean Hangul characters."""
    return bool(_KR_CHAR_RE.search(text))


def needs_romanization(text: str) -> bool:
    """Return True if line contains Japanese or Korean script."""
    return has_japanese(text) or has_korean(text)


def _romanize_korean_runs(text: str) -> str:
    if not _KR_AVAILABLE:
        return text

    def _repl(match: re.Match[str]) -> str:
        seg = match.group(0)
        try:
            return _KoreanRomanizer(seg).romanize()
        except Exception:
            return seg

    return _KR_RUN_RE.sub(_repl, text)


def _romanize_japanese(text: str) -> str:
    if _KAKASI_INSTANCE is None:
        return text

    normalized = text.translate(_JP_PUNCT_MAP)
    tokens: list[str] = []
    for item in _KAKASI_INSTANCE.convert(normalized):
        hep = (item.get("hepburn") or item.get("orig") or "").strip()
        if hep:
            tokens.append(hep)
    return " ".join(tokens)


@lru_cache(maxsize=2048)
def romanize_line(text: str) -> str:
    """Convert Japanese/Korean lyric line to Romaji/Romanization.

    Returns ``""`` if the line does not contain Japanese/Korean characters or if
    romanization produces the exact same string.
    """
    raw = (text or "").strip()
    if not raw or not needs_romanization(raw):
        return ""

    out = raw
    # Process Hangul runs first (handles Korean-only and mixed Korean/English cleanly)
    if has_korean(out):
        out = _romanize_korean_runs(out)

    # Process Japanese Kana/Kanji (avoid running pykakasi on pure Korean lines)
    if has_japanese(out):
        out = _romanize_japanese(out)

    out = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", out)
    out = _MULTI_SPACE_RE.sub(" ", out).strip()
    if not out or out.lower() == raw.lower():
        return ""
    return out
