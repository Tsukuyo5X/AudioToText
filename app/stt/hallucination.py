"""Drop the silence hallucinations Whisper emits when a segment is mostly noise."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter

_EXACT = {
    "thanks for watching",
    "thank you for watching",
    "thanks for watching.",
    "thank you for watching.",
    "thanks for listening",
    "thank you for listening",
    "please subscribe",
    "subscribe",
    "subtitles by",
    "subtitle by",
    "ご視聴ありがとうございました",
    "ご視聴ありがとう",
    "字幕",
    "좋아요",
    "구독",
}

_CONTAINS_SHORT = ("amara.org", "sous-titres", "translated by")


def _normalize(text: str) -> str:
    collapsed = re.sub(r"\s+", " ", text).strip().lower()
    return collapsed.strip(" .!?,;:。！？…~\"'“”«»-")


def acceptable_transcript(
    text: str,
    *,
    no_speech_prob: float | None = None,
    avg_logprob: float | None = None,
    compression_ratio: float | None = None,
) -> bool:
    raw = (text or "").replace("\x00", "").strip()
    if not raw:
        return False
    if not any(unicodedata.category(ch).startswith(("L", "N")) for ch in raw):
        return False
    if (
        no_speech_prob is not None
        and avg_logprob is not None
        and no_speech_prob >= 0.6
        and avg_logprob <= -1.0
    ):
        return False
    if compression_ratio is not None and compression_ratio >= 2.4:
        return False
    norm = _normalize(raw)
    if not norm or norm in _EXACT:
        return False
    if len(norm) < 80 and any(token in norm for token in _CONTAINS_SHORT):
        return False
    words = norm.split()
    if len(words) >= 6:
        top_count = Counter(words).most_common(1)[0][1]
        if top_count >= 6 and top_count / len(words) > 0.7:
            return False
    letters = [ch for ch in norm if unicodedata.category(ch).startswith("L")]
    if len(letters) >= 8 and len(set(letters)) == 1:
        return False
    return True
