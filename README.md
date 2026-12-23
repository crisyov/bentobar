# BentoBar

Tu cajita compacta en el borde superior de Windows 11 con animación fluida a 60 fps: reloj, música (celular USB + Bluetooth Audio Receiver / PC), letras sincronizadas con **Romaji** automático y notificaciones de Windows / Teams.

## Funciones principales

1. **Reloj, visualizador minimalista y animación fluida a 60 fps**:
   - Se despliega suavemente al acercar el cursor o hacer clic.
   - Muestra una **animación momentánea con carátula y canción** al iniciar o cambiar de pista y luego vuelve a minimizarse.
   - Incluye un **visualizador espectral minimalista** (onda compacta de 11 barras blancas) exclusivamente en el **indicador minimizado**, además de **carrusel con flechas laterales** (animación de rebote), indicador inferior que se expande en íconos al pasar el cursor y ajuste **Tamaño del notch** (`Auto`, `Small 100%`, `Medium 115%`, `Large 130%`, `Extra Large 150%`) desde la bandeja del sistema.
   - Se minimiza automáticamente al **indicador discreto** si detecta **pestañas reales** (de navegadores como Edge/Chrome/Brave/Firefox o Explorador de archivos) detrás del notch (para verlas y hacerles clic cómodamente) o tras unos minutos de inactividad, y vuelve a mostrarse automáticamente cuando quedan libres o detecta música.
2. **Audio del celular en PC integrado (USB-C + Bluetooth nativo)**:
   - Escucha la música y apps multimedia de tu celular directamente en tus audífonos de la PC **sin abrir apps externas**:
     - **Por cable USB-C** (activado por defecto al conectar): audio estéreo a 48 kHz sin latencia ni cortes de Bluetooth mediante el servidor embebido de `scrcpy`.
     - **Receptor Bluetooth integrado (A2DP)**: reemplaza por completo a *Bluetooth Audio Receiver* usando la API nativa de Windows 11 desde el ícono de **audífonos (🎧)** en BentoBar o en la bandeja (**Audio del celular en PC**).
   - Detecta título, artista, álbum, carátula, progreso en vivo, barra de progreso **interactiva (clic/arrastrar para adelantar o retroceder)**, saltos **-10s / +10s**, **Aleatorio**, **Repetir**, botón de **Me gusta (♡ / ♥)** y **Cola de reproducción ("A continuación")** sincronizados con **Spotify y YouTube Music** del celular vía ADB incluso detrás de Fortinet y con la pantalla del celular apagada.
   - Interfaz compacta estilo NUSA/Apple con controles de cristal oscuro, cabecera integrada junto a la portada y fila única de botones (**Letra / Cola / Controles / Volumen**). Las notificaciones y clics en BentoBar **nunca roban el foco** de lo que estás escribiendo.
3. **Letra sincronizada anclada o flotante (con Romaji automático)**:
   - Haz clic en la burbuja (`""`) para ver la letra sincronizada en **BentoBar**.
   - Convierte automáticamente letras en **Japonés (Kanji/Hiragana/Katakana)** y **Coreano (Hangul)** a **Romaji** con la letra original debajo (puedes alternar el botón **`Romaji`** en cualquier momento).
   - Pulsa **`Flotar ↗`** para desanclarla a una ventana **transparente, movible y redimensionable** (al pasar el mouse aparecen los controles de opacidad, sincronización `-0.5s`/`+0.5s`, volver a anclar o cerrar).
4. **Mezclador de volumen por aplicación integrado**:
   - Pulsa el ícono de **bocina (🔊)** en el reproductor (o **Mezclador de volumen...** en la bandeja) para abrir el mezclador estilo Windows 11 dentro del notch.
   - Controla el **volumen principal** (con el dispositivo de salida activo) y el **volumen/silencio individual** de cada app (Edge, Teams, Cloud PBX, BentoBar USB-C, Bluetooth, Sonidos del sistema), con indicador de apps reproduciendo audio en vivo. Clic derecho en la bocina silencia al instante.
5. **Notificaciones de Windows en BentoBar (Teams, WhatsApp, todas las apps)**:
   - Muestra íconos y nombres limpios por aplicación, un **banner amplio momentáneo** arriba al llegar un aviso y el **ícono + contador de no leídas** en la barra compacta.
   - Guarda el historial en un listado tipo celular accesible desde la **campana (🔔)** (se cierra automáticamente al hacer clic fuera de él).
   - Incluye opción activa por defecto para **ocultar los popups de abajo a la derecha** de Windows (y acceso rápido a *No molestar* de Windows desde el mismo panel o la bandeja).

## Instalación en otros equipos (sin Python)

Descarga desde [GitHub Releases](https://github.com/crisyov/bentobar/releases):
- **`BentoBar-Setup-v1.9.2.exe`**: instalador para Windows 11 (sin requerir permisos de administrador, crea acceso directo e inicio automático opcional).
- **`BentoBar.exe`**: versión portable de un solo archivo (incluye `adb.exe`, `scrcpy-server-v5.1`, receptor Bluetooth nativo, diccionarios de Romaji y auto-actualizador desde GitHub).

## Cómo iniciar desde código fuente

Haz doble clic en **`Iniciar_BentoBar.vbs`** (en segundo plano sin consola) o en **`run.bat`**.

## Compilar EXE e Instalador

```powershell
.\scripts\build_exe.ps1
```

## Actualizaciones desde GitHub

- La app revisa automáticamente al iniciar y cada 10 minutos si hay nuevas versiones publicadas en **GitHub Releases** (`crisyov/bentobar`), mostrando un **aviso compacto en el notch** con los botones **Más tarde** y **Actualizar** en un clic (sin robar el foco), y al actualizar muestra la barra de progreso en vivo dentro del mismo notch. También puedes pulsar **Buscar actualizaciones...** en la bandeja del sistema.
- Para publicar una nueva versión en GitHub:
  1. Actualiza `__version__` en `src/__init__.py` y `MyAppVersion` en `installer/BentoBar.iss`.
  2. Compila `BentoBar.exe` e instalador con `.\scripts\build_exe.ps1`.
  3. Haz commit, `git push origin main`, y publica el release adjuntando ambos `.exe`:
     `gh release create vX.Y.Z dist\BentoBar.exe dist\BentoBar-Setup-vX.Y.Z.exe --title "BentoBar vX.Y.Z" --notes "..."`
