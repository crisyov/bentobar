"""Core verification tests for NusaMusic Notch."""

from __future__ import annotations

import io
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import wave

import numpy as np

from src.lyrics.lrc_parser import find_active_line_index, parse_lrc
from src.lyrics.lrclib_client import LrcLibClient, clean_track_title
from src.lyrics.romanizer import romanize_line
from src.models import NotificationItem
from src.utils.updater import _clean_subprocess_env, build_swap_ps1_script, parse_version
from src.utils.window_detector import has_tab_overlapping_band, is_browser_behind_notch_hwnd
from src.sources.adb_source import AdbSource, find_media_helper_dex
from src.sources.audio_recognizer import AudioLoopbackRecognizer
from src.sources.bt_audio_receiver import BtAudioReceiver
from src.sources.phone_audio_manager import PhoneAudioManager
from src.sources.smtc_source import SmtcSource, get_smtc_track_sync
from src.sources.usb_audio_bridge import find_scrcpy_server
from src.sources.win_notifications import (
    WindowsNotificationMonitor,
    _UiaNotificationHandler,
    extract_teams_notification_texts,
    filetime_to_local_str,
    friendly_app_info,
    parse_toast_xml,
)


def test_lrc_parser_and_offset() -> None:
    sample = """
[ar:Test Artist]
[ti:Test Song]
[00:05.50]Line one
[00:10.00][00:25.250]Chorus line
[00:15.0]Line three
"""
    lines = parse_lrc(sample)
    assert len(lines) == 4, f"Expected 4 lines, got {len(lines)}"
    assert abs(lines[0].time_sec - 5.5) < 1e-6
    assert abs(lines[2].time_sec - 15.0) < 1e-6
    assert abs(lines[3].time_sec - 25.25) < 1e-6

    assert find_active_line_index(lines, 4.0) == -1
    assert find_active_line_index(lines, 6.0) == 0
    assert find_active_line_index(lines, 11.0) == 1
    assert find_active_line_index(lines, 9.6, offset_sec=0.5) == 1
    print("[PASS] LRC parser & offset lookup")


def test_lrclib_live_fetch() -> None:
    assert clean_track_title("The Chain (2004 Remaster) [Official Audio]") == "The Chain"
    assert clean_track_title("Brinca - Spotify Singles") == "Brinca"
    client = LrcLibClient()
    lyrics = client.fetch_lyrics("Fleetwood Mac", "The Chain")
    assert lyrics.has_synced or lyrics.has_plain, f"Expected lyrics from LRCLIB, got: {lyrics.status_message}"
    assert lyrics.duration_sec is not None and lyrics.duration_sec > 100
    print(f"[PASS] LRCLIB live fetch: synced={len(lyrics.synced_lines)} lines, duration={lyrics.duration_sec}s")


def test_wasapi_loopback_and_wav() -> None:
    import pyaudiowpatch as pyaudio
    from shazamio import Shazam

    rec = AudioLoopbackRecognizer()
    assert rec.available, "PyAudioWPatch or ShazamIO not available"

    pa = pyaudio.PyAudio()
    try:
        loopback = rec._find_default_loopback(pa)
        assert loopback is not None, "No WASAPI loopback device found"
        print(
            f"[PASS] WASAPI loopback found: {loopback['name']} "
            f"({loopback['defaultSampleRate']} Hz, {loopback['maxInputChannels']} ch)"
        )
    finally:
        pa.terminate()

    # Build a 2-second 440Hz sine wave WAV in memory and verify Shazam instance creation
    rate = 48000
    t = np.linspace(0, 2.0, rate * 2, endpoint=False)
    pcm = (np.sin(2 * math.pi * 440.0 * t) * 8000).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm.tobytes())
    wav_bytes = buf.getvalue()
    assert len(wav_bytes) > 44
    _ = Shazam()
    print("[PASS] In-memory WAV creation & Shazam initialization")


def test_smtc_query() -> None:
    smtc = SmtcSource()
    assert smtc.available, "WinRT SMTC not available"
    track = get_smtc_track_sync(smtc)
    print(f"[PASS] WinRT SMTC query executed (active track: {track.title if track else 'None'})")


def test_adb_parser() -> None:
    adb = AdbSource()
    sample_dump = """
Sessions Stack - have 1 sessions:
  com.spotify.music media_session/123 (userId=0)
    ownerPid=100, ownerUid=1000, userId=0
    state=PlaybackState {state=3, position=45000, buffered position=0, speed=1.0, updated=12345}
    metadata: size=3, description=Blinding Lights, The Weeknd, After Hours
    METADATA_KEY_DURATION = 200040
"""
    parsed = adb._parse_media_session_dump(sample_dump, phone_uptime_ms=22345.0, source_label="Xiaomi 12 Lite")
    assert parsed is not None
    assert parsed.title == "Blinding Lights"
    assert parsed.artist == "The Weeknd"
    assert parsed.source_label == "Xiaomi 12 Lite"
    assert abs(parsed.duration_sec - 200.04) < 0.01
    # 45000ms + (22345 - 12345)ms = 55000ms = 55.0s
    assert abs(parsed.position_sec - 55.0) < 0.01

    xiaomi_dump = """
  Sessions Stack - have 1 sessions:
    spotify-media-session com.spotify.music/spotify-media-session (userId=0)
      ownerPid=13060, ownerUid=10405, userId=0
      package=com.spotify.music
      active=true
      state=PlaybackState {state=PLAYING(3), position=1071, buffered position=0, speed=1.0, updated=51636729, actions=142259}
      metadata: size=20, description=Forever Young, BLACKPINK, SQUARE UP
"""
    xp = adb._parse_media_session_dump(xiaomi_dump, phone_uptime_ms=51784860.0, source_label="Xiaomi 12 Lite")
    assert xp is not None
    assert xp.title == "Forever Young"
    assert xp.artist == "BLACKPINK"
    assert xp.album == "SQUARE UP"
    assert xp.playback_state.value == "playing"
    # 1.071s + (51784.86 - 51636.729)s = 149.202s
    assert abs(xp.position_sec - 149.202) < 0.05

    multi_dump = """
  Sessions Stack - have 1 sessions:
    com.spotify.music/1 (userId=0)
      active=true
      state=PlaybackState {state=PLAYING(3), position=14000, buffered position=0, speed=1.0, updated=1000}
      metadata: size=20, description=Linea Del Perreo, Uzielito Mix, Yeri Mua, El Jordan 23, Dj Kiire, Linea Del Perreo
"""
    mp = adb._parse_media_session_dump(multi_dump, phone_uptime_ms=1000.0, source_label="Xiaomi 12 Lite")
    assert mp is not None
    assert mp.title == "Linea Del Perreo"
    assert mp.artist == "Uzielito Mix, Yeri Mua, El Jordan 23, Dj Kiire"
    assert mp.album == "Linea Del Perreo"

    sp_unliked = """
  Sessions Stack - have 1 sessions:
    spotify-media-session com.spotify.music/spotify-media-session (userId=0)
      package=com.spotify.music
      active=true
      rating type=2
      state=PlaybackState {state=PLAYING(3), position=1000, buffered position=0, speed=1.0, updated=1000, actions=142260, custom actions=[Action:mName='Agregar a la colección, mIcon=1, Action:mName='Iniciar radio, mIcon=2]}
      metadata: size=21, description=Dance All Night, FOVOS, Dance All Night
      queueTitle=Play Queue, size=35
"""
    sp1 = adb._parse_media_session_dump(sp_unliked, phone_uptime_ms=1000.0)
    assert sp1 is not None and sp1.can_like is True and sp1.is_liked is False
    assert sp1.can_seek is True and sp1.can_shuffle is True and sp1.can_repeat is True and sp1.has_queue is True

    sp_liked = sp_unliked.replace("Agregar a la colección", "Eliminar de la colección")
    sp2 = adb._parse_media_session_dump(sp_liked, phone_uptime_ms=1000.0)
    assert sp2 is not None and sp2.can_like is True and sp2.is_liked is True

    yt_unliked = """
  Sessions Stack - have 1 sessions:
    YouTubeMusic com.google.android.apps.youtube.music/1 (userId=0)
      package=com.google.android.apps.youtube.music
      active=true
      state=PlaybackState {state=PLAYING(3), position=1000, buffered position=0, speed=1.0, updated=1000, custom actions=[Action:mName='Thumbs up, mIcon=1, Action:mName='Thumbs down, mIcon=2]}
      metadata: size=10, description=Test Track, Test Artist, Test Album
"""
    yt1 = adb._parse_media_session_dump(yt_unliked, phone_uptime_ms=1000.0)
    assert yt1 is not None and yt1.can_like is True and yt1.is_liked is False

    yt_liked = yt_unliked.replace("Thumbs up", "Remove thumbs up")
    yt2 = adb._parse_media_session_dump(yt_liked, phone_uptime_ms=1000.0)
    assert yt2 is not None and yt2.can_like is True and yt2.is_liked is True

    no_like_dump = """
  Sessions Stack - have 1 sessions:
    generic com.example.player/1 (userId=0)
      package=com.example.player
      active=true
      state=PlaybackState {state=PLAYING(3), position=1000, buffered position=0, speed=1.0, updated=1000, custom actions=[Action:mName='Iniciar radio, mIcon=1]}
      metadata: size=3, description=Podcast Ep 1, Host, Show
"""
    nl = adb._parse_media_session_dump(no_like_dump, phone_uptime_ms=1000.0)
    assert nl is not None and nl.can_like is False and nl.is_liked is False

    dex = find_media_helper_dex()
    assert dex is not None and dex.exists() and dex.stat().st_size > 500, "bentobar-media.dex missing"
    print("[PASS] ADB media_session parser + like state & bentobar-media.dex")


def test_cover_art_metadata_fetch() -> None:
    from PIL import Image

    client = LrcLibClient(timeout_sec=10.0)
    samples = [
        ("Fleetwood Mac", "The Chain", "Rumours"),
        ("Uzielito Mix, Yeri Mua, El Jordan 23, Dj Kiire", "Linea Del Perreo", "Linea Del Perreo"),
        ("Yeri Mua, El Bogueto, Uzielito Mix", "Brinca - Spotify Singles", "Brinca - Spotify Singles"),
    ]
    sizes: list[str] = []
    for artist, title, album in samples:
        data = client.fetch_cover_by_metadata(artist, title, album)
        assert data is not None and len(data) > 1500, f"Expected cover bytes for {title}"
        assert data.startswith(b"\xff\xd8\xff") or data.startswith(
            b"\x89PNG\r\n\x1a\n"
        ), f"Expected JPEG/PNG bytes for {title}"
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        sizes.append(f"{title}={len(data)}B")
    print(f"[PASS] Cover art metadata fetch ({', '.join(sizes)})")


def test_windows_notifications_parser() -> None:
    xml_payload = """<toast><visual><binding template="ToastGeneric"><text>Juan Pérez</text><text>¿Revisamos el ticket?</text></binding></visual></toast>"""
    title, body, _ = parse_toast_xml(xml_payload)
    assert title == "Juan Pérez"
    assert body == "¿Revisamos el ticket?"

    app_name, color = friendly_app_info("MSTeams_8wekyb3d8bbwe!MSTeams")
    assert app_name == "Microsoft Teams"
    assert color.startswith("#")

    wa_name, _ = friendly_app_info("5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App")
    assert wa_name == "WhatsApp"

    ls_name, ls_color = friendly_app_info("NotifyIconGeneratedAumid", "Lightshot")
    assert ls_name == "Lightshot"
    assert ls_color == "#A855F7"

    edge_name, edge_color = friendly_app_info("Microsoft.MicrosoftEdge.Stable_8wekyb3d8bbwe!App")
    assert edge_name == "Microsoft Edge"
    assert edge_color == "#00A4EF"

    generic_name, _ = friendly_app_info("NotifyIconGeneratedAumid", "AppPrueba")
    assert generic_name == "AppPrueba"

    assert isinstance(is_browser_behind_notch_hwnd(0), bool)

    # Tab overlap geometry tests (1920px wide screen, collapsed notch centered ~827..1093)
    edge_3_tabs = [(32, 0, 288, 41), (271, 0, 527, 41), (510, 0, 766, 41)]
    assert not has_tab_overlapping_band(edge_3_tabs, 827, 1093, -12, 48)
    edge_4_tabs = edge_3_tabs + [(750, 0, 1006, 41)]
    assert has_tab_overlapping_band(edge_4_tabs, 827, 1093, -12, 48)
    explorer_4_tabs = [(8, 0, 248, 32), (248, 0, 488, 32), (488, 0, 728, 32), (724, 0, 972, 32)]
    assert has_tab_overlapping_band(explorer_4_tabs, 827, 1093, -12, 48)
    lower_page_tabs = [(850, 300, 1050, 340)]
    assert not has_tab_overlapping_band(lower_page_tabs, 827, 1093, -12, 48)

    t_str = filetime_to_local_str(134417394439058444, clock_24h=True)
    assert ":" in t_str

    mon = WindowsNotificationMonitor(enabled=True, suppress_windows_toasts=False)
    if mon._db_path.exists():
        mon._poll_once()
        items, _ = mon.get_snapshot()
        print(f"[PASS] Windows notifications parser + wpndatabase.db read ({len(items)} items)")
    else:
        print("[PASS] Windows notifications XML & app mapping parser")

    # Teams UIA text filtering & external injection dedup
    t_title, t_body = extract_teams_notification_texts(
        ["Microsoft Teams", "María López", "Hola, ¿tienes un minuto?", "Responder", "Cerrar"]
    )
    assert t_title == "María López"
    assert t_body == "Hola, ¿tienes un minuto?"

    ext = NotificationItem(
        notif_id=-1,
        app_id="MSTeams",
        app_name="Microsoft Teams",
        app_color="#7B83EB",
        title=t_title,
        body=t_body,
        timestamp_str="12:40 PM",
    )
    mon.inject_external_notification(ext)
    mon.inject_external_notification(ext)  # duplicate ignored
    snap_items, _ = mon.get_snapshot()
    assert snap_items[0].title == "María López"

    uia_handler = _UiaNotificationHandler()
    assert uia_handler.init_com_uia()
    scanned = uia_handler.scan_once(capture_enabled=True, suppress_toasts=False)
    uia_handler.uninit_com()
    assert isinstance(scanned, int)
    print("[PASS] UIA Teams capture + multi-monitor toast handler OK")


def test_phone_audio_bridge_components() -> None:
    srv = find_scrcpy_server()
    assert srv is not None and srv.exists() and srv.stat().st_size > 500_000, "scrcpy-server-v5.1 missing"

    bt = BtAudioReceiver()
    assert bt.available, "WinRT AudioPlaybackConnection should be available"
    bt.stop()

    mgr = PhoneAudioManager(mode="off")
    mgr.start()
    assert mgr.mode == "off"
    assert mgr.state == "off"
    mgr.stop()
    print(f"[PASS] Phone audio bridge components (scrcpy={srv.name}, BT WinRT=True)")


def test_romanizer() -> None:
    jp = romanize_line("夜に駆ける")
    assert "yoru" in jp and "kake" in jp, f"Unexpected JP romanization: {jp}"

    jp_mix = romanize_line("きみと together!")
    assert "kimi" in jp_mix and "together!" in jp_mix, f"Unexpected JP mixed: {jp_mix}"

    kr = romanize_line("영원히")
    assert kr.lower() == "yeongwonhi", f"Unexpected KR romanization: {kr}"

    kr_mix = romanize_line("Forever Young, 영원히")
    assert kr_mix == "Forever Young, yeongwonhi", f"Unexpected KR mixed: {kr_mix}"

    assert romanize_line("Hello world") == ""
    assert romanize_line("Hola mundo") == ""
    print(f"[PASS] Offline romanizer (JP='{jp}', KR='{kr}')")


def test_updater_version_parsing() -> None:
    assert parse_version("v1.0.0") == (1, 0, 0)
    assert parse_version("v1.2.10") > parse_version("1.2.2")
    assert parse_version("2.0.0") > parse_version("v1.9.9")

    old_mei = os.environ.get("_MEIPASS2")
    old_pyi = os.environ.get("_PYI_ARCHIVE_FILE")
    try:
        os.environ["_MEIPASS2"] = "C:\\Temp\\_MEI123"
        os.environ["_PYI_ARCHIVE_FILE"] = "C:\\Temp\\BentoBar.exe"
        cleaned = _clean_subprocess_env()
        assert "_MEIPASS2" not in cleaned
        assert "_PYI_ARCHIVE_FILE" not in cleaned
    finally:
        if old_mei is None:
            os.environ.pop("_MEIPASS2", None)
        else:
            os.environ["_MEIPASS2"] = old_mei
        if old_pyi is None:
            os.environ.pop("_PYI_ARCHIVE_FILE", None)
        else:
            os.environ["_PYI_ARCHIVE_FILE"] = old_pyi

    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        target_bin = td_path / "BentoBar.exe"
        new_bin = td_path / "BentoBar_new.exe"
        log_file = td_path / "swap.log"
        ps1_file = td_path / "swap.ps1"
        target_bin.write_bytes(b"OLD_VERSION")
        new_bin.write_bytes(b"NEW_VERSION_DATA")
        with open(ps1_file, "w", encoding="utf-8", newline="\r\n") as pf:
            pf.write(build_swap_ps1_script())

        res = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(ps1_file),
                "-OldPid",
                "999999",
                "-NewExe",
                str(new_bin),
                "-TargetExe",
                str(target_bin),
                "-LogFile",
                str(log_file),
                "-SkipLaunch",
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert res.returncode == 0, f"Swap PS1 failed: {res.stderr}"
        assert target_bin.read_bytes() == b"NEW_VERSION_DATA"
        assert not new_bin.exists()
        assert not ps1_file.exists()
        assert "Replaced executable" in log_file.read_text(encoding="utf-8")

    print("[PASS] GitHub updater version parsing & PowerShell EXE swapper")


def test_visualizer_and_spectrum() -> None:
    from PySide6.QtWidgets import QApplication
    from src.ui.widgets import MusicVisualizerWidget

    zeros = AudioLoopbackRecognizer._compute_spectrum_bands(np.array([], dtype=np.float32), 48000, 16)
    assert len(zeros) == 16 and all(v == 0.0 for v in zeros)

    t = np.linspace(0, 0.05, 2400, endpoint=False)
    sine = (np.sin(2 * math.pi * 440.0 * t) * 0.6).astype(np.float32)
    bands = AudioLoopbackRecognizer._compute_spectrum_bands(sine, 48000, 16)
    assert len(bands) == 16
    assert all(0.0 <= b <= 1.0 for b in bands)
    assert max(bands) > 0.1, f"Expected non-zero spectrum energy, got {bands}"

    _ = QApplication.instance() or QApplication([])
    viz = MusicVisualizerWidget(num_bars=32)

    # Playing with live FFT audio
    viz.setSpectrum(bands, rms=0.25, playing=True)
    viz._last_tick -= 0.04
    bars = viz.stepFrame()
    assert len(bars) == 32
    assert max(bars) > 0.1, f"Expected active visualizer bars, got max={max(bars)}"
    assert len(viz.sampleBars(11)) == 11
    assert viz.isAnimating()

    # Playing without PC loopback audio (organic wave fallback)
    viz_fb = MusicVisualizerWidget(num_bars=32)
    viz_fb.setSpectrum([0.0] * 16, rms=0.0, playing=True)
    viz_fb._last_tick -= 0.04
    bars_fb = viz_fb.stepFrame()
    assert len(bars_fb) == 32
    assert max(bars_fb) > 0.1, f"Expected organic fallback wave, got max={max(bars_fb)}"
    assert len(viz_fb.sampleBars(11)) == 11
    assert viz_fb.isAnimating()
    print(f"[PASS] 16-band FFT & minimalist 32/11-bar visualizer (peak={max(bars):.2f})")


def test_volume_mixer() -> None:
    from PySide6.QtWidgets import QApplication
    from src.ui.volume_mixer_widget import VolumeMixerWidget
    from src.utils.volume import (
        AppAudioSession,
        SystemVolumeController,
        friendly_audio_app_name,
    )

    assert friendly_audio_app_name("", "@%SystemRoot%\\System32\\AudioSrv.Dll,-202", is_system=True)[0] == "Sonidos del sistema"
    assert friendly_audio_app_name("BentoBar.exe")[0] == "BentoBar (Audio USB-C)"
    bt_name, bt_color = friendly_audio_app_name("svchost.exe", "Microphone (Xiaomi cristhian A2DP SNK)")
    assert bt_name == "Xiaomi cristhian (Bluetooth)" and bt_color == "#3B82F6"
    assert friendly_audio_app_name("msedge.exe")[0] == "Microsoft Edge"
    assert friendly_audio_app_name("ms-teams.exe")[0] == "Microsoft Teams"
    assert friendly_audio_app_name("Communicator.exe")[0] == "Cloud PBX"
    assert friendly_audio_app_name("MyCoolPlayer.exe")[0] == "MyCoolPlayer"

    ctrl = SystemVolumeController()
    sessions = ctrl.list_app_sessions()
    assert isinstance(sessions, list)
    for s in sessions:
        assert isinstance(s, AppAudioSession)
        assert s.session_key and s.display_name
        assert 0.0 <= s.volume <= 1.0

    _ = QApplication.instance() or QApplication([])
    mixer = VolumeMixerWidget(ctrl)
    mixer.refresh()
    print(f"[PASS] Per-app Volume Mixer ({len(sessions)} sessions enumerated)")


def test_apple_ui_and_no_focus_steal() -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    from src.models import QueueTrackItem
    from src.ui.notch_window import NotchState, NusaNotchWindow, resolve_notch_scale
    from src.ui.queue_widget import QueueWidget
    from src.ui.widgets import NotchProgressBar, UpdateBannerWidget

    assert resolve_notch_scale("small", 1920) == 1.00
    assert resolve_notch_scale("medium", 1920) == 1.15
    assert resolve_notch_scale("large", 1920) == 1.30
    assert resolve_notch_scale("xlarge", 1920) == 1.50
    assert resolve_notch_scale("auto", 1366) == 1.00
    assert resolve_notch_scale("auto", 1920) == 1.08
    assert resolve_notch_scale("auto", 2560) == 1.18

    _ = QApplication.instance() or QApplication([])
    notch = NusaNotchWindow(auto_hide_on_browser=False, notch_scale="small")
    try:
        assert notch.BASE_EXPANDED_H <= 210, f"Expected compact expanded height, got {notch.BASE_EXPANDED_H}"
        assert bool(notch.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus)
        assert not notch._visualizer.isVisible(), "Visualizer must stay hidden when expanded"
        base_w = notch.EXPANDED_W
        base_cov = notch._cover.width()
        base_play = notch._play_btn.width()
        base_prev = notch._prev_btn.width()
        base_vol = notch._vol_btn.width()
        base_dock = notch._page_dock.height()
        base_pb = notch._progress_bar.height()
        notch.set_notch_scale("xlarge")
        assert notch.EXPANDED_W > base_w
        assert notch._cover.width() > base_cov
        assert notch._play_btn.width() > base_play
        assert notch._prev_btn.width() > base_prev
        assert notch._vol_btn.width() > base_vol
        assert notch._page_dock.height() > base_dock
        assert notch._progress_bar.height() > base_pb
        notch.set_notch_scale("small")
        assert notch.EXPANDED_W == notch.BASE_EXPANDED_W
        assert notch._cover.width() == base_cov
        assert notch._play_btn.width() == base_play
        assert notch._prev_btn.width() == base_prev
        assert notch._vol_btn.width() == base_vol
        assert notch._page_dock.height() == base_dock
        assert notch._progress_bar.height() == base_pb

        assert notch._carousel.count() == 5
        assert notch._carousel.currentIndex() == 0
        notch._switch_carousel_page(1)
        assert notch._carousel.currentIndex() == 1
        notch._switch_carousel_page(-1)
        assert notch._carousel.currentIndex() == 0

        pb = NotchProgressBar()
        pb.setSeekable(True)
        pb.setProgress(0.45)

        ub = UpdateBannerWidget()
        ub.setVersion("v1.9.1")
        assert "1.9.1" in ub._subtitle.text()
        assert ub._btns_wrap.isHidden() is False
        ub.setUpdating("Descargando v1.9.1... 42%", 42)
        assert ub._title.text() == "Actualizando BentoBar"
        assert ub._progress_bar.isHidden() is False
        assert ub._btns_wrap.isHidden() is True
        ub.setError("Red bloqueada")
        assert ub._title.text() == "Error al actualizar"
        assert ub._close_btn.isHidden() is False

        notch.show_update_banner("1.9.1")
        assert notch._state == NotchState.UPDATE_BANNER
        notch.show_update_progress("Descargando v1.9.1...", 50)
        assert notch._state == NotchState.UPDATE_BANNER
        assert notch._update_in_progress is True
        notch.show_update_error("Error")
        assert notch._update_in_progress is False
        notch._on_update_later_clicked()
        assert notch._state == NotchState.COLLAPSED

        qw = QueueWidget()
        qw.setItems(
            [
                QueueTrackItem(queue_id=1, title="Track A", artist="Artist A", is_active=True),
                QueueTrackItem(queue_id=2, title="Track B", artist="Artist B", is_active=False),
            ]
        )
        assert qw._count_lbl.text() == "2"
    finally:
        notch.stop_watchers()
    print("[PASS] Scaling, bouncy carousel, hover dock, minimized-only visualizer & no-focus")


def test_sakura_edition_design_and_settings() -> None:
    from PIL import Image
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    from src.config import AppConfig, _validate_config
    from src.models import LyricLine, LyricsData, NotificationItem
    from src.theme import (
        SAKURA_DARK,
        SAKURA_LIGHT,
        contrast_ratio,
        get_theme_manager,
    )
    from src.ui.lyrics_widget import _SyncedLyricsCanvas
    from src.ui.notifications_widget import NotificationBannerWidget
    from src.ui.settings_window import SettingsWindow
    from src.ui.widgets import SakuraEmblemWidget, SakuraPetalOverlay
    from src.utils.resources import get_asset_path, verify_branding_assets
    from src.utils.window_detector import is_fullscreen_app_active

    # 1. Branding assets & 9-size ICO check
    brand = verify_branding_assets()
    assert all(brand.values()), f"Missing branding assets: {brand}"
    ico_path = get_asset_path("branding", "BentoBar.ico")
    with Image.open(ico_path) as im:
        sizes = set(im.info.get("sizes", []))
    expected_sizes = {(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64), (128, 128), (256, 256)}
    assert expected_sizes.issubset(sizes), f"Missing ICO sizes: {expected_sizes - sizes}"

    # 2. WCAG AA contrast validation
    for tok in (SAKURA_DARK, SAKURA_LIGHT):
        c_prim = contrast_ratio(tok.text_primary, tok.surface)
        c_sec = contrast_ratio(tok.text_secondary, tok.surface)
        c_acc = contrast_ratio(tok.text_on_accent, tok.accent)
        assert c_prim >= 7.0, f"{tok.name} primary contrast too low: {c_prim:.2f}"
        assert c_sec >= 4.5, f"{tok.name} secondary contrast too low: {c_sec:.2f}"
        assert c_acc >= 4.5, f"{tok.name} on-accent contrast too low: {c_acc:.2f}"

    # 3. Config backward-compatible validation
    bad = AppConfig(theme_mode="Invalid", bar_opacity=5.0, corner_radius=999, hover_delay_ms=-50, lyrics_display_mode="bad")
    _validate_config(bad)
    assert bad.theme_mode == "SakuraDark"
    assert bad.bar_opacity == 1.0
    assert bad.corner_radius == 28
    assert bad.hover_delay_ms == 0
    assert bad.lyrics_display_mode == "both"

    _ = QApplication.instance() or QApplication([])
    tm = get_theme_manager()
    tm.configure(mode="SakuraLight", emit=True)
    assert not tm.tokens.is_dark
    tm.configure(mode="SakuraDark", emit=True)
    assert tm.tokens.is_dark

    # 4. Sakura emblem & click-through petals
    emb = SakuraEmblemWidget(size=22)
    emb.setLevels([0.3, 0.9, 0.6], playing=True)
    emb.setLevels([0.3, 0.9, 0.6], playing=False)

    po = SakuraPetalOverlay()
    assert bool(po.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents))
    po.trigger(100, 20, count=6)  # clamped <= 4
    assert len(po._petals) <= 4
    po.clear()
    assert len(po._petals) == 0 and not po._timer.isActive()

    # 5. Lyrics canvas modes & idle timer stopped
    lc = _SyncedLyricsCanvas()
    assert not lc._anim_timer.isActive(), "Lyrics scroll timer must be idle when static"
    lc.setLyrics(
        LyricsData(
            artist="Test",
            title="Sakura",
            synced_lines=[LyricLine(0.0, "夜の空を見上げて"), LyricLine(5.0, "桜の花が舞う")],
            source="LRCLIB",
        )
    )
    lc.setDisplayMode("both")
    assert lc._line_rects[1][2] == "桜の花が舞う" and "sakura" in lc._line_rects[1][4].lower()
    lc.setDisplayMode("original")
    assert lc._line_rects[1][4] == ""
    lc.setDisplayMode("romaji")
    assert "sakura" in lc._line_rects[1][2].lower()

    # 6. Notification privacy mask
    nb = NotificationBannerWidget()
    item = NotificationItem(
        notif_id=7,
        app_id="MSTeams",
        app_name="Microsoft Teams",
        app_color="#7B83EB",
        title="Secret Title",
        body="Confidential message",
        timestamp_str="10:00 AM",
    )
    nb.setHideContent(True)
    nb.setNotification(item)
    assert "Confidential" not in nb._body_lbl.text() and "Secret" not in nb._title_lbl.text()

    # 7. SettingsWindow (9 sections)
    sw = SettingsWindow(AppConfig())
    assert sw._stack.count() == 9
    assert isinstance(is_fullscreen_app_active((0, 0, 1920, 1080), 0), bool)
    print(
        f"[PASS] Sakura Edition (9-size ICO, WCAG AA, live ThemeManager, emblem/petals, lyrics modes, privacy, 9-tab Settings)"
    )


if __name__ == "__main__":
    test_lrc_parser_and_offset()
    test_adb_parser()
    test_wasapi_loopback_and_wav()
    test_smtc_query()
    test_windows_notifications_parser()
    test_romanizer()
    test_updater_version_parsing()
    test_phone_audio_bridge_components()
    test_visualizer_and_spectrum()
    test_volume_mixer()
    test_apple_ui_and_no_focus_steal()
    test_sakura_edition_design_and_settings()
    test_lrclib_live_fetch()
    test_cover_art_metadata_fetch()
    print("ALL_CORE_TESTS_PASSED")
