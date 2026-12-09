#!/usr/bin/env bash
# Create a local virtual environment and install AudioToText.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
if ! "$PYTHON" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "Python 3.10 or newer is required." >&2
  exit 1
fi

"$PYTHON" -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

OS="$(uname -s)"
ARCH="$(uname -m)"
if [[ "$OS" == "Darwin" && "$ARCH" == "arm64" ]]; then
  python -m pip install -r requirements-macos.txt || echo "mlx-whisper did not install. Apple Silicon will use the CPU engine until it does."
  if ! command -v swiftc >/dev/null 2>&1; then
    echo "Install Xcode Command Line Tools for system-audio capture: xcode-select --install"
  fi
fi
if [[ "$OS" == "Linux" ]]; then
  echo "Linux system audio needs PipeWire or PulseAudio (pipewire-pulse) and libpulse."
fi

python -m app --check
echo
echo "Setup complete. Start the app with:  ./scripts/run.sh"
