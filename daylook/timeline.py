"""Clock-hour projection with overlap-safe per-device and combined totals.

No model or database access. Every single device is bounded at <= 3,600s/hour and
<= 86,400s/day, and ``device="all"`` computes a true wall-clock union across devices so
simultaneous Mac + iPhone + iPad use never double-counts or exceeds 24 hours.
"""
from collections import Counter
from datetime import datetime, timedelta


def _device_sort_key(name: str) -> tuple[int, str]:
    if name == "mac":
        return (0, name)
    if name.startswith("iphone"):
        return (1, name)
    if name.startswith("ipad"):
        return (2, name)
    return (3, name)


def _parse_spans(day_start: datetime, day_end: datetime, blocks: list[dict]) -> list[tuple]:
    spans = []
    for b in blocks:
        try:
            start = datetime.fromisoformat(b["start"]).replace(tzinfo=None)
            end = datetime.fromisoformat(b["end"]).replace(tzinfo=None)
            duration = max(0, float(b.get("duration_seconds") or 0))
            if end <= start or not duration:
                continue
            density = min(1., duration / (end - start).total_seconds())
            lo, hi = max(start, day_start), min(end, day_end)
            if lo < hi:
                source = b.get("source") or "mac"
                spans.append((lo, hi, density, {**b, "source": source}))
        except (KeyError, ValueError, TypeError):
            continue
    return spans


def _project_device_hour(start: datetime, end: datetime, spans: list[tuple]) -> tuple[int, list[dict]]:
    """Overlap-safe sweep-line projection for a single device within one clock hour."""
    active = [(max(lo, start), min(hi, end), density, b)
              for lo, hi, density, b in spans if lo < end and hi > start]
    if not active:
        return 0, []
    cuts = sorted({start, end, *(v for lo, hi, _, _ in active for v in (lo, hi))})
    entries = []
    fractional = 0.
    credited = 0
    for lo, hi in zip(cuts, cuts[1:]):
        candidates = [(density, b) for a, z, density, b in active if a <= lo and z >= hi]
        if not candidates:
            continue
        # User corrections override derived activity; overlaps within one device never double-count.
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
    return credited, entries


def _union_hour_seconds(start: datetime, end: datetime, spans: list[tuple]) -> int:
    """True wall-clock union across multiple devices within one clock hour (always <= 3600s)."""
    active = [(max(lo, start), min(hi, end), density)
              for lo, hi, density, _ in spans if lo < end and hi > start]
    if not active:
        return 0
    cuts = sorted({start, end, *(v for lo, hi, _ in active for v in (lo, hi))})
    fractional = 0.
    for lo, hi in zip(cuts, cuts[1:]):
        densities = [density for a, z, density in active if a <= lo and z >= hi]
        if densities:
            fractional += (hi - lo).total_seconds() * min(1., max(densities))
    return min(3600, round(fractional))


def hourly_timeline(date: str, blocks: list[dict], device: str = "mac") -> dict:
    day_start = datetime.strptime(date, "%Y-%m-%d")
    day_end = day_start + timedelta(days=1)
    all_spans = _parse_spans(day_start, day_end, blocks)

    by_source: dict[str, list[tuple]] = {}
    for sp in all_spans:
        by_source.setdefault(sp[3]["source"], []).append(sp)
    available_devices = sorted(by_source, key=_device_sort_key)

    # Always compute per-device totals + overlap-safe combined total for the day.
    device_totals: dict[str, int] = {src: 0 for src in available_devices}
    combined_total = 0

    selected_sources = available_devices if device == "all" else ([device] if device in by_source else [])

    hours, categories, apps = [], Counter(), Counter()
    for hour in range(24):
        start = day_start + timedelta(hours=hour)
        end = start + timedelta(hours=1)

        per_device_hour: dict[str, int] = {}
        hour_entries: list[dict] = []
        for src in available_devices:
            sec, entries = _project_device_hour(start, end, by_source[src])
            if sec:
                device_totals[src] += sec
                per_device_hour[src] = sec
            if src in selected_sources:
                hour_entries.extend(entries)

        union_all = _union_hour_seconds(start, end, all_spans)
        combined_total += union_all

        if device == "all":
            credited = union_all
            overlap = max(0, sum(per_device_hour.values()) - union_all)
        else:
            credited = per_device_hour.get(device, 0)
            overlap = 0

        hour_entries.sort(key=lambda e: (e["start"], _device_sort_key(e.get("source", "mac"))))
        for entry in hour_entries:
            categories[entry.get("category") or "other"] += entry["duration_seconds"]
            apps[entry.get("app_name") or "Manual entry"] += entry["duration_seconds"]

        hours.append({
            "hour": hour,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "tracked_seconds": credited,
            "untracked_seconds": max(0, 3600 - credited),
            "per_device_seconds": per_device_hour,
            "overlap_seconds": overlap,
            "entries": hour_entries,
        })

    tracked_total = sum(h["tracked_seconds"] for h in hours)
    overlap_total = max(0, sum(device_totals.values()) - combined_total)

    return {
        "date": date,
        "device": device,
        "available_devices": available_devices,
        "device_totals": device_totals,
        "combined_seconds": combined_total,
        "overlap_seconds": overlap_total,
        "hours": hours,
        "tracked_seconds": tracked_total,
        "time_by_category": dict(categories),
        "time_by_app": dict(apps),
    }
