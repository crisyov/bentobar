"""Native diagnostics exports: live silent observation OR explicitly numeric demo.

No audio is synthesized, played, recorded to disk or sent to recognition services.
"""
import argparse
import io
import math
from pathlib import Path
from PIL import Image
from PySide6.QtCore import QObject, QBuffer, QIODevice, QTimer, Signal
from PySide6.QtWidgets import QApplication, QLabel
from src.models import MediaSourceType, PlaybackState, TrackInfo
from src.spectrum import make_sample, spectrum_edges
from src.ui.sakura_pulse import PulseTestPanel
from src.ui.widgets import SakuraEmblemWidget


class NumericMedia(QObject):
    track_changed = Signal(object)
    position_updated = Signal(object)
    spectrum_updated = Signal(list, float)

    def __init__(self):
        super().__init__()
        self.track = TrackInfo(title="Prueba numérica", track_key="numbers", source=MediaSourceType.SMTC,
                               source_label="DATOS NUMÉRICOS · SIN AUDIO", playback_state=PlaybackState.PLAYING)
        self.latest = None
        self.audio_recognizer = self

    def get_active_track(self):
        return self.track

    def get_spectrum_sample(self):
        return self.latest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    app = QApplication([])
    emblem = SakuraEmblemWidget(size=32)
    if args.live:
        from src.media_controller import MediaController
        media = MediaController(source_mode="smtc")
        media.start()
        panel = PulseTestPanel(emblem,media)
        panel.show()
        panel.origin.setCurrentIndex(3)
        def capture():
            panel.refresh_diagnostics()
            panel.grab().save(str(args.output/"diagnostic-live.png"))
            panel.close()
            media.stop()
            app.quit()
        QTimer.singleShot(2000,capture)
        return app.exec()
    media = NumericMedia()
    panel = PulseTestPanel(emblem,media)
    panel.setWindowTitle("DEMO NUMÉRICA · Sakura Beat v0.2 · SIN AUDIO REAL")
    panel.layout().itemAt(0).widget().layout().insertWidget(0,QLabel("DEMO NUMÉRICA · NO ES AUDIO REAL"))
    now = [0.]
    panel.beat.clock = lambda:now[0]
    panel.beat._time = 0.
    panel.beat.accept_after = 0.
    panel.reduce.setChecked(False)
    panel.show()
    panel.origin.setCurrentIndex(3)
    panel.bass_enabled.setChecked(True)
    panel.intensity.setValue(1.08)
    for widget in (emblem,*panel.previews):
        renderer=widget._pulse
        renderer.clock=lambda:now[0]
        renderer._wall=renderer.elapsed=0.
        renderer.animation.reset("music",0.)
    frames=[]
    edges=spectrum_edges(48000)
    for frame in range(160):
        now[0]=frame/20.
        t=now[0]
        state=PlaybackState.PAUSED if 3 <= t < 4 else PlaybackState.PLAYING
        source=MediaSourceType.NONE if t >= 7 else MediaSourceType.SMTC
        if media.track.playback_state != state or media.track.source != source:
            media.track=TrackInfo(title="Prueba numérica",track_key="numbers",source=source,
                                 source_label="DATOS NUMÉRICOS · SIN AUDIO",playback_state=state)
            media.track_changed.emit(media.track)
        impulse=any(0 <= t-onset < .12 for onset in (.35,1.15,2.05,4.20,5.10))
        amplitudes=[(.07 if impulse and math.sqrt(a*b)<250 else .012+.008*math.sin(t*(i+2))**2)
                    for i,(a,b) in enumerate(zip(edges,edges[1:]))]
        silent=6 <= t < 7
        if silent:
            amplitudes=[0.]*16
        media.latest=make_sample(t,48000,1024,amplitudes,[min(1.,a/.08) for a in amplitudes],
                                 0. if silent else .03,"Espectro numérico de prueba",20.)
        media.spectrum_updated.emit(list(media.latest.display_bands),media.latest.rms)
        for widget in (emblem,*panel.previews):
            widget._pulse.tick()
        panel.refresh_diagnostics()
        panel.diagnostics.setText(panel.diagnostics.text().replace("real · mezcla WASAPI", "SINTÉTICO · prueba numérica"))
        app.processEvents()
        panel.status.setText("Secuencia numérica muestreada a 20 Hz\nNo representa audio real ni una medición de FPS.")
        buffer=QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        panel.grab().save(buffer,"PNG")
        frames.append(Image.open(io.BytesIO(bytes(buffer.data()))).convert("RGB"))
        if frame in (36,66,130):
            panel.grab().save(str(args.output/f"numeric-demo-{frame}.png"))
    frames[0].save(args.output/"sakura-beat-numeric-demo.gif",save_all=True,
                   append_images=frames[1:],duration=50,loop=0)
    panel.close()
    print(args.output.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
