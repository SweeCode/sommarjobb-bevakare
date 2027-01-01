"""Rekryteringssystem som många företag använder och som har öppna JSON-flöden.

I config listar man företagens "slug", dvs. namnet i deras karriärsidas adress:
  greenhouse:      boards.greenhouse.io/<slug>
  lever:           jobs.lever.co/<slug>  (eller jobs.eu.lever.co/<slug>, skriv då "eu:<slug>")
  smartrecruiters: jobs.smartrecruiters.com/<slug>
  teamtailor:      <slug>.teamtailor.com eller egen domän, t.ex. "career.foretag.se"
  recruitee:       <slug>.recruitee.com
  workday:         hela adressen till sidan, t.ex. https://foretag.wd3.myworkdayjobs.com/Careers
  ashby:           jobs.ashbyhq.com/<slug>
  workable:        apply.workable.com/<slug>
  eightfold:       karriärsidans värd, t.ex. "jobs.ericsson.com" (Eightfold, används av bl.a. Ericsson)
"""

from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import date
from email.utils import parsedate_to_datetime
from functools import partial

import requests

from ..models import Job
from ..season import with_year
from .http import parse_date, session, strip_html


def greenhouse(slug: str) -> list[Job]:
    r = session().get(
        f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", params={"content": "true"}, timeout=30
    )
    r.raise_for_status()
    company = slug
    out = []
    for j in r.json().get("jobs", []):
        company = j.get("company_name") or company
        out.append(
            Job(
                source="greenhouse",
                id=f"{slug}:{j['id']}",
                title=j.get("title", ""),
                company=company,
                url=j.get("absolute_url", ""),
                location=(j.get("location") or {}).get("name", ""),
                description=strip_html(j.get("content")),
                published=parse_date(j.get("updated_at")),
            )
        )
    return out


def lever(slug: str) -> list[Job]:
    host = "api.lever.co"
    if slug.startswith("eu:"):
        host, slug = "api.eu.lever.co", slug[3:]
    r = session().get(f"https://{host}/v0/postings/{slug}", params={"mode": "json"}, timeout=30)
    r.raise_for_status()
    out = []
    for j in r.json():
        cats = j.get("categories") or {}
        locs = cats.get("allLocations") or [cats.get("location") or ""]
        out.append(
            Job(
                source="lever",
                id=f"{slug}:{j['id']}",
                title=j.get("text", ""),
                company=slug,
                url=j.get("hostedUrl", ""),
                location=", ".join(loc for loc in locs if loc),
                description=" ".join(
                    filter(
                        None,
                        [
                            cats.get("commitment"),
                            cats.get("team"),
                            j.get("descriptionPlain"),
                            j.get("additionalPlain"),
                        ],
                    )
                ),
                published=parse_date(j.get("createdAt")),
            )
        )
    return out


def smartrecruiters(slug: str) -> list[Job]:
    s = session()
    out, offset = [], 0
    while True:
        r = s.get(
            f"https://api.smartrecruiters.com/v1/companies/{slug}/postings",
            params={"limit": 100, "offset": offset},
            timeout=30,
        )
        r.raise_for_status()
        data = r.json()
        for j in data.get("content", []):
            loc = j.get("location") or {}
            out.append(
                Job(
                    source="smartrecruiters",
                    id=f"{slug}:{j['id']}",
                    title=j.get("name", ""),
                    company=(j.get("company") or {}).get("name") or slug,
                    url=f"https://jobs.smartrecruiters.com/{slug}/{j['id']}",
                    location=", ".join(
                        x for x in [loc.get("city"), loc.get("region"), loc.get("country")] if x
                    ),
                    description=" ".join(
                        filter(
                            None,
                            [
                                (j.get("experienceLevel") or {}).get("label"),
                                (j.get("typeOfEmployment") or {}).get("label"),
                                (j.get("function") or {}).get("label"),
                            ],
                        )
                    ),
                    published=parse_date(j.get("releasedDate")),
                )
            )
        offset += 100
        if offset >= data.get("totalFound", 0) or not data.get("content"):
            break
    # Listan saknar annonstext. Hämta den bara för studentroller, så blir det få anrop.
    for job in out:
        if STUDENT_TITLE.search(job.title.lower()):
            try:
                pid = job.id.split(":", 1)[1]
                d = s.get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{pid}", timeout=30)
                d.raise_for_status()
                sections = (d.json().get("jobAd") or {}).get("sections") or {}
                job.description += " " + " ".join(
                    strip_html((v or {}).get("text")) for v in sections.values()
                )
            except Exception:
                pass
    return out


STUDENT_TITLE = re.compile(
    r"\bintern(?!al)|summer|sommar|trainee|student|thesis|exjobb|examensarbete|praktik|graduate|\b20\d\d\b"
)


def teamtailor(domain: str) -> list[Job]:
    host = domain if "." in domain else f"{domain}.teamtailor.com"
    r = session().get(f"https://{host}/jobs.rss", timeout=30, headers={"Accept": "application/rss+xml"})
    r.raise_for_status()
    root = ET.fromstring(r.content)
    company = (root.findtext("channel/title") or domain).strip()
    out = []
    for item in root.iter("item"):
        link = (item.findtext("link") or "").strip()
        loc = ", ".join(
            dict.fromkeys(
                (e.text or "").strip()
                for e in item.iter()
                if e.tag.split("}")[-1] in ("city", "country") and (e.text or "").strip()
            )
        )
        out.append(
            Job(
                source="teamtailor",
                id=f"{host}:{item.findtext('guid') or link}",
                title=(item.findtext("title") or "").strip(),
                company=company,
                url=link,
                location=loc.strip(),
                description=strip_html(item.findtext("description")),
                published=parse_date(_rfc822(item.findtext("pubDate"))),
            )
        )
    return out


def _rfc822(s: str | None) -> str | None:
    if not s:
        return None
    try:
        return parsedate_to_datetime(s).isoformat()
    except (TypeError, ValueError):
        return None


_WD = re.compile(r"https://([^.]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([^/?#]+)")


WORKDAY_SEARCHES = (
    "intern",
    "internship",
    "summer",
    "sommar",
    "sommarjobb",
    "trainee",
    "student",
    "graduate",
    "praktik",
    "ÅÅÅÅ",
)


WORKDAY_PAUSE = 1.5  # sekunder mellan anrop; Workday svarar 429 om man frågar för tätt


def _polite(call: Callable[[], requests.Response], tries: int = 4) -> requests.Response:
    """Pausar före varje Workday-anrop och väntar ut 429 (Too Many Requests)."""
    r: requests.Response | None = None
    for attempt in range(tries):
        time.sleep(WORKDAY_PAUSE)
        r = call()
        if r.status_code != 429:
            return r
        wait = r.headers.get("Retry-After", "")
        time.sleep(float(wait) if wait.isdigit() else 10 * (attempt + 1))
    assert r is not None
    return r


def workday(
    url: str, search_texts: tuple[str, ...] = WORKDAY_SEARCHES, max_per_search: int = 100
) -> list[Job]:
    m = _WD.match(url)
    if not m:
        raise ValueError(f"Känner inte igen Workday-adressen: {url}")
    tenant, wd, site = m.groups()
    base = f"https://{tenant}.{wd}.myworkdayjobs.com"
    api = f"{base}/wday/cxs/{tenant}/{site}"
    s = session()
    jobs: dict[str, Job] = {}
    for text in map(with_year, search_texts):
        offset = 0
        while offset < max_per_search:
            body = {"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": text}
            r = _polite(partial(s.post, f"{api}/jobs", json=body, timeout=30))
            r.raise_for_status()
            postings = r.json().get("jobPostings", [])
            for j in postings:
                path = j.get("externalPath", "")
                job = Job(
                    source="workday",
                    id=f"{tenant}:{path}",
                    title=j.get("title", ""),
                    company=tenant,
                    url=f"{base}/{site}{path}",
                    location=j.get("locationsText", ""),
                    description=" ".join(j.get("bulletFields") or []),
                )
                jobs.setdefault(job.key, job)
            if len(postings) < 20:
                break
            offset += 20
    # Listan saknar annonstext och visar ofta bara "3 Locations". Hämta detaljer för
    # studentroller så att ort och innehåll kan bedömas.
    for job in jobs.values():
        if not STUDENT_TITLE.search(job.title.lower()):
            continue
        try:
            path = job.id.split(":", 1)[1]
            d = _polite(partial(s.get, f"{api}{path}", timeout=30))
            d.raise_for_status()
            info = d.json().get("jobPostingInfo") or {}
            locs = [info.get("location") or "", *(info.get("additionalLocations") or [])]
            job.location = ", ".join(x for x in locs if x) or job.location
            job.description += " " + strip_html(info.get("jobDescription"))
            job.company = (d.json().get("hiringOrganization") or {}).get("name") or job.company
            job.published = parse_date(info.get("startDate")) or job.published
            job.deadline = parse_date(info.get("endDate")) or job.deadline
        except Exception:
            pass
    return list(jobs.values())


def ashby(slug: str) -> list[Job]:
    r = session().get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}", timeout=30)
    r.raise_for_status()
    out = []
    for j in r.json().get("jobs", []):
        if j.get("isListed") is False:
            continue
        addr = (j.get("address") or {}).get("postalAddress") or {}
        locs = [j.get("location") or ""]
        locs += [(x or {}).get("location") or "" for x in j.get("secondaryLocations") or []]
        locs += [addr.get("addressLocality") or "", addr.get("addressCountry") or ""]
        out.append(
            Job(
                source="ashby",
                id=f"{slug}:{j.get('id')}",
                title=j.get("title", ""),
                company=slug,
                url=j.get("jobUrl") or f"https://jobs.ashbyhq.com/{slug}/{j.get('id')}",
                location=", ".join(dict.fromkeys(x for x in locs if x))
                + (" remote" if j.get("isRemote") else ""),
                description=" ".join(
                    filter(
                        None,
                        [
                            j.get("employmentType"),
                            j.get("department"),
                            j.get("team"),
                            j.get("descriptionPlain"),
                        ],
                    )
                ),
                published=parse_date(j.get("publishedAt")),
            )
        )
    return out


def workable(slug: str) -> list[Job]:
    r = session().get(
        f"https://apply.workable.com/api/v1/widget/accounts/{slug}", params={"details": "true"}, timeout=30
    )
    r.raise_for_status()
    data = r.json()
    company = data.get("name") or slug
    out = []
    for j in data.get("jobs", []):
        locs = [
            ", ".join(x for x in [loc.get("city"), loc.get("country")] if x)
            for loc in j.get("locations") or []
        ]
        locs.append(", ".join(x for x in [j.get("city"), j.get("country")] if x))
        out.append(
            Job(
                source="workable",
                id=f"{slug}:{j.get('shortcode')}",
                title=j.get("title", ""),
                company=company,
                url=j.get("url") or j.get("shortlink") or "",
                location="; ".join(dict.fromkeys(x for x in locs if x))
                + (" remote" if j.get("telecommuting") else ""),
                description=" ".join(
                    filter(
                        None,
                        [j.get("employment_type"), j.get("department"), strip_html(j.get("description"))],
                    )
                ),
                published=parse_date(j.get("published_on")),
            )
        )
    return out


def _epoch_seconds(v: object) -> date | None:
    return parse_date(v * 1000) if isinstance(v, (int, float)) else parse_date(v)


EIGHTFOLD_SEARCHES = ("intern", "summer", "student", "trainee", "graduate")


def eightfold(host: str, search_texts: tuple[str, ...] = EIGHTFOLD_SEARCHES) -> list[Job]:
    """Eightfold-karriärsidor (t.ex. jobs.ericsson.com). Skriv "värd" eller "värd|domän"."""
    host, _, domain = host.partition("|")
    domain = domain or re.sub(r"^(jobs|careers|career|karriar)\.", "", host)
    s = session()
    jobs: dict[str, Job] = {}
    for text in search_texts:
        start = 0
        while start < 200:
            params: dict[str, str | int] = {
                "domain": domain,
                "start": start,
                "num": 10,
                "query": text,
                "location": "Sweden",
            }
            r = s.get(f"https://{host}/api/apply/v2/jobs", params=params, timeout=30)
            r.raise_for_status()
            positions = r.json().get("positions") or []
            for p in positions:
                locs = p.get("locations") or [p.get("location") or ""]
                job = Job(
                    source="eightfold",
                    id=f"{host}:{p.get('id')}",
                    title=p.get("name", ""),
                    company=domain.split(".")[0].capitalize(),
                    url=p.get("canonicalPositionUrl") or f"https://{host}/careers/job/{p.get('id')}",
                    location="; ".join(x for x in locs if x),
                    description=" ".join(
                        filter(
                            None,
                            [
                                p.get("department"),
                                p.get("business_unit"),
                                strip_html(p.get("job_description")),
                            ],
                        )
                    ),
                    published=_epoch_seconds(p.get("t_create")),
                )
                jobs.setdefault(job.key, job)
            if len(positions) < 10:
                break
            start += 10
    return list(jobs.values())


def recruitee(slug: str) -> list[Job]:
    r = session().get(f"https://{slug}.recruitee.com/api/offers/", timeout=30)
    r.raise_for_status()
    out = []
    for j in r.json().get("offers", []):
        loc = ", ".join(x for x in [j.get("city"), j.get("country")] if x) or j.get("location", "")
        out.append(
            Job(
                source="recruitee",
                id=f"{slug}:{j['id']}",
                title=j.get("title", ""),
                company=j.get("company_name") or slug,
                url=j.get("careers_url") or j.get("careers_apply_url", ""),
                location=loc + (" remote" if j.get("remote") else ""),
                description=strip_html(" ".join(filter(None, [j.get("description"), j.get("requirements")]))),
                published=parse_date(j.get("published_at")),
                deadline=parse_date(j.get("close_at")),
            )
        )
    return out


FETCHERS = {
    "greenhouse": greenhouse,
    "lever": lever,
    "smartrecruiters": smartrecruiters,
    "teamtailor": teamtailor,
    "workday": workday,
    "recruitee": recruitee,
    "ashby": ashby,
    "workable": workable,
    "eightfold": eightfold,
}
