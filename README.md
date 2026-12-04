# Daylook

A free Mac menu-bar app that records the focused window and builds a local, editable hourly journal. No account, subscription, invite code, or cloud API is required.

## Use

Open `Daylook.app`, select **Start recording**, and grant macOS Screen Recording permission. The journal opens in your browser at a loopback address. The app remains in the menu bar when you close the browser.

- **Hourly timeline:** activity is split at clock-hour boundaries. Expand an hour to see its tasks.
- **Recording controls:** start, pause, resume, and stop from the journal or menu bar.
- **Corrections:** select a task to change its title, category, or time. Add offline activity when needed.
- **History and export:** choose a date, filter tasks, or export a day as CSV.
- **Privacy:** app exclusions, automatic pause on lock/sleep, and raw screenshot retention (default seven days).
- **Automatic operation:** settings for opening at login and starting capture on launch are separate and initially off.

Basic classification uses window titles and Apple Vision text recognition. Unknown activity stays unclassified. Labels are estimates, not proof of what you intended or completed.

An optional **Qwen3 0.6B** text model runs through Ollama on the same Mac. Install/open Ollama, then use **Settings → Download model** and enable it. The model is approximately 523 MB to download; runtime memory is higher. It sees short text extracts, not screenshot streams. Calls are serialized, limited to six new contexts per processing pass, capped at 30 seconds and 512 generated tokens, and use a 4,096-token context and two CPU threads. `keep_alive: 0` requests unloading after each call. These are resource limits, not a guarantee of imperceptible load.

## What is recorded

One focused window is counted at a time, including in Split View and on external displays. A background pane is not counted again. Daylook cannot infer your gaze: reading an unfocused pane requires a click to change attribution. Window changes are debounced; stable windows receive a sample about every 12 seconds. Very brief switches can be missed.

Each sample credits at most 12 seconds, ending sooner at the next observed sample or midnight. Gaps are not filled with invented activity. The final sample can therefore overestimate a stop by at most one heartbeat; sparse historical data is conservatively undercounted. A static screen pauses after ten minutes, which can undercount long motionless reading sessions.

New recordings, settings, and the SQLite journal live under `~/.daylook`. Screenshots are temporary, but task titles and notes may contain sensitive content. Excluded apps are checked before screenshots are taken. Browser private mode is **not automatically detected**; pause recording or exclude that browser. No automatic phone/tablet import runs.

## Development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[capture,dev]'
mkdir -p daylook/bin
xcrun swiftc -O -module-cache-path /tmp/daylook-swift-cache packaging/ocr.swift -o daylook/bin/daylook-ocr
scripts/dev-api.sh
```

The development wrappers isolate data in `.dev_home`. Tests isolate every profile in a temporary directory. Never seed fake events into a personal journal.

```bash
.venv/bin/python -m pytest -q
node --check daylook/api/static/app.js
RUN_APP_SMOKE=1 .venv/bin/python -m pytest tests/test_api.py -k launcher_smoke
```

The last test needs permission to bind a loopback port. Optional historical cloud/MCP tests require explicit flags; they are not part of the app's runtime or installation.

## Code map

| Component | Files |
| --- | --- |
| Mac application and login | `daylook/launcher.py`, `daylook/loginitem.py` |
| Capture and permission health | `daylook/capture_script/real_capture.py`, `daylook/agents/root.py` |
| Offline classification | `daylook/local_analysis.py`, `packaging/ocr.swift` |
| Optional small model | `daylook/local_model.py` |
| Processing and persistence | `daylook/pipeline.py`, `daylook/storage/sqlite.py` |
| Clock-hour accounting | `daylook/timeline.py` |
| Local API and interface | `daylook/api/main.py`, `daylook/api/static/` |

The old payment website, relay, invite setup, and conversational cloud entry point have been removed. Some earlier analysis helpers and their regression tests remain while the storage migration is verified; they are not used to call cloud services in the app.

## Building and sharing

See [DISTRIBUTION.md](DISTRIBUTION.md). Current packaging targets **Apple Silicon Macs**, not Intel. An ad-hoc signed build is not notarized; recipients may see a Gatekeeper warning. App signing, notarization, live capture, OCR, and performance must be checked on an unrestricted Mac before calling a build release-ready.
