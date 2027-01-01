"""Googles jobbsök ("Google Jobs") via SerpApi, med SerpApis gratisnivå.

Google har inget öppet API för jobbsöket och att skrapa Google direkt bryter mot deras
villkor och blockeras snabbt. SerpApi har en gratisnivå (i skrivande stund 100–250
sökningar i månaden). Bevakaren räknar sina egna sökningar, gör högst `sokningar_per_dag` per dag
och slutar söka när `max_sokningar_per_manad` är nådd, så det kostar aldrig något.

Setup: skapa ett gratiskonto på serpapi.com och lägg nyckeln som secret SERPAPI_KEY.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import date, timedelta
from pathlib import Path

import requests

from ..models import Job
from ..season import with_year
from .http import session

log = logging.getLogger(__name__)

URL = "https://serpapi.com/search.json"

# SerpApi godtar bara platser i sin egen lista (https://serpapi.com/locations-api),
# t.ex. "Stockholm, Stockholm County, Sweden" men inte "Stockholm, Sweden".
SERPAPI_LOCATIONS = {
    "stockholm": "Stockholm, Stockholm County, Sweden",
    "göteborg": "Gothenburg, Vastra Gotaland County, Sweden",
    "malmö": "Malmo, Skane County, Sweden",
    "uppsala": "Uppsala, Uppsala County, Sweden",
    "linköping": "Linkoping, Ostergotland County, Sweden",
}


def _error_text(r: requests.Response) -> str:
    """SerpApis eget felmeddelande (innehåller inte nyckeln)."""
    try:
        return str(r.json().get("error", ""))[:200]
    except ValueError:
        return ""


class Budget:
    """Räknar SerpApi-sökningar per månad och per dag.

    Taket per dag gäller oavsett hur ofta bevakaren körs, så `varje_timme` tömmer inte
    månadens gratissökningar på några dagar.
    """

    def __init__(self, path: Path, limit: int, per_day: int | None = None, today: date | None = None):
        today = today or date.today()
        self.path, self.limit, self.per_day = path, limit, per_day
        self.month, self.day = today.strftime("%Y-%m"), today.isoformat()
        data = json.loads(path.read_text() or "{}") if path.exists() else {}
        if "manad" in data:
            self.used = int(data.get("anvant", 0)) if data.get("manad") == self.month else 0
            self.used_today = int(data.get("idag", 0)) if data.get("dag") == self.day else 0
        else:  # äldre format: {"ÅÅÅÅ-MM": antal}
            self.used, self.used_today = int(data.get(self.month, 0)), 0

    @property
    def month_left(self) -> bool:
        return self.used < self.limit

    @property
    def day_left(self) -> bool:
        return self.per_day is None or self.used_today < self.per_day

    def take(self) -> bool:
        if not (self.month_left and self.day_left):
            return False
        self.used += 1
        self.used_today += 1
        return True

    def refund(self) -> None:
        """Ge tillbaka en sökning som misslyckades (SerpApi debiterar inte felaktiga anrop)."""
        self.used = max(0, self.used - 1)
        self.used_today = max(0, self.used_today - 1)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {"manad": self.month, "anvant": self.used, "dag": self.day, "idag": self.used_today}
        self.path.write_text(json.dumps(data) + "\n")


def with_place(query: str, place: str) -> str:
    return query if place.lower() in query.lower() else f"{query} {place}"


ACCOUNT_URL = "https://serpapi.com/account.json"


def searches_left(s: requests.Session, key: str) -> int | None:
    """Hur många sökningar som finns kvar på kontot denna månad (kontoanropet är gratis)."""
    try:
        r = s.get(ACCOUNT_URL, params={"api_key": key}, timeout=30)
        if not r.ok:
            return None
        left = r.json().get("total_searches_left", r.json().get("plan_searches_left"))
        return int(left) if left is not None else None
    except (requests.RequestException, ValueError, TypeError):
        return None


def daily_quota(per_day: int, left: int | None, today: date) -> int:
    """Sprid kontots återstående sökningar jämnt över resten av månaden, högst `per_day` per dag."""
    if left is None:
        return per_day
    next_month = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
    days_left = (next_month - today).days
    return max(0, min(per_day, left, -(-left // days_left)))  # avrundat uppåt


def todays_searches(queries: list[str], places: list[str], n: int, today: date) -> list[str]:
    """Roterar genom alla kombinationer av fras och ort, n nya per dag."""
    combos = [with_place(q, p) for p in places for q in queries]
    combos = list(dict.fromkeys(combos))
    if not combos:
        return []
    start = today.toordinal() * n
    return [combos[(start + i) % len(combos)] for i in range(min(n, len(combos)))]


def fetch(opts: dict, default_place: str, state_dir: str = "data") -> list[Job]:
    key = os.getenv("SERPAPI_KEY")
    if not key:
        raise RuntimeError("sätt SERPAPI_KEY som secret (gratis på serpapi.com)")
    queries = [
        with_year(str(q)) for q in opts.get("sokningar") or ["summer internship ÅÅÅÅ", "sommarjobb student"]
    ]
    # Google Jobs har ingen svensk version hos SerpApi, så `location` styr svagt. Orten i själva
    # frasen gör att Google letar där. Flera orter roteras tillsammans med fraserna.
    places = [str(p) for p in opts.get("orter") or [default_place]]
    per_day = int(opts.get("sokningar_per_dag", 1))
    max_pages = max(1, int(opts.get("sidor_per_sokning", 1)))
    today = date.today()
    budget = Budget(
        Path(state_dir) / "serpapi_usage.json",
        int(opts.get("max_sokningar_per_manad", 90)),
        per_day=per_day,
    )

    s = session()
    # Läs hur många sökningar kontot har kvar, så att bevakaren aldrig tar slut på kvoten
    # mitt i månaden oavsett om kontot har 100 eller 250 gratissökningar.
    quota = daily_quota(per_day, searches_left(s, key), today)
    if quota < per_day:
        log.info("google_jobs: kontot har få sökningar kvar, gör %d i dag", quota)
    budget.per_day = min(per_day, quota + budget.used_today)

    jobs: dict[str, Job] = {}
    try:
        for q in todays_searches(queries, places, quota, today):
            city = next((p for p in places if p.lower() in q.lower()), default_place)
            location = opts.get("plats") or SERPAPI_LOCATIONS.get(city.lower(), f"{city}, Sweden")
            token: str | None = None
            for _page in range(max_pages):
                if not budget.take():
                    if budget.month_left:
                        log.info("google_jobs: dagens sökningar är redan gjorda, hoppar över")
                    else:
                        log.info("google_jobs: månadens gratissökningar är slut, hoppar över")
                    return list(jobs.values())
                params = {
                    "engine": "google_jobs",
                    "q": q,
                    "location": location,
                    "hl": opts.get("sprak", "sv"),
                    # Inget "gl": SerpApis Google Jobs godtar inte "se". Platsen räcker.
                    "api_key": key,
                }
                if token:
                    params["next_page_token"] = token
                r = s.get(URL, params=params, timeout=60)
                if not r.ok:
                    budget.refund()
                    # Inte raise_for_status(): dess felmeddelande innehåller adressen med api_key.
                    raise RuntimeError(f"SerpApi svarade {r.status_code} {r.reason}: {_error_text(r)}")
                data = r.json()
                found = parse(data)
                log.info("google_jobs: %r gav %d annonser %s", q, len(found), data.get("error") or "")
                for j in found:
                    jobs.setdefault(j.key, j)
                token = (data.get("serpapi_pagination") or {}).get("next_page_token")
                if not token or len(found) < 10:
                    break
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
