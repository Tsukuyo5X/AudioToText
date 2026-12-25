"""Pick NVIDIA CUDA, AMD ROCm, Apple Metal, or CPU."""

from __future__ import annotations

import os
import platform
import sys
from pathlib import Path

from app.paths import is_frozen


class ComputeInfo:
    def __init__(
        self,
        kind: str,
        device: str,
        compute_type: str,
        label: str,
        engine: str,
        weight_kind: str,
    ) -> None:
        self.kind = kind
        self.device = device
        self.compute_type = compute_type
        self.label = label
        self.engine = engine
        self.weight_kind = weight_kind


def detect_compute() -> ComputeInfo:
    rocm_ready = _enable_rocm_runtime()
    names = _gpu_names()
    amd = next((name for name in names if _is_amd(name)), "")
    nvidia = next((name for name in names if _is_nvidia(name)), "")
    count = _cuda_count()
    if count > 0 and rocm_ready and amd:
        return ComputeInfo(
            kind="rocm",
            device="cuda",
            compute_type="float16",
            label=f"AMD ROCm · {_short_amd(amd)}",
            engine="faster-whisper",
            weight_kind="ct2",
        )
    if count > 0 and nvidia:
        return ComputeInfo(
            kind="cuda",
            device="cuda",
            compute_type="float16",
            label="NVIDIA CUDA",
            engine="faster-whisper",
            weight_kind="ct2",
        )
    if count > 0:
        return ComputeInfo(
            kind="cuda",
            device="cuda",
            compute_type="float16",
            label="GPU",
            engine="faster-whisper",
            weight_kind="ct2",
        )
    apple = sys.platform == "darwin" and platform.machine().lower() in {"arm64", "aarch64"}
    if apple and _metal_available():
        return ComputeInfo(
            kind="metal",
            device="metal",
            compute_type="float16",
            label="Apple Metal",
            engine="mlx-whisper",
            weight_kind="mlx",
        )
    if apple:
        return ComputeInfo(
            kind="cpu",
            device="cpu",
            compute_type="int8",
            label="Apple Silicon",
            engine="faster-whisper",
            weight_kind="ct2",
        )
    if amd:
        return ComputeInfo(
            kind="cpu",
            device="cpu",
            compute_type="int8",
            label=f"CPU · {_short_amd(amd)} needs ROCm",
            engine="faster-whisper",
            weight_kind="ct2",
        )
    return ComputeInfo(
        kind="cpu",
        device="cpu",
        compute_type="int8",
        label="CPU",
        engine="faster-whisper",
        weight_kind="ct2",
    )


_dll_handles = {}


def _enable_rocm_runtime() -> bool:
    """Make hipBLAS visible before CTranslate2 loads. Returns True when a ROCm bin folder exists."""
    found = False
    for folder in _rocm_bin_dirs():
        if not folder.is_dir():
            continue
        found = True
        if sys.platform == "win32":
            try:
                if folder not in _dll_handles:
                    _dll_handles[folder] = os.add_dll_directory(str(folder))
                if is_frozen() and (folder / "rocblas/library").is_dir():
                    os.environ["ROCBLAS_TENSILE_LIBPATH"] = str(folder / "rocblas/library")
                    os.environ["HIPBLASLT_TENSILE_LIBPATH"] = str(folder / "hipblaslt/library")
                    return True
            except (AttributeError, OSError):
                os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")
        else:
            os.environ["LD_LIBRARY_PATH"] = str(folder) + os.pathsep + os.environ.get("LD_LIBRARY_PATH", "")
    return found


def _rocm_bin_dirs() -> list[Path]:
    folders: list[Path] = []
    if is_frozen():
        folders.append(Path(getattr(sys, "_MEIPASS", "")) / "_rocm_sdk_libraries_custom" / "bin")
    rocm_path = os.environ.get("ROCM_PATH", "").strip()
    if rocm_path:
        folders.append(Path(rocm_path) / "bin")
    try:
        import _rocm_sdk_libraries_custom

        root = Path(next(iter(_rocm_sdk_libraries_custom.__path__)))
        folders.append(root / "bin")
    except Exception:
        pass
    try:
        from rocm_sdk._devel import get_devel_root

        folders.append(Path(str(get_devel_root())) / "bin")
    except Exception:
        pass
    unique: list[Path] = []
    seen: set[str] = set()
    for folder in folders:
        key = str(folder).casefold()
        if key in seen:
            continue
        seen.add(key)
        unique.append(folder)
    return unique


def _cuda_count() -> int:
    try:
        import ctranslate2
    except Exception:
        return 0
    try:
        return int(ctranslate2.get_cuda_device_count())
    except Exception:
        return 0


def _gpu_names() -> list[str]:
    if sys.platform == "win32":
        return _windows_gpu_names()
    if sys.platform.startswith("linux"):
        return _linux_gpu_names()
    return []


def _windows_gpu_names() -> list[str]:
    import winreg

    path = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    names: list[str] = []
    try:
        adapter = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path)
    except OSError:
        return names
    with adapter:
        for index in range(64):
            try:
                subname = winreg.EnumKey(adapter, index)
            except OSError:
                break
            if not subname.isdigit():
                continue
            try:
                device = winreg.OpenKey(adapter, subname)
            except OSError:
                continue
            with device:
                try:
                    description, _kind = winreg.QueryValueEx(device, "DriverDesc")
                except OSError:
                    continue
            text = str(description).strip()
            if text and "microsoft" not in text.casefold():
                names.append(text)
    return names


def _linux_gpu_names() -> list[str]:
    try:
        import subprocess

        output = subprocess.check_output(["lspci", "-mm"], text=True, timeout=5, stderr=subprocess.DEVNULL)
    except Exception:
        return []
    names = []
    for line in output.splitlines():
        lowered = line.casefold()
        if "vga" in lowered or "3d" in lowered or "display" in lowered:
            names.append(line)
    return names


def _is_amd(name: str) -> bool:
    lowered = name.casefold()
    return "radeon" in lowered or "amd" in lowered


def _is_nvidia(name: str) -> bool:
    lowered = name.casefold()
    return "nvidia" in lowered or "geforce" in lowered or "quadro" in lowered


def _short_amd(name: str) -> str:
    text = name.strip()
    for prefix in ("AMD Radeon ", "Radeon ", "AMD "):
        if text.lower().startswith(prefix.lower()):
            text = text[len(prefix) :].strip()
            break
    return text or "Radeon"


def _metal_available() -> bool:
    try:
        import mlx.core as mx
    except Exception:
        return False
    try:
        return bool(mx.metal.is_available())
    except Exception:
        return False
