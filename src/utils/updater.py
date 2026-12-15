"""GitHub Releases auto-updater for NusaMusic Notch (supports source & frozen .exe)."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Callable, Optional
import zipfile

import httpx

from src import GITHUB_REPO, __version__

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_ALLOWED_ROOT_ITEMS = {
    "src",
    "tests",
    "assets",
    "scripts",
    "requirements.txt",
    "run.bat",
    "Iniciar_BentoBar.vbs",
    "README.md",
    ".gitignore",
}
_SWAP_LAUNCHED = False


@dataclass(slots=True)
class UpdateInfo:
    """Result from checking GitHub Releases for a newer version."""

    current_version: str
    latest_version: str = ""
    has_update: bool = False
    release_notes: str = ""
    release_url: str = ""
    zip_url: str = ""
    exe_url: str = ""
    error: str = ""


def parse_version(tag: str) -> tuple[int, ...]:
    """Parse version tag like 'v1.2.3' or '1.2.3' into an integer tuple."""
    nums = re.findall(r"\d+", (tag or "").strip())
    if not nums:
        return (0,)
    return tuple(int(n) for n in nums[:4])


def check_for_updates(
    repo: str = GITHUB_REPO,
    current_version: str = __version__,
    timeout_sec: float = 8.0,
) -> UpdateInfo:
    """Query GitHub Releases latest endpoint for newer versions."""
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    headers = {
        "User-Agent": f"BentoBar/{current_version}",
        "Accept": "application/vnd.github+json",
    }
    try:
        with httpx.Client(headers=headers, timeout=timeout_sec, follow_redirects=True) as client:
            resp = client.get(url)
            if resp.status_code == 404:
                return UpdateInfo(
                    current_version=current_version,
                    latest_version=current_version,
                    has_update=False,
                    release_url=f"https://github.com/{repo}/releases",
                    error="Aún no hay releases publicados.",
                )
            if resp.status_code != 200:
                return UpdateInfo(
                    current_version=current_version,
                    error=f"GitHub respondió HTTP {resp.status_code}",
                )

            data = resp.json()
            tag = str(data.get("tag_name") or "").strip()
            latest_ver = tag.lstrip("vV") or current_version
            has_upd = parse_version(latest_ver) > parse_version(current_version)

            exe_url = ""
            for asset in data.get("assets") or []:
                aname = str(asset.get("name") or "").lower()
                if aname.endswith(".exe") and "setup" not in aname:
                    exe_url = str(asset.get("browser_download_url") or "")
                    break

            return UpdateInfo(
                current_version=current_version,
                latest_version=latest_ver,
                has_update=has_upd,
                release_notes=str(data.get("body") or "").strip(),
                release_url=str(data.get("html_url") or f"https://github.com/{repo}/releases"),
                zip_url=str(data.get("zipball_url") or ""),
                exe_url=exe_url,
            )
    except Exception as exc:
        return UpdateInfo(
            current_version=current_version,
            error=f"No se pudo conectar con GitHub: {exc}",
        )


def _clean_subprocess_env() -> dict[str, str]:
    """Return environment stripped of PyInstaller bootloader vars (_MEI* / _PYI_*)."""
    env = dict(os.environ)
    for k in list(env.keys()):
        up = k.upper()
        if up.startswith("_MEI") or up.startswith("_PYI_") or up.startswith("PYINSTALLER"):
            env.pop(k, None)
    return env


def build_swap_ps1_script() -> str:
    """Return the PowerShell helper script that waits, replaces the EXE, relaunches, and cleans up."""
    return (
        "param(\r\n"
        "    [int]$OldPid = 0,\r\n"
        "    [Parameter(Mandatory=$true)][string]$NewExe,\r\n"
        "    [Parameter(Mandatory=$true)][string]$TargetExe,\r\n"
        "    [string]$LogFile = '',\r\n"
        "    [switch]$SkipLaunch\r\n"
        ")\r\n"
        "function Write-Log([string]$msg) {\r\n"
        "    if ($LogFile) {\r\n"
        "        $dir = Split-Path -Parent $LogFile\r\n"
        "        if ($dir -and -not (Test-Path -LiteralPath $dir)) {\r\n"
        "            New-Item -ItemType Directory -Path $dir -Force -ErrorAction SilentlyContinue | Out-Null\r\n"
        "        }\r\n"
        "        $line = \"[$(Get-Date -Format 's')] $msg\"\r\n"
        "        Add-Content -LiteralPath $LogFile -Value $line -ErrorAction SilentlyContinue\r\n"
        "    }\r\n"
        "}\r\n"
        "try {\r\n"
        "    Write-Log \"Updater started OldPid=$OldPid Target=$TargetExe New=$NewExe\"\r\n"
        "    if ($OldPid -gt 0) {\r\n"
        "        for ($i = 0; $i -lt 12; $i++) {\r\n"
        "            $p = Get-Process -Id $OldPid -ErrorAction SilentlyContinue\r\n"
        "            if (-not $p) { break }\r\n"
        "            Start-Sleep -Milliseconds 500\r\n"
        "        }\r\n"
        "    }\r\n"
        "    Get-Process -ErrorAction SilentlyContinue | Where-Object {\r\n"
        "        try { $_.Path -and ($_.Path -ieq $TargetExe) } catch { $false }\r\n"
        "    } | Stop-Process -Force -ErrorAction SilentlyContinue\r\n"
        "    Start-Sleep -Milliseconds 300\r\n"
        "    $swapped = $false\r\n"
        "    for ($attempt = 1; $attempt -le 24; $attempt++) {\r\n"
        "        try {\r\n"
        "            Move-Item -LiteralPath $NewExe -Destination $TargetExe -Force -ErrorAction Stop\r\n"
        "            $swapped = $true\r\n"
        "            Write-Log \"Replaced executable on attempt $attempt\"\r\n"
        "            break\r\n"
        "        } catch {\r\n"
        "            Write-Log \"Attempt $attempt lock/error: $($_.Exception.Message)\"\r\n"
        "            Start-Sleep -Milliseconds 500\r\n"
        "        }\r\n"
        "    }\r\n"
        "    if ($swapped -and -not $SkipLaunch) {\r\n"
        "        $workDir = Split-Path -Parent $TargetExe\r\n"
        "        Start-Process -FilePath $TargetExe -WorkingDirectory $workDir\r\n"
        "        Write-Log \"Relaunched $TargetExe\"\r\n"
        "    } elseif (-not $swapped) {\r\n"
        "        Write-Log \"Failed to replace $TargetExe after 24 attempts\"\r\n"
        "    }\r\n"
        "} finally {\r\n"
        "    if ($PSCommandPath -and (Test-Path -LiteralPath $PSCommandPath)) {\r\n"
        "        Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue\r\n"
        "    }\r\n"
        "}\r\n"
    )


def _get_update_log_path() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        try:
            d = Path(appdata) / "BentoBar"
            d.mkdir(parents=True, exist_ok=True)
            return d / "last_update.log"
        except OSError:
            pass
    return Path(tempfile.gettempdir()) / "bentobar_last_update.log"


def download_and_apply_update(
    info: UpdateInfo,
    project_root: Path,
    on_progress: Optional[Callable[[str], None]] = None,
    on_percent: Optional[Callable[[int], None]] = None,
) -> tuple[bool, str]:
    """Download GitHub Release (.exe when frozen, zipball when running from source) and apply."""
    global _SWAP_LAUNCHED
    _SWAP_LAUNCHED = False

    def report(msg: str) -> None:
        if on_progress:
            on_progress(msg)

    def report_pct(pct: int) -> None:
        if on_percent:
            on_percent(pct)

    is_frozen = bool(getattr(sys, "frozen", False))
    if is_frozen and info.exe_url:
        return _update_frozen_exe(info, report, report_pct)

    if not info.zip_url:
        return False, "El release no contiene archivo descargable."
    if is_frozen and not info.exe_url:
        return False, "El release no incluye el ejecutable BentoBar.exe. Descárgalo desde GitHub."

    tmp_dir = Path(tempfile.mkdtemp(prefix="bentobar_update_"))
    try:
        report(f"Descargando v{info.latest_version}...")
        report_pct(-1)
        zip_path = tmp_dir / "release.zip"
        headers = {"User-Agent": f"BentoBar/{info.current_version}"}
        with httpx.Client(headers=headers, timeout=30.0, follow_redirects=True) as client:
            with client.stream("GET", info.zip_url) as resp:
                if resp.status_code != 200:
                    return False, f"Error al descargar release (HTTP {resp.status_code})."
                total = int(resp.headers.get("content-length") or 0)
                downloaded = 0
                last_ui = 0.0
                last_pct = -2
                with open(zip_path, "wb") as f:
                    for chunk in resp.iter_bytes(chunk_size=65536):
                        f.write(chunk)
                        downloaded += len(chunk)
                        now = time.monotonic()
                        if total > 0:
                            pct = min(99, int(downloaded * 100 / total))
                            if pct >= last_pct + 2 or (now - last_ui) >= 0.12:
                                last_pct = pct
                                last_ui = now
                                report(f"Descargando v{info.latest_version}... {pct}%")
                                report_pct(pct)
                        elif (now - last_ui) >= 0.15:
                            last_ui = now
                            mb = downloaded / (1024 * 1024)
                            report(f"Descargando v{info.latest_version}... ({mb:.1f} MB)")

        report_pct(100)
        report("Extrayendo e instalando archivos...")
        extract_dir = tmp_dir / "extracted"
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(extract_dir)

        subdirs = [p for p in extract_dir.iterdir() if p.is_dir()]
        src_root = subdirs[0] if len(subdirs) == 1 else extract_dir

        old_req_path = project_root / "requirements.txt"
        old_req = old_req_path.read_text(encoding="utf-8", errors="ignore") if old_req_path.exists() else ""

        for item in src_root.iterdir():
            if item.name not in _ALLOWED_ROOT_ITEMS:
                continue
            dest = project_root / item.name
            if item.is_dir():
                shutil.copytree(item, dest, dirs_exist_ok=True)
            else:
                shutil.copy2(item, dest)

        new_req_path = project_root / "requirements.txt"
        new_req = new_req_path.read_text(encoding="utf-8", errors="ignore") if new_req_path.exists() else ""
        if new_req and new_req != old_req:
            venv_py = project_root / ".venv" / "Scripts" / "python.exe"
            if venv_py.exists():
                report("Instalando nuevas dependencias...")
                subprocess.run(
                    [str(venv_py), "-m", "pip", "install", "-r", str(new_req_path)],
                    cwd=str(project_root),
                    capture_output=True,
                    timeout=180,
                    creationflags=_NO_WINDOW,
                )

        report("Actualización lista. Reiniciando...")
        return True, f"Actualizado a v{info.latest_version}. Reiniciando..."
    except Exception as exc:
        return False, f"Error aplicando actualización: {exc}"
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _update_frozen_exe(
    info: UpdateInfo,
    report: Callable[[str], None],
    report_pct: Optional[Callable[[int], None]] = None,
) -> tuple[bool, str]:
    global _SWAP_LAUNCHED
    try:
        report(f"Conectando con GitHub para v{info.latest_version}...")
        if report_pct:
            report_pct(-1)
        tmp_dir = Path(tempfile.gettempdir())
        new_exe = tmp_dir / "BentoBar_new.exe"
        headers = {"User-Agent": f"BentoBar/{info.current_version}"}
        with httpx.Client(headers=headers, timeout=90.0, follow_redirects=True) as client:
            with client.stream("GET", info.exe_url) as resp:
                if resp.status_code != 200:
                    return False, f"Error al descargar ejecutable (HTTP {resp.status_code})."
                total = int(resp.headers.get("content-length") or 0)
                downloaded = 0
                last_ui = 0.0
                last_pct = -2
                with open(new_exe, "wb") as f:
                    for chunk in resp.iter_bytes(chunk_size=65536):
                        f.write(chunk)
                        downloaded += len(chunk)
                        now = time.monotonic()
                        if total > 0:
                            pct = min(99, int(downloaded * 100 / total))
                            if pct >= last_pct + 2 or (now - last_ui) >= 0.12:
                                last_pct = pct
                                last_ui = now
                                mb_done = downloaded / (1024 * 1024)
                                mb_tot = total / (1024 * 1024)
                                report(
                                    f"Descargando v{info.latest_version}... {pct}% ({mb_done:.1f} / {mb_tot:.1f} MB)"
                                )
                                if report_pct:
                                    report_pct(pct)
                        elif (now - last_ui) >= 0.15:
                            last_ui = now
                            mb_done = downloaded / (1024 * 1024)
                            report(f"Descargando v{info.latest_version}... ({mb_done:.1f} MB)")

        report("Verificando archivo descargado...")
        if report_pct:
            report_pct(100)

        size = new_exe.stat().st_size if new_exe.exists() else 0
        with open(new_exe, "rb") as vf:
            magic = vf.read(2)
        if size < 5_000_000 or magic != b"MZ":
            try:
                new_exe.unlink(missing_ok=True)
            except OSError:
                pass
            return False, "El ejecutable descargado está incompleto o fue bloqueado por la red."

        current_exe = Path(sys.executable).resolve()
        ps1_path = tmp_dir / "bentobar_swap_update.ps1"
        with open(ps1_path, "w", encoding="utf-8", newline="\r\n") as pf:
            pf.write(build_swap_ps1_script())

        log_path = _get_update_log_path()
        report("Preparando actualización y reinicio...")
        create_group = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-File",
                str(ps1_path),
                "-OldPid",
                str(os.getpid()),
                "-NewExe",
                str(new_exe),
                "-TargetExe",
                str(current_exe),
                "-LogFile",
                str(log_path),
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=_clean_subprocess_env(),
            creationflags=_NO_WINDOW | create_group,
            close_fds=True,
        )
        _SWAP_LAUNCHED = True
        return True, f"Actualización a v{info.latest_version} lista. Reiniciando BentoBar..."
    except Exception as exc:
        return False, f"Error descargando actualización: {exc}"


def relaunch_app(project_root: Path) -> None:
    """Spawn a fresh BentoBar instance (skipped if EXE swapper already launched)."""
    if _SWAP_LAUNCHED:
        return
    create_group = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    if getattr(sys, "frozen", False):
        subprocess.Popen(
            [str(Path(sys.executable).resolve())],
            cwd=str(Path(sys.executable).resolve().parent),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=_clean_subprocess_env(),
            creationflags=_NO_WINDOW | create_group,
            close_fds=True,
        )
        return
    pyw = project_root / ".venv" / "Scripts" / "pythonw.exe"
    exe = str(pyw) if pyw.exists() else "pythonw.exe"
    subprocess.Popen(
        [exe, "-m", "src.main"],
        cwd=str(project_root),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=_NO_WINDOW | create_group,
        close_fds=True,
    )
