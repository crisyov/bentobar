"""Entrypoint for NusaMusic Notch."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import threading

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from src.config import AppConfig, load_config, save_config
from src.media_controller import MediaController
from src.models import (
    LyricLine,
    LyricsData,
    MediaSourceType,
    NotificationItem,
    PlaybackState,
    TrackInfo,
)
from src.sources.phone_audio_manager import PhoneAudioManager
from src.sources.win_notifications import (
    WindowsNotificationMonitor,
    open_windows_dnd_settings,
)
from src.theme import get_theme_manager
from src.ui.adb_dialog import AdbConnectDialog
from src.ui.audio_bridge_dialog import PhoneAudioDialog
from src.ui.floating_lyrics import FloatingLyricsWindow
from src.ui.notch_window import NotchState, NusaNotchWindow
from src.ui.settings_window import SettingsWindow
from src.ui.tray import NusaTrayIcon
from src.ui.update_dialog import UpdateDialog
from src.utils.autostart import is_autostart_enabled, set_autostart_enabled
from src.utils.resources import get_app_icon, verify_branding_assets
from src.utils.updater import check_for_updates, download_and_apply_update, relaunch_app


class _StartupUpdateBridge(QObject):
    """Marshals background startup update result safely to the Qt main thread."""

    update_found = Signal(object)


class _InNotchUpdaterBridge(QObject):
    """Marshals in-notch download progress and completion safely to the Qt main thread."""

    progress_text = Signal(str)
    progress_percent = Signal(int)
    install_done = Signal(bool, str)


def _run_self_check(out_file: str = "") -> int:
    """Verify bundled features (Romaji, ADB, UIA COM) inside source or frozen EXE."""
    from src.lyrics.romanizer import romanize_line
    from src.sources.adb_source import find_adb_executable, find_media_helper_dex
    from src.sources.bt_audio_receiver import _BT_WINRT_AVAILABLE
    from src.sources.usb_audio_bridge import find_scrcpy_server
    from src.sources.win_notifications import _UiaNotificationHandler
    from src.utils.uia_com import uninit_thread_uia
    from src.utils.window_detector import TabOverlapWatcher

    jp = romanize_line("夜に駆ける")
    kr = romanize_line("영원히")
    adb_path = find_adb_executable() or ""
    media_dex = str(find_media_helper_dex() or "")
    scrcpy_srv = str(find_scrcpy_server() or "")
    bt_ok = bool(_BT_WINRT_AVAILABLE)
    uia = _UiaNotificationHandler()
    uia_ok = uia.init_com_uia()
    tab_watcher = TabOverlapWatcher()
    tab_uia_ok = tab_watcher._init_com_uia()
    uia.uninit_com()
    uninit_thread_uia()

    brand_status = verify_branding_assets()
    brand_ok = all(brand_status.values())

    ok = (
        ("yoru" in jp)
        and (kr.lower() == "yeongwonhi")
        and bool(adb_path)
        and bool(media_dex)
        and bool(scrcpy_srv)
        and bt_ok
        and uia_ok
        and tab_uia_ok
        and brand_ok
    )
    report = (
        f"SELF_CHECK_OK={ok}\nJP={jp}\nKR={kr}\nADB={adb_path}\n"
        f"MEDIA_DEX={media_dex}\nSCRCPY_SRV={scrcpy_srv}\nBT_WINRT={bt_ok}\nUIA={uia_ok}\n"
        f"TAB_UIA={tab_uia_ok}\nBRAND_OK={brand_ok}\nBRAND={brand_status}\n"
    )
    if out_file:
        Path(out_file).write_text(report, encoding="utf-8")
    else:
        print(report)
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="BentoBar")
    parser.add_argument("--sakura-pulse", action="store_true",
                        help="Open native Sakura Pulse / Sakura Beat development diagnostics.")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Run UI state transitions briefly and exit cleanly.",
    )
    parser.add_argument(
        "--self-check",
        action="store_true",
        help="Verify bundled dependencies (Romaji, ADB, UIA) and exit.",
    )
    parser.add_argument(
        "--self-check-out",
        default="",
        help="Optional file path to write --self-check report.",
    )
    args = parser.parse_args()

    if args.self_check:
        return _run_self_check(args.self_check_out)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("BentoBar")
    app.setWindowIcon(get_app_icon())

    if not args.smoke_test:
        from src.instance import Instance
        try:
            instance = Instance()
            if not instance.enter(args.sakura_pulse):
                return 0
        except OSError as error:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(None, "BentoBar", f"No se pudo asegurar una única instancia.\n{error}")
            return 1

    cfg = load_config()
    get_theme_manager().configure(
        mode=cfg.theme_mode,
        accent_override=cfg.accent_color,
        opacity=cfg.bar_opacity,
        corner_radius=cfg.corner_radius,
        transparency_enabled=cfg.enable_transparency,
        emit=False,
    )
    notch = NusaNotchWindow(
        clock_24h=cfg.clock_24h,
        monitor_index=cfg.monitor_index,
        pinned=cfg.pinned,
        lyrics_offset=cfg.lyrics_offset_sec,
        romanize_lyrics=cfg.romanize_lyrics,
        auto_hide_minutes=cfg.auto_hide_minutes,
        suppress_toasts=cfg.suppress_windows_toasts,
        auto_hide_on_browser=cfg.auto_hide_on_browser,
        notch_scale=cfg.notch_scale,
    )
    notch.set_source_mode(cfg.source_mode)
    notch.apply_app_config(cfg)

    floating_lyrics = FloatingLyricsWindow(
        x=cfg.floating_lyrics_x,
        y=cfg.floating_lyrics_y,
        w=cfg.floating_lyrics_w,
        h=cfg.floating_lyrics_h,
        opacity=cfg.floating_lyrics_opacity,
        initial_offset=cfg.lyrics_offset_sec,
        romanize_enabled=cfg.romanize_lyrics,
    )

    controller = MediaController(source_mode=cfg.source_mode)
    phone_audio = PhoneAudioManager(
        mode=cfg.phone_audio_mode,
        bt_device_id=cfg.bt_audio_device_id,
        bt_device_name=cfg.bt_audio_device_name,
    )
    notif_monitor = WindowsNotificationMonitor(
        enabled=cfg.capture_notifications,
        suppress_windows_toasts=cfg.suppress_windows_toasts,
        clock_24h=cfg.clock_24h,
    )

    tray = NusaTrayIcon(
        clock_24h=cfg.clock_24h,
        source_mode=cfg.source_mode,
        monitor_index=cfg.monitor_index,
        pinned=cfg.pinned,
        auto_hide_minutes=cfg.auto_hide_minutes,
        auto_hide_on_browser=cfg.auto_hide_on_browser,
        capture_notifications=cfg.capture_notifications,
        suppress_toasts=cfg.suppress_windows_toasts,
        romanize_lyrics=cfg.romanize_lyrics,
        autostart_enabled=is_autostart_enabled(),
        phone_audio_mode=cfg.phone_audio_mode,
        notch_scale=cfg.notch_scale,
        theme_mode=cfg.theme_mode,
    )

    # Wire media controller -> notch & floating lyrics
    def on_track_changed(track: TrackInfo) -> None:
        notch.set_track(track)
        floating_lyrics.setTrack(track)

    def on_position_updated(track: TrackInfo) -> None:
        notch.update_position(track)
        floating_lyrics.updatePosition(track.position_sec)

    def on_lyrics_updated(lyrics: LyricsData) -> None:
        notch.set_lyrics(lyrics)
        floating_lyrics.setLyrics(lyrics)

    controller.track_changed.connect(on_track_changed)
    controller.position_updated.connect(on_position_updated)
    controller.lyrics_updated.connect(on_lyrics_updated)
    controller.cover_updated.connect(notch.set_cover_bytes)
    controller.spectrum_updated.connect(notch.update_spectrum)
    controller.status_changed.connect(notch.set_status_hint)
    controller.phone_connected.connect(notch.on_phone_connected)
    controller.queue_updated.connect(notch.set_queue_items)

    # Wire Windows notification monitor -> notch
    notif_monitor.notification_arrived.connect(notch.show_notification_toast)
    notif_monitor.notifications_updated.connect(notch.set_notifications)

    notch.notifications_opened.connect(notif_monitor.mark_all_read)
    notch.notification_dismissed.connect(notif_monitor.dismiss_notification)
    notch.notifications_cleared.connect(notif_monitor.clear_all)

    # Wire UI -> controller / config
    notch.detect_requested.connect(controller.trigger_detect_now)
    notch.playback_command.connect(controller.send_playback_command)
    notch.like_toggled.connect(controller.toggle_like)
    notch.seek_requested.connect(controller.seek_to)
    notch.seek_relative_requested.connect(controller.seek_relative)
    notch.shuffle_toggled.connect(controller.toggle_shuffle)
    notch.repeat_toggled.connect(controller.toggle_repeat)
    notch.queue_refresh_requested.connect(controller.refresh_queue)
    notch.queue_item_selected.connect(controller.play_queue_item)

    def on_pin_changed(pinned: bool) -> None:
        cfg.pinned = pinned
        notch.set_pinned(pinned)
        tray.set_pinned_checked(pinned)
        save_config(cfg)

    def on_offset_changed(offset: float) -> None:
        cfg.lyrics_offset_sec = offset
        notch.set_lyrics_offset(offset)
        floating_lyrics.setOffsetSeconds(offset)
        save_config(cfg)

    def on_romanize_toggled(enabled: bool) -> None:
        cfg.romanize_lyrics = enabled
        notch.set_romanize_enabled(enabled)
        floating_lyrics.setRomanizeEnabled(enabled)
        tray.set_romanize_checked(enabled)
        save_config(cfg)

    def on_source_mode_changed(mode: str) -> None:
        cfg.source_mode = mode
        notch.set_source_mode(mode)
        controller.set_source_mode(mode)
        save_config(cfg)

    def on_clock_changed(is_24h: bool) -> None:
        cfg.clock_24h = is_24h
        notch.set_clock_24h(is_24h)
        notif_monitor.set_clock_24h(is_24h)
        save_config(cfg)

    def on_monitor_changed(idx: int) -> None:
        cfg.monitor_index = idx
        notch.set_monitor_index(idx)
        save_config(cfg)

    def on_notch_scale_changed(mode: str) -> None:
        cfg.notch_scale = mode
        notch.set_notch_scale(mode)
        tray.set_notch_scale_checked(mode)
        save_config(cfg)

    def on_auto_hide_changed(minutes: int) -> None:
        cfg.auto_hide_minutes = minutes
        notch.set_auto_hide_minutes(minutes)
        save_config(cfg)

    def on_auto_hide_browser_toggled(enabled: bool) -> None:
        cfg.auto_hide_on_browser = enabled
        notch.set_auto_hide_on_browser(enabled)
        save_config(cfg)

    def on_capture_notif_toggled(enabled: bool) -> None:
        cfg.capture_notifications = enabled
        notif_monitor.set_enabled(enabled)
        save_config(cfg)

    def on_suppress_toasts_toggled(enabled: bool) -> None:
        cfg.suppress_windows_toasts = enabled
        notif_monitor.set_suppress_windows_toasts(enabled)
        notch.set_suppress_toasts_checked(enabled)
        tray.set_suppress_toasts_checked(enabled)
        save_config(cfg)

    def on_floating_geom_changed(x: int, y: int, w: int, h: int, opacity: float) -> None:
        cfg.floating_lyrics_x = x
        cfg.floating_lyrics_y = y
        cfg.floating_lyrics_w = w
        cfg.floating_lyrics_h = h
        cfg.floating_lyrics_opacity = opacity
        save_config(cfg)

    def open_floating_lyrics() -> None:
        floating_lyrics.show()
        floating_lyrics.raise_()

    def toggle_floating_lyrics() -> None:
        if floating_lyrics.isVisible():
            floating_lyrics.hide()
        else:
            open_floating_lyrics()

    def dock_lyrics_back() -> None:
        notch.set_state(NotchState.LYRICS)

    def toggle_visible() -> None:
        if notch.isVisible():
            notch.hide()
        else:
            notch.show()
            notch.raise_()

    def open_adb_dialog() -> None:
        dlg = AdbConnectDialog(controller.adb_source, last_host=cfg.adb_last_host)
        dlg.exec()
        if dlg.last_host:
            cfg.adb_last_host = dlg.last_host
            save_config(cfg)

    def set_phone_audio_mode(mode: str) -> None:
        cfg.phone_audio_mode = mode
        phone_audio.set_mode(mode)
        tray.set_phone_audio_mode_checked(mode)
        save_config(cfg)

    def on_phone_audio_status(mode: str, state: str, label: str) -> None:
        notch.set_phone_audio_status(mode, state, label)
        if mode == "bluetooth" and state == "connected" and phone_audio.selected_bt_id:
            if (
                phone_audio.selected_bt_id != cfg.bt_audio_device_id
                or phone_audio.selected_bt_name != cfg.bt_audio_device_name
            ):
                cfg.bt_audio_device_id = phone_audio.selected_bt_id
                cfg.bt_audio_device_name = phone_audio.selected_bt_name
                save_config(cfg)

    def connect_bt_audio_device(did: str, name: str) -> None:
        cfg.phone_audio_mode = "bluetooth"
        cfg.bt_audio_device_id = did
        cfg.bt_audio_device_name = name
        phone_audio.connect_bt_device(did, name)
        tray.set_phone_audio_mode_checked("bluetooth")
        save_config(cfg)

    def open_audio_dialog() -> None:
        dlg = PhoneAudioDialog(phone_audio)
        dlg.mode_selected.connect(set_phone_audio_mode)
        dlg.bt_connect_requested.connect(connect_bt_audio_device)
        dlg.exec()

    phone_audio.status_changed.connect(on_phone_audio_status)

    def shutdown() -> None:
        controller.stop()
        phone_audio.stop()
        notif_monitor.stop()
        notch.stop_watchers()
        floating_lyrics.hide()
        tray.hide()
        app.quit()

    project_root = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent

    def on_autostart_toggled(enabled: bool) -> None:
        set_autostart_enabled(enabled, project_root)

    latest_update_info: dict[str, Optional[object]] = {"info": None}
    bell_notified_versions: set[str] = set()
    update_state: dict[str, object] = {
        "running": False,
        "msg": "Obteniendo actualización...",
        "pct": -1,
    }

    def open_update_dialog(auto_start: bool = False) -> None:
        init_info = latest_update_info["info"] if auto_start else None
        dlg = UpdateDialog(project_root, initial_info=init_info, auto_start=auto_start)
        dlg.restart_app_requested.connect(shutdown)
        dlg.exec()

    update_bridge = _StartupUpdateBridge()
    in_notch_bridge = _InNotchUpdaterBridge()

    def on_in_notch_progress_text(msg: str) -> None:
        if not update_state["running"]:
            return
        update_state["msg"] = msg
        notch.show_update_progress(msg, int(update_state["pct"]))

    def on_in_notch_progress_percent(pct: int) -> None:
        if not update_state["running"]:
            return
        update_state["pct"] = int(pct)
        notch.show_update_progress(str(update_state["msg"]), int(pct))

    def on_in_notch_install_done(ok: bool, msg: str) -> None:
        if ok:
            notch.show_update_progress("Instalando y reiniciando...", 100)
            relaunch_app(project_root)
            QTimer.singleShot(850, shutdown)
        else:
            update_state["running"] = False
            update_state["pct"] = -1
            notch.show_update_error(msg)

    in_notch_bridge.progress_text.connect(on_in_notch_progress_text)
    in_notch_bridge.progress_percent.connect(on_in_notch_progress_percent)
    in_notch_bridge.install_done.connect(on_in_notch_install_done)

    def start_in_notch_update() -> None:
        if update_state["running"]:
            return
        update_state["running"] = True
        update_state["msg"] = "Obteniendo actualización..."
        update_state["pct"] = -1
        notch.show_update_progress("Obteniendo actualización...", -1)

        def worker() -> None:
            info = latest_update_info["info"]
            if info is None or not getattr(info, "has_update", False):
                info = check_for_updates()
                latest_update_info["info"] = info
            if info.error:
                in_notch_bridge.install_done.emit(False, info.error)
                return
            if not info.has_update:
                in_notch_bridge.install_done.emit(
                    False, f"Ya tienes la última versión (v{info.latest_version})."
                )
                return
            ok, msg = download_and_apply_update(
                info,
                project_root,
                on_progress=in_notch_bridge.progress_text.emit,
                on_percent=in_notch_bridge.progress_percent.emit,
            )
            in_notch_bridge.install_done.emit(ok, msg)

        threading.Thread(target=worker, daemon=True).start()

    def on_startup_update_found(info) -> None:
        if not info.has_update or update_state["running"]:
            return
        latest_update_info["info"] = info
        if info.latest_version not in bell_notified_versions:
            bell_notified_versions.add(info.latest_version)
            notif_monitor.inject_external_notification(
                NotificationItem(
                    notif_id=-9999,
                    app_id="BentoBar.Update",
                    app_name="BentoBar",
                    app_color="#5CC2FF",
                    title=f"Actualización disponible: v{info.latest_version}",
                    body="Haz clic aquí para actualizar ahora.",
                    timestamp_str="GitHub",
                    is_read=False,
                ),
                emit_toast=False,
            )
        notch.show_update_banner(info.latest_version)

    update_bridge.update_found.connect(on_startup_update_found)

    def start_silent_update_check() -> None:
        threading.Thread(
            target=lambda: update_bridge.update_found.emit(check_for_updates()),
            daemon=True,
        ).start()

    def on_theme_mode_changed(mode: str) -> None:
        cfg.theme_mode = mode
        get_theme_manager().configure(mode=mode, emit=True)
        tray.set_theme_mode_checked(mode)
        save_config(cfg)

    def on_settings_changed(updated_cfg: AppConfig) -> None:
        notch.apply_app_config(updated_cfg)
        notch.set_source_mode(updated_cfg.source_mode)
        controller.set_source_mode(updated_cfg.source_mode)
        phone_audio.set_mode(updated_cfg.phone_audio_mode)
        notif_monitor.set_clock_24h(updated_cfg.clock_24h)
        notif_monitor.set_enabled(updated_cfg.capture_notifications)
        notif_monitor.set_suppress_windows_toasts(updated_cfg.suppress_windows_toasts)
        floating_lyrics.setRomanizeEnabled(updated_cfg.romanize_lyrics)
        floating_lyrics._lyrics_widget.setDisplayMode(updated_cfg.lyrics_display_mode)
        tray.set_pinned_checked(updated_cfg.pinned)
        tray.set_suppress_toasts_checked(updated_cfg.suppress_windows_toasts)
        tray.set_capture_notifications_checked(updated_cfg.capture_notifications)
        tray.set_romanize_checked(updated_cfg.romanize_lyrics)
        tray.set_phone_audio_mode_checked(updated_cfg.phone_audio_mode)
        tray.set_notch_scale_checked(updated_cfg.notch_scale)
        tray.set_theme_mode_checked(updated_cfg.theme_mode)
        save_config(updated_cfg)

    settings_win_holder: dict[str, Optional[SettingsWindow]] = {"win": None}

    def open_settings_window(section: str = "general") -> None:
        win = settings_win_holder["win"]
        if win is None:
            win = SettingsWindow(cfg, autostart_enabled=is_autostart_enabled())
            win.config_changed.connect(on_settings_changed)
            win.autostart_toggled.connect(on_autostart_toggled)
            win.open_audio_dialog_requested.connect(open_audio_dialog)
            win.open_adb_dialog_requested.connect(open_adb_dialog)
            win.open_floating_lyrics_requested.connect(toggle_floating_lyrics)
            win.open_dnd_requested.connect(open_windows_dnd_settings)
            win.check_updates_requested.connect(lambda: open_update_dialog(auto_start=False))
            settings_win_holder["win"] = win
        win.open_section(section)

    notch.pin_changed.connect(on_pin_changed)
    notch.lyrics_offset_changed.connect(on_offset_changed)
    notch.romanize_toggled.connect(on_romanize_toggled)
    notch.detach_lyrics_requested.connect(open_floating_lyrics)
    notch.suppress_toasts_toggled.connect(on_suppress_toasts_toggled)
    notch.open_dnd_requested.connect(open_windows_dnd_settings)
    notch.update_notification_clicked.connect(start_in_notch_update)
    notch.update_now_requested.connect(start_in_notch_update)
    notch.audio_bridge_requested.connect(open_audio_dialog)
    notch.settings_requested.connect(lambda: open_settings_window("appearance"))

    floating_lyrics.offset_changed.connect(on_offset_changed)
    floating_lyrics.romanize_toggled.connect(on_romanize_toggled)
    floating_lyrics.dock_requested.connect(dock_lyrics_back)
    floating_lyrics.geometry_or_opacity_changed.connect(on_floating_geom_changed)

    def open_volume_mixer() -> None:
        if not notch.isVisible():
            notch.show()
            notch.raise_()
        notch.open_volume_mixer()

    tray.toggle_visible_requested.connect(toggle_visible)
    tray.play_pause_requested.connect(lambda: controller.send_playback_command("play_pause"))
    tray.floating_lyrics_requested.connect(toggle_floating_lyrics)
    tray.volume_mixer_requested.connect(open_volume_mixer)
    tray.romanize_toggled.connect(on_romanize_toggled)
    tray.notifications_requested.connect(notch.open_notifications)
    tray.detect_now_requested.connect(controller.trigger_detect_now)
    tray.pin_toggled.connect(on_pin_changed)
    tray.capture_notifications_toggled.connect(on_capture_notif_toggled)
    tray.suppress_toasts_toggled.connect(on_suppress_toasts_toggled)
    tray.open_dnd_requested.connect(open_windows_dnd_settings)
    tray.auto_hide_changed.connect(on_auto_hide_changed)
    tray.auto_hide_browser_toggled.connect(on_auto_hide_browser_toggled)
    tray.phone_audio_mode_changed.connect(set_phone_audio_mode)
    tray.audio_dialog_requested.connect(open_audio_dialog)
    tray.source_mode_changed.connect(on_source_mode_changed)
    tray.clock_format_changed.connect(on_clock_changed)
    tray.theme_mode_changed.connect(on_theme_mode_changed)
    tray.notch_scale_changed.connect(on_notch_scale_changed)
    tray.monitor_changed.connect(on_monitor_changed)
    tray.adb_dialog_requested.connect(open_adb_dialog)
    tray.settings_requested.connect(lambda: open_settings_window("general"))
    tray.about_requested.connect(lambda: open_settings_window("about"))
    tray.autostart_toggled.connect(on_autostart_toggled)
    tray.check_updates_requested.connect(lambda: open_update_dialog(auto_start=False))
    tray.quit_requested.connect(shutdown)

    if cfg.start_minimized and not args.smoke_test:
        notch._apply_state_immediate(NotchState.HIDDEN_STUB)
    notch.show()
    tray.show()

    pulse_panel = None

    def activate(action):
        nonlocal pulse_panel
        if action == b"L" and pulse_panel is None:
            from src.ui.sakura_pulse import PulseTestPanel
            from PySide6.QtGui import QAction
            pulse_panel = PulseTestPanel(notch._mini_dot, controller, phone_audio)
            pulse_action = QAction("Sakura Beat · Diagnóstico experimental", tray)
            pulse_action.triggered.connect(lambda: activate(b"L"))
            tray.contextMenu().insertAction(tray.contextMenu().actions()[-1], pulse_action)
            app.aboutToQuit.connect(pulse_panel.close)
        if action == b"L" or (pulse_panel and pulse_panel.isVisible()):
            pulse_panel.showNormal()
            pulse_panel.raise_()
            pulse_panel.activateWindow()
        else:
            notch.show()
            notch.raise_()  # The compact bar intentionally never steals keyboard focus.

    if not args.smoke_test:
        instance.requested.connect(activate)
    if args.sakura_pulse:
        activate(b"L")

    if args.smoke_test:
        demo_track = TrackInfo(
            title="Smoke Test Track",
            artist="Xiaomi 12 Lite",
            duration_sec=180.0,
            position_sec=12.0,
            playback_state=PlaybackState.PLAYING,
            source=MediaSourceType.ADB,
            source_label="Xiaomi 12 Lite",
            can_control=True,
        )
        demo_lyrics = LyricsData(
            artist="Xiaomi 12 Lite",
            title="Smoke Test Track",
            synced_lines=[
                LyricLine(0.0, "Primera línea de prueba"),
                LyricLine(10.0, "Línea activa sincronizada"),
                LyricLine(20.0, "Siguiente línea"),
            ],
            source="LRCLIB",
        )
        demo_notif = NotificationItem(
            notif_id=1,
            app_id="MSTeams",
            app_name="Microsoft Teams",
            app_color="#7B83EB",
            title="Mensaje de prueba",
            body="Notificación de prueba en el notch.",
            timestamp_str="10:30 AM",
        )
        demo_lightshot = NotificationItem(
            notif_id=2,
            app_id="NotifyIconGeneratedAumid",
            app_name="Lightshot",
            app_color="#A855F7",
            title="Lightshot",
            body="Su pantalla se copió al portapapeles",
            timestamp_str="10:31 AM",
        )
        on_track_changed(demo_track)
        on_lyrics_updated(demo_lyrics)
        on_position_updated(demo_track)
        notch.set_notifications([demo_lightshot, demo_notif], 2)

        QTimer.singleShot(200, lambda: notch.set_state(NotchState.MUSIC_PEEK))
        QTimer.singleShot(450, lambda: notch.set_state(NotchState.HIDDEN_STUB))
        QTimer.singleShot(650, lambda: notch.show_update_banner("1.9.1"))
        QTimer.singleShot(850, lambda: notch.show_update_progress("Descargando v1.9.1... 45%", 45))
        QTimer.singleShot(1050, lambda: notch.show_update_error("Prueba de cierre"))
        QTimer.singleShot(1200, lambda: notch.show_notification_toast(demo_lightshot))
        QTimer.singleShot(1400, lambda: notch.set_state(NotchState.EXPANDED))
        QTimer.singleShot(1650, lambda: notch.set_state(NotchState.LYRICS))
        QTimer.singleShot(1900, open_floating_lyrics)
        QTimer.singleShot(2100, lambda: notch.set_state(NotchState.NOTIFICATIONS))
        QTimer.singleShot(2350, lambda: notch.set_state(NotchState.COLLAPSED))
        QTimer.singleShot(2650, shutdown)
    else:
        controller.start()
        phone_audio.start()
        notif_monitor.start()
        QTimer.singleShot(6000, start_silent_update_check)
        periodic_update_timer = QTimer(notch)
        periodic_update_timer.setInterval(600_000)  # 10 minutes
        periodic_update_timer.timeout.connect(start_silent_update_check)
        periodic_update_timer.start()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
