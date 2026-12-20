"""Arbetsförmedlingens öppna annons-API (JobTech JobSearch). Kräver ingen nyckel."""

from __future__ import annotations

from datetime import datetime, timedelta

from ..config import Config
from ..models import Job
from ..taxonomy import JOB_TYPE_QUERIES
from .http import parse_date, session

URL = "https://jobsearch.api.jobtechdev.se/search"
PAGE = 100


def build_queries(cfg: Config) -> list[str]:
    qs: list[str] = []
    for t in cfg.jobbtyper:
        qs += JOB_TYPE_QUERIES.get(t, [t])
    qs += (
        cfg.kallor.get("jobtech", {}).get("extra_fragor", [])
        if isinstance(cfg.kallor.get("jobtech"), dict)
        else []
    )
    return list(dict.fromkeys(qs))


def fetch(cfg: Config) -> list[Job]:
    opts = cfg.kallor.get("jobtech", True)
    if opts is False:
        return []
    opts = opts if isinstance(opts, dict) else {}
    days = int(opts.get("dagar_bakat", 120))
    max_per_query = int(opts.get("max_per_fraga", 500))
    since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%dT00:00:00")

    s = session()
    jobs: dict[str, Job] = {}
    for q in build_queries(cfg):
        offset = 0
        while offset < max_per_query:
            params: dict[str, str | int] = {"q": q, "limit": PAGE, "offset": offset, "published-after": since}
            if opts.get("regioner"):
                params["region"] = str(opts["regioner"])
            r = s.get(URL, params=params, timeout=30)
            r.raise_for_status()
            hits = r.json().get("hits", [])
            for h in hits:
                job = _to_job(h)
                jobs.setdefault(job.key, job)
            if len(hits) < PAGE:
                break
            offset += PAGE
    return list(jobs.values())


def _to_job(h: dict) -> Job:
    addr = h.get("workplace_address") or {}
    loc = ", ".join(
        x
        for x in [addr.get("municipality") or addr.get("city"), addr.get("region"), addr.get("country")]
        if x
    )
    app = h.get("application_details") or {}
    url = (
        h.get("webpage_url")
        or app.get("url")
        or f"https://arbetsformedlingen.se/platsbanken/annonser/{h.get('id')}"
    )
    return Job(
        source="jobtech",
        id=str(h.get("id")),
        title=h.get("headline") or "",
        company=(h.get("employer") or {}).get("name") or "",
        url=url,
        location=loc,
        description=" ".join(
            filter(
                None,
                [
                    (h.get("description") or {}).get("text"),
                    "anställningsform: " + ((h.get("employment_type") or {}).get("label") or ""),
                    (h.get("duration") or {}).get("label"),
                ],
            )
        ),
        deadline=parse_date(h.get("application_deadline")),
        published=parse_date(h.get("publication_date")),
    )
