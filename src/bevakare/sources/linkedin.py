"""LinkedIn som källa, på två sätt.

1. mejl (rekommenderat, på som standard när det är konfigurerat):
   Skapa jobbaviseringar på LinkedIn (t.ex. "summer internship" i Stockholm, dagligen).
   Bevakaren läser aviseringsmejlen via IMAP och tar med jobben. Följer LinkedIns villkor.

2. direkt (avstängt som standard):
   Läser LinkedIns publika jobbsökning (samma sida som visas för utloggade besökare).
   OBS: automatisk hämtning bryter mot LinkedIns användarvillkor, blockeras ofta från
   molnservrar som GitHub Actions och kan sluta fungera när LinkedIn ändrar sidan.
   Använd på egen risk.
"""

from __future__ import annotations

import contextlib
import email
import email.utils
import html as htmllib
import imaplib
import os
import re
import time
from datetime import date, timedelta
from email.message import Message

import requests

from ..models import Job
from .http import parse_date, strip_html

JOB_ID = re.compile(r"linkedin\.com/(?:comm/)?jobs/view/(\d+)")


# ---------------------------------------------------------------- 1. mejl
def has_credentials() -> bool:
    return bool(
        (os.getenv("IMAP_USER") or os.getenv("SMTP_USER"))
        and (os.getenv("IMAP_PASSWORD") or os.getenv("SMTP_PASSWORD"))
    )


def fetch_from_email(opts: dict) -> list[Job]:
    user = os.getenv("IMAP_USER") or os.getenv("SMTP_USER")
    pw = os.getenv("IMAP_PASSWORD") or os.getenv("SMTP_PASSWORD")
    if not (user and pw):
        raise RuntimeError("sätt IMAP_USER och IMAP_PASSWORD (Gmail app-lösenord) som secrets")
    host = os.getenv("IMAP_HOST", "imap.gmail.com")
    days = int(opts.get("dagar_bakat", 3))
    sender = opts.get("avsandare", "jobalerts-noreply@linkedin.com")
    since = (date.today() - timedelta(days=days)).strftime("%d-%b-%Y")

    jobs: dict[str, Job] = {}
    with imaplib.IMAP4_SSL(host) as m:
        m.login(user, pw)
        m.select(opts.get("mapp", "INBOX"), readonly=True)
        _, data = m.search(None, f'(FROM "{sender}" SINCE {since})')
        for num in data[0].split():
            _, msg_data = m.fetch(num, "(BODY.PEEK[])")
            first = msg_data[0]
            if not isinstance(first, tuple):
                continue
            msg = email.message_from_bytes(first[1])
            for j in parse_alert_email(msg):
                jobs.setdefault(j.key, j)
    return list(jobs.values())


def _part(msg: Message, ctype: str) -> str:
    for part in msg.walk():
        if part.get_content_type() == ctype:
            payload = part.get_payload(decode=True)
            if not isinstance(payload, bytes):
                return ""
            return payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    return ""


def parse_alert_email(msg: Message) -> list[Job]:
    received: date | None = None
    with contextlib.suppress(TypeError, ValueError):
        received = email.utils.parsedate_to_datetime(msg.get("Date", "")).date()
    jobs = _parse_plain(_part(msg, "text/plain"), received)
    if not jobs:
        jobs = _parse_html(_part(msg, "text/html"), received)
    return jobs


def _parse_plain(text: str, received: date | None) -> list[Job]:
    """Textdelen av LinkedIns mejl ser ut ungefär så här för varje jobb:

    Summer Intern 2027
    Företaget AB
    Stockholm, Stockholms län, Sverige
    Visa jobb: https://www.linkedin.com/comm/jobs/view/1234567890/?...
    """
    jobs: list[Job] = []
    block: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        m = JOB_ID.search(line)
        if m:
            lines = [ln for ln in block if not set(ln) <= set("-_=*")]
            title, company, loc = ([*lines[-3:], "", "", ""])[:3]
            if title:
                jobs.append(_job(m.group(1), title, company, loc, received))
            block = []
        elif line:
            block.append(line)
            block = block[-6:]
    return jobs


def _parse_html(html: str, received: date | None) -> list[Job]:
    found: dict[str, list[str]] = {}
    for href, inner in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', html, flags=re.S | re.I):
        m = JOB_ID.search(htmllib.unescape(href))
        if not m:
            continue
        txt = strip_html(inner)
        if txt:
            found.setdefault(m.group(1), [])
            if txt not in found[m.group(1)]:
                found[m.group(1)].append(txt)
    jobs = []
    for jid, texts in found.items():
        # Första länktexten är oftast titeln, ibland följd av "Företag · Ort"
        title = texts[0]
        rest = texts[1] if len(texts) > 1 else ""
        company, _, loc = rest.partition("·")
        jobs.append(_job(jid, title, company.strip(), loc.strip(), received))
    return jobs


def _job(jid: str, title: str, company: str, loc: str, received: date | None) -> Job:
    return Job(
        source="linkedin",
        id=jid,
        title=title,
        company=company,
        location=loc,
        url=f"https://www.linkedin.com/jobs/view/{jid}/",
        published=received,
    )


# ---------------------------------------------------------------- 2. direkt
GUEST_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
CARD = re.compile(r"<li>(.*?)</li>", re.S)


def fetch_direct(opts: dict, default_places: list[str]) -> list[Job]:
    keywords = opts.get("sokord") or ["summer internship", "sommarjobb", "internship ÅÅÅÅ"]
    places = opts.get("platser") or default_places[:1] or ["Stockholm"]
    s = requests.Session()
    s.headers["User-Agent"] = (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )
    jobs: dict[str, Job] = {}
    for kw in keywords:
        for place in places:
            for start in range(0, int(opts.get("max_per_sokning", 50)), 25):
                params = {
                    "keywords": kw,
                    "location": place,
                    "start": start,
                    "f_TPR": f"r{int(opts.get('dagar_bakat', 7)) * 86400}",
                }
                if opts.get("bara_praktik", True):
                    params["f_E"] = "1"  # erfarenhetsnivå: internship
                r = s.get(GUEST_URL, params=params, timeout=30)
                if r.status_code in (429, 999):
                    raise RuntimeError(f"LinkedIn blockerade förfrågan ({r.status_code})")
                r.raise_for_status()
                got = parse_guest_html(r.text)
                for j in got:
                    jobs.setdefault(j.key, j)
                if len(got) < 25:
                    break
                time.sleep(2)
    return list(jobs.values())


def _first(pattern: str, s: str) -> str:
    m = re.search(pattern, s, re.S)
    return strip_html(m.group(1)) if m else ""


def parse_guest_html(html: str) -> list[Job]:
    out = []
    for card in CARD.findall(html):
        jid = re.search(r"jobPosting:(\d+)", card) or JOB_ID.search(card)
        if not jid:
            continue
        out.append(
            Job(
                source="linkedin",
                id=jid.group(1),
                title=_first(r"base-search-card__title[^>]*>(.*?)</h3>", card),
                company=_first(r"base-search-card__subtitle[^>]*>(.*?)</h4>", card),
                location=_first(r"job-search-card__location[^>]*>(.*?)</span>", card),
                url=f"https://www.linkedin.com/jobs/view/{jid.group(1)}/",
                published=parse_date(_first(r'<time[^>]*datetime="([^"]+)"', card) or None),
            )
        )
    return out
