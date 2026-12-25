"""Launch AudioToText, or check that the local install can import."""

from __future__ import annotations

import os
import sys

from app import __version__
from app.logging_setup import configure_logging

HELP = """\
AudioToText — local multilingual speech to text

Usage:
  python -m app            Open the desktop window
  python -m app --check    Verify imports, languages, and audio devices
  python -m app --help     Show this help

The first transcription needs a downloaded model. Use Models inside the app.
Nothing is uploaded. Models and settings stay in your user data folder.
"""


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    import logging
    logging.info("AudioToText %s starting from %s", __version__, sys.executable)
    args = list(sys.argv[1:] if argv is None else argv)
    if "--help" in args or "-h" in args:
        print(HELP)
        return 0
    if "--check" in args:
        return run_check()
    if "--test-recording" in args:
        from pathlib import Path
        from app.stt.engine import SpeechEngine
        from app.audio.media import media_frames
        import logging
        import numpy as np
        engine = SpeechEngine()
        try:
            engine.load("large-v3-turbo", "whisper")
            frames = []
            for frame, _, _ in media_frames(Path(args[args.index("--test-recording") + 1]), lambda: False):
                frames.append(frame)
                if len(frames) == 39:
                    break
            for language, beam in [("en", 1), (None, 1), ("en", 5)]:
                result = engine.transcribe(np.concatenate(frames), language, beam_size=beam)
                logging.info("Diagnostic decode on %s, beam %d, text length %d", engine.compute.label,
                             beam, len(result.text) if result else 0)
            return 0 if engine.compute.device == "cuda" else 2
        finally:
            engine.close()
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AudioToText.Desktop")
        except Exception:
            pass
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from app.ui.main_window import MainWindow

    application = QApplication(sys.argv)
    application.setApplicationName("AudioToText")
    application.setOrganizationName("AudioToText")
    window = MainWindow()
    if "--test-live" in args:
        from app.live_check import check_live
        return check_live(application, window, args[args.index("--test-live") + 1])
    window.show()
    if os.environ.get("AUDIOTOTEXT_SMOKE") == "1":
        QTimer.singleShot(800, application.quit)
    return int(application.exec())


def run_check() -> int:
    print(f"AudioToText {__version__}")
    missing: list[str] = []
    modules = (
        "numpy",
        "PySide6",
        "sounddevice",
        "faster_whisper",
        "onnxruntime",
        "huggingface_hub",
    )
    if sys.platform == "win32":
        modules = modules + ("pyaudiowpatch",)
    if sys.platform.startswith("linux"):
        modules = modules + ("soundcard",)
    for name in modules:
        try:
            __import__(name)
            print(f"  import {name}: ok")
        except Exception as exc:
            missing.append(f"{name}: {exc}")
            print(f"  import {name}: FAILED ({exc})")
    from app.stt.languages import LANGUAGES

    print(f"  languages: {len(LANGUAGES)}")
    try:
        from app.stt.compute import detect_compute

        info = detect_compute()
        print(f"  compute: {info.label} via {info.engine}")
    except Exception as exc:
        print(f"  compute: {exc}")
    try:
        from app.audio.devices import list_devices

        for mode in ("pc", "mic"):
            devices, error = list_devices(mode)
            names = ", ".join(device.name for device in devices[:6]) or "(none)"
            print(f"  {mode} devices: {len(devices)} [{names}]")
            if error:
                print(f"    note: {error}")
    except Exception as exc:
        print(f"  devices: {exc}")
    from app.paths import data_dir

    print(f"  data: {data_dir()}")
    if missing:
        print("Check failed. Run the setup script and try again.")
        return 1
    if len(LANGUAGES) < 99:
        print("Check failed. The language list is incomplete.")
        return 1
    print("Check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
