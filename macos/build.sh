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

# Only publish a fully assembled, verified app. Keep a single runnable copy.
.venv/bin/python - <<'PYTHON'
from pathlib import Path
from tempfile import TemporaryDirectory

built = Path("build/stage/拾页.app")
dest = Path("dist/拾页.app")
with TemporaryDirectory(dir="build") as tmp:
    previous = Path(tmp) / "previous"
    if dest.exists():
        if dest.is_symlink() or not (dest / "Contents/MacOS/Shiye").is_file():
            raise SystemExit("目标不是拾页构建产物，已停止替换")
        dest.rename(previous)
    try:
        built.rename(dest)
    except BaseException:
        if previous.exists():
            previous.rename(dest)
        raise
PYTHON
