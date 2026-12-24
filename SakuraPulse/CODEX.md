# BentoBar · Prueba 01

Implementa únicamente la primera prueba en el proyecto existente. Lee las instrucciones del repositorio, identifica el framework y la barra compacta, conserva cambios locales y comprueba la compilación inicial. Si ya existe un emblema, reutiliza su ubicación. Mantén el comportamiento normal por defecto. No publiques ni cambies servicios, dependencias, instalador o ajustes globales.

## Referencias

Abre Inicio.html localmente si el entorno lo permite. Es una maqueta de comparación. No incluyas esa página ni un navegador nuevo en producción. Icon.png es el original. Usa Sakura.svg como geometría de referencia para el componente nativo, con la flor y tres barras independientes. El cuadrado índigo pertenece al icono de Windows. En la barra se muestra la flor directamente. Conserva la proporción, las muescas y el margen del viewBox. Si tu framework no admite SVG, traduce el trazado a su API vectorial.

## Entrega de esta ronda

Crea una vista de prueba accesible en desarrollo mediante el mecanismo del proyecto o un interruptor local desactivado por defecto. Muestra el emblema en la barra compacta sin modificar su posición ni su zona de clic. Si la app no puede ejecutarse aquí, deja pasos exactos para Windows. Añade controles de depuración fuera de la barra para elegir estado, tamaño, fotograma fijo y movimiento reducido. No sustituyas datos reales de la app con datos de demostración.

1. Reposo. Rosa #F69BCC, barras #190537. Escala centrada 1 + 0.018 sin(2πt/4), t en segundos.
2. Música simulada. Flor estable. Tres barras de base fija y=837. Para i=0,1,2 usa alturas [235,403,293][i] + 115 sin((6+2i)t) cos(3t+i). Conserva extremos redondos. No captures audio.
3. Pausa. Oculta la barra central. Muestra dos barras de 113 × 340 en x=476 y 665, y=460. Flor #D2A4D7. Detén el ciclo de animación.

El fotograma fijo usa t=0. Con movimiento reducido conserva las formas estáticas. Detén actualizaciones al ocultar o desmontar el componente. No acumules temporizadores. Mantén el reloj y los controles existentes. Los otros seis estados de la maqueta quedan para después.

## Validación y entrega

- Compara los tres estados a 24 y 32 unidades lógicas, con el navegador al 100% y el mismo escalado de pantalla. Revisa también 16 y 40. Compara el emblema, no toda la página de referencia.
- Alterna 20 veces música, pausa y reposo. Comprueba que no haya saltos de posición, recortes, animaciones duplicadas ni movimiento tras la pausa.
- Compila y ejecuta las pruebas disponibles. Si puedes ejecutar Windows, entrega capturas identificadas y un video corto del cambio de estado. Indica lo pendiente si no puedes obtenerlos. No infieras FPS a partir de las capturas.
- Informa archivos modificados, comandos exactos para abrir la prueba, cómo desactivarla y diferencias visuales observadas. Termina esta ronda tras la prueba 01.

## Después de la revisión visual

02. Conectar los tres estados al reproductor existente. Separar actividad simulada de medición real. Validar pausa, cambio de pista y pérdida de fuente.
03. Probar notificación durante reproducción, conexión y error. Restaurar el estado multimedia vigente al cerrar. Añadir letras y modo gaming.
04. Revisar movimiento reducido, DPI y consumo en Windows. Medir fluidez antes de activar por defecto.
