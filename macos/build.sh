#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "$(uname -m)" == arm64 && "$(uname)" == Darwin ]]
export PYINSTALLER_CONFIG_DIR="$PWD/build/cache"
mkdir -p build/Shiye.iconset dist
if [[ "${1:-}" != --reuse-engine ]]; then ./macos/build-engine.sh; fi
swift=(swiftc -target arm64-apple-macosx13.0 -module-cache-path "$PWD/.venv/swift-cache")
"${swift[@]}" macos/main.swift -o build/Shiye
"${swift[@]}" macos/icon.swift -o build/icon
"${swift[@]}" scripts/ocr.swift -o build/content-ocr
build/icon build/Shiye.iconset
iconutil -c icns build/Shiye.iconset -o build/Shiye.icns
.venv/bin/python macos/assemble.py
app="build/stage/拾页.app"
# Local ad-hoc integrity seal only, without an Apple identity or notarization.
codesign --force --sign - --timestamp=none "$app"
codesign --verify --strict "$app"
plutil -lint "$app/Contents/Info.plist"
