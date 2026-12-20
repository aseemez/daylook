"""Offline task classification from window metadata and Apple Vision OCR.

These are conservative rules, not a language model. Labels quote observed titles;
unknown tasks stay 'other'. Each event credits at most one capture heartbeat, so
sleep, pause, crashes, and missing samples cannot turn into hours of invented work.
"""
from __future__ import annotations

import json
import re
import subprocess
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from daylook import config
from daylook.agents.analyst import BatchAnalysis, LabeledBlock

OCR_BINARY = Path(__file__).parent / "bin" / "daylook-ocr"
MAX_OCR_IMAGES = 16
_ocr_error = None


def ocr_status() -> dict:
    return {"available": OCR_BINARY.is_file(), "engine": "Apple Vision", "error": _ocr_error}


def read_screen_text(paths: list[Path]) -> dict[str, str]:
    global _ocr_error
    if not paths or not OCR_BINARY.is_file():
        return {}
    try:
        result = subprocess.run(
            [str(OCR_BINARY)], input=json.dumps([str(p) for p in paths]),
            text=True, capture_output=True, timeout=60, check=True,
        )
        _ocr_error = result.stderr.strip()[:200] or None
        return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        _ocr_error = str(exc)[:200]
        # Metadata still produces a useful journal; capture files remain local.
        return {}


_RULES = [
    ("meeting", r"\b(zoom meeting|google meet|microsoft teams|facetime|webex|huddle)\b"),
    ("social", r"(\s/\s*x$|^x$|\bon x:|x\.com|twitter|\b(instagram|tiktok|facebook|reddit|threads|bluesky|snapchat|pinterest)\b)"),
    ("coding", r"\b(xcode|visual studio code|vscode|cursor|antigravity|zed|pycharm|intellij|webstorm|terminal|iterm2?|warp|ghostty|alacritty|kitty|wezterm|github|gitlab|pull request|traceback|localhost|docker|postman|tableplus|datagrip|jupyter|colab|leetcode|claude code|codex)\b"),
    ("writing", r"\b(obsidian|notion|pages|microsoft word|google docs|overleaf|bear|ulysses|craft|latex|typora)\b"),
    ("planning", r"\b(calendar|reminders|todoist|trello|linear\.app|asana|things|ticktick|cron|fantastical)\b"),
    ("communication", r"\b(mail|gmail|outlook|slack|messages|whatsapp|telegram|discord|signal|messenger)\b"),
    ("research", r"\b(arxiv|wikipedia|documentation|stack overflow|lectures?|lec\d+|tutorial|course|assignment|textbook|research|scholar|pointer arithmetic|linked lists?|data structures?|(?:explain|study|review) (?:.+ )?chapter|chapter \d+ (?:notes|exercises)|cs\d{4}|ee\d{4}|canvas|blackboard|piazza|gradescope|anki|goodnotes|perplexity|chatgpt|claude|gemini)\b"),
    ("entertainment", r"\b(netflix|spotify|twitch|disney|youtube|apple music|vlc|iina|steam|prime video|hbo|crunchyroll)\b"),
]


def classify(app: str, title: str, screen_text: str = "") -> tuple[str, str, str]:
    title = re.sub(r"\s*[🔈🔉🔊🔇🕪-🕭]\ufe0f?\s*$", "", " ".join(title.split()))[:180]
    # Title outranks app and OCR: a lecture in YouTube is research, not entertainment.
    category = "other"
    for evidence in (title, app, screen_text):
        match = next((cat for cat, pattern in _RULES if re.search(pattern, evidence, re.I)), None)
        if match:
            category = match
            break
    label = title or f"Activity in {app}"
    detail = f"Observed in {app}. " + ("Category suggested from local screen text and window information."
                                            if category != "other" else "Task unclear; review the category if needed.")
    return label, category, detail


def analyze_batches(batches, pending_dir=None, use_cache=True):
    from daylook import settings
    from daylook.local_model import suggest
    pending = Path(pending_dir) if pending_dir is not None else config.pending_dir()
    ordered = sorted((e for b in batches for e in b.events), key=lambda e: (e.timestamp, e.event_id))
    successors = {a.event_id: b.dt for a, b in zip(ordered, ordered[1:])}
    model_enabled = settings.load().get("local_model_enabled", False)
    contexts = {}
    for event in ordered:
        key = (event.app_name, event.window_title)
        image = event.image_path(pending)
        if key not in contexts and image.is_file():
            contexts[key] = image
    # Process a bounded sample even if the backlog spans a full day. The timeline
    # still includes every event, using window metadata for unsampled contexts.
    sampled_images = list(contexts.values())[-MAX_OCR_IMAGES:]
    screen_text = read_screen_text(sampled_images)
    analyses = []
    model_used = False
    for batch in batches:
        context_keys = list(dict.fromkeys((event.app_name, event.window_title) for event in batch.events))
        suggestions = {}
        if model_enabled and not model_used:
            suggestions = suggest([{"app": app, "title": title[:180],
                "screen_text": screen_text.get(str(contexts.get((app, title))), "")[:500]}
                for app, title in context_keys])
            model_used = True
        suggested = {key: suggestions[i] for i, key in enumerate(context_keys) if i in suggestions}
        blocks = []
        for event in batch.events:
            start = event.dt
            midnight = start.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
            end = min(start + timedelta(seconds=config.HEARTBEAT_SECONDS),
                      successors.get(event.event_id, midnight), midnight,
                      datetime.fromisoformat(event.observed_end) if event.observed_end else midnight)
            seconds = max(0, int((end - start).total_seconds()))
            if not seconds:
                continue
            label, category, detail = classify(event.app_name, event.window_title,
                screen_text.get(str(contexts.get((event.app_name, event.window_title))), ""))
            estimate = suggested.get((event.app_name, event.window_title))
            if estimate:
                label, category = estimate["label"], estimate["category"]
                detail = f"Local model suggestion. Observed in {event.app_name}: {event.window_title[:180]}"
            block = LabeledBlock(start.isoformat(), end.isoformat(), seconds, label,
                                 category, event.app_name, [event.event_id], detail)
            if (blocks and blocks[-1].end == block.start and blocks[-1].label == label
                    and blocks[-1].app_name == event.app_name and blocks[-1].category == category):
                prev = blocks.pop()
                block = LabeledBlock(prev.start, block.end, prev.duration_seconds + seconds,
                    label, category, event.app_name, prev.source_event_ids + [event.event_id], detail)
            blocks.append(block)
        analyses.append(BatchAnalysis(batch.batch_id, batch.date, blocks))
    return analyses


def write_journal(day, refinements=None, use_cache=True):
    counts = Counter()
    for block in day["blocks"]:
        counts[block["category"]] += block["duration_seconds"]
    total = sum(counts.values())
    categories = ", ".join(f"{name}: {seconds // 60} min" for name, seconds in counts.most_common())
    return f"Recorded {total // 60} minutes. {categories}. Categories are local estimates; entries can be corrected."
