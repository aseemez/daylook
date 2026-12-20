# Daylook

A free, local-first macOS menu-bar app that builds an editable, clock-hour journal of the apps, websites, and tabs you actually used across your **Mac, iPhone, and iPad**.

No account. No cloud upload. No subscription. Everything stays in `~/.daylook` on your Mac.

---

## Features

- **Hourly timeline & 24-hour rhythm:** Activity is split cleanly at clock-hour boundaries with an interactive 24-hour strip, search, and per-app deep dives.
- **Website & tab grouping:** Browser activity (Chrome, Safari, Arc, Brave, etc.) is grouped into first-class websites and web apps rather than one giant "Chrome" bucket.
- **Multi-device view (`All devices`, `Mac`, `iPhone`, `iPad`):** Computes overlap-safe wall-clock totals so simultaneous Mac + iPhone use is never double-counted or pushed over 24 hours.
- **iPhone & iPad sync via Apple Biome (optional):** Reads macOS's local synced `App.InFocus` streams when Full Disk Access and Screen Time *Share Across Devices* are enabled — with live sync timestamps and 1-click recovery for missed iOS stop events (without fabricating phantom hours).
- **Accurate, low-overhead Mac capture:** Tracks one focused window at a time (including Split View and external displays), debounces rapid Cmd-Tab flicker, automatically pauses on screen lock/sleep, and supports excluded apps and optional idle pause.
- **Local intelligence:** Uses window titles + a compiled native Apple Vision OCR helper (`packaging/ocr.swift`). Optionally pairs with **Qwen3 0.6B** via local [Ollama](https://ollama.com) (`127.0.0.1:11434`) for refined task labels.
- **Full ownership:** Edit any entry's title, category, or time, add offline activities, and export any day to CSV.

---

## Install

Requires **macOS 12+** (prebuilt release targets **Apple Silicon**; Intel Macs can build from source below).

### Option 1: Homebrew (Recommended)

```bash
brew tap aseemez/daylook https://github.com/aseemez/daylook.git
brew install --cask --no-quarantine daylook
```

Then open **Daylook** from `/Applications` (or Spotlight).

> **Note on `--no-quarantine`:** Prebuilt releases are currently ad-hoc signed rather than Apple-notarized. Passing `--no-quarantine` prevents macOS Gatekeeper from blocking first launch. If you installed without that flag, run:
> ```bash
> xattr -dr com.apple.quarantine /Applications/Daylook.app
> ```
> To uninstall: `brew uninstall --cask daylook` (add `--zap` to also delete `~/.daylook`).

### Option 2: Build & Install from Source

Requires Python 3.11+, [`uv`](https://docs.astral.sh/uv/), and Xcode Command Line Tools (`xcode-select --install`).

```bash
git clone https://github.com/aseemez/daylook.git
cd daylook
packaging/build.sh --install
open -a Daylook
```

`packaging/build.sh` compiles the native Swift Apple Vision OCR helper, bundles `Daylook.app` with PyInstaller, signs it (auto-picking an Apple Development certificate in your keychain if present so macOS permissions survive rebuilds), runs offline self-tests and a loopback smoke test, and atomically installs `/Applications/Daylook.app`.

---

## Permissions & Privacy

Daylook runs entirely on `127.0.0.1` and never sends your activity to any remote server.

1. **Screen Recording (Mac activity):** Open Daylook, click **Start recording**, and enable **Daylook** in **System Settings → Privacy & Security → Screen & System Audio Recording** (quit & reopen Daylook after granting).
2. **Full Disk Access (optional — iPhone & iPad sync):**
   - Enable **System Settings → Screen Time → Share Across Devices** on your Mac, iPhone, and iPad.
   - Enable **Daylook** in **System Settings → Privacy & Security → Full Disk Access**.
   - Click **Settings → Sync iPhone & iPad now** in Daylook (afterwards it syncs automatically every 5 minutes).
   - *Good to know:* macOS's `biomesyncd` syncs iPhone activity in batches (paused while iPhone **Low Power Mode** is on) and iOS excludes apps that are locked/hidden with Face ID or have **Settings → Apps → \<App\> → Apple Intelligence & Siri → Learn from this App** turned off.
3. **Local data & retention:** Journal data (`journal.sqlite`), settings (`settings.json`), and temporary screenshots live in `~/.daylook`. Raw screenshots are automatically pruned after 7 days (configurable 1–30 days in Settings). Excluded apps are checked before any screenshot is captured. Browser private windows are not automatically detected — pause recording or exclude the browser when needed.

---

## Optional Local AI Model (Ollama)

Basic classification works completely offline with zero extra downloads. For richer task summaries, install [Ollama](https://ollama.com), open it, and click **Settings → Download model** in Daylook to pull **Qwen3 0.6B** (~523 MB):

- Talks strictly to `127.0.0.1:11434` (never a remote proxy).
- Receives short extracted text snippets, never raw screenshots.
- Bounded to serialized calls, 6 new contexts per pass, 30s timeout, 512 generated tokens, 4,096 context window, 2 CPU threads, and `keep_alive: 0`.

---

## Time Accounting Guarantees

- **No invented time:** Each Mac heartbeat credits at most 12 seconds (ending sooner on window switch, lock/sleep, or midnight). Unclosed iPhone sessions longer than 5 minutes are flagged as a telemetry gap with 1-click confirmation instead of silently fabricated.
- **No double-counting:** Every clock hour is bounded at `≤ 3,600s` per device, and **All devices** computes the true wall-clock union across Mac, iPhone, and iPad.
- **Clean midnight splits:** Sessions crossing midnight split cleanly at `00:00:00` local time.
- **User edits always win:** Manual corrections override overlapping captured blocks and survive reprocessing.

---

## Development & Testing

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[capture,dev]'

# Compile Apple Vision OCR helper
mkdir -p daylook/bin
xcrun swiftc -O packaging/ocr.swift -o daylook/bin/daylook-ocr

# Run isolated local dev server (never touches ~/.daylook)
DAYLOOK_HOME=.dev_home daylook
```

Run the test suite and checks:

```bash
.venv/bin/python -m pytest -q
node --check daylook/api/static/app.js
RUN_APP_SMOKE=1 .venv/bin/python -m pytest tests/test_api.py -k launcher_smoke
```

Build a distributable `.dmg`:

```bash
CODESIGN_IDENTITY="-" packaging/build.sh
packaging/make_dmg.sh dist/Daylook-0.2.0-arm64.dmg
```

---

## Code Map

| Component | Files |
| --- | --- |
| Mac menu-bar app & login item | `daylook/launcher.py`, `daylook/loginitem.py` |
| Mac focus capture & permission health | `daylook/capture_script/real_capture.py`, `daylook/agents/root.py` |
| iPhone / iPad Biome & Screen Time sync | `daylook/capture_script/screentime_import.py` |
| Offline rules & Apple Vision OCR | `daylook/local_analysis.py`, `packaging/ocr.swift` |
| Optional local Ollama model | `daylook/local_model.py` |
| Pipeline & SQLite persistence | `daylook/pipeline.py`, `daylook/storage/sqlite.py` |
| Overlap-safe clock-hour accounting | `daylook/timeline.py` |
| Local FastAPI server & journal UI | `daylook/api/main.py`, `daylook/api/static/` |
| Packaging & Homebrew Cask | `packaging/build.sh`, `packaging/make_dmg.sh`, `Casks/daylook.rb` |
