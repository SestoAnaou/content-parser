#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
(cd dist && shasum -a 256 -c SHA256SUMS.txt)
mount="$(mktemp -d "$PWD/build/mount.XXXXXX")"
hdiutil attach -readonly -nobrowse -mountpoint "$mount" "dist/$(awk '{print $2}' dist/SHA256SUMS.txt)"
trap 'hdiutil detach "$mount"' EXIT
app="$mount/拾页.app"
test "$(readlink "$mount/Applications")" = /Applications
codesign --verify --strict "$app"
"$app/Contents/MacOS/Shiye" --smoke-test
.venv/bin/python macos/check.py "$app" "$@"
.venv/bin/python desktop/check_ocr.py "$app/Contents/Resources/content-ocr"
