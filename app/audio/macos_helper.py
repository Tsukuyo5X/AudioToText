"""Build and talk to the ScreenCaptureKit helper. Imported on every OS; it only runs on macOS."""

from __future__ import annotations

import logging
import shutil
import subprocess
import sys
from pathlib import Path

from app.paths import macos_helper_path, macos_helper_source

log = logging.getLogger(__name__)


def swift_available() -> bool:
    return shutil.which("swiftc") is not None


def list_displays() -> tuple[list[dict], str | None]:
    if sys.platform != "darwin":
        return [], "System audio capture with ScreenCaptureKit only runs on macOS."
    source = macos_helper_source()
    if not source.is_file():
        return [], "The macOS system-audio helper source is missing from the project."
    binary = macos_helper_path()
    if not binary.is_file():
        if not swift_available():
            return [], (
                "System audio needs the Swift compiler. Install Xcode Command Line Tools "
                "with xcode-select --install, then click Refresh."
            )
        return [], None
    try:
        completed = subprocess.run(
            [str(binary), "--list"],
            capture_output=True,
            text=True,
            timeout=12,
            check=False,
        )
    except Exception as exc:
        return [], f"Could not list displays for system audio ({exc})."
    stdout = completed.stdout or ""
    stderr = completed.stderr or ""
    displays = []
    for line in stdout.splitlines():
        parts = line.strip().split()
        if len(parts) >= 3 and parts[0] == "DISPLAY":
            try:
                index = int(parts[1])
            except ValueError:
                continue
            size = parts[2]
            name = "System audio" if index == 0 else f"Display {index + 1}"
            displays.append({"index": index, "name": f"{name} ({size})"})
    error = _permission_error(stderr) or _permission_error(stdout)
    if completed.returncode != 0 and not displays:
        detail = _error_line(stderr) or _error_line(stdout) or "ScreenCaptureKit could not start."
        return [], detail
    return displays, error


def ensure_binary() -> Path:
    source = macos_helper_source()
    binary = macos_helper_path()
    if not source.is_file():
        raise RuntimeError("The macOS system-audio helper source is missing from the project.")
    if binary.is_file() and binary.stat().st_mtime >= source.stat().st_mtime:
        return binary
    if not swift_available():
        raise RuntimeError(
            "System audio needs the Swift compiler. Install Xcode Command Line Tools "
            "with xcode-select --install, then try again."
        )
    binary.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "swiftc",
        "-O",
        "-parse-as-library",
        "-o",
        str(binary),
        str(source),
        "-framework",
        "ScreenCaptureKit",
        "-framework",
        "AVFoundation",
        "-framework",
        "CoreMedia",
        "-framework",
        "CoreAudio",
        "-framework",
        "AudioToolbox",
        "-framework",
        "Foundation",
    ]
    log.info("Compiling ScreenCaptureKit helper")
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0 or not binary.is_file():
        detail = (completed.stderr or completed.stdout or "swiftc failed").strip()
        raise RuntimeError(f"Could not build the macOS system-audio helper. {detail}")
    return binary


def _error_line(text: str) -> str:
    for line in text.splitlines():
        if line.startswith("ERROR "):
            return line[6:].strip()
    return ""


def _permission_error(text: str) -> str | None:
    lowered = text.lower()
    if any(token in lowered for token in ("permission", "declined", "not authorized", "tcc", "denied")):
        return _error_line(text) or "Screen Recording permission was denied."
    return None
