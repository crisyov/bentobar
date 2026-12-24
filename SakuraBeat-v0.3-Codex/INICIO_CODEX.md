# BentoBar · Sakura Beat v0.3 · Hard Pulse

Implementa y verifica esta iteración en el repositorio local de BentoBar para Windows 11. Ejecuta el trabajo, no te quedes en el plan. Conserva los cambios locales del usuario. Revisa las instrucciones del proyecto, el estado de Git y las firmas reales antes de integrar. Si falta v0.2, localiza la rama o pide la base correcta sin sustituir archivos del usuario. El kit incluye un detector de referencia y pruebas autónomas. Adapta imports y rutas al proyecto.

## Objetivo visual

Cristhian ya aprobó las tres barras. Conserva sus alturas, respuesta, colores y transiciones. Al llegar el kick debe sentirse un golpe breve en la silueta rosa, incluso sobre bajos fuertes. El reloj, texto, contenedor y centro del emblema permanecen fijos. Mantén la estética japonesa minimalista. Nada de destellos blancos, giro, partículas o latidos inventados. Todo queda en el laboratorio --sakura-pulse hasta que el usuario lo apruebe.

## Cambio 1 · Comparación reproducible

1. Ejecuta la suite existente y registra el resultado inicial. Ejecuta desde el kit python -m unittest -v. Integra hard_pulse.py en src y las pruebas en la suite del proyecto.
2. En src/ui/sakura_pulse.py, PulseTestPanel, agrega A · v0.2 y B · v0.3, con A al abrir. En B inicia en Hard y permite Soft, Balanced y Hard. Mantén controles específicos de A separados de los perfiles de B. Respeta el interruptor Bass Pulse y los controles de accesibilidad. Ofrece vista simultánea A/B en el diagnóstico con dos flores del mismo tamaño y una única muestra de entrada. La barra compacta muestra sólo la selección activa. Ningún cambio debe reiniciar el reproductor o abrir una nueva captura.
3. En src/sakura_beat.py conserva la ruta BassPulse de A íntegra. Alimenta una sola instancia de HardPulse por controlador con sample.three[0] y sample.timestamp antes del recorte visual a 0…1. Nunca pases _targets[0]**2 a B. Usa las mismas validaciones de fuente, fecha, reproducción y silencio de v0.2. Calcula ambos detectores por muestra válida para que cambiar A/B no pierda el golpe. No sumes ni multipliques las dos escalas. Lee frame(now) con el mismo reloj monotónico para las vistas. El flujo positivo de amplitud logarítmica es una aproximación al ataque del grave. Si la señal original ya viene plana, evita inventar golpes. Solo si las pruebas lo exigen, evalúa el flujo positivo por bandas graves usando amplitudes y edges de la FFT existente.
4. Limpia B al cambiar pista, dispositivo, fuente o perfil, al recibir datos caducados, al pausar, al desconectar, en silencio, al desactivar el efecto o al cerrar. Conserva el símbolo de pausa y las transiciones originales. Con movimiento reducido o fotograma fijo, desactiva escala adicional, brillo y apertura. No alteres la simulación manual.
5. Conserva beat_music_frame y el cálculo original de las barras. Extiende el modelo de dibujo con valores neutros compatibles. Aplica Impact.scale solo a los pétalos alrededor del centro, una sola vez. Usa Impact.opening para abrir levemente las puntas hacia fuera, hasta 1° por lado si el vector lo permite, conservando las muescas. Si el contorno es indivisible, prioriza su forma y documenta la limitación. Usa Impact.glow como opacidad máxima de un halo rosa suave cacheado, detrás de la flor, sin cubrir las barras. No agrandes la barra, no recortes la flor. Limita el efecto al espacio disponible. A 16 y 20 px omite el halo si pierde legibilidad. Si el retorno se siente brusco, prueba un rebote inferior al 0.5% solo en B, verificando continuidad.
6. Parámetros iniciales de los perfiles, ajustables tras la prueba real.

| Perfil | Expansión máxima | Ataque | Retorno al reposo | Halo máximo |
|---|---:|---:|---:|---:|
| Soft | 3% | 40 ms | 190 ms | 0% |
| Balanced | 6% | 25 ms | 150 ms | 12% |
| Hard | 9% | 15 ms | 115 ms | 25% |

El productor observado entrega unas 25 muestras/s, una cada 40 ms. El ataque de 15 ms describe la curva visual desde la detección. Mide la latencia por separado. No subas la frecuencia de FFT ni dupliques temporizadores para esta prueba. Registra flujo, umbral, golpes, escala máxima realmente dibujada, antigüedad de la muestra, FPS de pintura y p95 del intervalo entre cuadros. Evita escribir en disco por cuadro.

## Cambio 2 · Evitar eco por doble apertura

Entrega este cambio por separado y reversible. Comprueba si ya existe control de instancia. Reutilízalo o establece exclusión atómica por usuario y sesión antes de crear PhoneAudioManager, UsbAudioBridge, scrcpy, capturas o reproductores. Comparte identidad entre builds actualizadas instalada y experimental. Una segunda apertura debe enfocar la primera y solicitar abrir su laboratorio si se pasó --sakura-pulse, mediante IPC local limitado al usuario y a acciones conocidas. Ante fallo de comunicación muestra un aviso y evita iniciar otro transporte. No mates procesos ni modifiques controladores, Bluetooth o el audio de Windows. Prueba arranque simultáneo, cierre, reinicio tras caída y apertura normal seguida de experimental. Una versión vieja que no participe del bloqueo puede coexistir, documenta ese límite.

## Validación y entrega

- Añade pruebas de integración para igualdad de barras A/B por muestra, ausencia de doble consumo, pausa, reconexión, ausencia de FFT, movimiento reducido y restauración al cerrar. Prueba tamaños 16, 20, 24, 32 y 40 con escalado Windows 100%, 125% y 150% donde esté disponible.
- Compara el mismo fragmento con entrada suave, bajo sostenido y drop. Usa Spotify PC primero y luego Xiaomi 12 Lite por USB con una sola instancia. Durante 5 s de grave constante sin ataques el logo debe estabilizarse. En el drop deben distinguirse golpes separados y volver al tamaño base entre ellos. Elige B Hard en la barra y observa a 24 y 32 px. Pausa 3 s y reanuda. Verifica que la salida no se duplica. No guardes audio ni datos privados.
- Ejecuta pruebas existentes y nuevas. Si no tienes Windows o dispositivos reales, separa resultados automáticos y verificaciones pendientes. Entrega cambios por archivo, pruebas, comparación A/B, capturas cuando sea posible, parche reversible por cambio, comando exacto para abrir el laboratorio y pasos de reversión. Si existe compilación de pruebas, genera un EXE aparte sin instalarlo ni sustituir la versión estable. Evita incluir cambios ajenos. No declares aprobada v0.3 hasta la revisión visual.
