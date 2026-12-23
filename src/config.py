"""Configuration persistence for BentoBar."""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class AppConfig:
    """User-configurable settings persisted to JSON."""

    clock_24h: bool = False
    source_mode: str = "usb_pc"  # "usb_pc" | "adb" | "smtc" | "auto" | "bt_audio"
    monitor_index: int = 0
    pinned: bool = False
    lyrics_offset_sec: float = 0.0
    adb_last_host: str = ""
    visible: bool = True
    auto_hide_minutes: int = 2
    auto_hide_on_browser: bool = True
    capture_notifications: bool = True
    suppress_windows_toasts: bool = True
    floating_lyrics_x: int = -1
    floating_lyrics_y: int = -1
    floating_lyrics_w: int = 460
    floating_lyrics_h: int = 220
    floating_lyrics_opacity: float = 0.48
    romanize_lyrics: bool = True
    phone_audio_mode: str = "usb"  # "usb" | "bluetooth" | "off"
    bt_audio_device_id: str = ""
    bt_audio_device_name: str = ""
    notch_scale: str = "auto"  # "auto" | "small" | "medium" | "large" | "xlarge"


def get_config_path() -> Path:
    """Return the path to config.json in %APPDATA%\\BentoBar, migrating legacy NusaMusicNotch."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        base = Path(appdata) / "BentoBar"
        try:
            base.mkdir(parents=True, exist_ok=True)
            cfg_file = base / "config.json"
            if not cfg_file.exists():
                legacy = Path(appdata) / "NusaMusicNotch" / "config.json"
                if legacy.exists():
                    try:
                        shutil.copy2(legacy, cfg_file)
                    except OSError:
                        pass
            return cfg_file
        except OSError:
            pass
    local_base = Path(__file__).resolve().parent.parent
    return local_base / "config.json"


def load_config() -> AppConfig:
    """Load persisted configuration or return defaults on missing/corrupt file."""
    path = get_config_path()
    if not path.exists():
        return AppConfig()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        cfg = AppConfig()
        for key, value in raw.items():
            if hasattr(cfg, key):
                setattr(cfg, key, value)
        return cfg
    except Exception:
        return AppConfig()


def save_config(cfg: AppConfig) -> None:
    """Save configuration to disk safely."""
    path = get_config_path()
    try:
        path.write_text(json.dumps(asdict(cfg), indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
