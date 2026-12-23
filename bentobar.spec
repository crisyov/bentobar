# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for standalone BentoBar.exe."""

import os
from pathlib import Path
import shutil

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

ROOT = Path(SPECPATH)

datas = []
binaries = []
hiddenimports = []

# Language romanizers & dictionaries
datas += collect_data_files("pykakasi")
hiddenimports += collect_submodules("pykakasi")
kr_datas, kr_bins, kr_hidden = collect_all("korean_romanizer")
datas += kr_datas
binaries += kr_bins
hiddenimports += kr_hidden

# Audio recognition, WinRT SMTC, volume, UIA COM
shz_datas, shz_bins, shz_hidden = collect_all("shazamio_core")
datas += shz_datas
binaries += shz_bins
hiddenimports += shz_hidden
hiddenimports += collect_submodules("shazamio")

winrt_datas, winrt_bins, winrt_hidden = collect_all("winrt")
datas += winrt_datas
binaries += winrt_bins
hiddenimports += winrt_hidden

hiddenimports += collect_submodules("pycaw")
hiddenimports += collect_submodules("comtypes")
hiddenimports += ["pyaudiowpatch", "httpx", "numpy", "PIL"]

# Bundle branding assets, app icon, scrcpy audio server, and media helper dex
branding_dir = ROOT / "assets" / "branding"
if branding_dir.exists():
    for fname in ("Icon.png", "Logo.png", "Logo_dark.png", "Banner.png", "BentoBar.ico", "check_dark.png", "check_light.png"):
        fpath = branding_dir / fname
        if fpath.exists():
            datas.append((str(fpath), "assets/branding"))

icon_file = branding_dir / "BentoBar.ico"
if not icon_file.exists():
    icon_file = ROOT / "assets" / "icon.ico"
if (ROOT / "assets" / "icon.ico").exists():
    datas.append((str(ROOT / "assets" / "icon.ico"), "assets"))
scrcpy_srv = ROOT / "assets" / "scrcpy-server-v5.1"
if scrcpy_srv.exists():
    datas.append((str(scrcpy_srv), "assets"))
media_dex = ROOT / "assets" / "bentobar-media.dex"
if media_dex.exists():
    datas.append((str(media_dex), "assets"))

# Locate and bundle ADB platform-tools binaries (adb.exe + DLLs)
adb_exe = shutil.which("adb")
if not adb_exe:
    local_app = os.environ.get("LOCALAPPDATA", "")
    winget_dir = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
    if winget_dir.exists():
        matches = list(winget_dir.glob("Google.PlatformTools*/platform-tools/adb.exe"))
        if matches:
            adb_exe = str(matches[0])

if adb_exe:
    adb_dir = Path(adb_exe).parent
    for fname in ("adb.exe", "AdbWinApi.dll", "AdbWinUsbApi.dll"):
        fpath = adb_dir / fname
        if fpath.exists():
            binaries.append((str(fpath), "tools/adb"))

excludes = [
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebChannel",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtSql",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtGraphs",
    "PySide6.QtDesigner",
    "PySide6.QtTest",
    "tkinter",
    "matplotlib",
    "scipy",
    "pandas",
    "IPython",
    "jupyter",
]

a = Analysis(
    [str(ROOT / "src" / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="BentoBar",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(icon_file) if icon_file.exists() else None,
)
