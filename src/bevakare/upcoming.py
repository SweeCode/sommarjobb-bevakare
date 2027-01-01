"""Kommande jobb: roller som har en sida men där ansökan inte har öppnat än.

Vid varje körning:
1. Hittar nya kandidater. Dels sidorna under `bevaka_sidor` och `kommande_oppningar` i config,
   dels annonser från källorna som skriver att ansökan öppnar senare ("ansökan öppnar 12 januari").
2. Läser varje bevakad sida och bedömer om ansökan är öppen, inte öppen än eller stängd.
3. När en sida går från "inte öppen än" (eller stängd) till öppen, eller när datumet den själv
   angav har kommit, blir det en pling överst i utskicket: "Nu går det att söka".

Bevakningslistan sparas i `data/kommande.json` så att den följer med mellan körningarna.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path

from .config import Config
from .models import Job
from .sources.http import parse_date, session, strip_html

log = logging.getLogger(__name__)

NOT_YET = re.compile(
    r"(ansökan|ansökningar(na)?|ansökningsperioden|rekryteringen|programmet)\s+(öppnar|startar|börjar|öppnas)"
    r"|öppnar\s+(för\s+)?ansökning?(ar)?"
    r"|(applications?|the application period|recruitment)\s+(will\s+)?(open|opens|start|starts|begin|begins)"
    r"|(opens|open)\s+for\s+applications"
    r"|kommer\s+(snart|att)\s+(publiceras|öppna|läggas\s+ut)"
    r"|publiceras\s+(i|den|under)\s"
    r"|coming soon|not (yet )?open|inte (öppnat|öppen) (än|ännu)"
)
CLOSED = re.compile(
    r"ansökan\s+(är\s+)?stängd|ansökningstiden\s+har\s+(gått\s+ut|passerat)|applications?\s+(are\s+|is\s+)?(now\s+)?closed"
    r"|no longer accepting|inte längre aktiv|annonsen har (gått ut|avpublicerats)|position (has been )?filled"
)
OPEN = re.compile(
    r"ansök\s+(nu|här|idag|senast)|sök\s+(nu|här|tjänsten)|apply\s+(now|here|today|by|before)"
    r"|skicka in din ansökan|submit your application|application deadline"
    r"|sista ansökningsdag|ansökningsformulär"
    r"|ansökan är öppen|applications? (are |is )?(now )?open\b"
)

MONTHS = {
    "jan": 1, "januari": 1, "january": 1, "feb": 2, "februari": 2, "february": 2, "mar": 3, "mars": 3,
    "march": 3, "apr": 4, "april": 4, "maj": 5, "may": 5, "jun": 6, "juni": 6, "june": 6, "jul": 7,
    "juli": 7, "july": 7, "aug": 8, "augusti": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "okt": 10, "oct": 10, "oktober": 10, "october": 10, "nov": 11, "november": 11, "dec": 12,
    "december": 12,
}  # fmt: skip
_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
_DATE_DM = re.compile(rf"\b(\d{{1,2}})(?:e|:e|st|nd|rd|th)?\s+({_MONTH})\.?(?:\s+(\d{{4}}))?\b")
_DATE_MD = re.compile(rf"\b({_MONTH})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?(?:\s+(\d{{4}}))?\b")
_DATE_ISO = re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)\b")
_MONTH_ONLY = re.compile(
    rf"\b(?:i|in|under|during|early|late|början av|slutet av)\s+({_MONTH})\b(?:\s+(\d{{4}}))?"
)

MAX_PAGES = 40  # högst så många sidor läses per körning
FORGET_AFTER = timedelta(days=150)  # upptäckta kandidater glöms om inget händer


@dataclass
class Watch:
    url: str
    company: str = ""
    title: str = ""
    origin: str = "config"  # config | upptäckt
    status: str = "okänd"  # okänd | inte öppen än | öppen | stängd
    opens: str = ""  # ÅÅÅÅ-MM-DD om sidan eller config angav ett datum
    closes: str = ""
    first_seen: str = ""
    last_checked: str = ""
    failures: int = 0
    notified: str = ""  # datum då plingen skickades
    history: list[str] = field(default_factory=list)


def _year_for(month: int, day: int, today: date, year: str | None) -> date | None:
    try:
        if year:
            return date(int(year), month, day)
        d = date(today.year, month, day)
        # Utan årtal: ett datum som passerat för mer än en månad sedan gäller nästa år.
        return d if d >= today - timedelta(days=31) else date(today.year + 1, month, day)
    except ValueError:
        return None


def find_date(text: str, today: date) -> date | None:
    """Första datum i texten, t.ex. "12 januari", "January 12, 2027", "2027-01-12" eller "i februari"."""
    text = text.lower()
    best: tuple[int, date] | None = None
    for m in _DATE_ISO.finditer(text):
        d = parse_date(m.group(0))
        if d and (best is None or m.start() < best[0]):
            best = (m.start(), d)
    for m in _DATE_DM.finditer(text):
        d = _year_for(MONTHS[m.group(2)], int(m.group(1)), today, m.group(3))
        if d and (best is None or m.start() < best[0]):
            best = (m.start(), d)
    for m in _DATE_MD.finditer(text):
        d = _year_for(MONTHS[m.group(1)], int(m.group(2)), today, m.group(3))
        if d and (best is None or m.start() < best[0]):
            best = (m.start(), d)
    if best is None:
        mo = _MONTH_ONLY.search(text)
        if mo:
            d = _year_for(MONTHS[mo.group(1)], 1, today, mo.group(2))
            if d:
                best = (mo.start(), d)
    return best[1] if best else None


def classify(text: str, today: date) -> tuple[str, date | None]:
    """Bedömer en sida: ("inte öppen än", datum) / ("öppen", None) / ("stängd", None) / ("okänd", None)."""
    t = text.lower()
    m = NOT_YET.search(t)
    if m:
        opens = find_date(t[m.start() : m.end() + 120], today)
        if opens and opens <= today:
            # Sidan säger att ansökan öppnade ett datum som redan varit: räknas som öppen om den
            # också har något att söka med, annars vet vi inte.
            return ("öppen" if OPEN.search(t) else "okänd"), opens
        return "inte öppen än", opens
    if CLOSED.search(t):
        return "stängd", None
    if OPEN.search(t):
        return "öppen", None
    return "okänd", None


class WatchList:
    def __init__(self, path: Path):
        self.path = path
        self.items: dict[str, Watch] = {}
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8") or "{}")
            for url, d in raw.items():
                self.items[url] = Watch(**{k: v for k, v in d.items() if k in Watch.__dataclass_fields__})

    def add(self, w: Watch, today: date) -> Watch:
        cur = self.items.get(w.url)
        if cur is None:
            w.first_seen = w.first_seen or today.isoformat()
            self.items[w.url] = w
            return w
        # Config vinner över det som upptäckts, men ett datum som redan är känt behålls.
        for f in ("company", "title", "opens", "closes"):
            if getattr(w, f) and (w.origin == "config" or not getattr(cur, f)):
                setattr(cur, f, getattr(w, f))
        if w.origin == "config":
            cur.origin = "config"
        return cur

    def prune(self, today: date, config_urls: set[str]) -> None:
        keep = {}
        for url, w in self.items.items():
            closes = parse_date(w.closes)
            if closes and closes < today:
                continue
            if w.origin != "config" and w.notified:
                continue  # en upptäckt roll som plingat behöver inte bevakas mer
            if w.origin == "config" and url not in config_urls:
                continue  # borttagen ur config
            seen = parse_date(w.first_seen) or today
            if w.origin != "config" and today - seen > FORGET_AFTER and w.status != "inte öppen än":
                continue
            keep[url] = w
        self.items = keep

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {u: asdict(w) for u, w in sorted(self.items.items())}
        self.path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def config_watches(cfg: Config) -> list[Watch]:
    out = []
    for k in [*cfg.bevaka_sidor, *cfg.kommande]:
        url = str(k.get("url") or "").strip()
        if not url.startswith("https://"):
            continue
        out.append(
            Watch(
                url=url,
                company=str(k.get("foretag") or ""),
                title=str(k.get("roll") or ""),
                origin="config",
                opens=str(k.get("datum") or ""),
                closes=str(k.get("stanger") or ""),
            )
        )
    return out


def discover(jobs: list[Job], today: date) -> list[Watch]:
    """Annonser (redan bedömda som relevanta) som själva säger att ansökan öppnar senare."""
    out = []
    for j in jobs:
        if not j.url.startswith("https://"):
            continue
        status, opens = classify(j.text, today)
        if status == "inte öppen än":
            out.append(
                Watch(
                    url=j.url,
                    company=j.company,
                    title=j.title,
                    origin="upptäckt",
                    status=status,
                    opens=opens.isoformat() if opens else "",
                    closes=j.deadline.isoformat() if j.deadline else "",
                )
            )
            j.warnings.append(
                "ansökan har inte öppnat än"
                + (f" (öppnar {opens.isoformat()})" if opens else "")
                + ", bevakas och du får en pling när den öppnar"
            )
    return out


Fetch = Callable[[str], str]


def fetch_text(url: str) -> str:
    s = session()
    s.headers["Accept"] = "text/html,application/xhtml+xml"
    r = s.get(url, timeout=20)
    r.raise_for_status()
    return strip_html(re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", r.text))


def check(wl: WatchList, today: date, fetch: Fetch = fetch_text) -> list[Job]:
    """Läser de bevakade sidorna och returnerar en pling för varje som har öppnat."""
    plings: list[Job] = []
    order = sorted(wl.items.values(), key=lambda w: (w.origin != "config", w.last_checked))
    for w in order[:MAX_PAGES]:
        before = w.status
        try:
            status, opens = classify(fetch(w.url), today)
            w.failures = 0
        except Exception as e:
            w.failures += 1
            log.info("kommande: kunde inte läsa %s (%s)", w.url, type(e).__name__)
            status, opens = w.status, None
        w.last_checked = today.isoformat()
        if opens and (not w.opens or w.origin != "config"):
            w.opens = opens.isoformat()
        if status != before:
            w.history.append(f"{today.isoformat()} {before} -> {status}")
            w.history = w.history[-10:]
        w.status = status
        log.info(
            "kommande: %s %s -> %s%s",
            w.company or "",
            w.url,
            status,
            f" (öppnar {w.opens})" if w.opens else "",
        )
        opened = status == "öppen" and before in ("inte öppen än", "stängd")
        date_reached = bool(w.opens) and (parse_date(w.opens) or date.max) <= today and status != "stängd"
        if (opened or date_reached) and not w.notified:
            w.notified = today.isoformat()
            plings.append(_pling(w, opened))
    return plings


def _pling(w: Watch, confirmed: bool) -> Job:
    job = Job(
        source="kommande",
        id=w.url,
        title=f"Nu går det att söka: {w.title or w.company or 'bevakad sida'}",
        company=w.company,
        url=w.url,
        deadline=parse_date(w.closes),
    )
    job.score = 100.0
    job.reasons = [
        "sidan har öppnat för ansökan" if confirmed else f"ansökan skulle öppna {w.opens}, kolla sidan"
    ]
    return job


def render(wl: WatchList) -> str:
    waiting = [w for w in wl.items.values() if not w.notified]
    if not waiting:
        return ""
    lines = ["", "<details><summary>Bevakas: kommande jobb som inte öppnat än</summary>", ""]
    for w in sorted(waiting, key=lambda w: (w.opens or "9999", w.company)):
        when = f"öppnar {w.opens}" if w.opens else "datum okänt"
        name = (w.company + ": " if w.company else "") + (w.title or w.url)
        broken = f" · sidan gick inte att läsa {w.failures} gånger" if w.failures >= 3 else ""
        lines.append(f"- [{_esc(name)}]({w.url}) · {w.status} · {when}{broken}")
    lines.append("</details>")
    return "\n".join(lines) + "\n"


def _esc(s: str) -> str:
    return re.sub(r"([\[\]\\`*_])", r"\\\1", s)


def run(
    cfg: Config, matching: list[Job], state_dir: Path, today: date, fetch: Fetch = fetch_text
) -> tuple[list[Job], str]:
    """Hela steget: upptäck, bevaka, pinga. Returnerar (plingar, avsnitt till utskicket)."""
    wl = WatchList(state_dir / "kommande.json")
    cfg_watches = config_watches(cfg)
    for w in cfg_watches:
        wl.add(w, today)
    for w in discover(matching, today):
        wl.add(w, today)
    wl.prune(today, {w.url for w in cfg_watches})
    plings = check(wl, today, fetch)
    wl.save()
    return plings, render(wl)


def notified_urls(state_dir: Path) -> set[str]:
    """Sidor som redan plingat, så att datumpåminnelsen för samma sida inte kommer också."""
    return {u for u, w in WatchList(state_dir / "kommande.json").items.items() if w.notified}
