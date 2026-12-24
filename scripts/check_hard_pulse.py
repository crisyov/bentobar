"""Reproducible Qt render and paint probe using only numeric spectrum metadata."""
import json
import math
from pathlib import Path
import time
from PySide6.QtCore import Qt, QTimer, QRectF
from PySide6.QtGui import QImage, QPainter, QColor
from PySide6.QtWidgets import QApplication
from src.theme import get_theme_manager
from src.spectrum import make_sample
from src.ui.widgets import SakuraEmblemWidget
from src.ui.sakura_pulse import PulseTestPanel
from tests.test_sakura_beat import FakeMedia

out = Path("dist/HardPulse")
out.mkdir(parents=True, exist_ok=True)
app = QApplication([])
media = FakeMedia()
icon = SakuraEmblemWidget(size=32)
panel = PulseTestPanel(icon, media)
beat = panel.beat
panel.show()
panel.origin.setCurrentIndex(3)
panel.variant.setCurrentIndex(1)
panel.reduce.setChecked(False)
panel.bass_enabled.setChecked(True)
renderer = panel.hero._pulse
colors = get_theme_manager().tokens


def sample(now, bass):
    values = (bass,)*6 + (.042,)*6 + (.022,)*4
    media.latest = make_sample(now, 48000, 1024, values, values, .08, "numeric")
    media.spectrum_updated.emit(list(values), .08)


def compare():
    instant = time.perf_counter()
    beat.clock = lambda: instant
    frames = []
    for i in range(151):
        instant += .04
        sample(instant, .24 if i == 130 else .10)
        if i in (129, 130, 134):
            instant += .015
            frames.append(panel.beat_frame(0))
            instant -= .015
    assert beat.hits == 1 and frames[0].impact.scale == frames[-1].impact.scale == 1.
    assert math.isclose(frames[1].impact.scale, 1.09)
    image = QImage(960, 612, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(colors.background))
    pen = QPainter(image)
    pen.setRenderHint(QPainter.RenderHint.Antialiasing)

    def label(x, y, w, text, size, color):
        pen.setPen(QColor(color))
        font = pen.font()
        font.setPixelSize(size)
        font.setBold(size >= 20)
        pen.setFont(font)
        pen.drawText(QRectF(x, y, w, 40), Qt.AlignmentFlag.AlignCenter, text)

    label(0, 16, 960, "Sakura Beat    /    Grave sostenido + ataque", 26, colors.text_primary)
    for row, title in enumerate(("A   v0.2", "B   Hard")):
        y = 124 + 224*row
        label(5, y+70, 150, title, 22, colors.text_primary)
        for col, frame in enumerate(frames):
            x = 170 + col*260
            if not row:
                label(x, 70, 240, ("Antes", "+15 ms", "+175 ms")[col], 18, colors.text_secondary)
            pen.save()
            pen.translate(x, y)
            renderer.draw(pen, 240, 178, frame, bool(row))
            pen.restore()
            scale = frame.impact.scale if row else frame.scale
            label(x, y+172, 240, f"×{scale:.3f}", 17, colors.text_secondary)
    label(0, 559, 960, "Entrada numérica · 25 muestras/s · amplitud grave 0,10 → 0,24 → 0,10", 16, colors.text_secondary)
    pen.end()
    assert image.save(str(out/"AB.png"))
    for size in (16, 20, 24, 32, 40):
        for dpr in (1., 1.25, 1.5):
            n = round(size*dpr)
            img = QImage(2*n, n, image.format())
            img.setDevicePixelRatio(dpr)
            img.fill(Qt.GlobalColor.transparent)
            painter = QPainter(img)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            for hard in (False, True):
                renderer.draw(painter, size, size, frames[1], hard)
                painter.translate(size, 0)
            painter.end()
            assert not any(img.pixelColor(x, y).alpha() > 0 for x, y in
                           [(0, 0), (n-1, 0), (n, n-1), (2*n-1, n-1)])
            assert img.save(str(out/f"pair-{size}-{dpr}.png"))
    beat.clock = time.perf_counter
    beat.stop()
    panel.apply()
    panel.change_profile("Hard")


compare()
times, latency, ages, hits = [], [], [], []
count = 0
start = time.perf_counter()
cpu = time.process_time()


def produce():
    global count
    now = time.perf_counter()
    bass = .004 if count < 20 else .10
    if count >= 150 and count % 8 == 0:
        bass = .24
    sample(now, bass)
    if beat.hard.onset == now:
        hits.append((count, beat.hard.flux, beat.hard.threshold))
    count += 1
    if count < 250:
        QTimer.singleShot(max(1, round(1000*(start+count*.04-now))), produce)
    else:
        QTimer.singleShot(40, finish)


def painted():
    now = time.perf_counter()
    if now-start > .5:
        times.append(now)
        ages.append(1000*beat.sample_age)
        if renderer.last_scale > 1 and beat.hard.onset and beat.hard.onset > start+6:
            if not latency or latency[-1][0] != beat.hard.onset:
                latency.append((beat.hard.onset, (now-beat.hard.onset)*1000))


def p95(values):
    return sorted(values)[math.ceil(.95*len(values))-1] if values else None


def finish():
    renderer.painted.disconnect(painted)
    result = dict(seconds=time.perf_counter()-start, cpu_seconds=time.process_time()-cpu,
                  frames=len(times), fps=(len(times)-1)/(times[-1]-times[0]),
                  p95_ms=p95([(b-a)*1000 for a,b in zip(times,times[1:])]),
                  sample_age_p95_ms=p95(ages), first_paint_p95_ms=p95([x[1] for x in latency]),
                  peaks_seen=len(latency), peak=renderer.peak, hits=hits)
    (out/"metrics.json").write_text(json.dumps(result, indent=2))
    panel.grab().save(str(out/'laboratorio.png'))
    panel.close()
    app.quit()


renderer.painted.connect(painted)
produce()
app.exec()
