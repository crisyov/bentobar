# BentoBar

Tu cajita compacta en el borde superior de Windows 11 con animación fluida a 60 fps: reloj, música (celular USB + Bluetooth Audio Receiver / PC), letras sincronizadas con **Romaji** automático y notificaciones de Windows / Teams.

## Funciones principales

1. **Reloj, música y animación fluida a 60 fps**:
   - Se despliega suavemente al acercar el cursor o hacer clic.
   - Si no hay música ni actividad tras unos minutos (configurable: 1, 2, 5 min o Nunca), se minimiza a un **indicador discreto** arriba al centro y vuelve a mostrarse automáticamente si **cambia la hora**, **detecta música** o **conectas el celular**.
2. **Celular USB (Oficina / Fortinet) + Bluetooth Audio Receiver**:
   - Sigue escuchando el audio por **Bluetooth Audio Receiver**.
   - Conecta tu Xiaomi por cable USB con **Depuración USB** para ver título, artista, carátula, progreso en vivo y controles de **Anterior / Play-Pausa / Siguiente**.
3. **Letra sincronizada anclada o flotante (con Romaji automático)**:
   - Haz clic en la burbuja (`""`) para ver la letra sincronizada en **BentoBar**.
   - Convierte automáticamente letras en **Japonés (Kanji/Hiragana/Katakana)** y **Coreano (Hangul)** a **Romaji** con la letra original debajo (puedes alternar el botón **`Romaji`** en cualquier momento).
   - Pulsa **`Flotar ↗`** para desanclarla a una ventana **transparente, movible y redimensionable** (al pasar el mouse aparecen los controles de opacidad, sincronización `-0.5s`/`+0.5s`, volver a anclar o cerrar).
4. **Notificaciones de Windows en BentoBar (Teams, WhatsApp, todas las apps)**:
   - Muestra un **banner amplio momentáneo** arriba cuando llega una notificación y guarda el historial en un listado tipo celular accesible desde el ícono de **campana (🔔)**.
   - Incluye opción activa por defecto para **ocultar los popups de abajo a la derecha** de Windows (y acceso rápido a *No molestar* de Windows desde el mismo panel o la bandeja).

## Instalación en otros equipos (sin Python)

Descarga desde [GitHub Releases](https://github.com/crisyov/bentobar/releases):
- **`BentoBar-Setup-v1.2.0.exe`**: instalador para Windows 11 (sin requerir permisos de administrador, crea acceso directo e inicio automático opcional).
- **`BentoBar.exe`**: versión portable de un solo archivo (incluye `adb.exe`, diccionarios de Romaji y auto-actualizador desde GitHub).

## Cómo iniciar desde código fuente

Haz doble clic en **`Iniciar_BentoBar.vbs`** (en segundo plano sin consola) o en **`run.bat`**.

## Compilar EXE e Instalador

```powershell
.\scripts\build_exe.ps1
```

## Actualizaciones desde GitHub

- La app revisa automáticamente si hay nuevas versiones publicadas en **GitHub Releases** (`crisyov/bentobar`) y también puedes pulsar **Buscar actualizaciones...** en el menú de la bandeja del sistema para descargar e instalar mejoras en un clic.
- Para publicar una nueva versión en GitHub:
  1. Actualiza `__version__` en `src/__init__.py` y `MyAppVersion` en `installer/BentoBar.iss`.
  2. Compila `BentoBar.exe` e instalador con `.\scripts\build_exe.ps1`.
  3. Haz commit, `git push origin main`, y publica el release adjuntando ambos `.exe`:
     `gh release create vX.Y.Z dist\BentoBar.exe dist\BentoBar-Setup-vX.Y.Z.exe --title "BentoBar vX.Y.Z" --notes "..."`
