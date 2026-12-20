# Apple Silicon bundle: local journal, native OCR helper, no cloud SDKs.
from pathlib import Path
import sys
sys.path.insert(0, str(Path(SPECPATH).parent))

from PyInstaller.utils.hooks import collect_all, collect_submodules, collect_data_files

datas, binaries, hiddenimports = [], [], []


def _add_all(pkg):
    try:
        d, b, h = collect_all(pkg)
        datas.extend(d)
        binaries.extend(b)
        hiddenimports.extend(h)
    except Exception as exc:  # a missing optional package shouldn't abort the whole build
        print(f"[spec] collect_all({pkg!r}) skipped: {exc}")


# Packages whose data/lazy imports PyInstaller misses on its own.
for pkg in (
    "uvicorn",
    "fastapi",
    "starlette",
    "pydantic",
    "anyio",
    "PIL",
    "mss",          # screenshots (capture child)
    "objc",         # pyobjc core
    "Quartz",       # CGWindowList (window title / z-order)
    "Cocoa",        # NSWorkspace
    "AppKit",       # NSApplication reopen loop (launcher tap-to-open fix)
    "Foundation",   # NSObject for the reopen delegate
    "tzdata",       # zoneinfo data, if present
):
    _add_all(pkg)

# Our own package: bundle the code and the chat UI static file.
hiddenimports += collect_submodules("daylook")
datas += collect_data_files("daylook", includes=["api/static/*"])
binaries.append((str(Path(SPECPATH).parent / "daylook/bin/daylook-ocr"), "daylook/bin"))

# uvicorn resolves these by string at runtime.
hiddenimports += collect_submodules("uvicorn")

a = Analysis(
    ["entry.py"],
    pathex=[str(Path(SPECPATH).parent)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["google", "mcp", "opentelemetry", "tkinter", "matplotlib", "PyQt5", "PySide2", "PySide6", "PyQt6", "IPython", "notebook"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Daylook",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # no terminal window; it's a GUI-launched local server
    target_arch="arm64",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Daylook",
)

app = BUNDLE(
    coll,
    name="Daylook.app",
    icon=str(Path(SPECPATH) / "Daylook.icns"),
    bundle_identifier="com.daylook.app",
    info_plist={
        "CFBundleName": "Daylook",
        "CFBundleDisplayName": "Daylook",
        "CFBundleShortVersionString": "0.2.0",
        "CFBundleVersion": "0.2.0",
        "NSHighResolutionCapable": True,
        # Menubar background app (Phase 1): no Dock icon / app-switcher entry. The launcher
        # runs an NSStatusItem menu as the control surface; reopen (Finder double-click /
        # `open -a`) still opens the journal in the browser.
        "LSUIElement": True,
        # We open the user's default browser at the local server, so no in-app WebView is needed.
        # Screen Recording is requested at runtime by the capture child (TCC prompt, attributed to
        # this bundle id) — no Info.plist usage string exists for Screen Recording on macOS.
        "LSMinimumSystemVersion": "12.0",
        "NSHumanReadableCopyright": "Daylook — runs locally on your Mac.",
    },
)
