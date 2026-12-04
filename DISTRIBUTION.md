# Build and share Daylook

The app is free. Recipients do not need Python, an API key, or an account. Basic classification is included. The optional small model requires Ollama and a one-time model download.

## Build

On an Apple Silicon Mac with Xcode Command Line Tools and `uv`:

```bash
bash packaging/build.sh
bash packaging/make_dmg.sh
```

The build compiles the Apple Vision helper, packages the Python app and static interface, signs the bundle, and runs a loopback startup smoke test in an isolated temporary profile.

If the build environment already has dependencies installed, `DAYLOOK_OFFLINE_BUILD=1` avoids package downloads. `DAYLOOK_SKIP_SMOKE=1` can produce a candidate inside a restricted sandbox, but that candidate has **not passed startup verification**.

A ZIP is also shareable:

```bash
ditto -c -k --sequesterRsrc --keepParent dist/Daylook.app dist/Daylook-macOS-arm64.zip
```

Drag the extracted app into Applications before enabling login launch. This build targets arm64 only. An Intel build needs a separate build and verification on Intel; do not label this universal.

## Signing

The build selects an available Apple signing identity, or uses an ad-hoc signature. An ad-hoc signature does not provide notarization or a trusted developer identity. Rebuilds can require Screen Recording permission to be granted again.

A normal public release should use Developer ID signing and notarization. Those are distribution costs, not a required subscription for users. Do not claim that an unnotarized download opens without macOS warnings. Apple's explanation: https://support.apple.com/en-us/102445

## Release gate

Before uploading a release, verify:

1. Tests and JavaScript syntax checks pass.
2. The packaged app starts with an empty data profile and no environment credentials.
3. Start/Pause/Resume/Stop work, including permission denial and regrant.
4. The journal updates after one minute without a prompt or model.
5. Split View and an external monitor attribute only the focused window.
6. Sleep, lock, wake, exclusion, midnight, and manual corrections behave correctly.
7. Native OCR recognizes a known image; its errors appear in the UI.
8. Optional model download, inference, failure fallback, and unloading work. Measure memory and CPU on the target Mac.
9. The exported CSV and shared installer open on a second Mac.

## Current candidate

The 0.2.0 beta is a source preview for local builds on Apple Silicon. The release gate above applies to the downloadable installer. See `VERIFY.md` for desktop test results and remaining checks.
