#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
app="build/stage/拾页.app"
version=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$app/Contents/Info.plist")
name="Shiye-${version}-macOS-arm64.dmg"
codesign --verify --strict "$app"
stage="$(mktemp -d "$PWD/build/dmg.XXXXXX")"
ditto "$app" "$stage/拾页.app"
ln -s /Applications "$stage/Applications"
hdiutil create -ov -fs HFS+ -format UDZO -volname "拾页 $version" -srcfolder "$stage" "dist/$name"
hdiutil verify "dist/$name"
(cd dist && shasum -a 256 "$name" > SHA256SUMS.txt)
