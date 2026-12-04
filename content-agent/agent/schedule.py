"""Posting calendar: consistent posting at your best times (config.yaml -> publishing)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .settings import Settings

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def taken_slots(settings: Settings) -> set[str]:
    slots = set()
    for f in settings.jobs_dir.glob("*/job.json"):
        s = json.loads(f.read_text())
        if s.get("scheduled_for"):
            slots.add(s["scheduled_for"])
    return slots


def next_slot(settings: Settings, now: datetime | None = None) -> str:
    """The next free posting time, as a UTC ISO timestamp (what Ayrshare's scheduleDate expects)."""
    pub = settings.raw.get("publishing", {})
    tz = ZoneInfo(pub.get("timezone", "Asia/Kolkata"))
    times = pub.get("post_times", ["09:00"])
    days = [d.lower()[:3] for d in pub.get("post_days", DAYS)]
    earliest = (now or datetime.now(timezone.utc)) + timedelta(minutes=30)
    taken = taken_slots(settings)
    local_today = earliest.astimezone(tz).date()
    for offset in range(60):
        day = local_today + timedelta(days=offset)
        if DAYS[day.weekday()] not in days:
            continue
        for t in sorted(times):
            hh, mm = (int(x) for x in t.split(":"))
            slot = datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz).astimezone(timezone.utc)
            iso = slot.strftime("%Y-%m-%dT%H:%M:%SZ")
            if slot >= earliest and iso not in taken:
                return iso
    raise RuntimeError("No free posting slot in the next 60 days; add post_times or post_days.")
