# AudioToText

[Download the latest release](https://github.com/Tsukuyo5X/AudioToText/releases/latest)

## Transcription workspace (1.2)

Choose PC audio or Microphone in the sidebar, then choose a device, language and model. **Balanced** is the default. **Fast** uses a single decoding candidate and can reuse Whisper's audio encoding for language detection. This can reduce accuracy on difficult recordings. The speed selector is available for faster-whisper. Other engines control their own speed.

Drag a recording into the workspace or click **Transcribe file**. With an existing transcript, use the upload icon beside the copy button. The sliders button beside search controls timestamps, source badges, language badges and automatic scrolling.

| Shortcut | Action |
| --- | --- |
| Ctrl+Enter | Start, pause or resume capture |
| Ctrl+Shift+Enter | Stop |
| Ctrl+O | Open a recording |
| Ctrl+F | Search the transcript |
| Ctrl+Shift+C | Copy the visible matches |

Use Command in place of Ctrl on macOS. In the language picker, type a name or code, move with the arrow keys and press Enter to select.

## Local recordings

Use **Transcribe file** (Ctrl+O or Command+O) to open a local recording without playing it through the speakers. Common formats include WAV, MP3, FLAC, M4A, MP4, MOV, MKV and WebM. The app reads the first audio track in chunks and detects speech locally. The status line shows the recording position. Stop keeps completed phrases.

File imports append to the existing timeline after confirmation. For standalone captions, save your previous work and clear it first. Timestamps follow decoded audio, so a video with a delayed soundtrack may need a subtitle offset. Choose **Export → WebVTT** for captions without badges, or **JSON** for an array of phrases with start and end in seconds, text, language and mode. A search filter limits exports to matching phrases.

## Overview

AudioToText turns computer audio or microphone speech into text on your own machine. It runs on Windows, macOS, and Linux. Transcription stays local: there is no account, no API key, and no cloud speech service.

The window has two capture modes:

- **PC Audio** listens to what is playing through the speakers or headphones (a video, a meeting, a stream).
- **Microphone** listens to the input you choose.

Speech is split at pauses with Silero VAD, then transcribed with multilingual Whisper. Language can be detected again on every phrase, so a conversation can change language without being locked to the first few seconds.

## What you need

- Python 3.10 or newer (3.12 is a good choice)
- A speaker or headphone for PC Audio, or a microphone for dictation
- Disk space for the model you choose (about 75 MB for Tiny, about 1.6 GB for Large v3 Turbo)
- An NVIDIA GPU is used automatically when CUDA is available. Apple Silicon uses Metal when `mlx-whisper` is installed, and otherwise the CPU. Other machines use the CPU.

The first model download needs a network connection. After that, transcription works offline.

## Install and run

### Windows

Install Python from [python.org](https://www.python.org/downloads/) and enable **Add python.exe to PATH**. The Microsoft Store Python alias is not a real interpreter.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
.\scripts\run.ps1
```

PC Audio uses the Windows WASAPI loopback. No virtual cable is required. If Windows blocks the microphone, open **Settings → Privacy & security → Microphone** and allow desktop apps.

### macOS

macOS 13 or newer is required for system audio.

```bash
chmod +x scripts/setup.sh scripts/run.sh
./scripts/setup.sh
./scripts/run.sh
```

System audio is captured with ScreenCaptureKit. The setup script compiles a small Swift helper, which needs Xcode Command Line Tools:

```bash
xcode-select --install
```

The first time you start PC Audio, macOS asks for **Screen & System Audio Recording** (older systems call this **Screen Recording**). The app records audio only. Microphone mode asks for **Microphone** access instead. Enable AudioToText, or the terminal you launched it from, under **System Settings → Privacy & Security**, then start capture again.

On Apple Silicon, setup also installs `mlx-whisper` so the model can run on the GPU. Intel Macs use the CPU.

### Linux

```bash
chmod +x scripts/setup.sh scripts/run.sh
./scripts/setup.sh
./scripts/run.sh
```

PC Audio records the monitor source of the default speakers through PipeWire or PulseAudio. No virtual cable is required. On Debian and Ubuntu:

```bash
sudo apt install python3 python3-venv libportaudio2 libpulse0 pipewire-pulse wireplumber
systemctl --user enable --now pipewire pipewire-pulse wireplumber
```

Then click **Refresh** in the app. Microphones are the normal input devices.

## Installers

Speech models are not inside these packages. The app downloads the one you choose on first use.

| System | Application | Installer |
| --- | --- | --- |
| Windows | `release/windows/AudioToText.exe` | `release/windows/AudioToText.msi` |
| macOS | `release/macos/AudioToText.app` and `AudioToText.dmg` | `release/macos/AudioToText.pkg` |
| Linux | `release/linux/AudioToText.AppImage` | `AudioToText.deb` and, when `rpmbuild` is installed, `AudioToText.rpm` |

Windows, from this folder:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\package.ps1
```

The MSI installs for the current user under Program Files and adds Start menu and desktop shortcuts. Double-click the `.exe` if you want a portable copy instead.

macOS, on a Mac:

```bash
chmod +x packaging/macos/build_packages.sh
./packaging/macos/build_packages.sh
```

Open the disk image and drag AudioToText to Applications, or install the `.pkg`. The first PC Audio capture still asks for Screen & System Audio Recording permission.

Linux, on Linux:

```bash
chmod +x packaging/linux/build_packages.sh
./packaging/linux/build_packages.sh
```

Run the AppImage directly, or install the Debian package with `sudo apt install ./release/linux/AudioToText.deb`. These native packages have to be built on macOS and Linux. A Windows machine can produce the `.exe` and `.msi` only.

## Using the app

1. Choose **PC Audio** or **Microphone**.
2. Pick a device. **Refresh** reloads the list.
3. Leave the language on **Auto-detect**, or search and lock one language. Auto-detect runs again for each spoken phrase. Pin languages you use often; recent choices stay near the top.
4. Open **Models** and download a model if you have not already. **Large v3 Turbo** is the recommended multilingual model. **Large v3** is the most accurate. Tiny, Base, Small, and Medium are lighter multilingual options. English-only weights are not used.
5. Press **Start capture**. Pause holds the transcript. Stop ends listening and keeps the text.
6. **Copy all**, **Clear**, or **Export** as UTF-8 text, Markdown, SubRip, WebVTT or JSON.

The transcript shows finalized lines in the main feed and the phrase still being recognized underneath. You can show or hide timestamps, `[PC]` / `[Mic]` labels, and language badges such as `[EN]` or `[JA]`. Right-to-left text is laid out right to left. Filter the feed, and turn auto-scroll off when you want to read back.

A level meter shows that audio is arriving. Silence is not sent to the recognizer, which avoids the captions Whisper invents when nobody is speaking.

## Models and hardware

| Model | Role | Download |
| --- | --- | --- |
| Tiny | Fastest check that everything works | ~75 MB |
| Base | Light notes on a CPU | ~145 MB |
| Small | Balance of speed and accuracy | ~480 MB |
| Medium | Higher accuracy | ~1.5 GB |
| Large v3 Turbo | Recommended default | ~1.6 GB |
| Large v3 | Highest accuracy | ~3.1 GB |

Weights are stored only on this computer:

- Windows: `%LOCALAPPDATA%\AudioToText`
- macOS: `~/Library/Application Support/AudioToText`
- Linux: `$XDG_DATA_HOME/audiototext` or `~/.local/share/audiototext`

The model manager shows how much space they use and can delete them. Switching model applies the next time you press Start.

NVIDIA cards use CUDA when the normal CTranslate2 package is installed. AMD Radeon RX 6000 and RX 7000 cards on Windows, including the RX 7900 XT, use the same speech models through AMD ROCm. DirectML does not accelerate this engine. Run this once in the project folder, then start the app again:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\enable-amd.ps1
```

The window should then show **AMD ROCm** instead of **CPU**. Older Radeon cards that ROCm does not support stay on the CPU. On Linux, install the ROCm CTranslate2 wheel from the [CTranslate2 releases](https://github.com/OpenNMT/CTranslate2/releases) and the app will use it the same way. Apple Silicon prefers Metal through MLX. If a GPU runtime cannot start, transcription stays on the CPU.

## Optional: more than Whisper's languages

Whisper covers about 100 languages, including Cantonese, Mandarin, Japanese, Korean, Spanish, French, German, Arabic, Hindi, Portuguese, and Russian. Meta's MMS model covers 1,100+ languages. It is optional because it needs PyTorch:

```bash
pip install -r requirements-mms.txt
```

Then, in **Models**, download **MMS-1B** and press **Use**. Pick a language first. MMS cannot auto-detect. The card in Models explains the extra disk and memory use.

## Check the install

```bash
python -m app --check
```

This confirms the Python packages, lists capture devices, and prints which engine will run. It does not download a speech model.

Tests that do not need audio hardware:

```bash
python -m unittest discover -s tests
```

## Project layout

```
app/            window, capture, VAD, and transcription
native/macos/   ScreenCaptureKit helper compiled on first macOS system-audio use
scripts/        setup and run for Windows, macOS, and Linux
tests/          unit tests for languages, segmentation, export, and resampling
```

Capture backends:

| System | PC Audio | Microphone |
| --- | --- | --- |
| Windows | WASAPI loopback | WASAPI input |
| macOS | ScreenCaptureKit | Core Audio input |
| Linux | PipeWire / PulseAudio monitor | PortAudio input |

## If something goes wrong

The window shows a banner instead of closing. Details are also written to `audiototext.log` in the data folder above.

- **No PC Audio devices on Windows:** enable a playback device in the Sound control panel, then Refresh.
- **No PC Audio devices on Linux:** install and start `pipewire-pulse`, then Refresh. `pactl list short sources` should show a `*.monitor` source.
- **macOS captures silence or will not start:** grant Screen & System Audio Recording, quit the app fully, and open it again. Permission is attached to the terminal when you launch from one.
- **The transcript is late on a CPU:** download a smaller model, or Large v3 Turbo instead of Large v3.
- **A phrase was skipped:** the recognizer rejected a low-confidence or silence-like result. The next phrase continues.

## License

AudioToText is licensed under the same terms as Ember. See [LICENSE](LICENSE). You may install and run it for personal, non-commercial use. Redistribution and modification need written permission from the copyright holder.

Whisper weights are subject to the [MIT license used by OpenAI Whisper](https://github.com/openai/whisper/blob/main/LICENSE). Silero VAD and MMS have their own upstream licenses. Those files are downloaded only when you ask for them.
