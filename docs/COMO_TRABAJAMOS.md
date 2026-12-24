# Cómo estamos trabajando en BentoBar

## Desarrollo por fases y revisión visual

El usuario define el alcance y evalúa visualmente cada entrega. Codex revisa la
arquitectura, conserva los cambios locales, implementa en la tecnología nativa,
ejecuta las verificaciones y documenta resultados y limitaciones. Las instrucciones
operativas compartidas con otros agentes están en [AGENTS.md](../AGENTS.md).

La aplicación continúa en **BentoBar 2.0.0**. Sakura Pulse y Sakura Beat son fases
experimentales del emblema, no versiones publicadas de toda la aplicación:

| Fase | Alcance | Situación |
|---|---|---|
| Pulse v0.1 | SVG nativo, reposo, música simulada, pausa y panel manual | Geometría, proporciones y colores aprobados visualmente por el usuario |
| Pulse v0.1.1 | Transiciones interrumpibles, cámara lenta y diagnóstico | Base de animación conservada en v0.2; resultados en su informe |
| Beat v0.2 | Estado multimedia existente, FFT existente, Bass Pulse optativo y render adaptativo | Implementado y probado numéricamente; pendiente validación física completa |

No se avanza a nuevas funciones sin acordar la siguiente fase. Se conserva la
geometría aprobada de `SakuraPulse/Sakura.svg`. `Inicio.html` es una referencia
visual y matemática: el componente usa PySide6, Qt Widgets y QPainter, sin navegador
embebido. Las referencias originales y su ZIP se conservan en el repositorio.

## Activación y pruebas manuales

Desde la raíz del repositorio, con el entorno de desarrollo preparado:

```powershell
.\.venv\Scripts\python.exe -m src.main --sakura-pulse
```

El panel permite elegir reposo, música y pausa manualmente, tamaños
16/20/24/32/40, fotograma fijo, movimiento reducido, cámara lenta al 25% y ciclo
automático de tres segundos. También ofrece orígenes simulados y multimedia real,
diagnóstico de espectro y ajustes temporales de Bass Pulse, inicialmente apagado.
Cerrar el panel restaura el emblema habitual. Puede reabrirse desde la bandeja con
**Sakura Beat · Diagnóstico experimental**. Iniciar sin el argumento mantiene el
funcionamiento normal y no guarda estos ajustes en la configuración global.

Se prueba desde el código fuente o el ejecutable de desarrollo. No se sustituye,
abre ni cierra la instalación del usuario en `%LOCALAPPDATA%\BentoBar`.

## Verificación y evidencia

Las pruebas numéricas se distinguen de la reproducción física. Una demostración
sintética no acredita integración real ni FPS de presentación. Los informes
registran comandos, resultados observados, medidas y tareas pendientes:

- [Pulse v0.1](sakura-pulse-v01.md).
- [Pulse v0.1.1](sakura-pulse-v011.md).
- [Beat v0.2](sakura-beat-v020.md).

En la entrega v0.2 aprobaron siete pruebas Pulse, dieciocho Beat, la suite core,
los smoke tests y la compilación/verificación del ejecutable local. La captura
WASAPI produjo muestras reales silenciosas. En el equipo de validación, SMTC falló
por un servicio de Windows ausente, ADB estaba desconectado y no pudo enumerarse
Bluetooth. Reproducción real de PC/USB/Bluetooth, cambios de pista y Bass Pulse con
música real siguen pendientes. No se modificaron servicios para forzar resultados.

Comandos de las suites específicas:

```powershell
.\.venv\Scripts\python.exe -m tests.test_sakura_pulse
.\.venv\Scripts\python.exe -m tests.test_sakura_beat
.\.venv\Scripts\python.exe -m tests.test_core
```

## Colaboración, publicación y reversión

Antes de editar se revisan el estado de Git y los commits recientes. Se respetan
los cambios previos del usuario y otros agentes. Se documentan cambios en
`CHANGELOG.md` y reglas visuales en `DESIGN_SYSTEM.md`. No se añaden dependencias,
rediseños ni funciones ajenas a la fase sin necesidad acordada.

Los commits incluyen código, pruebas, documentación y referencias. `build/`,
`dist/`, `.venv/`, configuraciones personales y capturas temporales quedan fuera.
Las capturas y mediciones locales se generan con los scripts documentados; no se
publican como resultados nuevos sin ejecutarlos. Hacer push requiere autorización
expresa del usuario; subir código no crea una release ni distribuye un instalador.

Para desactivar el experimento basta arrancar sin `--sakura-pulse`. Los informes
de fase explican la reversión mediante los parches locales entregados: sus rutas
son locales y los parches no se descargan automáticamente al clonar. Para retirar
todo un commit publicado se prefiere `git revert`, revisando su alcance y evitando
reescribir el historial compartido. Retirar solamente v0.2 requiere su parche de
fase o una reversión selectiva que conserve v0.1/v0.1.1.
