"""USB-C Android audio receiver using embedded scrcpy-server and PyAudioWPatch."""

from __future__ import annotations

from pathlib import Path
import random
import socket
import subprocess
import sys
import threading
import time
from typing import Optional

from PySide6.QtCore import QObject, Signal

from src.sources.adb_source import find_adb_executable

try:
    import pyaudiowpatch as pyaudio

    _PYAUDIO_AVAILABLE = True
except Exception:
    pyaudio = None  # type: ignore[assignment]
    _PYAUDIO_AVAILABLE = False

SCRCPY_VERSION = "5.1"
SCRCPY_SERVER_FILENAME = f"scrcpy-server-v{SCRCPY_VERSION}"
REMOTE_SERVER_PATH = "/data/local/tmp/scrcpy-server.jar"
SAMPLE_RATE = 48000
CHANNELS = 2
FRAME_BYTES = 4  # 2 channels * 16-bit PCM

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def find_scrcpy_server() -> Optional[Path]:
    """Locate bundled scrcpy-server-v5.1 in PyInstaller _MEIPASS or local assets/."""
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "assets" / SCRCPY_SERVER_FILENAME)
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / "assets" / SCRCPY_SERVER_FILENAME)
    candidates.append(Path(__file__).resolve().parent.parent.parent / "assets" / SCRCPY_SERVER_FILENAME)
    for path in candidates:
        if path.exists() and path.is_file():
            return path
    return None


def _find_free_local_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise EOFError("Stream closed before receiving expected bytes")
        buf.extend(chunk)
    return bytes(buf)


class UsbAudioBridge(QObject):
    """Streams live stereo 48kHz PCM audio from an Android 11+ phone over USB-C ADB."""

    status_changed = Signal(str, str)  # (state, friendly_label)

    def __init__(self, enabled: bool = False, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._enabled = bool(enabled)
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._state = "off"
        self._status_text = "Audio USB-C desactivado"
        self._device_name = ""
        self._pushed_serials: set[str] = set()
        self._active_sock: Optional[socket.socket] = None
        self._active_proc: Optional[subprocess.Popen] = None

    @property
    def state(self) -> str:
        return self._state

    @property
    def status_text(self) -> str:
        return self._status_text

    @property
    def device_name(self) -> str:
        return self._device_name

    def _emit_status(self, state: str, label: str) -> None:
        with self._lock:
            changed = (state != self._state) or (label != self._status_text)
            self._state = state
            self._status_text = label
        if changed:
            self.status_changed.emit(state, label)

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        if self._enabled:
            self._ensure_thread()
        else:
            self._emit_status("off", "Audio USB-C desactivado")

    def stop(self) -> None:
        self._running = False
        self._enabled = False
        self._abort_active_session()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.5)
        self._device_name = ""
        self._emit_status("off", "Audio USB-C desactivado")

    def set_enabled(self, enabled: bool) -> None:
        want = bool(enabled)
        if want == self._enabled and (not want or (self._thread and self._thread.is_alive())):
            return
        self._enabled = want
        if want:
            if not self._running:
                self._running = True
            self._ensure_thread()
        else:
            self._abort_active_session()
            self._device_name = ""
            self._emit_status("off", "Audio USB-C desactivado")

    def _ensure_thread(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(
            target=self._supervisor_loop, name="UsbAudioBridge", daemon=True
        )
        self._thread.start()

    def _abort_active_session(self) -> None:
        sock = self._active_sock
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass
        proc = self._active_proc
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass

    def _run_adb(self, adb_exe: str, args: list[str], timeout: float = 4.0) -> Optional[str]:
        try:
            res = subprocess.run(
                [adb_exe, *args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                creationflags=_NO_WINDOW,
            )
            if res.returncode == 0:
                return res.stdout.strip()
            return None
        except Exception:
            return None

    def _first_device_status(self, adb_exe: str) -> tuple[str, str]:
        out = self._run_adb(adb_exe, ["devices"], timeout=6.0)
        if out is None:
            return "waiting", ""
        fallback = ""
        for line in out.splitlines()[1:]:
            parts = line.strip().split()
            if len(parts) < 2:
                continue
            serial, st = parts[0], parts[1]
            if st == "device":
                return "device", serial
            if not fallback:
                fallback = st
        return (fallback or "waiting"), ""

    def _get_phone_info(self, adb_exe: str, serial: str) -> tuple[int, str]:
        sdk_str = self._run_adb(
            adb_exe, ["-s", serial, "shell", "getprop", "ro.build.version.sdk"], timeout=2.5
        )
        try:
            sdk = int((sdk_str or "0").strip())
        except ValueError:
            sdk = 0

        model = (
            self._run_adb(
                adb_exe, ["-s", serial, "shell", "getprop", "ro.product.marketname"], timeout=2.5
            )
            or self._run_adb(
                adb_exe, ["-s", serial, "shell", "getprop", "ro.product.model"], timeout=2.5
            )
            or serial
        )
        return sdk, model.strip()

    def _open_audio_output(self):
        pa = pyaudio.PyAudio()
        try:
            stream = pa.open(
                format=pyaudio.paInt16,
                channels=CHANNELS,
                rate=SAMPLE_RATE,
                output=True,
                frames_per_buffer=1024,
            )
            return pa, stream
        except Exception:
            try:
                dev = pa.get_default_output_device_info()
                stream = pa.open(
                    format=pyaudio.paInt16,
                    channels=CHANNELS,
                    rate=SAMPLE_RATE,
                    output=True,
                    output_device_index=int(dev["index"]),
                    frames_per_buffer=1024,
                )
                return pa, stream
            except Exception:
                pa.terminate()
                raise

    def _supervisor_loop(self) -> None:
        while self._running and self._enabled:
            adb_exe = find_adb_executable()
            server_path = find_scrcpy_server()
            if not adb_exe or not server_path or not _PYAUDIO_AVAILABLE:
                self._emit_status("error", "Falta ADB, scrcpy-server o PyAudioWPatch")
                time.sleep(3.0)
                continue

            status, serial = self._first_device_status(adb_exe)
            if status == "unauthorized":
                self._emit_status("waiting", "Acepta 'Depuración USB' en tu celular")
                time.sleep(1.5)
                continue
            if status != "device" or not serial:
                self._device_name = ""
                self._emit_status("waiting", "Esperando celular conectado por USB-C...")
                time.sleep(1.5)
                continue

            sdk, model = self._get_phone_info(adb_exe, serial)
            self._device_name = model
            if 0 < sdk < 30:
                self._emit_status("error", f"{model}: requiere Android 11+ para audio USB-C")
                time.sleep(4.0)
                continue

            self._emit_status("connecting", f"Conectando audio USB-C ({model})...")
            self._stream_session(adb_exe, server_path, serial, model)

            if self._running and self._enabled:
                time.sleep(1.4)

    def _stream_session(
        self, adb_exe: str, server_path: Path, serial: str, model: str
    ) -> None:
        port = 0
        proc: Optional[subprocess.Popen] = None
        sock: Optional[socket.socket] = None
        pa = None
        stream = None

        try:
            exists = self._run_adb(
                adb_exe,
                ["-s", serial, "shell", f"[ -s {REMOTE_SERVER_PATH} ] && echo OK"],
                timeout=3.0,
            )
            if serial not in self._pushed_serials or exists != "OK":
                pushed = self._run_adb(
                    adb_exe,
                    ["-s", serial, "push", str(server_path), REMOTE_SERVER_PATH],
                    timeout=10.0,
                )
                if pushed is None:
                    self._emit_status("error", f"No se pudo enviar servidor a {model}")
                    return
                self._pushed_serials.add(serial)

            port = _find_free_local_port()
            scid = f"{random.getrandbits(31):08x}"
            fwd_ok = self._run_adb(
                adb_exe,
                ["-s", serial, "forward", f"tcp:{port}", f"localabstract:scrcpy_{scid}"],
                timeout=3.0,
            )
            if fwd_ok is None:
                self._emit_status("error", "No se pudo abrir túnel ADB para audio")
                return

            server_cmd = (
                f"CLASSPATH={REMOTE_SERVER_PATH} app_process / com.genymobile.scrcpy.Server "
                f"{SCRCPY_VERSION} scid={scid} log_level=warn tunnel_forward=true "
                "video=false audio=true audio_codec=raw audio_source=output "
                "control=false cleanup=false send_device_meta=false "
                "send_frame_meta=false send_stream_meta=true send_dummy_byte=true"
            )
            proc = subprocess.Popen(
                [adb_exe, "-s", serial, "shell", server_cmd],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                creationflags=_NO_WINDOW,
            )
            self._active_proc = proc

            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                if not self._running or not self._enabled:
                    return
                if proc.poll() is not None:
                    break
                try:
                    candidate = socket.create_connection(("127.0.0.1", port), timeout=1.0)
                    candidate.settimeout(4.0)
                    dummy = _recv_exact(candidate, 1)
                    if not dummy:
                        candidate.close()
                        time.sleep(0.12)
                        continue
                    codec_hdr = _recv_exact(candidate, 4)
                    sock = candidate
                    self._active_sock = sock
                    break
                except (ConnectionRefusedError, EOFError, OSError):
                    time.sleep(0.12)

            if sock is None:
                self._emit_status("error", f"No se pudo conectar audio USB-C en {model}")
                return

            if codec_hdr not in (b"\x00raw", b"raw\x00"):
                if codec_hdr == b"\x00\x00\x00\x00":
                    self._emit_status("error", f"{model} deshabilitó captura de audio")
                else:
                    self._emit_status("error", f"Codec inesperado del servidor: {codec_hdr!r}")
                return

            pa, stream = self._open_audio_output()
            sock.settimeout(1.5)
            self._emit_status("connected", f"Audio USB-C · {model}")

            leftover = b""
            while self._running and self._enabled:
                if proc.poll() is not None:
                    break
                try:
                    data = sock.recv(4096)
                except socket.timeout:
                    # Keep the USB tunnel open while the phone is silent/paused.
                    continue
                except OSError:
                    break

                if not data:
                    break

                buf = leftover + data
                usable = len(buf) - (len(buf) % FRAME_BYTES)
                leftover = buf[usable:]
                if usable > 0:
                    try:
                        stream.write(buf[:usable])
                    except Exception:
                        break
        except Exception as exc:
            if self._running and self._enabled:
                self._emit_status("error", f"Error audio USB-C: {exc}")
        finally:
            self._active_sock = None
            self._active_proc = None
            if stream is not None:
                try:
                    stream.stop_stream()
                    stream.close()
                except Exception:
                    pass
            if pa is not None:
                try:
                    pa.terminate()
                except Exception:
                    pass
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=1.0)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
            if port:
                self._run_adb(adb_exe, ["-s", serial, "forward", "--remove", f"tcp:{port}"], timeout=2.0)
