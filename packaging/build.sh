#!/usr/bin/env bash
# Build Daylook.app with PyInstaller in a dedicated Python 3.13 env.
#
# The build keeps its Python and packaging dependencies separate from the dev environment.
#
#   packaging/build.sh            # full build + smoke test
#   packaging/build.sh --install  # build, verify, and update /Applications/Daylook.app
#   DAYLOOK_LIVE_UI=1 packaging/build.sh  # browser refresh picks up local journal UI edits
#
# Output: dist/Daylook.app
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"
export PYINSTALLER_CONFIG_DIR="$REPO_ROOT/build/pyinstaller-cache"

DEST_DIR="$REPO_ROOT/dist"
if [[ "${1:-}" == "--install" && $# -le 2 ]]; then
    DEST_DIR="${2:-/Applications}"
    if [[ "${DAYLOOK_SKIP_SMOKE:-0}" == "1" ]]; then
        echo "Installation requires the startup smoke test." >&2
        exit 1
    fi
elif [[ $# -ne 0 ]]; then
    echo "Usage: $0 [--install [directory]]" >&2
    exit 2
fi

BUILD_VENV="packaging/.build-venv"
PY_VERSION="3.13.7"

echo "==> Ensuring build venv ($PY_VERSION) at $BUILD_VENV"
# Reuse an existing venv (fast repeat builds); create it only if missing.
if [[ ! -d "$BUILD_VENV" ]]; then
    uv venv --python "$PY_VERSION" "$BUILD_VENV"
fi
PY="$BUILD_VENV/bin/python"

echo "==> Compiling offline Apple Vision helper"
mkdir -p daylook/bin
xcrun swiftc -O -module-cache-path "${TMPDIR:-/tmp}/daylook-swift-cache" \
    packaging/ocr.swift -o daylook/bin/daylook-ocr

# Existing build environments can build completely offline. First builds need these
# dependencies; no Google SDK, account, or cloud credential is required.
if [[ "${DAYLOOK_OFFLINE_BUILD:-0}" != "1" ]]; then
    uv pip install --python "$PY" "pyinstaller>=6.6" ".[capture]"
fi

mkdir -p build "$DEST_DIR"
BUILD_STAGE="$(mktemp -d "$REPO_ROOT/build/daylook.XXXXXXXX")"
INSTALL_STAGE=""
trap 'rm -rf "$BUILD_STAGE"; if [[ -n "$INSTALL_STAGE" ]]; then rm -rf "$INSTALL_STAGE"; fi' EXIT
echo "==> Running PyInstaller"
"$BUILD_VENV/bin/pyinstaller" packaging/daylook.spec \
    --noconfirm --distpath "$BUILD_STAGE" --workpath "$BUILD_STAGE/work"

APP="$BUILD_STAGE/Daylook.app"
BIN="$APP/Contents/MacOS/Daylook"
if [[ ! -x "$BIN" ]]; then
    echo "!! Build failed: $BIN not found" >&2
    exit 1
fi

if [[ "${DAYLOOK_LIVE_UI:-0}" == "1" ]]; then
    /usr/bin/plutil -insert DaylookLiveJournalDirectory -string "$REPO_ROOT/daylook/api/static" \
        "$APP/Contents/Info.plist"
    echo "==> Journal refresh will read the interface from this checkout"
fi

echo "==> Code-signing the bundle"
# The signing identity decides whether macOS permissions SURVIVE A REBUILD. TCC (Screen
# Recording etc.) keys off the app's designated requirement:
#   * ad-hoc ("-"): the requirement IS the binary's hash, so every rebuild is a brand-new
#     identity and macOS silently revokes the grant — the app then captures only the desktop
#     wallpaper while believing it works (this cost two days of journals). Grants only stick
#     across LAUNCHES of one unmodified build.
#   * a real certificate (even a free "Apple Development" one from Xcode): the requirement
#     anchors to the cert + bundle id, so rebuilds keep the same identity and the one-time
#     grant sticks across updates too.
# CODESIGN_IDENTITY overrides; otherwise auto-pick the first Apple Development/Developer ID
# cert in the keychain, falling back to ad-hoc (with a loud warning) if none exists. Neither
# removes the first-open Gatekeeper prompt (that needs a paid Developer ID + notarization).
IDENTITY="${CODESIGN_IDENTITY:-}"
if [[ -z "$IDENTITY" ]]; then
    IDENTITY="$(security find-identity -v -p codesigning 2>/dev/null \
        | grep -oE '"(Developer ID Application|Apple Development)[^"]*"' | head -1 | tr -d '"')" || true
fi
if [[ -n "$IDENTITY" ]]; then
    echo "    signing with: $IDENTITY"
    codesign --force --deep --sign "$IDENTITY" "$APP"
else
    echo "    WARNING: no signing certificate found — falling back to ad-hoc."
    echo "    Screen Recording permission will be REVOKED every time this app is rebuilt."
    codesign --force --deep --sign - "$APP"
fi
codesign --verify --deep --strict "$APP" && echo "    signature OK ($(codesign -dv "$APP" 2>&1 | grep -oE 'Signature=adhoc|TeamIdentifier=[A-Z0-9]+' | head -1))"
# Strip quarantine locally so our own smoke run doesn't get App-Translocated to a random path
# (which would itself defeat TCC persistence during testing).
xattr -dr com.apple.quarantine "$APP" 2>/dev/null || true

echo "==> Checking the packaged offline pipeline"
"$BIN" --self-test

if [[ "${DAYLOOK_SKIP_SMOKE:-0}" == "1" ]]; then
    echo "==> Live server smoke test SKIPPED by environment; run --smoke before distributing."
else
    echo "==> Smoke-testing the frozen app"
    DAYLOOK_HOME="$BUILD_STAGE/smoke-home" "$BIN" --smoke --no-browser
fi

echo "==> Installing the bundle in $DEST_DIR"
INSTALL_STAGE="$(mktemp -d "$DEST_DIR/.daylook-update.XXXXXXXX")"
ditto "$APP" "$INSTALL_STAGE/Daylook.app"
codesign --verify --deep --strict "$INSTALL_STAGE/Daylook.app"
"$PY" packaging/replace_bundle.py "$INSTALL_STAGE/Daylook.app" "$DEST_DIR/Daylook.app"
echo "==> Done: $DEST_DIR/Daylook.app"
if [[ "${1:-}" == "--install" ]]; then
    echo "Quit and reopen Daylook to use this build."
fi
