"""Configuration persistence for BentoBar."""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import asdict, dataclass, field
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

    # Sakura Edition appearance, animation, clock, lyrics, notifications & performance
    theme_mode: str = "SakuraDark"  # "SakuraDark" | "SakuraLight" | "System"
    accent_color: str = ""  # "" uses theme default
    bar_opacity: float = 0.96
    corner_radius: int = 22
    show_brand_icon: bool = True
    enable_transparency: bool = True
    animations_enabled: bool = True
    animation_speed: float = 1.0
    sakura_petals: bool = True
    equalizer_enabled: bool = True
    reduced_motion: bool = False
    hover_delay_ms: int = 160
    clock_show_seconds: bool = False
    clock_show_date: bool = True
    clock_show_weekday: bool = True
    start_minimized: bool = False
    lyrics_enabled: bool = True
    lyrics_display_mode: str = "both"  # "both" | "original" | "romaji"
    lyrics_font_size: int = 15
    lyrics_alignment: str = "center"  # "center" | "left"
    notif_duration_sec: int = 6
    notif_hide_content: bool = False
    notif_muted_apps: list[str] = field(default_factory=list)
    performance_mode: str = "Balanced"  # "Balanced" | "LowPower"
    hide_in_fullscreen: bool = True
    reduce_effects_in_games: bool = True
    pause_hidden_animations: bool = True


def _validate_config(cfg: AppConfig) -> AppConfig:
    """Clamp numeric settings and sanitize enum strings for backward compatibility."""
    if cfg.theme_mode not in ("SakuraDark", "SakuraLight", "System"):
        cfg.theme_mode = "SakuraDark"
    if cfg.notch_scale not in ("auto", "small", "medium", "large", "xlarge"):
        cfg.notch_scale = "auto"
    if cfg.source_mode not in ("usb_pc", "adb", "smtc", "auto", "bt_audio"):
        cfg.source_mode = "usb_pc"
    if cfg.phone_audio_mode not in ("usb", "bluetooth", "off"):
        cfg.phone_audio_mode = "usb"
    if cfg.lyrics_display_mode not in ("both", "original", "romaji"):
        cfg.lyrics_display_mode = "both"
    if cfg.lyrics_alignment not in ("center", "left"):
        cfg.lyrics_alignment = "center"
    if cfg.performance_mode not in ("Balanced", "LowPower"):
        cfg.performance_mode = "Balanced"

    cfg.bar_opacity = max(0.70, min(1.0, float(cfg.bar_opacity)))
    cfg.corner_radius = max(12, min(28, int(cfg.corner_radius)))
    cfg.animation_speed = max(0.5, min(2.0, float(cfg.animation_speed)))
    cfg.hover_delay_ms = max(0, min(600, int(cfg.hover_delay_ms)))
    cfg.lyrics_font_size = max(11, min(24, int(cfg.lyrics_font_size)))
    cfg.notif_duration_sec = max(2, min(20, int(cfg.notif_duration_sec)))
    cfg.floating_lyrics_opacity = max(0.15, min(0.92, float(cfg.floating_lyrics_opacity)))
    cfg.auto_hide_minutes = max(0, min(60, int(cfg.auto_hide_minutes)))
    if not isinstance(cfg.notif_muted_apps, list):
        cfg.notif_muted_apps = []
    else:
        cfg.notif_muted_apps = [str(a).strip() for a in cfg.notif_muted_apps if str(a).strip()]
    return cfg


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
        if isinstance(raw, dict):
            for key, value in raw.items():
                if hasattr(cfg, key):
                    setattr(cfg, key, value)
        return _validate_config(cfg)
    except Exception:
        return AppConfig()


def save_config(cfg: AppConfig) -> None:
    """Save configuration to disk safely."""
    path = get_config_path()
    try:
        _validate_config(cfg)
        path.write_text(json.dumps(asdict(cfg), indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
