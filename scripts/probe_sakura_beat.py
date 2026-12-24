"""Read-only local signal audit: existing capture, recognition off; no playback or PCM storage."""
import argparse
import json
from pathlib import Path
import time
from PySide6.QtCore import QCoreApplication, QTimer
from src.media_controller import MediaController


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--seconds", type=float, default=8.)
    args = parser.parse_args()
    app = QCoreApplication([])
    media = MediaController(source_mode="smtc")
    media.audio_recognizer.acquire_spectrum_metadata(app)
    stamps, rms_values = [], []
    def observed(_bands, _rms):
        sample = media.audio_recognizer.get_spectrum_sample()
        if sample is not None and (not stamps or sample.timestamp > stamps[-1]):
            stamps.append(sample.timestamp)
            rms_values.append(sample.rms)
    media.spectrum_updated.connect(observed)
    start_cpu, start_wall = time.process_time(), time.perf_counter()
    media.start()
    def finish():
        sample = media.audio_recognizer.get_spectrum_sample()
        track = media.get_active_track()
        elapsed = time.perf_counter()-start_wall
        report = {
            "seconds": elapsed, "cpu_percent_one_core": (time.process_time()-start_cpu)/elapsed*100,
            "source": track.source.value, "playback": track.playback_state.value,
            "sample_count": len(stamps),
            "producer_hz": (len(stamps)-1)/(stamps[-1]-stamps[0]) if len(stamps)>1 else 0,
            "rms_min": min(rms_values, default=0), "rms_max": max(rms_values, default=0),
            "sample_rate": sample.sample_rate if sample else None,
            "fft_size": sample.fft_size if sample else None,
            "edges_hz": sample.edges if sample else [],
            "device": sample.device if sample else "none",
            "pcm_ring_frames": media.audio_recognizer._ring_frames,
            "recognition_enabled": media.audio_recognizer._recog_enabled,
        }
        media.stop()
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,indent=2),encoding="utf-8")
        print(json.dumps(report),flush=True)
        app.quit()
    QTimer.singleShot(round(args.seconds*1000),finish)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
