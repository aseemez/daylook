# Verification status

## Verified on this Mac

- `RUN_APP_SMOKE=1 .venv/bin/python -m pytest -q` passed 154 tests. Six historical integration tests were skipped.
- JavaScript syntax and the Git diff whitespace check passed.
- The packaged Apple Silicon app passed its offline self-test and its live startup check on loopback.
- The test bundle launched through the macOS desktop and opened the journal with a separate data profile. Running the GUI executable directly from the restricted shell aborted in macOS application registration.
- The desktop-launched package processed a test image containing “documentation tutorial” and classified it as research. The shell-only OCR probe failed in Core Video on the same Mac. This verifies recognition through the desktop process for a known image.
- With Screen Recording permission off, the desktop test correctly showed the permission error and wrote no capture events.
- With Screen Recording enabled, the final desktop build captured Chrome and ChatGPT, wrote no frames during a 13-second pause, and resumed on request. It processed three full-size captures with OCR, recorded 35 seconds in the journal, and exported three CSV rows.
- In the browser, a 12-second fixture split across two hours into four and eight seconds. Renaming the entry preserved the total.
- The release ZIP passed archive validation. The extracted app's code signature passed strict verification.
- Metadata classification and timeline generation processed 2,400 synthetic observations representing eight hours in 0.235 seconds. This fixture had no screenshots and no model inference.

## Still to verify

- Split View, external displays, sleep/wake, long sessions, and installation on a second Mac still need desktop testing. The automated checks cover selection logic and capture controls using simulated inputs.
- Ollama was not listening on the local port and the model registry timed out. Test real model inference and resource use before enabling the model by default.
- The shareable archive uses an ad-hoc signature. It has no Apple notarization.

## Repeat startup checks

```bash
dist/Daylook.app/Contents/MacOS/Daylook --self-test
DAYLOOK_HOME="$(mktemp -d)" dist/Daylook.app/Contents/MacOS/Daylook --smoke --no-browser
```

The startup checks use isolated profiles and leave recording off.
