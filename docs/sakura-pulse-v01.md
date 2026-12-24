# Sakura Pulse v0.1 · Prueba 01

Desde la raíz de `bentobar`, abrir el panel y la aplicación:

```powershell
.\.venv\Scripts\python.exe -m src.main --sakura-pulse
```

En el selector elegir **Reposo**, **Música simulada** o **Pausa**. La casilla
**Activar Sakura Pulse en la barra compacta** cambia el dibujo en el widget existente,
sin cambiar su zona de interacción. Desmarcarla o cerrar el panel restaura el emblema
anterior y detiene el timer experimental de la barra. El arranque sin argumento
conserva el funcionamiento habitual. No se guarda ninguna preferencia de este experimento.

**Fotograma fijo** usa t=0, al igual que **Movimiento reducido**, inicializado según
Windows. Pausa no tiene timer activo. La ocultación detiene las actualizaciones;
al reaparecer se reinicia el ciclo, igual que en la referencia. El tamaño 16/20/24/32/40
solo afecta la miniatura de comparación: la barra mantiene el escalado original.
La vista grande mide 198 unidades lógicas, igual que el hero del HTML.

## Arquitectura y alcance

PySide6, QWidget/QPainter; empaquetado PyInstaller. `SakuraEmblemWidget` conserva
su API normal y delega a `PulseRenderer` únicamente al activar el experimento.
No se reemplazan datos reales por datos de ejemplo ni se conecta Pulse al audio.
`PulseTestPanel` es una ventana independiente. Cada emblema experimental tiene
un solo QTimer hijo; el panel no cambia el tamaño ni la jerarquía de la barra.
No se incluyen HTML, navegador, nuevas dependencias o recursos externos en el EXE.

## Verificación

Antes de modificar: PyInstaller, suite core y smoke test terminaron con código 0.
El entorno instalado es Python 3.15.1, PySide6 6.12.1 (el repositorio documenta 3.13).

Resultado final: compilación PyInstaller exit 0; suite core `ALL_CORE_TESTS_PASSED`;
3 pruebas nuevas OK; smoke normal y experimental exit 0. En el EXE congelado:
`SELF_CHECK_OK=True`, self-check exit 0 y `--smoke-test --sakura-pulse` exit 0.

```powershell
.\.venv\Scripts\python.exe -m tests.test_sakura_pulse
.\.venv\Scripts\python.exe -m tests.test_core
.\.venv\Scripts\python.exe -m src.main --smoke-test
.\.venv\Scripts\pyinstaller.exe --noconfirm --clean bentobar.spec
```

La suite nueva compara el trazado con el SVG, las fórmulas y los renders estáticos
en los tres estados a 16/24/32/40 unidades con el mismo DPR. La tolerancia media
por canal es inferior a 2/255; no afirma equivalencia con el rasterizador del navegador.
También alterna música/pausa/reposo 20 veces y verifica geometría estable, un timer,
parada en pausa/ocultación/fotograma/reducción y restauración al cerrar.

Se inspeccionaron Reposo, Música y Pausa en Windows. La automatización del navegador
se detuvo porque no pudo verificar su URL: queda pendiente la comparación visual
directa con `Inicio.html` al 100% y al mismo escalado. No se midieron FPS ni CPU.

Capturas reproducibles de los widgets nativos y clip GIF silencioso de seis segundos:

```powershell
.\.venv\Scripts\python.exe -m scripts.capture_sakura_pulse "$env:TEMP\sakura-pulse-v01"
```

Son capturas del render nativo del panel y una secuencia muestreada de sus estados;
el GIF no es una grabación del escritorio ni prueba de fluidez en tiempo real.

## Diferencias deliberadas respecto al HTML

- Controles nativos de Qt y panel separado, sin reproducir el diseño de toda la página.
- Solo tres estados. La transición a pausa es inmediata, igual que `run()` en el HTML.
- El SVG conserva geometría y margen; Qt y el navegador pueden diferir en antialiasing.
- Tamaño real de la barra conservado; selector aplicado solo a la vista de comparación.
- Alto contraste sustituye colores de identidad por tokens accesibles del sistema de temas.
- Timer de Qt de 16 ms frente a requestAnimationFrame; tiempo basado en reloj monotónico,
  sin asumir que la frecuencia solicitada sea la frecuencia real de presentación.

## Archivos de esta fase

Modificados: `src/main.py`, `src/theme.py`, `src/ui/widgets.py`, `CHANGELOG.md`,
`DESIGN_SYSTEM.md`.
Nuevos: `src/ui/sakura_pulse.py`, `tests/test_sakura_pulse.py`,
`scripts/capture_sakura_pulse.py`, `docs/sakura-pulse-v01.md`.
Las referencias `SakuraPulse/` y el ZIP local se conservan sin cambios.

## Revertir exclusivamente esta fase

Para desactivar basta cerrar el panel o arrancar sin `--sakura-pulse`.
La entrega incluye un parche externo `sakura-pulse-v01.patch` con todos los archivos
de esta fase. Desde la raíz del repositorio, usando la ruta absoluta del parche:

```powershell
git apply --reverse --check "RUTA\sakura-pulse-v01.patch"
git apply --reverse "RUTA\sakura-pulse-v01.patch"
```

Ejecutar el segundo comando solo si el primero pasa. Si hubo modificaciones posteriores
que se solapan, Git puede rechazarlo; revisar esas diferencias antes de revertir.
El parche no incluye las referencias ni el ZIP, la configuración personal o los artefactos
de compilación. La versión de BentoBar continúa en 2.0.0. Esta ronda termina en v0.1.
