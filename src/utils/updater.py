"""GitHub Releases auto-updater for NusaMusic Notch."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Callable, Optional
import zipfile

import httpx

from src import GITHUB_REPO, __version__

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_ALLOWED_ROOT_ITEMS = {"src", "tests", "requirements.txt", "run.bat", "Iniciar_NusaMusic.vbs", "README.md", ".gitignore"}


@dataclass(slots=True)
class UpdateInfo:
    """Result from checking GitHub Releases for a newer version."""

    current_version: str
    latest_version: str = ""
    has_update: bool = False
    release_notes: str = ""
    release_url: str = ""
    zip_url: str = ""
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
        "User-Agent": f"NusaMusicNotch/{current_version}",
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
            return UpdateInfo(
                current_version=current_version,
                latest_version=latest_ver,
                has_update=has_upd,
                release_notes=str(data.get("body") or "").strip(),
                release_url=str(data.get("html_url") or f"https://github.com/{repo}/releases"),
                zip_url=str(data.get("zipball_url") or ""),
            )
    except Exception as exc:
        return UpdateInfo(
            current_version=current_version,
            error=f"No se pudo conectar con GitHub: {exc}",
        )


def download_and_apply_update(
    info: UpdateInfo,
    project_root: Path,
    on_progress: Optional[Callable[[str], None]] = None,
) -> tuple[bool, str]:
    """Download GitHub Release zipball and apply code updates safely (preserving .venv and config)."""
    if not info.zip_url:
        return False, "El release no contiene archivo descargable."

    def report(msg: str) -> None:
        if on_progress:
            on_progress(msg)

    tmp_dir = Path(tempfile.mkdtemp(prefix="nusa_update_"))
    try:
        report(f"Descargando v{info.latest_version}...")
        zip_path = tmp_dir / "release.zip"
        headers = {"User-Agent": f"NusaMusicNotch/{info.current_version}"}
        with httpx.Client(headers=headers, timeout=30.0, follow_redirects=True) as client:
            with client.stream("GET", info.zip_url) as resp:
                if resp.status_code != 200:
                    return False, f"Error al descargar release (HTTP {resp.status_code})."
                with open(zip_path, "wb") as f:
                    for chunk in resp.iter_bytes(chunk_size=65536):
                        f.write(chunk)

        report("Extrayendo archivos...")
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


def relaunch_app(project_root: Path) -> None:
    """Spawn a fresh detached NusaMusic Notch instance."""
    pyw = project_root / ".venv" / "Scripts" / "pythonw.exe"
    exe = str(pyw) if pyw.exists() else "pythonw.exe"
    subprocess.Popen(
        [exe, "-m", "src.main"],
        cwd=str(project_root),
        creationflags=_NO_WINDOW | getattr(subprocess, "DETACHED_PROCESS", 0),
    )
