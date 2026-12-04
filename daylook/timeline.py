"""Clock-hour projection with overlap-safe totals. No model or database access."""
from collections import Counter
from datetime import datetime, timedelta


def hourly_timeline(date: str, blocks: list[dict]) -> dict:
    day_start = datetime.strptime(date, "%Y-%m-%d")
    day_end = day_start + timedelta(days=1)
    spans = []
    for b in blocks:
        # Cross-device Screen Time is not evidence of activity on this Mac.
        if b.get("source", "mac") != "mac":
            continue
        try:
            start = datetime.fromisoformat(b["start"]).replace(tzinfo=None)
            end = datetime.fromisoformat(b["end"]).replace(tzinfo=None)
            duration = max(0, float(b.get("duration_seconds") or 0))
            if end <= start or not duration:
                continue
            density = min(1., duration / (end - start).total_seconds())
            lo, hi = max(start, day_start), min(end, day_end)
            if lo < hi:
                spans.append((lo, hi, density, b))
        except (KeyError, ValueError, TypeError):
            continue
    hours, categories, apps = [], Counter(), Counter()
    for hour in range(24):
        start = day_start + timedelta(hours=hour)
        end = start + timedelta(hours=1)
        active = [(max(lo, start), min(hi, end), density, b)
                  for lo, hi, density, b in spans if lo < end and hi > start]
        cuts = sorted({start, end, *(v for lo, hi, _, _ in active for v in (lo, hi))})
        entries = []
        fractional = 0.
        credited = 0
        for lo, hi in zip(cuts, cuts[1:]):
            candidates = [(density, b) for a, z, density, b in active if a <= lo and z >= hi]
            if not candidates:
                continue
            # User corrections override derived activity; overlaps never double-count.
            density, b = max(candidates, key=lambda pair: (bool(pair[1].get("manual")), pair[1].get("id", 0)))
            fractional += (hi - lo).total_seconds() * density
            seconds = round(fractional) - credited
            credited += seconds
            if not seconds:
                continue
            entry = {**b, "start": lo.isoformat(), "end": hi.isoformat(), "duration_seconds": seconds}
            if entries and entries[-1].get("id") == b.get("id") and entries[-1]["end"] == entry["start"]:
                entries[-1]["end"] = entry["end"]
                entries[-1]["duration_seconds"] += seconds
            else:
                entries.append(entry)
            categories[b.get("category") or "other"] += seconds
            apps[b.get("app_name") or "Manual entry"] += seconds
        hours.append({"hour": hour, "start": start.isoformat(), "end": end.isoformat(),
                      "tracked_seconds": credited, "untracked_seconds": 3600 - credited, "entries": entries})
    return {"date": date, "hours": hours, "tracked_seconds": sum(h["tracked_seconds"] for h in hours),
            "time_by_category": dict(categories), "time_by_app": dict(apps)}
