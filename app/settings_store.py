"""Small JSON settings file. Nothing here is sent anywhere."""

from __future__ import annotations

import json
from typing import Any

from app.paths import settings_path

DEFAULTS: dict[str, Any] = {
    "theme": "dark",
    "mode": "pc",
    "language": "auto",
    "model_id": "large-v3-turbo",
    "backend": "whisper",
    "device_pc": "",
    "device_mic": "",
    "pinned_languages": [],
    "recent_languages": [],
    "show_timestamps": True,
    "show_mode": True,
    "show_language": True,
    "autoscroll": True,
    "fast": False,
    "geometry": None,
}


def load_settings() -> dict[str, Any]:
    path = settings_path()
    data = dict(DEFAULTS)
    if path.is_file():
        try:
            stored = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            stored = {}
        if isinstance(stored, dict):
            data.update(stored)
    data["pinned_languages"] = _str_list(data.get("pinned_languages"))
    data["recent_languages"] = _str_list(data.get("recent_languages"))[:6]
    if data.get("theme") not in {"dark", "light"}:
        data["theme"] = "dark"
    if data.get("mode") not in {"pc", "mic"}:
        data["mode"] = "pc"
    if data.get("backend") not in {"whisper", "mms"}:
        data["backend"] = "whisper"
    if not isinstance(data.get("language"), str) or not data["language"]:
        data["language"] = "auto"
    return data


def save_settings(data: dict[str, Any]) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item]
