"""Download, measure, and delete local Whisper and MMS weights."""

from __future__ import annotations

import logging
import os
import shutil
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from app.paths import models_root

log = logging.getLogger(__name__)

DEFAULT_MODEL_ID = "large-v3-turbo"


class DownloadCancelled(Exception):
    pass


@dataclass(frozen=True)
class ModelSpec:
    id: str
    label: str
    summary: str
    size_label: str
    approx_bytes: int
    ct2_repos: tuple[str, ...]
    mlx_repos: tuple[str, ...]
    recommended: bool = False


WHISPER_MODELS: tuple[ModelSpec, ...] = (
    ModelSpec(
        id="tiny",
        label="Tiny",
        summary="Fastest multilingual model. Useful as a quick test.",
        size_label="~75 MB",
        approx_bytes=77_000_000,
        ct2_repos=("Systran/faster-whisper-tiny",),
        mlx_repos=("mlx-community/whisper-tiny", "mlx-community/whisper-tiny-mlx"),
    ),
    ModelSpec(
        id="base",
        label="Base",
        summary="Light multilingual model for notes and slower computers.",
        size_label="~145 MB",
        approx_bytes=148_000_000,
        ct2_repos=("Systran/faster-whisper-base",),
        mlx_repos=("mlx-community/whisper-base", "mlx-community/whisper-base-mlx"),
    ),
    ModelSpec(
        id="small",
        label="Small",
        summary="A strong balance of speed, accuracy, and download size.",
        size_label="~480 MB",
        approx_bytes=488_000_000,
        ct2_repos=("Systran/faster-whisper-small",),
        mlx_repos=("mlx-community/whisper-small-mlx", "mlx-community/whisper-small"),
    ),
    ModelSpec(
        id="medium",
        label="Medium",
        summary="High accuracy when you can spare the time and the disk space.",
        size_label="~1.5 GB",
        approx_bytes=1_570_000_000,
        ct2_repos=("Systran/faster-whisper-medium",),
        mlx_repos=("mlx-community/whisper-medium-mlx", "mlx-community/whisper-medium"),
    ),
    ModelSpec(
        id="large-v3-turbo",
        label="Large v3 Turbo",
        summary="Recommended. Near large-v3 accuracy, and much faster.",
        size_label="~1.6 GB",
        approx_bytes=1_690_000_000,
        ct2_repos=("mobiuslabsgmbh/faster-whisper-large-v3-turbo",),
        mlx_repos=("mlx-community/whisper-large-v3-turbo",),
        recommended=True,
    ),
    ModelSpec(
        id="large-v3",
        label="Large v3",
        summary="Maximum accuracy for difficult audio, accents, and noise.",
        size_label="~3.1 GB",
        approx_bytes=3_220_000_000,
        ct2_repos=("Systran/faster-whisper-large-v3",),
        mlx_repos=("mlx-community/whisper-large-v3-mlx", "mlx-community/whisper-large-v3"),
    ),
)

MMS_ID = "mms-1b-all"
MMS_REPO = "facebook/mms-1b-all"
BY_ID = {spec.id: spec for spec in WHISPER_MODELS}

CT2_FILES = (
    "config.json",
    "model.bin",
    "tokenizer.json",
    "vocabulary.json",
    "preprocessor_config.json",
)


def get_model(model_id: str) -> ModelSpec:
    try:
        return BY_ID[model_id]
    except KeyError as exc:
        known = ", ".join(BY_ID)
        raise KeyError(f"Unknown speech model '{model_id}'. Choose one of: {known}") from exc


def weights_dir(model_id: str, kind: str) -> Path:
    path = models_root() / kind / model_id
    return path


def directory_size(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for item in path.rglob("*"):
        if item.is_file():
            try:
                total += item.stat().st_size
            except OSError:
                continue
    return total


def storage_bytes() -> int:
    return directory_size(models_root())


def is_installed(model_id: str, kind: str) -> bool:
    path = weights_dir(model_id, kind)
    if kind == "mlx":
        has_weights = any(path.rglob("weights.npz")) or any(path.rglob("*.safetensors")) or any(path.rglob("*.npz"))
        return (path / "config.json").is_file() and has_weights
    if kind == "mms":
        return (path / "config.json").is_file() and (
            any(path.glob("*.bin")) or any(path.glob("*.safetensors"))
        )
    return (path / "model.bin").is_file() and (path / "config.json").is_file()


def delete_model(model_id: str, kind: str) -> None:
    path = weights_dir(model_id, kind)
    if path.exists():
        shutil.rmtree(path)


def format_bytes(num: int) -> str:
    value = float(max(0, num))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def download_model(
    model_id: str,
    kind: str,
    progress,
    cancel_event: threading.Event,
) -> None:
    if kind == "mms":
        repos = (MMS_REPO,)
        spec_id = MMS_ID
    else:
        spec = get_model(model_id)
        repos = spec.mlx_repos if kind == "mlx" else spec.ct2_repos
        spec_id = spec.id
    repo = _resolve_repo(repos)
    dest = weights_dir(spec_id if kind != "mms" else MMS_ID, kind)
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    try:
        files = _list_files(repo)
        if not files and kind == "ct2":
            files = [(name, 0) for name in CT2_FILES]
        if not files:
            raise RuntimeError(f"The model repository {repo} did not list any files.")
        total = sum(size for _name, size in files) or 1
        completed = 0

        def report(done: int, _file_total: int) -> None:
            progress(min(completed + done, total), total)

        optional = {"vocabulary.json", "preprocessor_config.json", "tokenizer.json"}
        for name, size in files:
            if cancel_event.is_set():
                raise DownloadCancelled()
            try:
                _download_one(repo, name, dest, report, cancel_event)
            except DownloadCancelled:
                raise
            except Exception:
                if name in optional or name.endswith(".md"):
                    log.info("Skipping optional file %s", name)
                else:
                    raise
            completed += size
            progress(min(completed, total), total)
        if kind == "ct2" and not is_installed(model_id, kind):
            raise RuntimeError("The download finished without a usable model.bin.")
        if kind == "mlx" and not is_installed(model_id, kind):
            raise RuntimeError("The download finished without MLX weights.")
        if kind == "mms" and not is_installed(MMS_ID, kind):
            raise RuntimeError("The download finished without MMS weights.")
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)
        raise


def _resolve_repo(repos: tuple[str, ...]) -> str:
    from huggingface_hub import HfApi

    api = HfApi()
    last: Exception | None = None
    for repo in repos:
        try:
            api.model_info(repo)
            return repo
        except Exception as exc:
            last = exc
            log.info("Model repo %s is not available: %s", repo, exc)
    raise RuntimeError(
        "Could not reach a model repository. Check the connection and try the download again."
    ) from last


def _list_files(repo: str) -> list[tuple[str, int]]:
    from huggingface_hub import HfApi

    info = HfApi().model_info(repo, files_metadata=True)
    files: list[tuple[str, int]] = []
    for sibling in info.siblings or []:
        name = sibling.rfilename
        if not name or name.startswith(".") or name.endswith(".md") or name.endswith(".gitattributes"):
            continue
        files.append((name, _sibling_size(sibling)))
    return files


def _sibling_size(sibling) -> int:
    size = getattr(sibling, "size", None)
    if size:
        return int(size)
    lfs = getattr(sibling, "lfs", None)
    if isinstance(lfs, dict):
        return int(lfs.get("size") or 0)
    if lfs is not None:
        return int(getattr(lfs, "size", 0) or 0)
    return 0


def _download_one(repo: str, filename: str, dest: Path, on_chunk, cancel_event: threading.Event) -> None:
    last: Exception | None = None
    for attempt in range(3):
        if cancel_event.is_set():
            raise DownloadCancelled()
        try:
            _stream_file(repo, filename, dest, on_chunk, cancel_event)
            return
        except DownloadCancelled:
            raise
        except Exception as exc:
            last = exc
            log.warning("Download attempt %s failed for %s: %s", attempt + 1, filename, exc)
            time.sleep(1.2 * (attempt + 1))
    try:
        from huggingface_hub import hf_hub_download

        hf_hub_download(repo_id=repo, filename=filename, local_dir=str(dest))
        return
    except Exception as exc:
        raise RuntimeError(f"Could not download {filename} from {repo}. {exc}") from last


def _stream_file(repo: str, filename: str, dest: Path, on_chunk, cancel_event: threading.Event) -> None:
    import requests
    from huggingface_hub import get_hf_file_metadata, hf_hub_url

    url = hf_hub_url(repo_id=repo, filename=filename)
    meta = get_hf_file_metadata(url)
    target = dest / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".part")
    with requests.get(meta.location, stream=True, timeout=(20, 180), allow_redirects=True) as response:
        response.raise_for_status()
        expected = int(response.headers.get("Content-Length") or meta.size or 0)
        written = 0
        with tmp.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 256):
                if cancel_event.is_set():
                    tmp.unlink(missing_ok=True)
                    raise DownloadCancelled()
                if not chunk:
                    continue
                handle.write(chunk)
                written += len(chunk)
                on_chunk(written, expected)
    os.replace(tmp, target)
