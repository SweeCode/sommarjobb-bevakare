"""Googles jobbsök ("Google Jobs") via SerpApi, med SerpApis gratisnivå.

Google har inget öppet API för jobbsöket och att skrapa Google direkt bryter mot deras
villkor och blockeras snabbt. SerpApi har en gratisnivå (i skrivande stund 100–250
sökningar i månaden). Bevakaren räknar sina egna sökningar och slutar söka när
`max_sokningar_per_manad` är nådd, så det kostar aldrig något.

Setup: skapa ett gratiskonto på serpapi.com och lägg nyckeln som secret SERPAPI_KEY.
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

from ..models import Job
from .http import session

URL = "https://serpapi.com/search.json"


class Budget:
    def __init__(self, path: Path, limit: int):
        self.path, self.limit = path, limit
        self.month = date.today().strftime("%Y-%m")
        data = json.loads(path.read_text()) if path.exists() else {}
        self.used = data.get(self.month, 0)

    def take(self) -> bool:
        if self.used >= self.limit:
            return False
        self.used += 1
        return True

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({self.month: self.used}) + "\n")


def fetch(opts: dict, default_place: str, state_dir: str = "data") -> list[Job]:
    key = os.getenv("SERPAPI_KEY")
    if not key:
        raise RuntimeError("sätt SERPAPI_KEY som secret (gratis på serpapi.com)")
    queries = opts.get("sokningar") or ["summer internship 2027", "sommarjobb student"]
    per_run = int(opts.get("sokningar_per_dag", 1))
    budget = Budget(Path(state_dir) / "serpapi_usage.json", int(opts.get("max_sokningar_per_manad", 90)))
    location = opts.get("plats") or f"{default_place}, Sweden"

    # Rotera mellan sökfraserna dag för dag så att alla används inom gratisnivån.
    start = date.today().toordinal() * per_run
    todays = [queries[(start + i) % len(queries)] for i in range(min(per_run, len(queries)))]

    s = session()
    jobs: dict[str, Job] = {}
    try:
        for q in todays:
            if not budget.take():
                print("google_jobs: månadens gratissökningar är slut, hoppar över")
                break
            r = s.get(
                URL,
                params={
                    "engine": "google_jobs",
                    "q": q,
                    "location": location,
                    "hl": opts.get("sprak", "sv"),
                    "gl": "se",
                    "api_key": key,
                },
                timeout=60,
            )
            r.raise_for_status()
            for j in parse(r.json()):
                jobs.setdefault(j.key, j)
    finally:
        budget.save()
    return list(jobs.values())


def parse(data: dict) -> list[Job]:
    out = []
    for j in data.get("jobs_results", []):
        apply = j.get("apply_options") or []
        url = (apply[0].get("link") if apply else None) or j.get("share_link") or ""
        jid = j.get("job_id") or url
        out.append(
            Job(
                source="google",
                id=str(jid)[:200],
                title=j.get("title", ""),
                company=j.get("company_name", ""),
                url=url,
                location=j.get("location", ""),
                description=j.get("description", ""),
            )
        )
    return out
