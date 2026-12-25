# -*- mode: python ; coding: utf-8 -*-
"""Frozen AudioToText build. One file on Windows and Linux, an .app bundle on macOS."""

from __future__ import annotations

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve().parent
ICON = ROOT / "packaging" / "windows" / "AudioToText.ico"
MAC_ICON = ROOT / "packaging" / "macos" / "AudioToText.icns"

datas = [
    (str(ROOT / "app" / "assets"), "app/assets"),
    (str(ROOT / "native"), "native"),
]
binaries: list = []
hiddenimports = [
    "PySide6.QtSvg",
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "faster_whisper",
    "ctranslate2",
    "onnxruntime",
    "sounddevice",
    "_sounddevice",
    "_sounddevice_data",
    "huggingface_hub",
    "tokenizers",
    "numpy",
    "requests",
    "av",
]

_sounddevice_data = Path(sys.prefix) / "Lib" / "site-packages" / "_sounddevice_data"
if sys.platform != "win32":
    _sounddevice_data = Path(sys.prefix) / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages" / "_sounddevice_data"
if _sounddevice_data.is_dir():
    datas.append((str(_sounddevice_data), "_sounddevice_data"))

_rocm_bin = Path(sys.prefix) / "Lib" / "site-packages" / "_rocm_sdk_libraries_custom" / "bin"
if not _rocm_bin.is_dir():
    _rocm_bin = (
        Path(sys.prefix)
        / "lib"
        / f"python{sys.version_info.major}.{sys.version_info.minor}"
        / "site-packages"
        / "_rocm_sdk_libraries_custom"
        / "bin"
    )
if _rocm_bin.is_dir():
    datas.append((str(_rocm_bin), "_rocm_sdk_libraries_custom/bin"))

if sys.platform == "win32":
    hiddenimports.append("pyaudiowpatch")
if sys.platform.startswith("linux"):
    hiddenimports.append("soundcard")

for package in (
    "faster_whisper",
    "ctranslate2",
    "onnxruntime",
    "tokenizers",
    "sounddevice",
    "av",
    "huggingface_hub",
):
    try:
        package_datas, package_binaries, package_hidden = collect_all(package)
    except Exception:
        continue
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hidden

if sys.platform == "win32":
    try:
        package_datas, package_binaries, package_hidden = collect_all("pyaudiowpatch")
        datas += package_datas
        binaries += package_binaries
        hiddenimports += package_hidden
    except Exception:
        pass

icon = None
if sys.platform == "win32" and ICON.is_file():
    icon = str(ICON)
elif sys.platform == "darwin" and MAC_ICON.is_file():
    icon = str(MAC_ICON)

block_cipher = None

a = Analysis(
    [str(ROOT / "packaging" / "launch_audiototext.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "unittest",
        "pytest",
        "IPython",
        "matplotlib",
        "PySide6.QtWebEngine",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DRender",
        "PySide6.QtCharts",
        "PySide6.QtQuick",
        "PySide6.QtQml",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="AudioToText",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    icon=icon,
    target_arch=None,
)

if sys.platform == "darwin":
    app = BUNDLE(
        exe,
        name="AudioToText.app",
        icon=icon,
        bundle_identifier="com.audiototext.desktop",
        info_plist={
            "CFBundleName": "AudioToText",
            "CFBundleDisplayName": "AudioToText",
            "CFBundleShortVersionString": "1.2.1",
            "CFBundleVersion": "1.2.1",
            "NSMicrophoneUsageDescription": "AudioToText uses the microphone for dictation.",
            "NSScreenCaptureUsageDescription": "AudioToText captures system audio from the speakers. Video is not saved.",
            "LSMinimumSystemVersion": "13.0",
        },
    )
