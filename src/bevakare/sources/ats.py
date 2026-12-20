"""Rekryteringssystem som många företag använder och som har öppna JSON-flöden.

I config listar man företagens "slug", dvs. namnet i deras karriärsidas adress:
  greenhouse:      boards.greenhouse.io/<slug>
  lever:           jobs.lever.co/<slug>  (eller jobs.eu.lever.co/<slug>, skriv då "eu:<slug>")
  smartrecruiters: jobs.smartrecruiters.com/<slug>
  teamtailor:      <slug>.teamtailor.com eller egen domän, t.ex. "career.foretag.se"
  recruitee:       <slug>.recruitee.com
  workday:         hela adressen till sidan, t.ex. https://foretag.wd3.myworkdayjobs.com/Careers
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from ..models import Job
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
    r"intern|summer|sommar|trainee|student|thesis|exjobb|examensarbete|praktik|graduate"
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


WORKDAY_SEARCHES = ("intern", "summer", "sommar", "trainee", "student")


def workday(url: str, search_texts: tuple[str, ...] = WORKDAY_SEARCHES) -> list[Job]:
    m = _WD.match(url)
    if not m:
        raise ValueError(f"Känner inte igen Workday-adressen: {url}")
    tenant, wd, site = m.groups()
    api = f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs"
    s = session()
    jobs: dict[str, Job] = {}
    for text in search_texts:
        r = s.post(api, json={"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": text}, timeout=30)
        r.raise_for_status()
        for j in r.json().get("jobPostings", []):
            path = j.get("externalPath", "")
            job = Job(
                source="workday",
                id=f"{tenant}:{path}",
                title=j.get("title", ""),
                company=tenant,
                url=f"https://{tenant}.{wd}.myworkdayjobs.com/{site}{path}",
                location=j.get("locationsText", ""),
                description=" ".join(j.get("bulletFields") or []),
            )
            jobs.setdefault(job.key, job)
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
}
