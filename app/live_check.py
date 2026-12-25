"""Opt-in Windows capture diagnostic. Only fixture audio reaches recognition."""
import logging
import time
from pathlib import Path

from app.audio.media import media_frames


def check_live(app, window, path):
    def wait(condition, timeout=30):
        deadline = time.monotonic() + timeout
        while not condition():
            app.processEvents()
            time.sleep(.01)
            if time.monotonic() > deadline:
                raise RuntimeError("Timed out waiting for " + window.status_label.text())
        app.processEvents()

    window._save = lambda: None
    window.show()
    pipe = window.pipeline
    start = pipe._capture.start
    received = []
    pipe._capture.start = lambda device, callback, error: start(
        device, lambda samples, rate: received.append(samples.size), error
    )
    fixture = []
    for samples, _, _ in media_frames(Path(path), lambda: False):
        fixture.append(samples)
        if len(fixture) == 150:
            break
    try:
        wait(lambda: window.models.compute_known and window.device_box.currentData())
        for mode, fast, vocals in [
            ("mic", False, False), ("mic", True, False),
            ("pc", True, True), ("pc", False, True), ("pc", False, False),
        ]:
            window.mode_switch._buttons[mode].click()
            wait(lambda: window.device_box.currentData())
            window.speed._buttons["fast" if fast else "balanced"].click()
            window.vocals.setChecked(vocals)
            received.clear()
            before = len(window.segments)
            window.start_button.click()
            wait(lambda: window._state == "listening")
            for i, samples in enumerate(fixture):
                pipe._on_pcm(samples, 16000)
                app.processEvents()
                time.sleep(.032)
            wait(lambda: len(window.segments) > before)
            window.pause_button.click()
            wait(lambda: pipe._paused)
            window.start_button.click()
            wait(lambda: not pipe._paused)
            window.stop_button.click()
            wait(lambda: window._state == "idle")
            logging.info("Live check %s fast=%s vocals=%s device frames=%d phrases=%d engine=%s",
                         mode, fast, vocals, sum(received), len(window.segments)-before,
                         pipe.engine.compute.label)
            if mode == "mic" and not received:
                raise RuntimeError("No microphone callbacks")
        return 0
    finally:
        pipe.shutdown()
