"""LRCLIB client and album art downloader with in-memory LRU caching."""

from __future__ import annotations

from collections import OrderedDict
import re
import time
from typing import Optional

import httpx

from src.lyrics.lrc_parser import parse_lrc
from src.models import LyricsData

USER_AGENT = "NusaMusicNotch/1.0 (https://github.com/local/nusa-music-notch)"
LRCLIB_BASE = "https://lrclib.net/api"

_NOISE_PARENS_RE = re.compile(
    r"\s*[\(\[]"
    r"(?:feat\.?|ft\.?|with|official\s+video|official\s+audio|official\s+music\s+video|"
    r"lyric\s+video|lyrics|audio|(?:\d{4}\s+)?remaster(?:ed)?(?:\s+\d{4})?|live|radio\s+edit|"
    r"explicit|clean|deluxe|version|bonus\s+track|sped\s+up|slowed(?:\s*\+\s*reverb)?)"
    r"[^\)\]]*[\)\]]",
    re.IGNORECASE,
)
_DASH_SUFFIX_RE = re.compile(
    r"\s+-\s+(?:\d{4}\s+)?(?:remaster(?:ed)?|live|radio\s+edit|single\s+version|acoustic).*$",
    re.IGNORECASE,
)
_FEAT_INLINE_RE = re.compile(r"\s+(?:feat\.?|ft\.?)\s+.*$", re.IGNORECASE)


def clean_track_title(title: str) -> str:
    """Strip common streaming/YouTube noise from track titles for better matching."""
    cleaned = _NOISE_PARENS_RE.sub("", title)
    cleaned = _DASH_SUFFIX_RE.sub("", cleaned)
    cleaned = _FEAT_INLINE_RE.sub("", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def clean_artist_name(artist: str) -> str:
    """Normalize multi-artist strings (e.g. 'Artist A, Artist B' -> 'Artist A')."""
    primary = re.split(r"\s*(?:,|&|feat\.?|ft\.?|x\s)\s*", artist, maxsplit=1, flags=re.IGNORECASE)[0]
    return primary.strip() or artist.strip()


class LrcLibClient:
    """Fetches synced/plain lyrics from LRCLIB and cover art bytes."""

    def __init__(self, timeout_sec: float = 8.0, max_cache: int = 128) -> None:
        self._timeout = timeout_sec
        self._max_cache = max_cache
        self._lyrics_cache: OrderedDict[str, LyricsData] = OrderedDict()
        self._cover_cache: OrderedDict[str, bytes] = OrderedDict()
        self._cover_meta_cache: OrderedDict[str, bytes] = OrderedDict()

    def _cache_put(self, cache: OrderedDict, key: str, value: object) -> None:
        cache[key] = value
        cache.move_to_end(key)
        while len(cache) > self._max_cache:
            cache.popitem(last=False)

    def fetch_lyrics(
        self,
        artist: str,
        title: str,
        album: str = "",
        duration_sec: Optional[float] = None,
        fallback_plain: str = "",
    ) -> LyricsData:
        """Fetch synced lyrics from LRCLIB, falling back to search and plain text."""
        artist_clean = artist.strip()
        title_clean = title.strip()
        if not title_clean:
            return LyricsData(
                artist=artist_clean,
                title=title_clean,
                status_message="Sin información de canción.",
            )

        cache_key = f"{artist_clean.lower()}::{title_clean.lower()}"
        if cache_key in self._lyrics_cache:
            self._lyrics_cache.move_to_end(cache_key)
            return self._lyrics_cache[cache_key]

        headers = {"User-Agent": USER_AGENT}
        result: Optional[LyricsData] = None

        try:
            with httpx.Client(headers=headers, timeout=self._timeout, follow_redirects=True) as client:
                # 1. Try exact /api/get when artist & title are known
                if artist_clean:
                    params: dict[str, object] = {
                        "track_name": title_clean,
                        "artist_name": artist_clean,
                    }
                    if album.strip():
                        params["album_name"] = album.strip()
                    if duration_sec and duration_sec > 5:
                        params["duration"] = int(round(duration_sec))

                    resp = client.get(f"{LRCLIB_BASE}/get", params=params)
                    if resp.status_code == 200:
                        result = self._parse_lrclib_item(resp.json(), artist_clean, title_clean)

                # 2. Fallback to /api/search with cleaned title and artist
                if result is None or (not result.has_synced and not result.instrumental):
                    simplified_title = clean_track_title(title_clean)
                    simplified_artist = clean_artist_name(artist_clean) if artist_clean else ""

                    search_attempts: list[dict[str, str]] = []
                    if simplified_artist:
                        search_attempts.append(
                            {"track_name": simplified_title, "artist_name": simplified_artist}
                        )
                        search_attempts.append({"q": f"{simplified_artist} {simplified_title}"})
                    else:
                        search_attempts.append({"q": simplified_title})

                    best_candidate: Optional[LyricsData] = result
                    for attempt_params in search_attempts:
                        resp = client.get(f"{LRCLIB_BASE}/search", params=attempt_params)
                        if resp.status_code != 200:
                            continue
                        items = resp.json()
                        if not isinstance(items, list) or not items:
                            continue

                        chosen = self._pick_best_match(items, duration_sec)
                        if chosen:
                            parsed = self._parse_lrclib_item(chosen, artist_clean, title_clean)
                            if parsed.has_synced:
                                best_candidate = parsed
                                break
                            if best_candidate is None and (parsed.has_plain or parsed.instrumental):
                                best_candidate = parsed

                    result = best_candidate
        except Exception:
            result = None

        if result is None or (not result.has_synced and not result.has_plain and not result.instrumental):
            if fallback_plain.strip():
                result = LyricsData(
                    artist=artist_clean,
                    title=title_clean,
                    plain_text=fallback_plain.strip(),
                    duration_sec=duration_sec,
                    source="Shazam",
                    status_message="Letra sin sincronizar (Shazam)",
                )
            else:
                result = LyricsData(
                    artist=artist_clean,
                    title=title_clean,
                    duration_sec=duration_sec,
                    source="LRCLIB",
                    status_message="No se encontró letra para esta canción.",
                )

        self._cache_put(self._lyrics_cache, cache_key, result)
        return result

    def fetch_cover_bytes(self, cover_url: str) -> Optional[bytes]:
        """Download album art image bytes with caching."""
        if not cover_url:
            return None
        if cover_url in self._cover_cache:
            self._cover_cache.move_to_end(cover_url)
            return self._cover_cache[cover_url]

        try:
            with httpx.Client(
                headers={"User-Agent": USER_AGENT},
                timeout=self._timeout,
                follow_redirects=True,
            ) as client:
                resp = client.get(cover_url)
                if resp.status_code == 200 and resp.content:
                    self._cache_put(self._cover_cache, cover_url, resp.content)
                    return resp.content
        except Exception:
            pass
        return None

    def fetch_cover_by_metadata(
        self,
        artist: str,
        title: str,
        album: str = "",
    ) -> Optional[bytes]:
        """Fetch album cover via MusicBrainz + Cover Art Archive (Fortinet-compatible)."""
        clean_title = clean_track_title(title)
        clean_artist = clean_artist_name(artist) if artist.strip() else ""
        clean_album = clean_track_title(album) if album.strip() else ""
        if not clean_title and not clean_album:
            return None

        meta_key = f"{clean_artist.lower()}::{clean_album.lower() or clean_title.lower()}"
        if meta_key in self._cover_meta_cache:
            self._cover_meta_cache.move_to_end(meta_key)
            cached = self._cover_meta_cache[meta_key]
            return cached if cached else None

        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        release_ids: list[str] = []
        mb_ok = False

        def mb_get(client: httpx.Client, url: str, params: dict) -> Optional[httpx.Response]:
            for attempt in range(3):
                resp = client.get(url, params=params)
                if resp.status_code == 200:
                    return resp
                if resp.status_code == 503 and attempt < 2:
                    time.sleep(1.2 * (attempt + 1))
                    continue
                return resp
            return None

        try:
            with httpx.Client(headers=headers, timeout=self._timeout, follow_redirects=True) as client:
                if clean_album and clean_artist:
                    q = f'release:"{clean_album}" AND artist:"{clean_artist}"'
                    r = mb_get(
                        client,
                        "https://musicbrainz.org/ws/2/release/",
                        {"query": q, "fmt": "json", "limit": 5},
                    )
                    if r is not None and r.status_code == 200:
                        mb_ok = True
                        for rel in r.json().get("releases") or []:
                            rid = rel.get("id")
                            if rid and rid not in release_ids:
                                release_ids.append(rid)

                if not release_ids and clean_title:
                    if clean_artist:
                        q = f'recording:"{clean_title}" AND artist:"{clean_artist}"'
                    else:
                        q = clean_title
                    r = mb_get(
                        client,
                        "https://musicbrainz.org/ws/2/recording/",
                        {"query": q, "fmt": "json", "limit": 5},
                    )
                    if r is not None and r.status_code == 200:
                        mb_ok = True
                        for rec in r.json().get("recordings") or []:
                            for rel in rec.get("releases") or []:
                                rid = rel.get("id")
                                if rid and rid not in release_ids:
                                    release_ids.append(rid)
                                if len(release_ids) >= 4:
                                    break
                            if len(release_ids) >= 4:
                                break

                for rid in release_ids[:4]:
                    art_url = f"https://coverartarchive.org/release/{rid}/front-250"
                    img_resp = client.get(
                        art_url,
                        headers={"User-Agent": USER_AGENT},
                    )
                    if img_resp.status_code == 200 and img_resp.content:
                        self._cache_put(self._cover_meta_cache, meta_key, img_resp.content)
                        return img_resp.content
        except Exception:
            return None

        if mb_ok:
            self._cache_put(self._cover_meta_cache, meta_key, b"")
        return None

    def _pick_best_match(
        self,
        items: list[dict],
        target_duration: Optional[float],
    ) -> Optional[dict]:
        """Prefer items with syncedLyrics, matching duration closely if available."""
        def score(item: dict) -> tuple[int, float]:
            has_synced = 2 if item.get("syncedLyrics") else (1 if item.get("plainLyrics") else 0)
            dur = item.get("duration")
            if target_duration and isinstance(dur, (int, float)) and dur > 0:
                diff = abs(float(dur) - target_duration)
                dur_penalty = diff
            else:
                dur_penalty = 0.0
            return (has_synced, -dur_penalty)

        valid = [it for it in items if isinstance(it, dict)]
        if not valid:
            return None
        return max(valid, key=score)

    def _parse_lrclib_item(self, item: dict, artist: str, title: str) -> LyricsData:
        synced_raw = item.get("syncedLyrics") or ""
        plain_raw = item.get("plainLyrics") or ""
        instrumental = bool(item.get("instrumental", False))
        dur = item.get("duration")
        duration_sec = float(dur) if isinstance(dur, (int, float)) and dur > 0 else None

        synced_lines = parse_lrc(synced_raw)
        status_msg = ""
        if instrumental and not synced_lines and not plain_raw.strip():
            status_msg = "Pista instrumental"
        elif synced_lines:
            status_msg = "Letra sincronizada"
        elif plain_raw.strip():
            status_msg = "Letra sin sincronizar"

        return LyricsData(
            artist=artist,
            title=title,
            synced_lines=synced_lines,
            plain_text=plain_raw.strip(),
            instrumental=instrumental,
            duration_sec=duration_sec,
            source="LRCLIB",
            status_message=status_msg,
        )
