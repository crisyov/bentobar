# Sakura Pulse v0.1.1 · Informe técnico

La revisión inicial encontró que v0.1 ya usaba QPainter, tiempo real y un QTimer
por emblema, pero sustituía los estados instantáneamente y reiniciaba la fase con
cualquier ajuste. Se conserva la geometría aprobada del SVG, viewBox, colores
finales, tamaños, API multimedia y comportamiento normal desactivado por defecto.
No se modifica `SakuraPulse/Sakura.svg`, ni se conecta Pulse a audio o servicios.

## Abrir y probar

Desde la raíz de `bentobar`:

```powershell
.\.venv\Scripts\python.exe -m src.main --sakura-pulse
```

El selector permite Reposo, Música simulada y Pausa. **Cámara lenta al 25%**
ralentiza tanto las transiciones como el movimiento continuo; **Ciclo automático**
recorre reposo → música → pausa cada 3 segundos reales. Sus duraciones a cámara
lenta son 1600/1000/1200 ms hacia reposo/música/pausa. Es posible interrumpir en
cualquier instante con el selector. Cambiar tamaño o velocidad conserva la fase.

Se conservan los tamaños 16/20/24/32/40 y fotograma fijo t=0. Movimiento reducido
usa formas estáticas sin transiciones. Entrar o salir de estos modos reinicia
explícitamente a t=0 para mantener una comparación reproducible; es una excepción
deliberada a la continuidad de los cambios normales de estado.

El indicador muestra estado/transición, duración nominal y duración a la velocidad
elegida. Los FPS son llamadas de pintura observadas en una ventana de ~1 s,
no presentación real del monitor. En pausa estable indica detenido.

Desmarcar la activación o cerrar el panel restaura el emblema anterior. El arranque
sin argumento sigue intacto. No se persiste ninguna nueva opción.

## Motor y renderizado

- Framework: PySide6 6.12.1, Qt Widgets, Python 3.15.1 en este entorno.
- Dibujo nativo con QPainter antialiasing, QPainterPath cacheado y geometría original.
  No navegador, nuevo recurso externo ni dependencia adicional.
- `PulseAnimation` produce un único fotograma de tres barras con x/y/ancho/altura/
  opacidad, escala y mezcla rosa/lavanda. Una sola transición activa por emblema;
  no se acumulan animaciones ni se retienen árboles de transiciones anteriores.
- Curva Qt BezierSpline con controles (0.4, 0) y (0.2, 1), equivalente a la curva
  CSS solicitada. Música → pausa 300 ms; pausa → música 250 ms;
  música → reposo 400 ms. Para los otros pares se usa la duración del destino.
- Al interrumpir, se muestrea el fotograma actual. Un término de velocidad saliente
  amortiguado deja desacelerar las barras hacia reposo; el destino musical se
  evalúa durante la transición y continúa con la misma fase al terminar.
  Hacia pausa se omite la tangente saliente para reducir de forma monótona la
  altura y opacidad centrales. No se promete continuidad de aceleración.
- Colores por interpolación RGBA de los tokens aprobados. En alto contraste se
  conservan los tokens accesibles del tema. La escala sigue limitada a .982–1.018.
- Reloj monotónico `perf_counter`, independiente del número de frames. Cámara
  lenta multiplica el tiempo acumulado por .25 sin saltos. La respiración conserva
  el ciclo de cuatro segundos a velocidad normal, centrada en (627, 627).
- Un QTimer PreciseTimer de 16 ms por emblema solicita update() (~62.5 solicitudes/s,
  objetivo aproximado de 60 FPS). Qt agrupa repintados; no se garantiza la
  presentación a esa frecuencia. No hay esperas ni captura en el hilo de UI.
- Ocultar o minimizar suspende el reloj y detiene el timer; restaurar continúa
  desde el tiempo suspendido. Al concluir pausa se dibuja el último frame y se
  detiene. El timer automático del panel es independiente, de 3000 ms, solo si
  está seleccionado y visible: debe seguir funcionando para poder salir de pausa.
- No se modifica el tamaño del contenedor durante la respiración o las transiciones.

## Verificación real

```powershell
.\.venv\Scripts\python.exe -m tests.test_sakura_pulse
.\.venv\Scripts\python.exe -m tests.test_core
.\.venv\Scripts\python.exe -m src.main --smoke-test
.\.venv\Scripts\python.exe -m src.main --sakura-pulse --smoke-test
.\.venv\Scripts\pyinstaller.exe --noconfirm --clean bentobar.spec
```

- Antes del cambio: las tres pruebas de v0.1 aprobaron.
- Después: siete pruebas Pulse aprobadas. Verifican SVG y colores estáticos en los
  cinco tamaños, fórmulas y duraciones, convergencia de pausa, continuidad en el
  límite de música, 60 interrupciones rápidas (20 ciclos), valores finitos,
  geometría acotada, un timer por renderer y contenedor invariable.
- También se verifican velocidad .25, congelación, reducción de movimiento,
  ocultación/minimización y recuperación sin avance de fase, controles de tamaño
  sin reinicio, parada y reanudación del ciclo automático y cierre del panel.
- Suite existente completa: `ALL_CORE_TESTS_PASSED`, incluidos los servicios
  Windows y las consultas de red ya presentes en el repositorio.
- Ambos smoke tests en fuente y compilación PyInstaller: exit 0.
- EXE congelado: `SELF_CHECK_OK=True`, self-check exit 0; smoke del panel exit 0.
- Lámina nativa con inicio/mitad/final de las tres transiciones a 16/20/24/32/40
  inspeccionada: sin recortes o deformación de la flor observables. El GIF muestra
  renders muestreados, no constituye medición de fluidez ni prueba exhaustiva de
  ausencia de parpadeos en otros equipos. La valoración perceptual final queda
  para la revisión del usuario a velocidad normal y al 25%.

## CPU y frecuencia medidas

Windows, DPR=1, 12 procesadores lógicos. Una muestra de aproximadamente 8 s por
estado, después de 1 s de asentamiento. `process_time / perf_counter` mide CPU
del proceso de prueba completo; no se resta su consumo base ni se mide GPU/DWM.
No es CPU de toda BentoBar. Había otras tareas en el equipo: no es un benchmark
controlado ni una comparación antes/después.

Emblema aislado de 32 unidades, sin iniciar servicios multimedia:

| Estado | CPU, % de un núcleo | CPU normalizada a 12 lógicos | Pinturas/s |
|---|---:|---:|---:|
| Reposo con respiración | 12.71% | 1.06% | 62.58 |
| Música simulada | 10.80% | 0.90% | 60.71 |
| Pausa estable | 3.12% | 0.26% | 0.00 |

En pausa, timer de animación inactivo y cero pinturas durante la muestra; el
consumo residual pertenece al proceso Qt de prueba, no demuestra una animación
activa. No se afirma consumo cero. El objetivo de <1% no se acredita para la
respiración con esta muestra de 1.06% normalizada.

Otra muestra del panel completo con vistas 198+32 registró 13.85/14.45/4.10% de
un núcleo y 62.43/62.51/0 pinturas/s en reposo/música/pausa respectivamente.

Reproducir medición (abre solo una ventana de prueba; no audio):

```powershell
.\.venv\Scripts\python.exe -m scripts.measure_sakura_pulse "$env:TEMP\pulse-emblem.json" --seconds 8 --emblem-only
.\.venv\Scripts\python.exe -m scripts.measure_sakura_pulse "$env:TEMP\pulse-panel.json" --seconds 8
.\.venv\Scripts\python.exe -m scripts.capture_sakura_pulse "$env:TEMP\pulse-v011"
```

La captura produce PNG estáticos, `transitions-sizes.png` y un GIF de diez segundos
muestreado a 20 Hz, deliberadamente sin presentarlo como FPS medidos.

## Servicios existentes que puede aprovechar v0.2

No se conectan en esta fase:

| Servicio | Datos/interfaz existente |
|---|---|
| `MediaController` | `track_changed`, `position_updated`, `TrackInfo.playback_state`, selección de fuentes y comandos de reproducción |
| `SmtcSource` | Sesiones multimedia de Windows: metadatos, estado y controles SMTC |
| `AdbSource` | Sesiones multimedia Android por ADB, estado, metadatos, controles y cola |
| `AudioLoopbackRecognizer` | WASAPI loopback, FFT de 16 bandas y RMS; reconocimiento Shazam ya existente |
| `MediaController.spectrum_updated` | Señal Qt `(list, float)` que ya transporta bandas y RMS; no equivale por sí misma a confirmar estado de reproducción |
| `PhoneAudioManager` | Estado/conmutación USB-C, Bluetooth y off |
| `UsbAudioBridge` / `BtAudioReceiver` | Transporte USB mediante scrcpy y receptor Bluetooth A2DP WinRT |
| Letras, portadas y cola | `lyrics_updated`, `cover_updated`, `queue_updated`; LRCLIB y romanización offline |

La futura integración deberá resolver reproducción/pausa/pérdida de fuente a
partir de los estados reales, manteniendo separada la simulación de una medición.
Aquí no se implementa ninguna conexión de v0.2.

## Archivos de v0.1.1

Modificados respecto a v0.1:

- `src/ui/sakura_pulse.py`
- `src/ui/widgets.py`
- `tests/test_sakura_pulse.py`
- `scripts/capture_sakura_pulse.py`
- `CHANGELOG.md`
- `DESIGN_SYSTEM.md`

Nuevos: `scripts/measure_sakura_pulse.py`, `docs/sakura-pulse-v011.md`.
Se conservan los cambios locales anteriores de v0.1 y las referencias del usuario.
La versión general de BentoBar permanece en 2.0.0; v0.1.1 identifica el experimento.

Para retirar solo este refinamiento, la entrega incluye `sakura-pulse-v011.patch`,
generado contra una copia de los archivos locales al iniciar esta fase. Desde
la raíz, usar `git apply --reverse --check RUTA_DEL_PARCHE`, y solo si pasa,
`git apply --reverse RUTA_DEL_PARCHE`. No usar el parche anterior de v0.1 para
retirar solamente v0.1.1. Si hay cambios posteriores solapados, revisar antes de revertir.
