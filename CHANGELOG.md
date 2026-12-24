# Changelog — BentoBar

## Sakura Beat v0.3 — Hard Pulse (laboratorio)
- Vista simultánea A/B con Bass Pulse v0.2 y tres perfiles de impacto sobre el grave lineal.
- Una entrada y un reloj por par. Medidas de pintura, flujo, umbral y pico en el diagnóstico.
- BentoBar sigue en 2.0.0. Pendiente de revisión con música real.

## Sakura Beat v0.2 — integración experimental (2026-12-24)
- BentoBar permanece en 2.0.0. SVG, colores y transiciones aprobadas conservados.
- Adaptador optativo a estados SMTC/ADB y a la FFT existente de la mezcla WASAPI.
- Metadatos numéricos bajo suscripción, magnitudes lineales del mismo FFT,
  reducción por solapamiento de frecuencias, suavizado temporal, silencio y caducidad.
- Sin nueva captura, grabación, analizador FFT o llamada Shazam desde Beat.
- Bass Pulse experimental con detección de cambios de energía, desactivado por defecto.
- Timer adaptativo 50/16 ms y omisión de repintados subpíxel en reposo pequeño.
- Diagnóstico ampliado y reapertura desde la bandeja solo con `--sakura-pulse`.
- 18 pruebas nuevas numéricas/de ciclo de vida; se mantienen las 7 pruebas Pulse.
- Auditoría y mediciones de 3 × 30 s documentadas en `docs/sakura-beat-v020.md`.

## Sakura Pulse v0.1.1 — transiciones experimentales (2026-12-24)
- Conserva SVG, proporciones, colores finales y respiración aprobados en v0.1.
- Transición interrumpible de geometría, opacidad, color y escala con curva
  cubic-bezier(0.4, 0, 0.2, 1), tiempo monotónico y una sola transición por emblema.
- Música → pausa 300 ms; pausa → música 250 ms; música → reposo 400 ms.
- Panel con cámara lenta al 25%, ciclo cada 3 s, estado, duración y FPS de pintura.
- Ocultar/minimizar suspende el tiempo; pausa detiene el timer al terminar;
  tamaño y velocidad no reinician la fase. Pruebas de interrupción y medición local.

## Sakura Pulse v0.1 — experimental (2026-12-24)
- Opción local `--sakura-pulse`, desactivada en el arranque normal y sin persistencia.
- Emblema QPainter con trazado exacto del SVG, respiración, música simulada y pausa.
- Panel externo con estados manuales, tamaños, fotograma t=0 y movimiento reducido.
- Pruebas de geometría, comparación SVG y ciclo de vida; cierre restaura el emblema previo.

## [2.0.0] — Sakura Edition (2026-12-23)
### Identidad visual y rediseño completo
- **Nuevos recursos de marca** en `assets/branding/`: `Icon.png`, `Logo.png`, `Logo_dark.png` (variante en Warm Ivory para fondos oscuros), `Banner.png`, `BentoBar.ico` (9 tamaños: `16`–`256 px`), y `check_dark.png` / `check_light.png`.
- **Sistema centralizado de diseño** (`src/theme.py`): `ThemeTokens`, `ThemeManager` singleton con cambio en tiempo real sin reiniciar (**Sakura Dark**, **Sakura Light** y **Seguir configuración de Windows**), respeto automático a *Alto contraste* y utilidades de contraste WCAG AA.
- **Emblema y efectos Sakura** (`src/ui/widgets.py`):
  - `SakuraEmblemWidget`: flor Sakura de 5 pétalos con 3 barras de ecualizador animadas durante reproducción y estáticas en pausa/reposo.
  - `SakuraPetalOverlay`: capa click-through con 2–4 pétalos sutiles al expandir o cambiar de tema (se detiene por completo al finalizar; 0% CPU en reposo).
  - Placeholder Sakura nocturno en `RoundedCoverLabel` cuando no hay portada.
- **Reproductor, letras, notificaciones, mezclador y cola**:
  - Todo migrado a tokens Sakura Dark/Light, barra de progreso y botón principal de reproducción en rosa Sakura, línea japonesa activa en Sakura Pink con Romaji debajo (modos `Original + Romaji`, `Solo original` y `Solo Romaji`).
  - Acento lateral Sakura en banners/tarjetas de notificaciones y modo de privacidad (*Ocultar contenido sensible*) + lista de apps silenciadas.
- **Ventana unificada de Configuración y Acerca de** (`src/ui/settings_window.py`) con 9 secciones funcionales: General, Apariencia (con vista previa en vivo), Animaciones, Reloj, Multimedia, Letras y Romaji, Notificaciones, Rendimiento y Acerca de (con `Banner.png` y `Logo_dark.png`/`Logo.png`).
- **Modo pantalla completa / juegos** (`src/utils/window_detector.py`): detección mediante APIs documentadas de Windows (`SHQueryUserNotificationState` + rectángulo de ventana en primer plano, sin hooks ni inyección).
- **Optimización y DWM Windows 11** (`src/utils/resources.py`): temporizador de letras detenido cuando no hay scroll, reloj cada 2 s cuando no se muestran segundos, pausa de animaciones cuando la barra está oculta y caché de imágenes.
- **Bandeja y diálogos**: icono oficial `BentoBar.ico`, acciones rápidas (*Reproducir / Pausar*, *Tema Sakura*, *Configuración...*, *Acerca de BentoBar...*) y todos los diálogos unificados con QSS Sakura.

## [1.9.2] — 2026-12-23
- Corrección de escalado proporcional completo en todos los tamaños del notch (`Auto`, `Small 100%`, `Medium 115%`, `Large 130%`, `Extra Large 150%`).

## [1.9.1] — 2026-12-23
- Interfaz de audio compacta estilo NUSA (`486×190 px` base) con cabecera integrada junto a la portada.
- Progreso de actualización en vivo dentro del mismo notch y recordatorio periódico cada 10 minutos.

## [1.9.0] — 2026-12-23
- Presets de tamaño del notch, carrusel con animación de rebote, dock inferior expandible al pasar el cursor y visualizador exclusivo en el indicador minimizado.

## [1.8.1] — 2026-12-23
- Aviso compacto de actualización disponible (`Más tarde` / `Actualizar`) dentro del notch sin robar foco.

## [1.8.0] — 2026-12-23
- Rediseño estilo Apple, controles multimedia completos por USB-C (barra interactiva, `-10s/+10s`, aleatorio, repetir, cola) y eliminación de robo de foco (`WS_EX_NOACTIVATE` + `MA_NOACTIVATE`).

## [1.7.0] — 2026-12-22
- Botón nativo de *Me gusta* (`♡ / ♥`) sincronizado con Spotify y YouTube Music vía `bentobar-media.dex`.

## [1.6.0] — 2026-12-22
- Mezclador de volumen por aplicación integrado estilo Windows 11.

## [1.5.0] — 2026-12-17
- Visualizador espectral FFT de 16 bandas y onda minimalista de 11 barras.

## [1.4.2] — 2026-12-17
- Portadas de álbum mediante endpoint compatible con Fortinet y limpieza de metadatos.
