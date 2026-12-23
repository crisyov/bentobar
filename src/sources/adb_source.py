"""Android ADB media session detector & remote control (USB or Wireless ADB)."""

from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from typing import Optional

from src.models import MediaSourceType, PlaybackState, QueueTrackItem, TrackInfo

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_DESC_RE = re.compile(r"description=(.+)$", re.MULTILINE)
_META_SIZE_RE = re.compile(r"metadata:\s*size=\d+,\s*description=(.+)$", re.MULTILINE)
_STATE_RE = re.compile(
    r"state=PlaybackState\s*\{state=(?:[A-Z_]+\()?(\d+)\)?,\s*position=(-?\d+),\s*buffered position=-?\d+,\s*speed=([\d.-]+),\s*updated=(\d+)"
)
_STATE_SIMPLE_RE = re.compile(r"state=(?:[A-Z_]+\()?(\d+)\)?")
_DURATION_RE = re.compile(r"METADATA_KEY_DURATION\s*=\s*(\d+)")
_TITLE_RE = re.compile(r"METADATA_KEY_(?:DISPLAY_)?TITLE\s*=\s*(.+)")
_ARTIST_RE = re.compile(r"METADATA_KEY_(?:ALBUM_)?ARTIST\s*=\s*(.+)")
_ALBUM_RE = re.compile(r"METADATA_KEY_ALBUM\s*=\s*(.+)")
_ACTIVE_RE = re.compile(r"\bactive=(true|false)\b", re.IGNORECASE)
_CUSTOM_ACTIONS_RE = re.compile(r"custom actions=\[([^\]]*)\]", re.IGNORECASE)
_ACTION_NAME_RE = re.compile(r"Action:mName='([^,']+)")
_RATING_TYPE_RE = re.compile(r"\brating type=(\d+)\b", re.IGNORECASE)
_ACTIONS_MASK_RE = re.compile(r"\bactions=(\d+)\b")
_QUEUE_SIZE_RE = re.compile(r"queueTitle=[^\n]*?\bsize=(\d+)", re.IGNORECASE)
_SPLIT_MARKER = "__NUSA_SPLIT__"
_REMOTE_MEDIA_DEX = "/data/local/tmp/bentobar-media.dex"
_LIKED_OK_RE = re.compile(r"new_liked=(true|false)", re.IGNORECASE)

_LIKE_IGNORE_WORDS = (
    "radio", "aleatorio", "shuffle", "repetir", "repeat",
    "no me gusta", "dislike", "thumbs down", "thumb down",
)
_LIKE_REMOVE_WORDS = (
    "eliminar de", "quitar", "remove from", "remove thumb",
    "unlike", "unfavorite", "ya te gusta",
)
_LIKE_ADD_WORDS = (
    "agregar a", "añadir a", "anadir a", "add to",
    "thumbs up", "me gusta", "like", "guardar",
)


def find_media_helper_dex() -> Optional[Path]:
    """Locate bundled bentobar-media.dex (PyInstaller _MEIPASS, frozen dir, or repo assets)."""
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "assets" / "bentobar-media.dex")
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / "assets" / "bentobar-media.dex")
    candidates.append(Path(__file__).resolve().parent.parent.parent / "assets" / "bentobar-media.dex")
    for p in candidates:
        if p.exists():
            return p
    return None


def _parse_like_state(block: str) -> tuple[bool, bool]:
    """Inspect a dumpsys media_session block and return (can_like, is_liked)."""
    ca_m = _CUSTOM_ACTIONS_RE.search(block)
    if ca_m:
        raw_actions = ca_m.group(1)
        for name_m in _ACTION_NAME_RE.finditer(raw_actions):
            name_low = name_m.group(1).strip().lower()
            if any(w in name_low for w in _LIKE_IGNORE_WORDS):
                continue
            if any(w in name_low for w in _LIKE_REMOVE_WORDS):
                return (True, True)
            if any(w in name_low for w in _LIKE_ADD_WORDS):
                return (True, False)

    if "package=com.google.android.apps.youtube.music" in block.lower():
        return (True, False)
    rt_m = _RATING_TYPE_RE.search(block)
    if rt_m and rt_m.group(1) in ("1", "2"):
        return (True, False)
    return (False, False)


def find_adb_executable() -> Optional[str]:
    """Locate adb.exe (bundled inside EXE first, then PATH / WinGet / Android SDK)."""
    bundled_dirs: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled_dirs.append(Path(meipass) / "tools" / "adb" / "adb.exe")
    if getattr(sys, "frozen", False):
        bundled_dirs.append(Path(sys.executable).resolve().parent / "tools" / "adb" / "adb.exe")
    for b in bundled_dirs:
        if b.exists():
            return str(b)

    found = shutil.which("adb")
    if found:
        return found

    local_app = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        Path(local_app) / "Android" / "Sdk" / "platform-tools" / "adb.exe",
        Path(local_app)
        / "Microsoft"
        / "WinGet"
        / "Packages"
        / "Google.PlatformTools_Microsoft.Winget.Source_8wekyb3d8bbwe"
        / "platform-tools"
        / "adb.exe",
    ]
    for cand in candidates:
        if cand.exists():
            return str(cand)

    # Search WinGet packages folder dynamically if present
    winget_dir = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
    if winget_dir.exists():
        for match in winget_dir.glob("Google.PlatformTools*/platform-tools/adb.exe"):
            return str(match)
    return None


class AdbSource:
    """Polls Android media_session over ADB when a phone is connected."""

    def __init__(self) -> None:
        self._adb = find_adb_executable()
        self._last_device_check = 0.0
        self._connected_serial: Optional[str] = None
        self._last_conn_status: tuple[str, Optional[str]] = ("disconnected", None)
        self._model_cache: dict[str, str] = {}
        self._pushed_dex_serials: dict[str, int] = {}

    @property
    def available(self) -> bool:
        return self._adb is not None

    @property
    def adb_path(self) -> Optional[str]:
        return self._adb

    def _run(self, args: list[str], timeout: float = 2.0) -> Optional[str]:
        if not self._adb:
            return None
        try:
            res = subprocess.run(
                [self._adb, *args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                creationflags=_NO_WINDOW,
            )
            if res.returncode == 0:
                return res.stdout
            return None
        except Exception:
            return None

    def _run_with_status(self, args: list[str], timeout: float = 8.0) -> tuple[bool, str]:
        if not self._adb:
            return False, "No se encontró adb.exe en el sistema."
        try:
            res = subprocess.run(
                [self._adb, *args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                creationflags=_NO_WINDOW,
            )
            out = (res.stdout + "\n" + res.stderr).strip()
            return res.returncode == 0, out
        except Exception as exc:
            return False, str(exc)

    def pair_device(self, host_port: str, pairing_code: str) -> tuple[bool, str]:
        """Pair with an Android phone via Wireless Debugging (adb pair IP:PORT CODE)."""
        return self._run_with_status(["pair", host_port.strip(), pairing_code.strip()], timeout=10.0)

    def connect_device(self, host_port: str) -> tuple[bool, str]:
        """Connect to a paired Android phone over Wi-Fi (adb connect IP:PORT)."""
        ok, out = self._run_with_status(["connect", host_port.strip()], timeout=8.0)
        if ok and ("connected" in out.lower() or "already" in out.lower()):
            self._last_device_check = 0.0
            return True, out
        return False, out or "No se pudo conectar."

    def get_connection_status(self) -> tuple[str, Optional[str]]:
        """Return ('connected'|'unauthorized'|'disconnected'|'no_adb', serial)."""
        if not self._adb:
            return ("no_adb", None)

        now = time.monotonic()
        if now - self._last_device_check < 2.0 and self._last_conn_status[0] == "connected":
            return self._last_conn_status

        self._last_device_check = now
        out = self._run(["devices"], timeout=1.5)
        if not out:
            self._connected_serial = None
            self._last_conn_status = ("disconnected", None)
            return self._last_conn_status

        unauthorized_serial: Optional[str] = None
        for line in out.splitlines()[1:]:
            parts = line.strip().split()
            if len(parts) < 2:
                continue
            serial, state = parts[0], parts[1]
            if state == "device":
                self._connected_serial = serial
                self._last_conn_status = ("connected", serial)
                return self._last_conn_status
            if state == "unauthorized" and unauthorized_serial is None:
                unauthorized_serial = serial

        self._connected_serial = None
        if unauthorized_serial is not None:
            self._last_conn_status = ("unauthorized", unauthorized_serial)
        else:
            self._last_conn_status = ("disconnected", None)
        return self._last_conn_status

    def has_connected_device(self) -> Optional[str]:
        """Return first online ADB device serial or None."""
        status, serial = self.get_connection_status()
        return serial if status == "connected" else None

    def get_device_model(self, serial: str) -> str:
        """Return friendly phone model (e.g. 'Xiaomi 12 Lite') cached per serial."""
        if serial in self._model_cache:
            return self._model_cache[serial]
        out = self._run(
            ["-s", serial, "shell", "getprop ro.product.marketname; echo '|'; getprop ro.product.model"],
            timeout=1.5,
        )
        model = ""
        if out and "|" in out:
            market, raw_model = out.split("|", 1)
            model = market.strip() or raw_model.strip()
        elif out:
            model = out.strip()
        if model:
            self._model_cache[serial] = model
        return model

    def get_current_track(self) -> Optional[TrackInfo]:
        """Read active media session and exact uptime clock from connected Android device."""
        serial = self.has_connected_device()
        if not serial:
            return None

        cmd = f"cat /proc/uptime; echo {_SPLIT_MARKER}; dumpsys media_session"
        out = self._run(["-s", serial, "shell", cmd], timeout=2.5)
        if not out:
            self._connected_serial = None
            self._last_device_check = 0.0
            return None

        phone_uptime_ms: Optional[float] = None
        dump_text = out
        if _SPLIT_MARKER in out:
            uptime_part, dump_text = out.split(_SPLIT_MARKER, 1)
            tokens = uptime_part.strip().split()
            if tokens:
                try:
                    phone_uptime_ms = float(tokens[0]) * 1000.0
                except ValueError:
                    phone_uptime_ms = None

        label = self.get_device_model(serial) or "Celular (ADB)"
        return self._parse_media_session_dump(
            dump_text,
            phone_uptime_ms=phone_uptime_ms,
            source_label=label,
        )

    def _parse_media_session_dump(
        self,
        dump: str,
        phone_uptime_ms: Optional[float] = None,
        source_label: str = "Celular (ADB)",
    ) -> Optional[TrackInfo]:
        """Extract active session (state=3 playing or state=2 paused) from dumpsys."""
        stack_idx = dump.find("Sessions Stack")
        body = dump[stack_idx:] if stack_idx != -1 else dump

        # Split by indented session headers (e.g. "    spotify-media-session com.spotify.music/... (userId=0)")
        blocks = re.split(r"\n(?=\s{2,8}\S+\s+\S+\s+\(userId=\d+\))", body)

        best_candidate: Optional[tuple[tuple[int, int], TrackInfo]] = None

        for block in blocks:
            state_match = _STATE_RE.search(block)
            updated_ms = 0
            if state_match:
                state_num = int(state_match.group(1))
                pos_ms = max(0, int(state_match.group(2)))
                speed = float(state_match.group(3))
                updated_ms = int(state_match.group(4))
            else:
                simple = _STATE_SIMPLE_RE.search(block)
                if not simple:
                    continue
                state_num = int(simple.group(1))
                pos_ms = 0
                speed = 1.0 if state_num == 3 else 0.0

            if state_num not in (2, 3):
                continue

            active_m = _ACTIVE_RE.search(block)
            is_active = True if active_m is None else (active_m.group(1).lower() == "true")
            if not is_active and state_num != 3:
                continue

            title = ""
            artist = ""
            album = ""

            t_m = _TITLE_RE.search(block)
            if t_m:
                title = t_m.group(1).strip()
            a_m = _ARTIST_RE.search(block)
            if a_m:
                artist = a_m.group(1).strip()
            al_m = _ALBUM_RE.search(block)
            if al_m:
                album = al_m.group(1).strip()

            # Android often summarizes metadata as: metadata: size=4, description=Title, Artist, Album
            if not title:
                meta_m = _META_SIZE_RE.search(block) or _DESC_RE.search(block)
                if meta_m:
                    desc = meta_m.group(1).strip()
                    if desc and desc.lower() != "null":
                        parts = [p.strip() for p in desc.split(",")]
                        if len(parts) >= 3:
                            title = parts[0]
                            artist = ", ".join(p for p in parts[1:-1] if p and p.lower() != "null")
                            album = "" if parts[-1].lower() == "null" else parts[-1]
                        elif len(parts) == 2:
                            title = parts[0]
                            artist = "" if parts[1].lower() == "null" else parts[1]
                        elif parts:
                            title = parts[0]

            if not title or title.lower() == "null":
                continue

            dur_m = _DURATION_RE.search(block)
            duration_sec = int(dur_m.group(1)) / 1000.0 if dur_m else 0.0

            live_pos_ms = float(pos_ms)
            if state_num == 3 and updated_ms > 0 and phone_uptime_ms is not None:
                delta_ms = phone_uptime_ms - float(updated_ms)
                if 0.0 <= delta_ms <= 3_600_000.0:
                    live_pos_ms += delta_ms * max(0.25, speed)

            position_sec = max(0.0, live_pos_ms / 1000.0)
            if duration_sec > 0:
                position_sec = min(position_sec, duration_sec)

            pb_state = PlaybackState.PLAYING if state_num == 3 else PlaybackState.PAUSED
            can_like, is_liked = _parse_like_state(block)
            block_low = block.lower()
            is_streaming_app = (
                "package=com.spotify.music" in block_low
                or "package=com.google.android.apps.youtube.music" in block_low
            )
            mask_m = _ACTIONS_MASK_RE.search(block)
            actions_mask = int(mask_m.group(1)) if mask_m else 0
            q_m = _QUEUE_SIZE_RE.search(block)
            queue_size = int(q_m.group(1)) if q_m else 0
            ca_m = _CUSTOM_ACTIONS_RE.search(block)
            ca_low = ca_m.group(1).lower() if ca_m else ""

            can_seek = bool(actions_mask & 256) or is_streaming_app
            can_shuffle = (
                bool(actions_mask & 2097152)
                or ("shuffle" in ca_low or "aleatorio" in ca_low)
                or is_streaming_app
            )
            can_repeat = (
                bool(actions_mask & 262144)
                or ("repeat" in ca_low or "repetir" in ca_low)
                or is_streaming_app
            )
            has_queue = (queue_size > 0) or bool(actions_mask & 4096)

            track = TrackInfo(
                title=title,
                artist=artist if artist.lower() != "null" else "",
                album=album if album.lower() != "null" else "",
                duration_sec=duration_sec,
                position_sec=position_sec,
                playback_state=pb_state,
                source=MediaSourceType.ADB,
                source_label=source_label,
                can_control=True,
                can_like=can_like,
                is_liked=is_liked,
                can_seek=can_seek,
                can_shuffle=can_shuffle,
                can_repeat=can_repeat,
                has_queue=has_queue,
            )

            score = (1 if pb_state == PlaybackState.PLAYING else 0, 1 if is_active else 0)
            if best_candidate is None or score > best_candidate[0]:
                best_candidate = (score, track)
            if score == (1, 1):
                break

        return best_candidate[1] if best_candidate else None

    def send_command(self, action: str) -> bool:
        """Send media keyevent to the connected Android phone."""
        serial = self.has_connected_device()
        if not serial:
            return False
        key_map = {
            "play_pause": "85",
            "next": "87",
            "prev": "88",
        }
        keycode = key_map.get(action)
        if not keycode:
            return False
        res = self._run(["-s", serial, "shell", "input", "keyevent", keycode], timeout=2.0)
        if res is not None:
            return True
        if action in ("next", "prev"):
            t_act = "next" if action == "next" else "previous"
            ok, _out = self._run_media_helper(serial, ["transport", t_act], timeout=4.0)
            return ok
        return False

    def _run_media_helper(
        self,
        serial: str,
        cmd_args: list[str],
        timeout: float = 4.5,
    ) -> tuple[bool, str]:
        if not self._ensure_media_helper_pushed(serial):
            return False, "No se pudo copiar bentobar-media.dex al celular."
        cmd = f"CLASSPATH={_REMOTE_MEDIA_DEX} app_process / BentoMediaAction " + " ".join(cmd_args)
        return self._run_with_status(["-s", serial, "shell", cmd], timeout=timeout)

    def _ensure_media_helper_pushed(self, serial: str) -> bool:
        """Ensure assets/bentobar-media.dex is present on the connected device."""
        dex = find_media_helper_dex()
        if dex is None or not dex.exists():
            return False
        local_size = dex.stat().st_size
        if self._pushed_dex_serials.get(serial) == local_size:
            return True

        stat_out = self._run(
            ["-s", serial, "shell", f"wc -c < {_REMOTE_MEDIA_DEX} 2>/dev/null || echo 0"],
            timeout=2.5,
        )
        remote_size = 0
        if stat_out:
            tok = stat_out.strip().split()
            if tok and tok[0].isdigit():
                remote_size = int(tok[0])
        if remote_size == local_size:
            self._pushed_dex_serials[serial] = local_size
            return True

        ok, _out = self._run_with_status(
            ["-s", serial, "push", str(dex), _REMOTE_MEDIA_DEX],
            timeout=6.0,
        )
        if ok:
            self._pushed_dex_serials[serial] = local_size
            return True
        return False

    def toggle_like(self) -> tuple[bool, Optional[bool], str]:
        """Toggle Like/Save state on the active Android media session via BentoMediaAction."""
        serial = self.has_connected_device()
        if not serial:
            return False, None, "No hay celular conectado por ADB."
        ok, out = self._run_media_helper(serial, ["toggle_like"], timeout=4.5)
        if ok and out.startswith("OK "):
            m = _LIKED_OK_RE.search(out)
            new_liked = (m.group(1).lower() == "true") if m else None
            return True, new_liked, out
        return False, None, out or "No se pudo cambiar el estado de Me gusta."

    def seek_to(self, position_sec: float) -> bool:
        """Seek active Android media session to `position_sec` seconds."""
        serial = self.has_connected_device()
        if not serial:
            return False
        pos_ms = max(0, int(round(position_sec * 1000.0)))
        ok, out = self._run_media_helper(serial, ["seek", str(pos_ms)], timeout=4.0)
        return ok and out.startswith("OK ")

    def toggle_shuffle(self) -> bool:
        """Toggle shuffle mode on the active Android media session."""
        serial = self.has_connected_device()
        if not serial:
            return False
        ok, out = self._run_media_helper(serial, ["toggle_shuffle"], timeout=4.0)
        return ok and out.startswith("OK ")

    def toggle_repeat(self) -> bool:
        """Cycle repeat mode on the active Android media session."""
        serial = self.has_connected_device()
        if not serial:
            return False
        ok, out = self._run_media_helper(serial, ["toggle_repeat"], timeout=4.0)
        return ok and out.startswith("OK ")

    def get_queue(self) -> list[QueueTrackItem]:
        """Fetch upcoming media queue items from the active Android session."""
        serial = self.has_connected_device()
        if not serial:
            return []
        ok, out = self._run_media_helper(serial, ["queue"], timeout=5.0)
        if not ok or not out:
            return []
        items: list[QueueTrackItem] = []
        for line in out.splitlines():
            if not line.startswith("QITEM\t"):
                continue
            parts = line.split("\t", 4)
            if len(parts) < 4:
                continue
            try:
                qid = int(parts[1])
            except ValueError:
                continue
            is_active = parts[2] == "1"
            title = parts[3].strip()
            artist = parts[4].strip() if len(parts) >= 5 else ""
            if title:
                items.append(
                    QueueTrackItem(
                        queue_id=qid,
                        title=title,
                        artist=artist,
                        is_active=is_active,
                    )
                )
        return items

    def play_queue_item(self, queue_id: int) -> bool:
        """Skip directly to a queue item ID on the connected Android phone."""
        serial = self.has_connected_device()
        if not serial:
            return False
        ok, out = self._run_media_helper(serial, ["play_queue_item", str(int(queue_id))], timeout=4.0)
        return ok and out.startswith("OK ")
