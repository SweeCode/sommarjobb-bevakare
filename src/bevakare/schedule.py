"""Bestämmer om det är dags att söka, utifrån `uppdatering` i config.yaml.

GitHub Actions startar bevakaren varje timme. Den här modulen avgör om just den här
timmen ska leda till en sökning, så att man kan välja frekvens i config.yaml utan att
röra workflow-filen.
"""

from __future__ import annotations

import json
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Stockholm")
HOURLY = {"varje_timme": 1, "var_3e_timme": 3, "var_6e_timme": 6, "var_12e_timme": 12}
DAYS = ["måndag", "tisdag", "onsdag", "torsdag", "fredag", "lördag", "söndag"]
INTERVALS = [*sorted(HOURLY), "två_gånger_per_dag", "dagligen", "vardagar", "veckovis"]
SLACK = timedelta(minutes=10)  # GitHub startar ibland körningar några minuter sent/tidigt


def _clock(s: str) -> time:
    h, _, m = str(s).partition(":")
    return time(int(h), int(m or 0))


def is_due(opts: dict, now: datetime, last: datetime | None) -> bool:
    now = now.astimezone(TZ)
    last = last.astimezone(TZ) if last else None
    interval = str(opts.get("intervall", "dagligen")).lower().replace(" ", "_")
    if interval in HOURLY:
        return last is None or now - last >= timedelta(hours=HOURLY[interval]) - SLACK

    at = _clock(opts.get("klockslag", "06:00"))
    slots = [at]
    if interval == "två_gånger_per_dag":
        slots.append(time((at.hour + 12) % 24, at.minute))
    # senaste schemalagda tidpunkt som har passerat
    candidates = []
    for days_back in range(8):
        d = (now - timedelta(days=days_back)).date()
        if interval == "vardagar" and d.weekday() >= 5:
            continue
        if interval == "veckovis" and d.weekday() != DAYS.index(str(opts.get("veckodag", "måndag")).lower()):
            continue
        for t in slots:
            slot = datetime.combine(d, t, TZ)
            if slot <= now + SLACK:
                candidates.append(slot)
    if not candidates:
        return False
    latest = max(candidates)
    return last is None or last < latest - SLACK


def load_last(path: Path) -> datetime | None:
    if not path.exists():
        return None
    v = json.loads(path.read_text() or "{}").get("senast")
    return datetime.fromisoformat(v) if v else None


def save_last(path: Path, when: datetime) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"senast": when.astimezone(TZ).isoformat(timespec="minutes")}) + "\n")
