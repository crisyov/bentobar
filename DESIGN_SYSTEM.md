# BentoBar — Sistema de Diseño (Sakura Edition)

### Sakura Beat v0.2 (solo desarrollo, `--sakura-pulse`)
Se conservan el trazado, viewBox, paleta y transiciones v0.1.1. Las barras reales
mantienen x=420/569/717, ancho=113, radio=56 y base y=837. Su altura va desde
113 hasta 350/518/408 según graves/medios/agudos normalizados. Estos máximos
corresponden a los límites del movimiento simulado aprobado. El silencio conserva
PLAYING con alturas mínimas; solo el estado multimedia verificable decide pausa.

La flor permanece estable en música, salvo Bass Pulse explícito del panel:
escala 1–1.04 por defecto, ajustable hasta 1.08, centrada en (627,627), sin tocar
el layout. Su envolvente usa attack 35 ms/release 160 ms, con refractario de 250 ms
y detección relativa a energía reciente, sin BPM. Movimiento reducido y fotograma
fijo lo desactivan. Una cola existente decae suavemente al cambiar canción/estado.

Reposo: reloj de 50 ms, respiración original de 4 s. En tamaños <=40 se omiten
repintados con desplazamiento estimado <0.025 unidades lógicas, sin reiniciar fase.
Música/transición: timer 16 ms. Pausa final/oculto/minimizado/reducción: detenido.
Las actualizaciones del ecualizador anterior conservan sus datos, pero no fuerzan
repintado del emblema experimental fuera de su reloj adaptativo.

El diagnóstico es externo a la barra. Usa tokens del tema en sus dos pestañas.
Manual y música simulada no suscriben servicios; multimedia real admite decoración
opcional sin FFT; espectro real nunca usa esa decoración. La FFT física puede
observarse en el panel aunque el emblema siga en reposo por ausencia de reproductor.
Sus gráficos no son reproducción de audio ni mediciones de presentación del monitor.

### Refinamiento Sakura Pulse v0.1.1 (experimental)
Sin cambios a la geometría ni a los estados finales aprobados. `PulseAnimation`
interpola x/y/altura/opacidad de las tres barras, mezcla de color y escala con
`QEasingCurve` cubic-bezier(0.4, 0, 0.2, 1). Duraciones hacia pausa/música/reposo:
300/250/400 ms. Captura los valores visibles al interrumpir; el destino musical
permanece dinámico y un término de velocidad saliente amortiguado suaviza el reposo.
La convergencia a pausa es monótona. La respiración conserva 4 s y [0.982, 1.018].
Un QTimer de 16 ms por emblema solicita repintado; perf_counter determina el tiempo.
Pausa final, movimiento reducido, fotograma fijo, ocultación y minimización detienen
ese timer. Al recuperar visibilidad continúa el tiempo suspendido. Cambiar tamaño
o velocidad no reinicia el ciclo. El ciclo automático de depuración usa un timer
independiente de 3 s y se detiene al ocultar/minimizar/cerrar el panel.
El indicador FPS cuenta llamadas de pintura, no presentaciones del compositor.

### Experimento Sakura Pulse v0.1 (solo `--sakura-pulse`)
El emblema compacto conserva ubicación, tamaño y eventos. QPainter reproduce el viewBox
1254 × 1254 y las curvas cuadráticas de `SakuraPulse/Sakura.svg`, sin fondo cuadrado.
Tokens `pulse_flower`, `pulse_bars`, `pulse_pause`: #F69BCC, #190537 y #D2A4D7.
Estos colores de identidad se conservan también en tema claro; alto contraste usa
`accent` y `text_on_accent`. Los controles del panel usan los tokens del tema activo.
Reposo: escala centrada 1 + .018 sin(πt/2). Música: tres barras con base y=837
y alturas del prototipo. Pausa: dos barras 113 × 340, y=460, x=476/665.
Fotograma fijo y movimiento reducido usan t=0; pausa y ocultación detienen el timer.
El selector de tamaño afecta la comparación del panel; la barra mantiene su escala.

Identidad visual: **Sakura nocturna** (*Ma* / minimalismo japonés contemporáneo para Windows 11).

## 1. Principios de diseño
- **Equilibrio y calma visual**: superficies oscuras en índigo nocturno con el rosa Sakura reservado como acento focal (controles principales, progreso, línea activa de letra, indicadores).
- **Legibilidad primero**: contraste mínimo WCAG AA en textos y botones; variante de acento más oscura (`#A33270`) en modo claro para asegurar lectura nítida.
- **Movimiento con propósito**: transiciones suaves objetivo 60 FPS (`16.67 ms`), pétalos Sakura aislados (máximo 2–4 por transición, `< 1000 ms`, click-through, 0% CPU en reposo) y respeto por *Movimiento reducido* de Windows.

## 2. Paleta y Design Tokens (`src/theme.py`)

### Colores de marca
| Token | Hex | Uso |
|---|---|---|
| `SakuraPink` | `#F69BCC` | Acento principal en tema oscuro |
| `SakuraLight` | `#FFC4DF` | Hover de acento |
| `SakuraPressed` | `#E680B5` | Estado presionado |
| `MidnightIndigo` | `#190537` | Texto sobre acento oscuro / texto primario claro |
| `Lavender` | `#9575AD` | Pistas de progreso, scrollbars y detalles sutiles |
| `LavenderLight` | `#C9A9E3` | Resaltado lavanda |
| `WarmIvory` | `#FFF0DE` | Texto principal en tema oscuro |

### Tema oscuro (`SakuraDark`, predeterminado)
| Token | Hex |
|---|---|
| `background` | `#100D19` |
| `surface` | `#191321` |
| `surface_elevated` | `#21162F` |
| `surface_hover` | `#32213F` |
| `surface_pressed` | `#40294F` |
| `surface_selected` | `#49345F` |
| `border` / `border_subtle` | `#45334F` / `#30233B` |
| `accent` / `text_on_accent` | `#F69BCC` / `#190537` |
| `text_primary` / `text_secondary` / `text_muted` | `#FFF0DE` / `#C7B6D2` / `#AA96B7` |
| `success` / `warning` / `error` / `information` | `#91D6B1` / `#F4CC88` / `#FF929F` / `#AABCF5` |

### Tema claro (`SakuraLight`)
| Token | Hex |
|---|---|
| `background` / `surface` / `surface_elevated` | `#FAF7FB` / `#FFFFFF` / `#F7EFF8` |
| `surface_hover` / `surface_pressed` / `surface_selected` | `#F3E5F0` / `#EBD8E9` / `#F6DCEB` |
| `border` / `border_subtle` | `#E6D9E8` / `#F0E7F1` |
| `accent` / `accent_hover` / `accent_pressed` | `#A33270` / `#8C285D` / `#75234E` |
| `text_primary` / `text_secondary` / `text_muted` | `#190537` / `#584663` / `#74617D` |
| `text_on_accent` | `#FFFFFF` |

Modos soportados en tiempo real (sin reiniciar): **Sakura Dark**, **Sakura Light** y **Seguir configuración de Windows**. También respeta automáticamente *Alto contraste* de Windows.

## 3. Tipografía
Cadena de fuentes en `src/theme.py`:
`Segoe UI Variable Text`, `Segoe UI`, `Yu Gothic UI`, `Meiryo`, `Noto Sans JP`.

Soporte completo para español, Kanji, Hiragana, Katakana, Hangul, Romaji y Unicode.

## 4. Espaciado y geometría
- Escala de espaciado (`SPACING`): `4, 8, 12, 16, 20, 24, 32, 40`.
- Radios (`RADII`): `btn_sm: 8`, `control: 12`, `card: 16`, `panel: 20`, `floating: 24`.
- Barra principal: forma de cápsula con borde `1 px` de bajo contraste y `corner_radius` configurable (`12–28 px`).

## 5. Recursos de marca (`assets/branding/`)
| Archivo | Uso |
|---|---|
| `BentoBar.ico` | Icono multi-resolución (16, 20, 24, 32, 40, 48, 64, 128, 256 px) para EXE, bandeja, diálogos e instalador |
| `Icon.png` | Fuente maestra de alta resolución (`1254×1254` RGBA) |
| `Logo.png` | Logotipo para fondos claros |
| `Logo_dark.png` | Variante con texto marfil (`#FFF0DE`) para fondos oscuros, conservando la flor rosa intacta |
| `Banner.png` | Banner oficial `3:1` (`2172×724`) para *Acerca de* y `README.md` |
| `check_dark.png` / `check_light.png` | Checkmarks de alto contraste para casillas `QCheckBox` |

Regenerar iconos y variantes ejecutando:
```powershell
.\.venv\Scripts\python.exe scripts\generate_icon.py
```

## 6. Arquitectura de componentes visuales
- `src/theme.py`: `ThemeTokens`, `ThemeManager`, validación WCAG AA, preferencias de Windows 11 y `build_dialog_qss`.
- `src/utils/resources.py`: caché de iconos/pixmaps y atributos DWM nativos de Windows 11 (modo oscuro, esquinas redondeadas, Mica opcional).
- `src/ui/widgets.py`: `SakuraEmblemWidget` (flor de 5 pétalos con ecualizador de 3 barras), `SakuraPetalOverlay`, `RoundedCoverLabel` (placeholder Sakura), `NotchProgressBar`, `NusaIconButton`, `PageDotDockWidget`, `UpdateBannerWidget`.
- `src/ui/settings_window.py`: ventana de Configuración & Acerca de con 9 secciones funcionales y vista previa en vivo.

## Sakura Beat v0.3 · laboratorio

La comparación comparte las tres barras de v0.2. En B el contorno único se expande
alrededor del centro sin deformar las muescas. Soft, Balanced y Hard permiten un
máximo de 3, 6 y 9 %. El halo usa el rosa de la flor y se omite por debajo de
24 unidades lógicas y en alto contraste. El fotograma fijo y el movimiento reducido
suprimen los impactos. El selector de barra comienza en A.
