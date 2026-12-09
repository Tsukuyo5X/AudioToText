#!/usr/bin/env bash
# Build the macOS equivalents of the Windows exe and msi:
#   AudioToText.app  (the application, like the .exe)
#   AudioToText.dmg  (drag-to-Applications disk image)
#   AudioToText.pkg  (installer, like the .msi)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
  "$PYTHON" -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller
if [[ "$(uname -m)" == "arm64" ]]; then
  python -m pip install -r requirements-macos.txt || echo "mlx-whisper was not installed. The app will use the CPU engine."
fi

python -m PyInstaller packaging/audiototext.spec --noconfirm --clean

STAGE="$ROOT/release/macos"
rm -rf "$STAGE"
mkdir -p "$STAGE/payload/Applications" "$STAGE/dmg"
cp -R "$ROOT/dist/AudioToText.app" "$STAGE/AudioToText.app"
cp -R "$ROOT/dist/AudioToText.app" "$STAGE/payload/Applications/AudioToText.app"
cp -R "$ROOT/dist/AudioToText.app" "$STAGE/dmg/AudioToText.app"
ln -s /Applications "$STAGE/dmg/Applications"

pkgbuild \
  --root "$STAGE/payload" \
  --identifier com.audiototext.desktop \
  --version 1.0.0 \
  --install-location / \
  "$STAGE/AudioToText.pkg"

hdiutil create \
  -volname AudioToText \
  -srcfolder "$STAGE/dmg" \
  -ov \
  -format UDZO \
  "$STAGE/AudioToText.dmg"

echo "Wrote:"
echo "  $STAGE/AudioToText.app"
echo "  $STAGE/AudioToText.dmg"
echo "  $STAGE/AudioToText.pkg"
