"""GitHub Releases update checker and installer dialog."""

from __future__ import annotations

from pathlib import Path
import sys
import threading
from typing import Optional

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from src import GITHUB_REPO, __version__
from src.theme import build_dialog_qss, get_theme_manager
from src.utils.resources import apply_win11_window_style, get_app_icon
from src.utils.updater import (
    UpdateInfo,
    check_for_updates,
    download_and_apply_update,
    relaunch_app,
)


class UpdateDialog(QDialog):
    """Dark dialog to check GitHub Releases and install updates in-place."""

    _check_done = Signal(object)     # UpdateInfo
    _progress_signal = Signal(str)
    _percent_signal = Signal(int)
    _install_done = Signal(bool, str)
    restart_app_requested = Signal()

    def __init__(
        self,
        project_root: Path,
        initial_info: Optional[UpdateInfo] = None,
        auto_start: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._project_root = project_root
        self._info: Optional[UpdateInfo] = None

        self._check_done.connect(self._on_check_done)
        self._progress_signal.connect(self._on_progress)
        self._percent_signal.connect(self._on_percent)
        self._install_done.connect(self._on_install_done)

        self.setWindowTitle("Actualizaciones — BentoBar")
        self.setWindowIcon(get_app_icon())
        self.setMinimumWidth(560)
        self.resize(580, 350)
        tok = get_theme_manager().tokens
        self.setStyleSheet(build_dialog_qss(tok))
        apply_win11_window_style(int(self.winId()), dark=tok.is_dark, mica=True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        ver_lbl = QLabel(f"Versión instalada: v{__version__}   ·   Repo: {GITHUB_REPO}", self)
        ver_lbl.setStyleSheet(f"color: {tok.text_primary}; font-size: 13px; font-weight: 600;")
        layout.addWidget(ver_lbl)

        self._status_lbl = QLabel("Buscando actualizaciones en GitHub...", self)
        self._status_lbl.setWordWrap(True)
        layout.addWidget(self._status_lbl)

        self._progress_bar = QProgressBar(self)
        self._progress_bar.setFixedHeight(14)
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.hide()
        layout.addWidget(self._progress_bar)

        self._notes_box = QTextEdit(self)
        self._notes_box.setReadOnly(True)
        self._notes_box.setMinimumHeight(170)
        self._notes_box.setPlaceholderText("Notas de la versión...")
        layout.addWidget(self._notes_box, 1)

        row = QHBoxLayout()
        row.setSpacing(8)

        self._github_btn = QPushButton("Abrir en GitHub", self)
        self._github_btn.clicked.connect(self._open_github)

        self._recheck_btn = QPushButton("Buscar de nuevo", self)
        self._recheck_btn.clicked.connect(self._start_check)

        self._install_btn = QPushButton("Actualizar y reiniciar", self)
        self._install_btn.setObjectName("primary")
        self._install_btn.setEnabled(False)
        self._install_btn.clicked.connect(self._start_install)

        self._close_btn = QPushButton("Cerrar", self)
        self._close_btn.clicked.connect(self.accept)

        for btn in (self._github_btn, self._recheck_btn, self._install_btn, self._close_btn):
            btn.setMinimumHeight(34)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)

        row.addWidget(self._github_btn)
        row.addWidget(self._recheck_btn)
        row.addStretch(1)
        row.addWidget(self._install_btn)
        row.addWidget(self._close_btn)
        layout.addLayout(row)

        if initial_info is not None:
            self._on_check_done(initial_info)
            if auto_start and initial_info.has_update and self._install_btn.isEnabled():
                QTimer.singleShot(150, self._start_install)
        else:
            self._start_check()

    def _start_check(self) -> None:
        tok = get_theme_manager().tokens
        self._recheck_btn.setEnabled(False)
        self._install_btn.setEnabled(False)
        self._status_lbl.setStyleSheet(f"color: {tok.text_secondary}; font-size: 12px;")
        self._status_lbl.setText("Consultando GitHub Releases...")
        threading.Thread(
            target=lambda: self._check_done.emit(check_for_updates()),
            daemon=True,
        ).start()

    def _on_check_done(self, info: UpdateInfo) -> None:
        tok = get_theme_manager().tokens
        self._info = info
        self._recheck_btn.setEnabled(True)
        if info.error:
            self._status_lbl.setStyleSheet(f"color: {tok.warning}; font-size: 12px;")
            self._status_lbl.setText(info.error)
            self._notes_box.setPlainText(info.release_notes or "")
            return

        if info.has_update:
            self._status_lbl.setStyleSheet(f"color: {tok.accent}; font-size: 12px; font-weight: 600;")
            self._status_lbl.setText(f"Nueva versión disponible: v{info.latest_version}")
            self._notes_box.setPlainText(info.release_notes or "Sin notas adicionales.")
            can_install = bool(info.exe_url) if getattr(sys, "frozen", False) else bool(info.zip_url)
            self._install_btn.setEnabled(can_install)
        else:
            self._status_lbl.setStyleSheet(f"color: {tok.success}; font-size: 12px;")
            self._status_lbl.setText(f"Ya tienes la última versión (v{info.latest_version}).")
            self._notes_box.setPlainText(info.release_notes or "Todo está al día.")

    def _start_install(self) -> None:
        if not self._info or not self._info.has_update:
            return
        tok = get_theme_manager().tokens
        self._install_btn.setEnabled(False)
        self._recheck_btn.setEnabled(False)
        self._close_btn.setEnabled(False)
        self._progress_bar.setRange(0, 0)
        self._progress_bar.show()
        self._status_lbl.setStyleSheet(f"color: {tok.accent}; font-size: 12.5px; font-weight: 600;")
        self._status_lbl.setText("Iniciando descarga...")
        info = self._info

        def worker() -> None:
            ok, msg = download_and_apply_update(
                info,
                self._project_root,
                on_progress=self._progress_signal.emit,
                on_percent=self._percent_signal.emit,
            )
            self._install_done.emit(ok, msg)

        threading.Thread(target=worker, daemon=True).start()

    def _on_progress(self, msg: str) -> None:
        tok = get_theme_manager().tokens
        self._status_lbl.setStyleSheet(f"color: {tok.accent}; font-size: 12.5px; font-weight: 600;")
        self._status_lbl.setText(msg)

    def _on_percent(self, pct: int) -> None:
        self._progress_bar.show()
        if pct < 0:
            if self._progress_bar.maximum() != 0:
                self._progress_bar.setRange(0, 0)
            return
        if self._progress_bar.maximum() == 0:
            self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(min(100, max(0, pct)))

    def _on_install_done(self, ok: bool, msg: str) -> None:
        tok = get_theme_manager().tokens
        if ok:
            self._progress_bar.setRange(0, 100)
            self._progress_bar.setValue(100)
            self._progress_bar.show()
            self._status_lbl.setStyleSheet(f"color: {tok.success}; font-size: 12.5px; font-weight: 600;")
            self._status_lbl.setText(msg)
            relaunch_app(self._project_root)
            QTimer.singleShot(900, self._finish_and_restart)
        else:
            self._progress_bar.hide()
            self._status_lbl.setStyleSheet(f"color: {tok.error}; font-size: 12.5px;")
            self._status_lbl.setText(msg)
            self._recheck_btn.setEnabled(True)
            self._install_btn.setEnabled(True)
            self._close_btn.setEnabled(True)

    def _finish_and_restart(self) -> None:
        self.accept()
        self.restart_app_requested.emit()

    def _open_github(self) -> None:
        url = (self._info.release_url if self._info and self._info.release_url else f"https://github.com/{GITHUB_REPO}/releases")
        QDesktopServices.openUrl(QUrl(url))
