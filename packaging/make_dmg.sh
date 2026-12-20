#!/usr/bin/env bash
# Package dist/Daylook.app into a drag-to-install dist/Daylook.dmg.
#
# Run after packaging/build.sh:
#   packaging/make_dmg.sh
#
# The image contains the signed app and an Applications shortcut.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

APP="dist/Daylook.app"
DMG="${1:-dist/Daylook.dmg}"
VOL="Daylook"

[[ -d "$APP" ]] || { echo "!! $APP not found — run packaging/build.sh first" >&2; exit 1; }

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
echo "==> Staging bundle for the dmg"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"

echo "==> Building $DMG"
IMAGE_DIR="$(mktemp -d "$(dirname "$DMG")/.daylook-image.XXXXXX")"
trap 'rm -rf "$STAGE" "$IMAGE_DIR"' EXIT
hdiutil create -volname "$VOL" -srcfolder "$STAGE" -format UDZO "$IMAGE_DIR/Daylook.dmg" >/dev/null
hdiutil verify "$IMAGE_DIR/Daylook.dmg" >/dev/null
mv -f "$IMAGE_DIR/Daylook.dmg" "$DMG"
echo "==> Done: $DMG"
du -sh "$DMG" | awk '{print "    dmg size: " $1}'
