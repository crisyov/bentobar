<p align="center">
  <img src="assets/branding/Banner.png" alt="BentoBar — Sakura Edition" width="100%" />
</p>

# BentoBar — Sakura Edition

Barra interactiva compacta para **Windows 11** inspirada en la estética **Sakura nocturna**: reloj digital, reproductor multimedia (PC, celular por USB-C y receptor Bluetooth A2DP integrado), letras sincronizadas con **Romaji** automático, mezclador de volumen por aplicación y notificaciones de Windows / Microsoft Teams.

---

## Novedades en v2.0.0 — Sakura Edition

El desarrollo experimental de **Sakura Pulse / Sakura Beat** se realiza por fases,
con revisión visual y activación optativa mediante `--sakura-pulse`. Consulta
[cómo estamos trabajando](docs/COMO_TRABAJAMOS.md) y el
[informe técnico de Sakura Beat v0.2](docs/sakura-beat-v020.md), que detalla las
pruebas completadas y la validación multimedia física pendiente.

- **Identidad visual Sakura nocturna**: paleta centralizada (`#100D19`, `#191321`, `#F69BCC`, `#FFF0DE`, `#9575AD`) con soporte en tiempo real para **Sakura Dark**, **Sakura Light** y **Seguir configuración de Windows** (además de *Alto contraste*). Consulta [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md).
- **Emblema y pétalos Sakura**: flor de 5 pétalos con 3 barras de ecualizador animadas durante reproducción, placeholder Sakura cuando no hay portada y pétalos sutiles click-through al expandir o cambiar de tema (desactivables, 0% CPU en reposo).
- **Ventana de Configuración y Acerca de**: 9 secciones funcionales (General, Apariencia con vista previa en vivo, Animaciones, Reloj, Multimedia, Letras y Romaji, Notificaciones, Rendimiento y Acerca de con banner y logotipo oficial).
- **Letras mejoradas**: modos *Original + Romaji*, *Solo original* y *Solo Romaji*, línea activa destacada en Sakura Pink, tipografía con respaldo japonés (`Segoe UI Variable Text`, `Yu Gothic UI`, `Meiryo`) y caché LRU de Romaji.
- **Notificaciones con privacidad**: acento lateral Sakura, opción para ocultar contenido sensible, lista de aplicaciones silenciadas y duración configurable.
- **Modo pantalla completa / juegos**: ocultamiento y reducción de efectos automáticos usando APIs documentadas de Windows (`SHQueryUserNotificationState`, sin hooks ni inyección).

---

## Funciones principales

1. **Reloj, emblema Sakura y animación fluida**:
   - Se despliega suavemente al acercar el cursor o hacer clic (retraso y velocidad configurables).
   - Se minimiza automáticamente al detectar **pestañas reales** detrás del notch, por inactividad o durante juegos/video en pantalla completa.
   - 5 tamaños (`Auto`, `Small 100%`, `Medium 115%`, `Large 130%`, `Extra Large 150%`) con escalado proporcional uniforme.
   - Carrusel con flechas laterales (`OutBack`) e indicador inferior de puntos que se expande en íconos al pasar el cursor.
2. **Audio del celular en PC integrado (USB-C + Bluetooth A2DP nativo)**:
   - **Por cable USB-C**: audio estéreo a 48 kHz sin cortes mediante `scrcpy-server-v5.1` embebido.
   - **Receptor Bluetooth integrado**: usa la API nativa WinRT de Windows 11 sin abrir apps externas.
   - Controles completos por ADB en Spotify y YouTube Music: barra de progreso interactiva, `-10s/+10s`, aleatorio, repetir, *Me gusta* (`♡ / ♥`) y cola *A continuación*.
3. **Letras sincronizadas con Romaji automático**:
   - Ancladas en el notch o en ventana flotante translúcida, movible y redimensionable.
   - Conversión offline de Japonés (Kanji/Hiragana/Katakana) y Coreano (Hangul) a Romaji.
4. **Mezclador de volumen por aplicación**:
   - Volumen principal y por app estilo Windows 11 integrado en el notch.
5. **Notificaciones de Windows y Microsoft Teams**:
   - Banner momentáneo, centro de notificaciones tipo móvil y supresión opcional de popups nativos sin robar el foco.

---

## Instalación y compilación

### Descargar en otros equipos (sin Python)
Desde [GitHub Releases](https://github.com/crisyov/bentobar/releases):
- **`BentoBar-Setup-v2.0.0.exe`**: instalador por usuario (sin permisos de administrador, acceso directo e inicio automático opcional).
- **`BentoBar.exe`**: ejecutable portable todo en uno.

### Configurar en una PC nueva (desarrollo con Codex / Antigravity)
```powershell
git clone https://github.com/crisyov/bentobar.git
cd bentobar
.\scripts\setup_dev.ps1
```

### Ejecutar desde código fuente
Haz doble clic en **`Iniciar_BentoBar.vbs`** o **`run.bat`**, o ejecuta:
```powershell
.\.venv\Scripts\python.exe -m src.main
```

### Regenerar iconos y compilar Release local
```powershell
.\scripts\build_exe.ps1
```

### Ejecutar pruebas automatizadas
```powershell
.\.venv\Scripts\python.exe -m tests.test_core
.\.venv\Scripts\python.exe -m src.main --smoke-test
```

---

## Estructura principal

```text
assets/branding/      Icon.png, Logo.png, Logo_dark.png, Banner.png, BentoBar.ico, check_*.png
src/theme.py          Design tokens Sakura Dark/Light, WCAG AA, ThemeManager y QSS compartido
src/config.py         Persistencia compatible en %APPDATA%\BentoBar\config.json
src/utils/resources.py Caché de recursos de marca y DWM Windows 11
src/ui/               Notch, widgets Sakura, letras, notificaciones, mezclador, cola, SettingsWindow y tray
src/sources/          ADB, scrcpy USB-C audio, BT A2DP WinRT, SMTC, Shazam/WASAPI, notificaciones Win/Teams
```

---

## Actualizaciones

La app revisa **GitHub Releases** (`crisyov/bentobar`) al iniciar y cada 10 minutos, mostrando un aviso compacto en el notch con barra de progreso en vivo al actualizar.

Consulta el historial completo de cambios en [CHANGELOG.md](CHANGELOG.md).
