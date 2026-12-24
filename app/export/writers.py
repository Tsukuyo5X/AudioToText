"""Plain text, Markdown, and SubRip exports. Files are UTF-8."""

from __future__ import annotations

from app.stt.languages import badge_code
from app.types import Segment, format_clock, format_srt_time


def to_txt(segments: list[Segment]) -> str:
    lines = [_line(segment) for segment in segments if segment.text.strip()]
    return "\n".join(lines) + ("\n" if lines else "")


def to_markdown(segments: list[Segment]) -> str:
    body = ["# Transcript", ""]
    for segment in segments:
        text = segment.text.strip()
        if not text:
            continue
        meta = " · ".join(
            part
            for part in (
                format_clock(segment.start),
                _mode_label(segment.mode),
                badge_code(segment.language),
            )
            if part
        )
        body.append(f"## {meta}" if meta else "##")
        body.append("")
        body.append(text)
        body.append("")
    return "\n".join(body).rstrip() + "\n"


def to_srt(segments: list[Segment]) -> str:
    blocks = []
    index = 1
    for segment in segments:
        text = segment.text.strip()
        if not text:
            continue
        start = format_srt_time(segment.start)
        end = format_srt_time(max(segment.end, segment.start + 0.2))
        prefix = " ".join(
            part
            for part in (
                f"[{_mode_label(segment.mode)}]" if segment.mode else "",
                f"[{badge_code(segment.language)}]" if segment.language else "",
            )
            if part
        )
        line = f"{prefix} {text}".strip() if prefix else text
        blocks.append(f"{index}\n{start} --> {end}\n{line}\n")
        index += 1
    return "\n".join(blocks)


def copy_text(segments: list[Segment], *, timestamps: bool, modes: bool, languages: bool) -> str:
    lines = []
    for segment in segments:
        text = segment.text.strip()
        if not text:
            continue
        bits = []
        if timestamps:
            bits.append(f"[{format_clock(segment.start)}]")
        if modes:
            bits.append(f"[{_mode_label(segment.mode)}]")
        if languages and segment.language:
            bits.append(f"[{badge_code(segment.language)}]")
        bits.append(text)
        lines.append(" ".join(bits))
    return "\n".join(lines)


def _line(segment: Segment) -> str:
    bits = [f"[{format_clock(segment.start)}]"]
    if segment.mode:
        bits.append(f"[{_mode_label(segment.mode)}]")
    if segment.language:
        bits.append(f"[{badge_code(segment.language)}]")
    bits.append(segment.text.strip())
    return " ".join(bits)


def _mode_label(mode: str) -> str:
    if mode == "pc":
        return "PC"
    if mode == "mic":
        return "Mic"
    return "File" if mode == "file" else mode


def to_vtt(segments: list[Segment]) -> str:
    from html import escape

    blocks = ["WEBVTT"]
    for segment in segments:
        text = " ".join(segment.text.splitlines()).strip()
        if text:
            start = format_srt_time(segment.start).replace(",", ".")
            end = format_srt_time(max(segment.end, segment.start + 0.2)).replace(",", ".")
            blocks.append(f"{start} --> {end}\n{escape(text, quote=False)}")
    return "\n\n".join(blocks) + "\n\n"


def to_json(segments: list[Segment]) -> str:
    import json
    from dataclasses import asdict

    return json.dumps([asdict(s) for s in segments], ensure_ascii=False, indent=2) + "\n"
