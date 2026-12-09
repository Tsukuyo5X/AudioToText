"""Turn driver and permission failures into a sentence a person can act on."""

from __future__ import annotations


def hint_for_capture_error(message: str, mode: str, platform_name: str) -> str:
    text = (message or "").lower()
    permission = any(
        token in text
        for token in (
            "permission",
            "not authorized",
            "not allowed",
            "denied",
            "tcc",
            "declined",
            "-9988",
            "privacy",
            "screen recording",
            "screencapture",
        )
    )
    if platform_name == "darwin" and mode == "pc" and (
        permission or "swift" in text or "command line" in text or "xcode" in text
    ):
        if "xcode" in text or "swift" in text or "command line" in text:
            return (
                "System audio on macOS is captured with ScreenCaptureKit. "
                "Install Xcode Command Line Tools (xcode-select --install), then click Refresh."
            )
        return (
            "macOS needs Screen & System Audio Recording permission to hear the computer, "
            "even though this app records audio only. Open System Settings, go to "
            "Privacy & Security, then Screen & System Audio Recording (older releases call it "
            "Screen Recording), and enable AudioToText or the terminal that launched it. "
            "Start capture again after granting access."
        )
    if platform_name == "darwin" and mode == "mic" and permission:
        return (
            "Microphone access is off for this app. Open System Settings, go to "
            "Privacy & Security, then Microphone, and enable AudioToText or the terminal "
            "that launched it. Click Refresh, then Start."
        )
    if platform_name == "win32" and mode == "mic" and permission:
        return (
            "Windows blocked the microphone. Open Settings, go to Privacy & security, "
            "then Microphone, and allow desktop apps to use it."
        )
    if platform_name.startswith("linux") and mode == "pc":
        guidance = (
            "System audio on Linux is the monitor of your speakers. Install PipeWire with "
            "the Pulse compatibility service (pipewire-pulse) and the Pulse client library, "
            "then click Refresh. Debian and Ubuntu: sudo apt install pipewire-pulse "
            "wireplumber libpulse0 libportaudio2"
        )
        if not message:
            return guidance
        if any(token in text for token in ("monitor", "pulse", "pipewire", "soundcard", "libpulse", "connection refused")):
            return f"{message.strip()}\n\n{guidance}"
        return message.strip()
    if message:
        return message.strip()
    if mode == "pc":
        return "Could not open system audio. Click Refresh and pick another output."
    return "Could not open the microphone. Click Refresh and pick another input."


def empty_device_hint(mode: str, platform_name: str) -> str:
    if mode == "pc" and platform_name == "win32":
        return (
            "No playback loopback was found. Enable a speaker or headphone device in "
            "Windows sound settings, then click Refresh."
        )
    if mode == "pc" and platform_name == "darwin":
        return (
            "System audio needs ScreenCaptureKit from Xcode Command Line Tools and "
            "Screen & System Audio Recording permission."
        )
    if mode == "pc":
        return (
            "No speaker monitor was found. Start PipeWire or PulseAudio, play a sound, "
            "and click Refresh."
        )
    if platform_name == "darwin":
        return (
            "No microphone was found. Connect one, allow Microphone access, and click Refresh."
        )
    if platform_name == "win32":
        return (
            "No microphone was found. Connect one and allow microphone access for desktop apps."
        )
    return "No microphone was found. Check the input device and that your user can access audio."
