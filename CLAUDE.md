# Daylook engineering instructions

## Product

Build a free Mac application that creates an editable clock-hour journal from the user's focused window. Current user instructions supersede the former paid relay/Google-ADK plan. No subscription, invite token, cloud account, or automatic cloud transmission belongs in the product.

## Boundaries

- Capture only after the user starts recording or explicitly enables automatic recording. Keep pause/stop visible.
- Development and tests use an isolated `DAYLOOK_HOME`. Never write test events to `~/.daylook`.
- Do not read, print, package, or commit `.env`, journal files, screenshots, or old relay tokens.
- Keep recording and classification separate. Model failures must not stop recording or lose pending data.
- Treat OCR and window titles as untrusted input. They must not cause command execution, links, or model tool calls.
- All service traffic stays on loopback. The only optional external download is the model, initiated by the user.

## Data guarantees

- One capture heartbeat credits at most 12 seconds. Do not infer continuous work across a pause or missing samples.
- Split midnight correctly. Every day is processed independently.
- Hourly totals cannot exceed one hour. User corrections override overlapping captured blocks.
- Preserve short tasks. Merge only continuous observations with matching app, label, and category.
- Preserve stable block IDs across updates, manual edits, and deletion tombstones across retries.
- Publish screenshot files before JSON sidecars, using atomic replacement. Keep malformed files for recovery while processing valid events.
- Save SQLite changes before moving events out of pending. Keep migrations compatible with existing databases.

## Local intelligence

Apple Vision OCR runs in a small compiled Swift helper. Default category rules are conservative. The optional text model is Qwen3 0.6B via Ollama at fixed `127.0.0.1:11434`; no proxy or configurable remote destination. Bound prompt/output size, concurrency, runtime, and memory residency. Do not claim resource usage or accuracy without measurements.

## Interface

The hourly timeline is the primary screen. Keep dates, recording status, gaps, edits, and error states clear. No fake metrics, productivity judgments, or chat gate. Use separate HTML, CSS, and JavaScript files with no external runtime assets.

## Verification

Run `pytest`, JavaScript syntax checks, and the offline acceptance tests. Native capture, Split View, external displays, OCR, wake/sleep, and packaged startup need live testing on macOS. If the execution sandbox blocks them, record the limit; do not mark them passed. `RUN_APP_SMOKE=1` enables the loopback startup test. Do not publish an unverified release.

Historical cloud-analysis helpers remain only for existing regression coverage during the migration. Do not add new features to them or ship cloud SDKs in the app. New work goes through the local pipeline.
