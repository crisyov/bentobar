# Sakura Beat v0.3 · Hard Pulse

Base 36927c2, Windows 11, Python 3.13.3, PyInstaller 6.22.3. BentoBar conserva la versión 2.0.0. Revisión visual pendiente. El ejecutable se generó con bentobar.spec en una carpeta separada. No se instaló ni se modificó la distribución estable.

## Interpretación de la comparación

![Un mismo ataque sobre bajo sostenido](AB.png)

Con grave lineal 0,10 → 0,24 → 0,10 ambos extremos superan el techo visual 0,08. A conserva su BassPulse original y no dispara un segundo golpe. B usa el incremento positivo de log(1 + grave / 0,006) antes del recorte. A los 15 ms el contorno alcanza ×1,09 y a los 175 ms ya está en reposo. El flujo es una aproximación al ataque. Una señal plana no permite reconstruir golpes. No se añadió FFT, captura, temporizador de animación ni rebote.

### Panel nativo de prueba

El panel generado por el script de medición recibe metadatos numéricos de prueba aunque los indicadores de ruta digan SMTC y WASAPI. No hay reproducción real. La pareja usa un único fotograma de barras. A conserva la transformación original de la flor completa. En B solo se escala la silueta, manteniendo las barras en coordenadas fijas. El SVG es un contorno continuo. Se conserva la muesca y se deja sin aplicar la apertura angular independiente. Halo rosa en caché detrás de la flor desde 24 px, salvo alto contraste. Movimiento reducido y cuadro fijo anulan el impacto.

| Perfil | Expansión | Ataque | Retorno tras el pico | Halo |
|---|---:|---:|---:|---:|
| Soft | 3 % | 40 ms | 190 ms | 0 % |
| Balanced | 6 % | 25 ms | 150 ms | 12 % |
| Hard | 9 % | 15 ms | 115 ms | 25 % |

## Resultados reproducibles

- Base de unittest con 25 pruebas correctas, kit autónomo con 6 y suite final con 36. Las 12 comprobaciones locales de test_core pasaron por separado. Hubo un aviso al cerrar una tarea de enumeración Bluetooth. LRCLIB falló inicialmente con la red restringida. Letras y portadas pasaron individualmente con red. El reintento conjunto de test_core no dio resultado concluyente al preparar el informe.
- Ensayo de interfaz en código fuente, autodiagnóstico del EXE y ensayo del EXE con --smoke-test --sakura-pulse terminaron con código 0.
- Windows nativo, panel A/B durante 10,02 s, 250 muestras numéricas, 590 pinturas después del calentamiento de 0,5 s. 61,87 FPS, intervalo p95 de 17,95 ms, edad p95 de 44,77 ms, primera pintura con impacto p95 de 19,22 ms desde la muestra inyectada. CPU de proceso 0,844 s, equivalente al 8,4 % de un núcleo durante esta prueba activa. No se midió latencia acústica, GPU, reposo ni consumo de la aplicación completa.
- El cambio de nivel inicial se detectó una vez. Más de 5 s de grave constante sin redisparos. Los 13 ataques siguientes separados por 320 ms se detectaron y pintaron. Pico observado ×1,0900. En metrics.json cada fila de hits representa índice de muestra, flujo y umbral. El p95 de la captura usa la última ventana de un segundo.
- 15 pares Qt a 16, 20, 24, 32 y 40 unidades con DPR 1, 1,25 y 1,5. Ningún píxel opaco tocó el borde. Equivale a renderizado de prueba, pendiente revisión en monitores físicos.
- IPC en procesos de prueba sin audio. Carrera simultánea, cierre y reapertura, normal seguida de petición de laboratorio, salida abrupta de prueba y reinicio correctos. Bloqueo de byte por usuario y sesión antes de los servicios, QLocalServer limitado al usuario, acciones F y L. Si falla la comunicación se avisa y se evita abrir otro transporte. El notch conserva su política de no robar foco. Solo las builds que incorporan el bloqueo comparten la exclusión. El EXE separado puede compartir configuración con la instalación. Evitar cambios de inicio automático y actualizaciones durante la prueba.

## Archivos y reproducción

- src/hard_pulse.py y tests/test_hard_pulse.py integran el kit conservando los originales.
- src/sakura_beat.py alimenta ambos detectores, valida y limpia estado. src/ui/sakura_pulse.py incorpora comparación, selección, perfiles, halo y métricas.
- tests/test_hard_integration.py cubre consumo único, cambios, accesibilidad y restauración. scripts/check_hard_pulse.py genera las imágenes y métricas. CHANGELOG.md y DESIGN_SYSTEM.md registran el experimento.
- src/instance.py, src/main.py y tests/test_instance.py constituyen el cambio independiente de instancia única.

Desde la raíz del repositorio en PowerShell, para reproducir las pruebas y capturas:

    .\.venv\Scripts\python.exe -m unittest discover -s tests -v
    .\.venv\Scripts\python.exe -m scripts.check_hard_pulse

El segundo comando genera la captura local en `dist/HardPulse/laboratorio.png`. Consulta [los resultados de las pruebas](pruebas.txt), [las métricas nativas](metrics.json) y [la medición sin ventana](offscreen.json).

| Tamaño | 100 % | 125 % | 150 % |
|---|---|---|---|
| 16 px | ![A/B](pair-16-1.0.png) | ![A/B](pair-16-1.25.png) | ![A/B](pair-16-1.5.png) |
| 20 px | ![A/B](pair-20-1.0.png) | ![A/B](pair-20-1.25.png) | ![A/B](pair-20-1.5.png) |
| 24 px | ![A/B](pair-24-1.0.png) | ![A/B](pair-24-1.25.png) | ![A/B](pair-24-1.5.png) |
| 32 px | ![A/B](pair-32-1.0.png) | ![A/B](pair-32-1.25.png) | ![A/B](pair-32-1.5.png) |
| 40 px | ![A/B](pair-40-1.0.png) | ![A/B](pair-40-1.25.png) | ![A/B](pair-40-1.5.png) |

Para generar el ejecutable experimental en una copia nueva del repositorio con las dependencias instaladas, ejecuta desde la raíz

    .\.venv\Scripts\pyinstaller.exe --workpath build\HardPulse --distpath dist\HardPulse bentobar.spec
    Rename-Item -LiteralPath .\dist\HardPulse\BentoBar.exe -NewName BentoBar-HardPulse.exe

El hash al final identifica el binario de la prueba original. Las compilaciones posteriores pueden producir otro hash.

## Prueba musical pendiente

1. Guarda el estado de reproducción y sal normalmente de otras versiones de BentoBar, incluidas las antiguas en bandeja. No abras el instalador. Ejecuta desde la raíz del repositorio:

       .\dist\HardPulse\BentoBar-HardPulse.exe --sakura-pulse

2. Usa primero Spotify PC con una pista disponible en tu biblioteca. Elige un fragmento repetible con entrada suave, bajo sostenido y drop. Anota los tiempos. Usa una sola salida y evita otras aplicaciones sonando.
3. Selecciona Espectro real (sin decoración). En Ajustes temporales activa Bass Pulse experimental. Verifica que haya reproducción y FFT vigentes. Si no hay FFT, la ausencia de golpes es esperada. La barra empieza en A. Compara las dos flores a la vez y selecciona B con Hard. El selector de tamaño cambia la miniatura, conservando la geometría de la barra.
4. Observa 24 y 32 px, cinco segundos de bajo sin ataques, separación y retorno de cada golpe en el drop, estabilidad del centro y legibilidad. Pausa tres segundos, comprueba el símbolo y reanuda. Prueba Balanced y Soft en el mismo fragmento. Verifica que el volumen y el número de salidas permanezcan constantes.
5. Detén Spotify PC. Conecta el Xiaomi 12 Lite por USB y repite el mismo fragmento en esa única instancia con ADB conectado. Comprueba que no haya eco antes y después de solicitar otra vez el laboratorio con el mismo comando. Cierra el panel para restaurar el emblema. No se guardan grabaciones en esta prueba.

## Reversión

Los dos parches se comprobaron en índices Git temporales contra 36927c2 y con verificación inversa en el árbol actual. Los cambios ya están aplicados. Cierra el experimental normalmente antes de revertir. Ejecuta solo el par deseado y detente si falla la comprobación.

    git apply --check -R docs/sakura-beat-v030/hard-pulse.patch
    git apply -R docs/sakura-beat-v030/hard-pulse.patch

    git apply --check -R docs/sakura-beat-v030/instance.patch
    git apply -R docs/sakura-beat-v030/instance.patch

Para volver a aplicar, omite -R. Los parches afectan al código fuente. El EXE ya compilado conserva ambos cambios. Para dejar de usarlo basta con salir de él. El kit original queda fuera de los parches.

SHA-256 del EXE experimental: 4578F8D3FD7548CC5FBA6573E7229B084BD243C025C4FBED24FE7C3EB68B678E
