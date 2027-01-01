"""Påminnelser om kända öppningsdatum (`kommande_oppningar` i config.yaml).

Många stora sommarprogram (Scania, Trafikverket m.fl.) publicerar ett datum i förväg och
har kort ansökningstid. Den dag ansökan öppnar, och varje körning tills den har skickats,
kommer en rad överst i utskicket med länken.
"""

from __future__ import annotations

from datetime import date

from .config import Config
from .models import Job
from .sources.http import parse_date

# Så länge efter öppningsdatumet som påminnelsen fortfarande skickas om den inte gått ut än
# (t.ex. om bevakaren inte körde den dagen).
GRACE_DAYS = 7


def due(cfg: Config, today: date) -> list[Job]:
    out = []
    for k in cfg.kommande:
        opens = parse_date(k.get("datum"))
        if not opens or not (opens <= today <= date.fromordinal(opens.toordinal() + GRACE_DAYS)):
            continue
        closes = parse_date(k.get("stanger"))
        if closes and closes < today:
            continue
        company = str(k.get("foretag") or "")
        role = str(k.get("roll") or "ansökan")
        job = Job(
            source="paminnelse",
            id=f"{company}:{role}:{opens.isoformat()}".lower(),
            title=f"Öppnar nu: {role}",
            company=company,
            url=str(k.get("url") or ""),
            location=str(k.get("ort") or ""),
            deadline=closes,
        )
        job.score = 100.0  # överst i listan
        job.reasons = [f"känt öppningsdatum {opens.isoformat()}"]
        if k.get("notering"):
            job.reasons.append(str(k["notering"]))
        out.append(job)
    return out
