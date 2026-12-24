# Sakura Beat v0.2 · Informe técnico

BentoBar sigue en **2.0.0**. Esta es una fase experimental optativa. Se conservaron
el SVG aprobado, proporciones, paleta, respiración y curvas/duraciones de v0.1.1.
No se implementaron Sakura Bloom ni cambios al diseño general de BentoBar.

## Inicio, orígenes y desactivación

Desde la raíz de `bentobar`:

```powershell
.\.venv\Scripts\python.exe -m src.main --sakura-pulse
```

En el selector **Origen**:

1. **Manual**: los tres estados y el ciclo automático anteriores; sin suscripción
   de Beat a servicios multimedia.
2. **Música simulada**: reproducción decorativa permanente, identificada como simulada.
3. **Multimedia real**: SMTC/ADB determinan el estado. Con FFT utilizable, barras reales;
   sin ella, mínimo estático o decoración si se activa explícitamente esa opción.
4. **Espectro real**: mismo seguimiento de reproducción, sin decoración de sustitución.
   No convierte sonido por sí solo en PLAYING. Permite inspeccionar la FFT física
   en diagnóstico aunque no haya un reproductor verificable.

En **Ajustes temporales** están Bass Pulse, escala máxima (1.04 por defecto, hasta
1.08), sensibilidad, factor de suavizado y attack/release por banda en ms. No se
guardan en la configuración global. Bass Pulse está desactivado inicialmente.

Se conservan tamaños 16/20/24/32/40, cámara lenta, fotograma fijo, reducción de
movimiento y ciclo manual de tres segundos. La cámara lenta afecta transiciones
y simulación; las muestras reales y su suavizado mantienen el tiempo monotónico
real. Fotograma fijo usa las formas aprobadas a t=0 y no Bass Pulse.

Cerrar el panel restaura el emblema previo y libera observadores/metadatos Beat.
Puede reabrirse desde **bandeja → Sakura Beat · Diagnóstico experimental**, entrada
que solo existe al iniciar con el argumento. Arrancar sin él deja desactivada esta
fase. No cerrar ni sustituir la instalación de `%LOCALAPPDATA%\BentoBar` para probar.

## Auditoría de servicios existentes

| Servicio | Comportamiento observado en el código |
|---|---|
| MediaController | En auto/usb_pc prefiere ADB y después SMTC; auto/bt_audio puede usar reconocimiento loopback como último recurso. Poll de metadatos 1000 ms en worker y tick de posición de 100 ms. |
| TrackInfo | PlaybackState solo tiene IDLE, PLAYING y PAUSED. Los proveedores descartan STOPPED/no sesión y se vuelve a IDLE; no se añadió un enum global. |
| track_changed | Se emite al cambiar identidad, playback, like o capacidades; otras actualizaciones usan position_updated. Beat escucha ambas y consulta la última copia del controlador. |
| SmtcSource | Usa la sesión actual de Windows, admite PLAYING/PAUSED con título y obtiene metadatos/controles. Otras situaciones devuelven None. |
| AdbSource | Interpreta estado Android 3 como playing y 2 como paused. Otros estados se descartan. La pérdida del dispositivo termina en una instantánea vacía. |
| AudioLoopbackRecognizer | Una captura de la salida predeterminada WASAPI. Callback de unos 40 ms, FFT en ese hilo; worker supervisor reconoce si corresponde y revisa cambios de salida cada 5 s. |
| spectrum_updated | Signal(list, float), emitida desde el callback mediante MediaController. No es el tick de posición de 100 ms. La entrega al observador se encola en el hilo Qt. |
| PhoneAudioManager | Señala modo, conexión y texto. Coordina USB/scrcpy y receptor Bluetooth; no aporta por sí mismo un estado de reproducción. |
| UsbAudioBridge | Reproduce en PC PCM estéreo de 48 kHz recibido por scrcpy. Beat no abre otra captura sobre el socket. |
| BtAudioReceiver | AudioPlaybackConnection/A2DP WinRT, estados de conexión. No expone metadatos/playback independientes a Beat. |

El capturador ya calculaba FFT cuando Shazam estaba desactivado. Se corrigió además
que su arranque dependiera de que Shazam estuviera instalado: el procesamiento local
solo requiere PyAudio. La capacidad de reconocimiento existente mantiene su propia
disponibilidad. Beat no llama start(), reconocimiento manual ni Shazam sobre los
servicios: observa los que inicia normalmente BentoBar. Los scripts locales de
medición/prueba usan expresamente modo SMTC, con reconocimiento desactivado.

Cuando el reconocimiento está desactivado no se conserva el ring PCM de siete
segundos que antes se llenaba innecesariamente. La función Beat no guarda ni envía
audio; solo mantiene muestras numéricas. Las funciones de reconocimiento previas
de BentoBar siguen dependiendo de su configuración existente y son independientes.

### Formato y frecuencias FFT

Las 16 bandas anteriores son `clip(log1p(2.1 * magnitud_media_FFT) / 3.3, 0, 1)`.
**No son dB**, ni amplitudes lineales normalizadas físicamente. Además se suavizan
con coeficientes fijos .58/.30. No se utilizan como si fueran energía lineal.

Se reutiliza la misma rFFT, sin segunda transformada. Para Beat se exponen, bajo
suscripción, amplitudes lineales `clip(2*magnitud_media / sum(ventana_Hann), 0, 1)`
antes del suavizado heredado, junto con timestamp del productor, dispositivo,
Fs, tamaño FFT, límites y frecuencia reciente de callbacks. La agrupación de tres
bandas se calcula en ese mismo hilo de audio. Sin observadores de diagnóstico,
se omite este trabajo adicional y no hay metadatos persistentes.

Se usan los últimos `min(1024, chunk)` samples con Hann; a 48 kHz son 1024 puntos,
resolución de bins 46.875 Hz y ventana de 21.33 ms dentro de chunks de unos 40 ms.
Los límites son geométricos de 45 Hz a `min(11000, .45*Fs)`. Si no hay un bin en
un intervalo estrecho, el algoritmo existente usa el bin más próximo. Por ello,
algunas bandas bajas comparten información aproximada; no son 16 mediciones
físicamente independientes ni una medida calibrada de potencia acústica.

Límites medidos con Fs=48000 Hz:

| Banda | Desde Hz | Hasta Hz |
|---|---:|---:|
| 1 | 45.00 | 63.46 |
| 2 | 63.46 | 89.48 |
| 3 | 89.48 | 126.18 |
| 4 | 126.18 | 177.93 |
| 5 | 177.93 | 250.91 |
| 6 | 250.91 | 353.82 |
| 7 | 353.82 | 498.93 |
| 8 | 498.93 | 703.56 |
| 9 | 703.56 | 992.12 |
| 10 | 992.12 | 1399.02 |
| 11 | 1399.02 | 1972.82 |
| 12 | 1972.82 | 2781.94 |
| 13 | 2781.94 | 3922.92 |
| 14 | 3922.92 | 5531.85 |
| 15 | 5531.85 | 7800.66 |
| 16 | 7800.66 | 11000.00 |

Se agrega RMS ponderada por solapamiento de anchura en Hz, sobre amplitudes lineales:
`sqrt(sum(amplitud_i² * solapamiento_i) / sum(solapamiento_i))` para 20–250,
250–4000 y 4000–20000 Hz. Solo contribuye la cobertura disponible. **No hay datos
20–45 Hz ni 11–20 kHz** a esta Fs; no se reconstruyen. No se reparten índices en
tres grupos arbitrarios. La aproximación de bins del productor limita la precisión.

La normalización visual divide por una referencia fija de amplitud FS **0.08**
y limita a [0,1]. No se divide por el máximo de cada frame. Se rechazan timestamps
inválidos, futuros, obsoletos o anteriores al cambio de fuente; NaN/inf/niveles fuera
de rango se saneán. El suavizado nuevo es exponencial, independiente de los FPS:
attack 25/40/20 ms, release 150/180/120 ms para graves/medios/agudos respectivamente.

RMS es `sqrt(mean(mono²))`, con mono por media de canales y PCM int16 dividido
por 32768 (o float32). Son unidades lineales FS, no dB. Promediar canales puede
cancelar señales en contrafase: limitación del productor existente.

### Alcance PC, USB y Bluetooth

La FFT representa la **mezcla completa de la salida predeterminada de Windows**.
No identifica la aplicación seleccionada, y puede incluir Teams/notificaciones
durante una canción. Si una aplicación usa otra salida, puede no aparecer.

- PC: SMTC aporta estado; se observa la salida predeterminada, sin aislamiento por app.
- USB: ADB aporta estado; la FFT solo se permite si el transporte de audio del
  teléfono está conectado cuando PhoneAudioManager está disponible. Los datos de
  ADB por sí solos no prueban que el audio llegue a Windows.
- Bluetooth: A2DP puede llegar a esa salida, pero el receptor no proporciona un
  playback verificable. BT_AUDIO y `__listening__` existentes se basan en actividad
  o silencio del loopback, así que **no autorizan PLAYING en Beat**. Se necesita
  una sesión SMTC/ADB verificable adicional. No se presenta esa limitación como
  reproducción Bluetooth real validada.

La FFT existe solo si el capturador arrancó y abrió un dispositivo válido. Puede
interrumpirse; la presencia del módulo o una conexión de teléfono no la garantiza.

## Adaptador, transiciones y ciclo de vida

`SakuraBeatController` es un QObject desacoplado. Slots Qt tipados consumen los
eventos en el hilo de UI; la FFT, reducción de bandas y publicación inmutable
permanecen en el callback de audio. El hilo de UI solo actualiza tres envolventes
escalares y pinta. No se añade otro capturador, FFT, worker de reconocimiento ni
dependencia. La señal existente spectrum_updated despierta al observador; este
consulta el último sample inmutable para evitar tratar eventos en cola como datos
nuevos. Se conservan su firma y los valores que reciben otros componentes.

SMTC/ADB PLAYING produce música; PAUSED transiciona a pausa e ignora residuales;
IDLE/sin fuente vuelve a respiración. RMS jamás decide el estado multimedia.
Cambio de canción/fuente/aplicación invalida muestras previas sin reiniciar el
componente; los niveles anteriores decaen y una cola Bass existente se libera
suavemente. Cambios de dispositivo invalidan la referencia de graves. Conexiones
repetidas son idempotentes. Pausa/fuente perdida desconectan la recepción musical;
ocultar/minimizar/cerrar libera observadores y metadatos. El panel puede consultar
la FFT física a 4 Hz para diagnóstico sin activar música en el emblema.

La histéresis de silencio entra con RMS <=0.0015 y sale con RMS >=0.0025 FS,
alrededor del umbral previo 0.0022. Un timestamp reciente con ceros es silencio:
reduce a cápsulas de altura 113 sin pausa ni amplitud inventada. Sin nuevos samples,
caduca después de `max(.5, min(2, 6*periodo_observado))` segundos. Se separa exactamente
el intervalo fresco del obsoleto al integrar el release; la recuperación no salta.
La decoración alternativa es optativa y se mezcla suavemente, etiquetada SIMULADO.
La recuperación también identifica la mezcla transitoria real/simulada en diagnóstico.

PulseAnimation conserva curva cubic-bezier(.4,0,.2,1) y 300/250/400 ms. Los destinos
musicales pueden proceder del adaptador; cambiar origen interpola desde la forma
actual. Bass Pulse detecta aumentos del nivel de graves al cuadrado (energía relativa)
frente a referencia EMA de 600 ms,
con umbral relativo/absoluto, requisito de incremento y refractario de 250 ms.
Un bajo sostenido no crea pulsos periódicos. Su envolvente attack 35 ms/release
160 ms no acumula animaciones y la escala máxima 1.08 permanece dentro del viewBox.

## Renderizado adaptativo

PySide6 6.12.1 / Qt Widgets / QPainter / QPainterPath cacheado, Python 3.15.1.
`perf_counter` sigue siendo la referencia. El timer cambia de intervalo sin reiniciar
fase: 50 ms en reposo estable, 16 ms en música o transición, detenido en pausa
final/oculto/minimizado/movimiento reducido. La respiración conserva cuatro segundos
y [0.982,1.018]. Para <=40 unidades se omite pintar si el cambio estimado desde la
última pintura es <0.025 unidades lógicas; el reloj sigue avanzando a 20 ticks/s.
La vista grande de 198 conserva unas 20 pinturas/s en reposo.

Se impide que setLevels del visualizador anterior fuerce repintados del emblema
experimental. Sus datos sí se conservan para restaurarlo al desactivar el panel.
No se modifican posiciones, tamaño del widget, reloj o controles adyacentes.

## Pruebas y límites de integración

Se conservan las siete pruebas Pulse y se añaden dieciocho Beat, con vectores
numéricos y sin producir/reproducir audio. Cubren vacíos/ceros, predominio por
frecuencia, máximos, fuera de rango, NaN/inf, ausencia/caducidad, histéresis,
pausa residual, cambio/pérdida de fuente, ruta USB ausente, desconexión, Bass on/off,
bajo sostenido y cola, independencia temporal, geometría/escala 1.08, conexión Qt
única, recepción en el hilo correcto, cierre/reapertura, suscripción optativa y
timer adaptativo sin reiniciar fase. Las siete pruebas originales mantienen la
comparación SVG en 16/20/24/32/40 y 60 interrupciones rápidas.

La suite core existente terminó con ALL_CORE_TESTS_PASSED. Las 7 pruebas Pulse
y las 18 Beat aprobaron. Ambos smoke tests en fuente terminaron con exit 0.
Compilación PyInstaller final: exit 0. EXE congelado: SELF_CHECK_OK=True,
SELF_CHECK_EXIT=0 y BEAT_SMOKE_EXIT=0. El self-check valida dependencias y recursos;
no acredita reproducción SMTC funcional ni sustituye las pruebas físicas pendientes.

Auditoría real: se recibieron muestras locales a unos 25 Hz en HyperX loopback,
Fs=48000/N=1024, RMS cero, reconocimiento desactivado y ring PCM vacío. No hubo
sesión SMTC activa detectada. La consulta directa al manager SMTC falló con
OSError / WinError -2147023836: «El servicio especificado no existe como servicio
instalado». No se infiere de ello que ninguna aplicación esté reproduciendo;
el proveedor de estados PC no es operativo en este entorno. No se modificaron
servicios de Windows. ADB informó disconnected. La API BT estaba disponible, pero
enumerar dispositivos dio FileNotFoundError; no se conectó ni modificó Bluetooth.

| Integración | Resultado |
|---|---|
| Captura FFT local sin Shazam/PCM retenido | Comprobada con muestras silenciosas reales |
| PC reproduciendo, pausa/reanudación, cambio/seek de canción | Pendiente: manager SMTC falla por servicio de Windows ausente |
| Música USB y desconexión física | Pendiente: ADB desconectado; estados simulados sí probados |
| Música Bluetooth | Pendiente: enumeración no disponible y sin estado de playback independiente |
| Notificación real durante una reproducción | Pendiente: no hubo reproducción controlada; mezcla no es exclusiva |
| Minimizar/restaurar y movimiento reducido | Probados con Qt; parada de timer y restauración verificadas |

No se activó reproducción externa para fabricar una prueba aprobada. El GIF es una
**demostración numérica explícita**, no audio real ni evidencia de integración
física. La captura `diagnostic-live.png` muestra la situación real sin fuente y FFT
silenciosa. Queda revisión perceptual de las barras reactivas con música del usuario.

## Rendimiento

| Escenario | CPU v0.1.1 % | CPU v0.2 mediana % (rango) | Pinturas/s v0.2 |
|---|---:|---:|---:|
| Reposo optimizado | 1.06 | 0.0043 (0.0000–0.0043) | 7.00 |
| Música simulada | 0.90 | 0.2735 (0.2474–0.2821) | 62.50 |
| Pausa | 0.26 | 0.0000 (0.0000–0.0000) | 0.00 |
| Minimizado | — | 0.0000 (0.0000–0.0043) | 0.00 |
| Captura/análisis local, sin render | — | 0.2301 (0.2214–0.2474) | 0 |
| Música con FFT real | — | Pendiente | — |
| Música con Bass real | — | Pendiente | — |

Las mediciones v0.2 son tres muestras de ~30 s por escenario, DPR=1, 12 procesadores
lógicos. CPU normalizada = tiempo CPU de proceso / tiempo real / 12. No incluye
GPU/DWM y no es la CPU total de BentoBar. Las muestras en cero no prueban consumo
absolutamente nulo: el contador mostró cuantización de 0.015625 s de CPU.
v0.1.1 era una única muestra de ~8 s; la comparación no es un A/B controlado ni
garantiza esos valores en otros equipos. El objetivo <=0.50% se observó para el
emblema aislado en reposo; no se garantiza para toda la aplicación.

La fila de captura incluye MediaController + SMTC + análisis WASAPI local, sin
pintar el emblema, con RMS cero y Shazam apagado. Se mide aparte del render, sin
restar muestras independientes para inventar un coste incremental. Música real y
Bass real se omiten explícitamente por falta de PLAYING verificable; no se sustituyen
por resultados sintéticos. Pinturas/s son callbacks, no FPS de presentación.

## Comandos reproducibles

```powershell
.\.venv\Scripts\python.exe -m tests.test_sakura_pulse
.\.venv\Scripts\python.exe -m tests.test_sakura_beat
.\.venv\Scripts\python.exe -m tests.test_core
.\.venv\Scripts\python.exe -m src.main --sakura-pulse --smoke-test
.\.venv\Scripts\pyinstaller.exe --noconfirm --clean bentobar.spec

.\.venv\Scripts\python.exe -m scripts.probe_sakura_beat "$env:TEMP\beat-audit.json" --seconds 8
.\.venv\Scripts\python.exe -m scripts.measure_sakura_pulse "$env:TEMP\beat-render.json" --seconds 30 --repeat 3 --emblem-only --scenarios idle,simulated,real,bass,pause,minimized
.\.venv\Scripts\python.exe -m scripts.measure_sakura_pulse "$env:TEMP\beat-live.json" --seconds 30 --repeat 3 --emblem-only --scenarios capture,real,bass --live
.\.venv\Scripts\python.exe -m scripts.capture_sakura_beat "$env:TEMP\beat-captures"
.\.venv\Scripts\python.exe -m scripts.capture_sakura_beat "$env:TEMP\beat-captures" --live
```

El último benchmark requiere una sesión SMTC reproduciendo y FFT fresca para
medir real/Bass; sin ella registra skipped con su motivo. El script de captura
sin --live usa números sintéticos claramente rotulados, sin generar audio.

## Archivos de esta fase y reversión

Modificados respecto al estado local v0.1.1: `src/ui/sakura_pulse.py`,
`src/ui/widgets.py`, `src/main.py`, `src/media_controller.py`,
`src/sources/audio_recognizer.py`, `scripts/measure_sakura_pulse.py`,
`CHANGELOG.md` y `DESIGN_SYSTEM.md`.

Nuevos: `src/sakura_beat.py`, `src/spectrum.py`, `tests/test_sakura_beat.py`,
`scripts/probe_sakura_beat.py`, `scripts/capture_sakura_beat.py` y este informe.
No se modificaron referencias, ZIP, configuración, dependencias, instalador ni
versión general. Los cambios locales v0.1/v0.1.1 se preservaron.

La entrega incluye `sakura-beat-v020.patch`, generado contra una copia del estado
local al iniciar esta fase. Desde la raíz del repositorio:

```powershell
git apply --reverse --check "RUTA\sakura-beat-v020.patch"
# Solo si la comprobación pasa:
git apply --reverse "RUTA\sakura-beat-v020.patch"
```

Esto retira solamente v0.2 y conserva v0.1.1. Si hubo cambios posteriores solapados,
revisarlos antes de revertir; no utilizar un parche antiguo de v0.1 para esta fase.
El parche no altera build/dist ni las capturas: recompilar después de revertir
si se va a utilizar el EXE portátil con el código de v0.1.1.
