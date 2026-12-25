"""PyInstaller entry point. Keeps a startup error visible when there is no console."""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path


def _report_startup_failure(exc: BaseException) -> None:
    text = "".join(traceback.format_exception(exc))
    try:
        if sys.platform == "win32":
            folder = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "AudioToText"
        elif sys.platform == "darwin":
            folder = Path.home() / "Library" / "Application Support" / "AudioToText"
        else:
            folder = Path.home() / ".local" / "share" / "audiototext"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "startup-error.log").write_text(text, encoding="utf-8")
    except Exception:
        pass
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, str(exc), "AudioToText", 0x10)
        except Exception:
            pass


def main() -> int:
    if not getattr(sys, "frozen", False):
        root = Path(__file__).resolve().parents[1]
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
    try:
        import PySide6.QtSvg  # noqa: F401  (SVG icon support inside the frozen app)
        from app.main import main as app_main

        return int(app_main())
    except Exception as exc:
        _report_startup_failure(exc)
        return 1


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    raise SystemExit(main())
