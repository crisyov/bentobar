"""Export native test-widget captures and a silent animated comparison to a chosen folder."""
import argparse
import io
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from src.ui.sakura_pulse import PulseAnimation, PulseTestPanel
from src.ui.widgets import SakuraEmblemWidget
from src.theme import get_theme_manager, make_font


def capture_sizes(output):
    """Native diagnostic grid: intermediate transition frames at actual logical sizes."""
    tokens = get_theme_manager().tokens
    sheet = QImage(610, 550, QImage.Format.Format_ARGB32_Premultiplied)
    sheet.fill(QColor(tokens.background))
    painter = QPainter(sheet)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setFont(make_font(9))
    painter.setPen(QColor(tokens.text_primary))
    sizes = (16, 20, 24, 32, 40)
    for column, size in enumerate(sizes):
        painter.drawText(225+column*75, 26, str(size))
    widget = SakuraEmblemWidget(size=40)
    widget.setPulsePreview(True)
    renderer = widget._pulse
    row = 0
    for source, target in (("music", "pause"), ("pause", "music"), ("music", "idle")):
        engine = PulseAnimation(source)
        engine.transition_to(target, 1.)
        for fraction in (0., .5, 1.):
            renderer.animation = engine
            renderer.elapsed = 1.+engine.duration*fraction
            y = 50+row*54
            painter.setPen(QColor(tokens.text_primary))
            painter.drawText(10, y+22, f"{source} → {target} · {fraction*100:.0f}%")
            for column, size in enumerate(sizes):
                painter.save()
                painter.translate(220+column*75, y+(40-size)/2)
                renderer.paint(painter, size, size)
                painter.restore()
            row += 1
    painter.end()
    sheet.save(str(output / "transitions-sizes.png"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    emblem = SakuraEmblemWidget(size=24)
    panel = PulseTestPanel(emblem)
    panel.freeze.setChecked(True)
    panel.show()
    app.processEvents()
    for index, name in enumerate(("reposo", "musica", "pausa")):
        panel.state.setCurrentIndex(index)
        app.processEvents()
        panel.grab().save(str(args.output / f"panel-{name}.png"))
    frames = []
    simulated = [0.]
    for widget in (emblem, *panel.previews):
        widget._pulse.clock = lambda: simulated[0]
        widget._pulse._wall = 0.
        widget._pulse.elapsed = 0.
        widget._pulse.animation.reset(widget._pulse.state, 0.)
    panel.freeze.setChecked(False)
    panel.state.setCurrentIndex(0)
    # Deterministic native transition renders, sampled at 20 Hz, not measured FPS.
    for index in (0, 1, 2, 1, 0):
        panel.state.setCurrentIndex(index)
        for frame in range(40):
            simulated[0] += .05
            for widget in (emblem, *panel.previews):
                widget._pulse.tick()
            app.processEvents()
            panel.status.setText("Secuencia muestreada a 20 Hz\nNo es una medición de FPS ni de fluidez real.")
            buffer = QBuffer()
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            panel.grab().save(buffer, "PNG")
            frames.append(Image.open(io.BytesIO(bytes(buffer.data()))).convert("RGB"))
    frames[0].save(args.output / "sakura-pulse-v011.gif", save_all=True,
                   append_images=frames[1:], duration=50, loop=0)
    capture_sizes(args.output)
    panel.close()
    print(args.output.resolve())


if __name__ == "__main__":
    main()
