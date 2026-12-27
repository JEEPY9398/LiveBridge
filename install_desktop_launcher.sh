#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
DESKTOP_FILE="$APP_DIR/livebridge.desktop"

mkdir -p "$APP_DIR"
cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=LiveBridge
GenericName=Real-Time Bilingual Speech Interpreter
Comment=Real-time bilingual speech-to-speech translator powered by Gemini 4 Live Translate
Exec="$PROJECT_DIR/run.sh"
Icon=$PROJECT_DIR/assets/icon.svg
Terminal=false
Categories=AudioVideo;Audio;Utility;
Keywords=translation;interpreter;live;speech;gemini;captions;subtitles;
StartupWMClass=livebridge
EOF

chmod +x "$PROJECT_DIR/run.sh" "$DESKTOP_FILE"
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APP_DIR" || true
fi
echo "Installed Ubuntu desktop launcher at: $DESKTOP_FILE"
