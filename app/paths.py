"""Locations for source files and per-user data. Models never leave this computer."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_root() -> Path:
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return project_root()


def project_root() -> Path:
    if is_frozen():
        return bundle_root()
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "native" / "macos" / "SystemAudioCapture.swift").is_file():
            return parent
        if (parent / "requirements.txt").is_file() and (parent / "app").is_dir():
            return parent
    return here.parents[1]


def data_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        path = base / "AudioToText"
    elif sys.platform == "darwin":
        path = Path.home() / "Library" / "Application Support" / "AudioToText"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
        path = base / "audiototext"
    path.mkdir(parents=True, exist_ok=True)
    return path


def models_root() -> Path:
    path = data_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def settings_path() -> Path:
    return data_dir() / "settings.json"


def log_path() -> Path:
    return data_dir() / "audiototext.log"


def vad_model_path() -> Path:
    return data_dir() / "silero_vad.onnx"


def macos_helper_path() -> Path:
    return data_dir() / "bin" / "SystemAudioCapture"


def macos_helper_source() -> Path:
    bundled = bundle_root() / "native" / "macos" / "SystemAudioCapture.swift"
    if bundled.is_file():
        return bundled
    return project_root() / "native" / "macos" / "SystemAudioCapture.swift"


def asset_path(name: str) -> Path:
    bundled = bundle_root() / "app" / "assets" / name
    if bundled.is_file():
        return bundled
    return Path(__file__).resolve().parent / "assets" / name
