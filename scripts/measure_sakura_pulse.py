"""Process CPU / actual paint callbacks. --live uses the existing local producer, no Shazam."""
import argparse
import json
import os
from pathlib import Path
import statistics
import time
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from src.sakura_beat import SakuraBeatController
from src.ui.sakura_pulse import PulseTestPanel, beat_music_frame
from src.ui.widgets import SakuraEmblemWidget


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    parser.add_argument('--seconds', type=float, default=8.)
    parser.add_argument('--repeat', type=int, default=1)
    parser.add_argument('--emblem-only', action='store_true')
    parser.add_argument('--scenarios', default='idle,simulated,pause')
    parser.add_argument('--live', action='store_true', help='One existing WASAPI + SMTC producer, recognition disabled')
    args = parser.parse_args()
    if args.seconds < 2 or args.repeat < 1:
        parser.error('Use >=2 seconds and >=1 repeat')
    scenarios = args.scenarios.split(',')
    if any(s not in ('idle','simulated','real','bass','pause','minimized','capture') for s in scenarios):
        parser.error('Unknown scenario')
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    emblem = SakuraEmblemWidget(size=32)
    panel = PulseTestPanel(emblem)
    panel.reduce.setChecked(False)
    if args.emblem_only:
        panel.hero._pulse.painted.disconnect(panel.on_painted)
        emblem.setPulsePreview(True)
        emblem.show()
    else:
        panel.show()
    renderer = emblem._pulse if args.emblem_only else panel.hero._pulse
    window = emblem if args.emblem_only else panel
    media = None
    beat = SakuraBeatController()
    if args.live:
        from src.media_controller import MediaController
        media = MediaController(source_mode='smtc')
        media.start()
        beat.start(media)
    provider = lambda seconds: beat_music_frame(beat.visual(), seconds)
    timer = QTimer()
    timer.setSingleShot(True)
    results, skipped = [], []
    pending = [(scenario, trial+1) for scenario in scenarios for trial in range(args.repeat)]
    current, started = {}, {}

    def finish():
        summary = {}
        for scenario in scenarios:
            rows = [r for r in results if r['scenario'] == scenario]
            if rows:
                summary[scenario] = {
                    key: {'median': statistics.median(r[key] for r in rows),
                          'min': min(r[key] for r in rows), 'max': max(r[key] for r in rows)}
                    for key in ('cpu_percent_one_core','cpu_percent_total','paints_per_second')}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps({
            'scope': '32-unit emblem' if args.emblem_only else 'Test panel 198+32 units',
            'live_capture_included': args.live, 'recognition': False,
            'logical_cpus': os.cpu_count(), 'screen_dpr': window.devicePixelRatioF(),
            'cpu_basis': 'process CPU / wall time; total divides by logical CPU count; no GPU/DWM',
            'samples': results, 'summary': summary, 'skipped': skipped}, indent=2), encoding='utf-8')
        beat.stop()
        if media is not None:
            media.stop()
        panel.close()
        emblem.close()
        app.quit()

    def prepare():
        if not pending:
            finish()
            return
        scenario, trial = pending.pop(0)
        if scenario in ('real','bass') and (media is None or beat.visual_state != 'music' or not beat.fresh):
            skipped.append({'scenario':scenario,'trial':trial,'reason':'No verified PLAYING SMTC session with fresh local FFT'})
            QTimer.singleShot(0, prepare)
            return
        if scenario == 'capture' and media is None:
            skipped.append({'scenario':scenario,'trial':trial,'reason':'--live required'})
            QTimer.singleShot(0, prepare)
            return
        current.update(scenario=scenario, trial=trial)
        window.showNormal()
        state = 'idle' if scenario == 'idle' else 'music' if scenario in ('simulated','real','bass','minimized') else 'pause'
        beat.bass.enabled = scenario == 'bass'
        beat.bass.clear()
        renderer.set_music_provider(provider if scenario in ('real','bass') else None)
        if args.emblem_only:
            emblem.setPulsePreview(True,state)
        else:
            panel.state.setCurrentIndex({'idle':0,'music':1,'pause':2}[state])
        if scenario == 'minimized':
            window.showMinimized()
        QTimer.singleShot(1200, begin_sample)

    def begin_sample():
        started.update(wall=time.perf_counter(),cpu=time.process_time(),paints=renderer.paint_count)
        timer.start(round(args.seconds*1000))

    def record():
        wall = time.perf_counter()-started['wall']
        cpu = time.process_time()-started['cpu']
        sample = media.audio_recognizer.get_spectrum_sample() if media is not None else None
        sample_age = time.perf_counter()-sample.timestamp if sample is not None else None
        row = {**current,'seconds':wall,'cpu_seconds':cpu,'cpu_percent_one_core':100*cpu/wall,
               'cpu_percent_total':100*cpu/wall/(os.cpu_count() or 1),
               'paints_per_second':(renderer.paint_count-started['paints'])/wall,
               'animation_timer_active':renderer.timer.isActive(),'timer_interval_ms':renderer.timer.interval(),
               'producer_hz':sample.producer_hz if sample is not None and sample_age < 1 else None,
               'beat_reception_hz':beat.reception_hz if args.live else None,
               'fft_sample_age_seconds':sample_age,
               'signal_valid_at_end':beat.fresh if args.live else None}
        if current['scenario'] in ('real','bass') and not beat.fresh:
            row['warning'] = 'Real signal lost during measurement; not valid continuous-live sample'
        results.append(row)
        print(json.dumps(row),flush=True)
        QTimer.singleShot(0,prepare)

    timer.timeout.connect(record)
    QTimer.singleShot(2000 if args.live else 0,prepare)
    return app.exec()


if __name__ == '__main__':
    raise SystemExit(main())
