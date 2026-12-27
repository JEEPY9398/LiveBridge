#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-1.0.0}"
ARCH="${2:-amd64}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
DIST_DIR="$ROOT/dist/LiveBridge"
PKG_ROOT="$ROOT/dist/deb/livebridge_${VERSION}_${ARCH}"

if [ ! -d "$DIST_DIR" ]; then
    echo "Error: $DIST_DIR not found. Run PyInstaller first." >&2
    exit 1
fi

rm -rf "$PKG_ROOT"
mkdir -p "$PKG_ROOT/DEBIAN" \
         "$PKG_ROOT/opt/livebridge" \
         "$PKG_ROOT/usr/bin" \
         "$PKG_ROOT/usr/share/applications" \
         "$PKG_ROOT/usr/share/icons/hicolor/scalable/apps"

cp -a "$DIST_DIR/." "$PKG_ROOT/opt/livebridge/"
cp "$ROOT/assets/icon.svg" "$PKG_ROOT/usr/share/icons/hicolor/scalable/apps/livebridge.svg"

cat > "$PKG_ROOT/usr/bin/livebridge" <<'EOF'
#!/usr/bin/env bash
exec /opt/livebridge/LiveBridge "$@"
EOF
chmod +x "$PKG_ROOT/usr/bin/livebridge"

cat > "$PKG_ROOT/usr/share/applications/livebridge.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=LiveBridge
GenericName=Real-Time Bilingual Speech Interpreter
Comment=Real-time bilingual speech-to-speech translator powered by Gemini 4 Live Translate
Exec=/usr/bin/livebridge
Icon=livebridge
Terminal=false
Categories=AudioVideo;Audio;Utility;
StartupWMClass=livebridge
EOF

cat > "$PKG_ROOT/DEBIAN/control" <<EOF
Package: livebridge
Version: ${VERSION}
Section: sound
Priority: optional
Architecture: ${ARCH}
Maintainer: LiveBridge Contributors
Description: Real-time bilingual speech-to-speech interpreter powered by Gemini 4 Live Translate
 Cross-platform desktop application for simultaneous voice-to-voice translation,
 event profiles, structured glossaries, live captions, and SRT/VTT subtitle export.
EOF

OUT_DEB="$ROOT/dist/livebridge_${VERSION}_${ARCH}.deb"
dpkg-deb --build "$PKG_ROOT" "$OUT_DEB"
echo "Built Debian package: $OUT_DEB"
