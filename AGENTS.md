# AGENTS.md — BentoBar (Sakura Edition)

Instrucciones operativas para agentes de código (OpenAI Codex, Antigravity, etc.) que trabajen en este repositorio.

## 1. Resumen del proyecto
- **App**: **BentoBar** — `v2.0.0` (**Sakura Edition**)
- **Plataforma**: Windows 11 (Python 3.13 + PySide6, empaquetado con PyInstaller + Inno Setup)
- **Repositorio**: `https://github.com/crisyov/bentobar` (rama principal: `main`)
- **Idioma**: Responde al usuario de forma concisa en **español**.

BentoBar es una barra interactiva compacta en el borde superior de Windows 11 con estética *Sakura nocturna*: reloj digital, reproductor multimedia (PC SMTC, celular por cable USB-C vía ADB + `scrcpy`, receptor Bluetooth A2DP WinRT integrado), letras sincronizadas con Romaji offline automático, mezclador de volumen por app, cola de reproducción y notificaciones de Windows/Microsoft Teams sin robar el foco.

## 2. Mapa de arquitectura
```text
src/
  __init__.py               Versión (__version__) y GITHUB_REPO
  main.py                   Entrypoint, --smoke-test, --self-check, bridges y wiring
  config.py                 AppConfig y persistencia en %APPDATA%\BentoBar\config.json
  theme.py                  Design tokens Sakura Dark/Light, WCAG AA, ThemeManager y QSS
  models.py                 Dataclasses de pista, letra y notificaciones
  media_controller.py       Orquestador multimedia (USB-C ADB, SMTC, WASAPI/Shazam)
  lyrics/
    lrc_parser.py           Parser LRC y sincronización por offset
    lrclib_client.py        LRCLIB + portadas compatibles con Fortinet
    romanizer.py            Conversión offline Japonés/Coreano -> Romaji (lru_cache)
  sources/
    adb_source.py           Metadatos, controles y cola vía ADB + bentobar-media.dex
    usb_audio_bridge.py     Audio estéreo 48 kHz por USB-C vía scrcpy-server-v5.1
    bt_audio_receiver.py    Receptor Bluetooth A2DP nativo (WinRT)
    phone_audio_manager.py  Conmutador USB-C / Bluetooth / off
    smtc_source.py          Sesiones multimedia locales de Windows
    audio_recognizer.py     WASAPI loopback + FFT 16 bandas + Shazam
    win_notifications.py    wpndatabase.db + UIA para Teams/toasts sin robar foco
  ui/
    notch_window.py         Ventana principal del notch (60 fps, escalado uniforme, fullscreen)
    widgets.py              SakuraEmblemWidget, SakuraPetalOverlay, botones vectoriales, docks
    lyrics_widget.py        Lienzo sincronizado (Original+Romaji / Original / Romaji)
    floating_lyrics.py      Ventana flotante translúcida de letras
    notifications_widget.py Banner y centro de notificaciones (con modo privacidad)
    volume_mixer_widget.py  Mezclador de volumen por aplicación
    queue_widget.py         Cola de reproducción ("A continuación")
    settings_window.py      Configuración & Acerca de (9 secciones)
    tray.py                 Bandeja del sistema con BentoBar.ico
    audio_bridge_dialog.py  Diálogo de audio USB-C / Bluetooth
    adb_dialog.py           Asistente USB / ADB Wi-Fi
    update_dialog.py        Actualizaciones manuales desde GitHub Releases
  utils/
    resources.py            Caché de recursos de marca y DWM Windows 11
    window_detector.py      Detección UIA de pestañas detrás del notch y modo pantalla completa
    volume.py               API pycaw de volumen por app
    updater.py              Auto-actualizador GitHub Releases + swapper PowerShell
    autostart.py            Registro HKCU Run
    uia_com.py              Helpers COM/UIA por hilo
assets/branding/            Icon.png, Logo.png, Logo_dark.png, Banner.png, BentoBar.ico, check_*.png
android_helper/             BentoMediaAction.java (compilado en assets/bentobar-media.dex)
installer/BentoBar.iss      Instalador Inno Setup (por usuario, sin admin)
bentobar.spec               Especificación PyInstaller
scripts/generate_icon.py    Regenera BentoBar.ico (9 tamaños), icon.ico, Logo_dark.png y check_*.png
scripts/build_exe.ps1       Compilación completa EXE + Instalador
scripts/setup_dev.ps1       Bootstrap de entorno local (.venv, deps, ADB/ISCC/gh, self-check)
requirements-dev.txt        Dependencias de ejecución + PyInstaller
tests/test_core.py          Suite de pruebas unitarias, contraste WCAG AA y red
DESIGN_SYSTEM.md            Referencia visual y tokens Sakura Edition
CHANGELOG.md                Historial de versiones
```

## 3. Reglas técnicas obligatorias
1. **Sistema de diseño Sakura** (`src/theme.py` + `DESIGN_SYSTEM.md`):
   - **No** hardcodees colores en widgets nuevos; consume siempre `get_theme_manager().tokens` (`ThemeTokens`).
   - Mantén contraste mínimo **WCAG AA** en **Sakura Dark** y **Sakura Light** (y compatibilidad con *Alto contraste*).
2. **PySide6 / Tipografía**:
   - **Nunca** pases un `float` a `QFont(familia, tam)`. Usa `make_font(point_size, weight)` de `src/theme.py` o `font.setPointSizeF(...)`.
   - En `QPen` con `QLinearGradient`, envuelve el gradiente en `QBrush(grad)`.
3. **Interacción sin robo de foco**:
   - Conserva `Qt.WindowType.WindowDoesNotAcceptFocus`, `WS_EX_NOACTIVATE` (`0x08000000`) y `MA_NOACTIVATE` (`WM_MOUSEACTIVATE` -> `(True, 3)`) en ventanas del notch/overlay.
4. **Escalado proporcional uniforme**:
   - Al agregar controles en `notch_window.py`, escálalos en `_apply_scale_metrics()` para que `small (100%)`, `medium (115%)`, `large (130%)` y `xlarge (150%)` mantengan proporciones idénticas sin recortes ni espacio muerto.
5. **Rendimiento en reposo**:
   - Mantén temporizadores de alta frecuencia detenidos cuando no hay animación activa (objetivo CPU en reposo `< 1%`).
   - El overlay de pétalos (`SakuraPetalOverlay`) debe ser `WA_TransparentForMouseEvents`, máximo 4 pétalos, `< 1000 ms`, y detener su `QTimer` al terminar.
6. **Compatibilidad de configuración**:
   - Toda nueva opción en `AppConfig` (`src/config.py`) debe tener valor por defecto y validación en `_validate_config()` sin romper archivos `config.json` anteriores.
7. **Entorno Windows / PowerShell 5.1**:
   - Usa siempre `.\.venv\Scripts\python.exe`.
   - Encadena comandos con `;` (no `&&` ni `||` en PowerShell 5.1).
   - Evita `\"` dentro de `python -c "..."`; usa `-m` o here-strings `@' ... '@ | .\.venv\Scripts\python.exe -`.

## 4. Guardrails de seguridad y colaboración
- **Al iniciar sesión**: ejecuta `git status --short; git log -n 5 --oneline` para ver cambios recientes hechos por el otro agente (Antigravity o Codex).
- **NUNCA** cierres, sobrescribas ni lances `%LOCALAPPDATA%\BentoBar\BentoBar.exe` (el usuario valida actualizaciones reales sobre su instalación).
- **NUNCA** hagas commit de `dist/`, `build/`, `.venv/`, `config.json`, ni archivos temporales/capturas.
- **NUNCA** ejecutes `git push` ni `gh release create` sin confirmación explícita del usuario.
- Mantén commits atómicos y claros; actualiza `CHANGELOG.md` (y `DESIGN_SYSTEM.md` si cambia el diseño).
- Si actualizas versión, hazlo de forma consistente en `src/__init__.py`, `installer/BentoBar.iss` y `README.md`.
- No inventes métricas de rendimiento ni resultados de pruebas; reporta solo salidas reales.

## 5. Comandos de verificación y compilación
```powershell
# Pruebas completas (incluye pruebas en vivo de red: LRCLIB y portadas)
.\.venv\Scripts\python.exe -m tests.test_core

# Smoke test de estados de UI en código fuente (exit 0)
.\.venv\Scripts\python.exe -m src.main --smoke-test

# Regenerar iconos (9 tamaños) y Logo_dark.png
.\.venv\Scripts\python.exe scripts\generate_icon.py

# Compilar EXE portable
.\.venv\Scripts\pyinstaller.exe --noconfirm --clean bentobar.spec

# Verificar EXE congelado (console=False requiere Start-Process -Wait -PassThru)
$out = "$env:TEMP\bentobar_selfcheck.txt"
$p = Start-Process -FilePath ".\dist\BentoBar.exe" -ArgumentList @("--self-check", "--self-check-out", $out) -Wait -PassThru
Write-Output "SELF_CHECK_EXIT=$($p.ExitCode)"; Get-Content $out
$p2 = Start-Process -FilePath ".\dist\BentoBar.exe" -ArgumentList @("--smoke-test") -Wait -PassThru
Write-Output "SMOKE_EXIT=$($p2.ExitCode)"

# Compilar instalador Inno Setup
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" "installer\BentoBar.iss"
```
