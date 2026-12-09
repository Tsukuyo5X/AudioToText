#!/usr/bin/env bash
# Build the Linux equivalents of the Windows exe and msi:
#   AudioToText.AppImage  (one portable file, like the .exe)
#   AudioToText.deb       (Debian and Ubuntu installer, like the .msi)
#   AudioToText.rpm       (Fedora and RHEL installer, when rpmbuild is installed)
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
python -m PyInstaller packaging/audiototext.spec --noconfirm --clean

STAGE="$ROOT/release/linux"
APPDIR="$STAGE/AudioToText.AppDir"
rm -rf "$STAGE"
mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/applications" "$APPDIR/usr/share/icons/hicolor/256x256/apps"

cp "$ROOT/dist/AudioToText" "$APPDIR/usr/bin/AudioToText"
chmod +x "$APPDIR/usr/bin/AudioToText"
cp "$ROOT/packaging/linux/audiototext.desktop" "$APPDIR/audiototext.desktop"
cp "$ROOT/packaging/linux/audiototext.desktop" "$APPDIR/usr/share/applications/audiototext.desktop"

export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"
python - <<'PY'
from pathlib import Path
import shutil
try:
    from PySide6.QtGui import QImage, QPainter, QColor, QPen
    from PySide6.QtCore import Qt, QRectF
    from PySide6.QtWidgets import QApplication
    import sys
    QApplication(sys.argv)
    image = QImage(256, 256, QImage.Format.Format_ARGB32)
    image.fill(QColor("#161a23"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#7d8cff"), 10))
    painter.drawRoundedRect(QRectF(12, 12, 232, 232), 48, 48)
    painter.end()
    dest = Path("release/linux/AudioToText.AppDir/audiototext.png")
    image.save(str(dest), "PNG")
    shutil.copy(dest, "release/linux/AudioToText.AppDir/usr/share/icons/hicolor/256x256/apps/audiototext.png")
except Exception as exc:
    print("Icon was not drawn:", exc)
PY

cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/AudioToText" "$@"
EOF
chmod +x "$APPDIR/AppRun"

export APPIMAGE_EXTRACT_AND_RUN=1
if ! command -v appimagetool >/dev/null 2>&1; then
  mkdir -p "$ROOT/.cache"
  TOOL="$ROOT/.cache/appimagetool"
  if [[ ! -x "$TOOL" ]]; then
    curl -L "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage" -o "$TOOL"
    chmod +x "$TOOL"
  fi
  ARCH="$(uname -m)" appimagetool "$APPDIR" "$STAGE/AudioToText.AppImage" || "$TOOL" "$APPDIR" "$STAGE/AudioToText.AppImage"
else
  ARCH="$(uname -m)" appimagetool "$APPDIR" "$STAGE/AudioToText.AppImage"
fi
chmod +x "$STAGE/AudioToText.AppImage" || true

DEBROOT="$STAGE/deb"
mkdir -p "$DEBROOT/DEBIAN" "$DEBROOT/usr/bin" "$DEBROOT/usr/share/applications" "$DEBROOT/usr/share/icons/hicolor/256x256/apps"
cp "$ROOT/dist/AudioToText" "$DEBROOT/usr/bin/AudioToText"
chmod 755 "$DEBROOT/usr/bin/AudioToText"
cp "$ROOT/packaging/linux/audiototext.desktop" "$DEBROOT/usr/share/applications/audiototext.desktop"
if [[ -f "$APPDIR/usr/share/icons/hicolor/256x256/apps/audiototext.png" ]]; then
  cp "$APPDIR/usr/share/icons/hicolor/256x256/apps/audiototext.png" "$DEBROOT/usr/share/icons/hicolor/256x256/apps/audiototext.png"
fi
ARCH="$(dpkg --print-architecture 2>/dev/null || echo amd64)"
cat > "$DEBROOT/DEBIAN/control" <<EOF
Package: audiototext
Version: 1.0.0
Section: sound
Priority: optional
Architecture: ${ARCH}
Maintainer: AudioToText
Depends: libportaudio2, libpulse0
Description: Local multilingual speech to text
 Transcribe PC audio or a microphone on this computer. No account and no cloud.
EOF
dpkg-deb --build "$DEBROOT" "$STAGE/AudioToText.deb"

if command -v rpmbuild >/dev/null 2>&1; then
  RPMROOT="$STAGE/rpmbuild"
  mkdir -p "$RPMROOT"/{BUILD,RPMS,SOURCES,SPECS,SRPMS}
  cp "$ROOT/dist/AudioToText" "$RPMROOT/SOURCES/AudioToText"
  cp "$ROOT/packaging/linux/audiototext.desktop" "$RPMROOT/SOURCES/audiototext.desktop"
  chmod 755 "$RPMROOT/SOURCES/AudioToText"
  cat > "$RPMROOT/SPECS/audiototext.spec" <<'EOF'
Name: audiototext
Version: 1.0.0
Release: 1
Summary: Local multilingual speech to text
License: Other
BuildArch: x86_64

%global debug_package %{nil}
%global _build_id_links none

%description
Transcribe PC audio or a microphone on this computer.

%install
mkdir -p %{buildroot}/usr/bin %{buildroot}/usr/share/applications
cp -a %{_sourcedir}/AudioToText %{buildroot}/usr/bin/AudioToText
cp -a %{_sourcedir}/audiototext.desktop %{buildroot}/usr/share/applications/audiototext.desktop

%files
/usr/bin/AudioToText
/usr/share/applications/audiototext.desktop
EOF
  rpmbuild --define "_topdir $RPMROOT" -bb "$RPMROOT/SPECS/audiototext.spec"
  cp "$RPMROOT"/RPMS/*/*.rpm "$STAGE/AudioToText.rpm"
else
  echo "rpmbuild is not installed, so the .rpm was skipped. The AppImage and .deb were still built."
fi

echo "Wrote Linux packages in $STAGE"
