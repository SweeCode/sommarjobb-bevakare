from __future__ import annotations

import re
from datetime import date

from .config import Config
from .models import Job
from .season import season_year, with_year
from .taxonomy import (
    GENERIC_PROGRAM_TERMS,
    GRADUATE_WORDS,
    LATE_STUDY_HINTS,
    MERIT_CONTEXT,
    SENIOR_WORDS,
    TITLE_ONLY_TYPE_TERMS,
)
from .textmatch import _pattern, find_terms, has_any

REMOTE_WORDS = ["distans", "remote", "hybrid", "på distans", "work from home"]
# Platsuppgifter som inte säger något om orten (Workday skriver t.ex. "3 Locations").
VAGUE_LOCATION = re.compile(
    r"^\s*(\d+\s+locations?|multiple locations?|flera orter|various|several locations?)?\s*$"
)
# Regionala platsuppgifter som ofta täcker Stockholm (t.ex. "Nordics", "EMEA - Remote").
NORDIC_WORDS = ["nordic*", "nordics", "norden", "scandinavia", "skandinavien"]
SWEDEN_WORDS = ["sverige", "sweden", "län", "stockholm", "göteborg", "malmö", "uppsala"]

UNIVERSITY_ALIASES = {
    "kth": ["kth", "kungliga tekniska högskolan", "royal institute of technology"],
    "ltu": ["ltu", "luleå tekniska universitet", "luleå university of technology"],
    "chalmers": ["chalmers"],
    "lth": ["lth", "lunds tekniska högskola", "lund university", "lunds universitet"],
    "liu": ["liu", "linköpings universitet", "linköping university"],
    "uu": ["uppsala universitet", "uppsala university"],
    "su": ["stockholms universitet", "stockholm university"],
    "hhs": ["handelshögskolan i stockholm", "stockholm school of economics", "sse"],
    "umu": ["umeå universitet", "umeå university"],
}


# Platsbankens anställningsform. Den har hetat både "feriearbete" och "feriejobb".
PLATSBANKEN_SUMMER = "anställningsform: sommarjobb"
SHORT_TEXT = 200  # tecken. Kortare annonstext än så går inte att bedöma på innehållet.

# "termin 5, 6 eller 7", "årskurs 3", "åk 3-4", "third year": det lägsta talet är kravet.
_TERM = re.compile(r"\b(?:termin|semester)\s+(\d{1,2})\b|\b(\d)(?::e|:a|th|rd)\s+(?:terminen|semester)\b")
_YEAR = re.compile(
    r"\b(?:årskurs|åk|studieår)\s*(\d)\b|\b(\d)(?:nd|rd|th)[- ]year\b|\b(second|third|fourth|fifth)[- ]year\b"
)
_YEAR_WORDS = {"second": 2, "third": 3, "fourth": 4, "fifth": 5}
_DEGREE_REQUIRED = re.compile(
    r"\b(?:ska|måste) (?:du )?ha (?:en |avslutad |avlagd )[^.]{0,60}examen"
    r"|\bmust have (?:a|completed)[^.]{0,40}degree"
)


_GRADUATION = re.compile(
    r"\b(?:graduat\w+|expected graduation|(?:planerad |beräknad |förväntad )?examen)\b[^.\d]{0,30}"
    r"(20\d\d)(?:\s*(?:[-–/]|or|to|eller|till)\s*(20\d\d))?"
)
# Linjer som är treåriga. Övriga räknas som femåriga (civilingenjör).
THREE_YEAR = {"ekonomi", "nationalekonomi", "systemvetenskap", "statistik", "datavetenskap"}
_DEADLINE = re.compile(
    r"(?:application deadline|apply by|sista ansökningsdag|sista dag att ansöka|ansök senast)"
    r"\W{0,5}(?:är |den |is )?"
    r"(?:(20\d\d)-(\d\d)-(\d\d)|(\d{1,2})/(\d{1,2})[-/ ](20\d\d))"
)


def too_early_graduation(text: str, cfg: Config, today: date) -> str:
    """Orden som säger att man ska ta examen tidigare än vad årskursen medger, annars tomt."""
    length = 3 if cfg.linje in THREE_YEAR else 5
    own = season_year(today) + length - cfg.arskurs
    for m in _GRADUATION.finditer(text):
        if season_year(today) <= int(m[2] or m[1]) < own:
            return m[0]
    return ""


def deadline_in_text(text: str) -> date | None:
    m = _DEADLINE.search(text)
    if not m:
        return None
    try:
        return date(int(m[1]), int(m[2]), int(m[3])) if m[1] else date(int(m[6]), int(m[5]), int(m[4]))
    except ValueError:
        return None


def required_year(text: str) -> tuple[int, str] | None:
    """Lägsta årskurs som annonsen verkar kräva, och orden som säger det."""
    found: list[tuple[int, str]] = []
    for m in _TERM.finditer(text):
        found.append(((int(m[1] or m[2]) + 1) // 2, m[0]))
    for m in _YEAR.finditer(text):
        found.append((_YEAR_WORDS.get(m[3] or "") or int(m[1] or m[2]), m[0]))
    found = [f for f in found if 1 <= f[0] <= 5]
    return min(found) if found else None


def desc_type_hits(text: str, terms: list[str], window: int = 70) -> list[str]:
    """Jobbtyp-ord i brödtexten som inte står i ett merit-sammanhang."""
    if PLATSBANKEN_SUMMER in text:
        return ["sommarjobb (anställningsform)"]
    hits = []
    for t in terms:
        if t in TITLE_ONLY_TYPE_TERMS:
            continue
        for m in _pattern(t).finditer(text):
            ctx = text[max(0, m.start() - window) : m.end() + window]
            if not has_any(ctx, MERIT_CONTEXT):
                hits.append(t)
                break
    return hits


def _clean(s: str) -> str:
    return s.lower()


_FILLER = {
    "som",
    "till",
    "på",
    "hos",
    "i",
    "at",
    "in",
    "the",
    "med",
    "för",
    "och",
    "and",
    "student",
    "studenter",
}
_FILLER |= {
    "students",
    "program",
    "programme",
    "internship",
    "internships",
    "job",
    "jobs",
    "sommar",
    "summer",
}


def says_nothing_about_work(job: Job, title: str, cfg: Config, type_title: list[str]) -> bool:
    """Sant för "Sommarjobb 2027" utan text, falskt för "Sommarjobb som vaktmästare"."""
    if len(job.description.strip()) >= SHORT_TEXT:
        return False
    for t in [*type_title, *cfg.place_terms]:
        title = _pattern(t).sub(" ", title)
    known = _FILLER | set(_norm(job.company).split())
    return not [w for w in _norm(title).split() if w not in known and not w.isdigit()]


def _reject(job: Job, reason: str) -> bool:
    job.rejected = reason
    return False


TERM_WORDS = ["höst*", "vår", "våren", "vårterminen", "spring", "autumn", "fall", "termin*", "lia", "lia-*"]
SUMMER_WORDS = ["sommar*", "summer*", "semester*", "juni", "juli", "augusti", "june", "july", "august"]


def is_term_internship(title: str, jobbtyper: list[str]) -> bool:
    """Praktik/LIA som görs under terminen (höst/vår) och inte nämner sommaren."""
    if "exjobb" in jobbtyper or "deltid" in jobbtyper:
        return False
    praktik = has_any(title, ["praktik*", "lia", "lia-*", "internship*", "intern"])
    return praktik and has_any(title, TERM_WORDS) and not has_any(title, SUMMER_WORDS)


def evaluate(job: Job, cfg: Config, today: date) -> bool:
    """Bedömer en annons. Sätter score/reasons/warnings och returnerar om den ska visas.

    Poäng (högst först i utskicket):
      +3 per jobbtyp-ord i titeln (max 2), +1 om jobbtypen bara står i texten
      +2 per linje/kategori-ord i titeln, +0.5 per ord i texten (max 6)
      +1.5 om orten matchar, +0.5 om distans
      +3 favoritföretag, +2 om ditt universitet nämns
      +1 om sista ansökningsdag är inom en vecka
      -2 om annonsen verkar kräva att man kommit längre i studierna
    """
    title = _clean(job.title)
    text = job.text

    job.rejected = ""
    job.deadline = job.deadline or deadline_in_text(text)
    if job.deadline and job.deadline < today:
        return _reject(job, "sista ansökningsdag har passerat")
    years = [int(y) for y in re.findall(r"\b20\d\d\b", title)]
    if years and max(years) < season_year(today):
        # Google Jobs visar ibland kvar gamla annonser, t.ex. "Praktik vår 2026".
        return _reject(job, "gäller ett tidigare år")
    if cfg.uteslut_ord and has_any(title, cfg.uteslut_ord):
        return _reject(job, "uteslutet ord i titeln")
    if is_term_internship(title, cfg.jobbtyper):
        # "Praktik höst 2026 & vår 2027", "LIA-praktik": en del av utbildningen under terminen.
        return _reject(job, "praktik under terminen, inte sommar")

    # Jobbtypen kan stå i titeln eller i texten. I texten räknas den bara om den inte
    # står som merit ("erfarenhet från sommarjobb är meriterande").
    type_title = find_terms(title, cfg.type_terms)
    type_desc = [] if type_title else desc_type_hits(text, cfg.type_terms)
    type_any = type_title or type_desc
    if not type_any:
        return _reject(job, "inte en studentroll")
    if not type_title and has_any(title, SENIOR_WORDS):
        return _reject(job, "senior roll")
    if "trainee" not in cfg.jobbtyper and set(type_title) <= GENERIC_PROGRAM_TERMS:
        # Rubriken säger inte sommarjobb eller praktik: kolla att det inte är för färdigutbildade.
        if type_title and has_any(text, GRADUATE_WORDS):
            return _reject(job, "program för färdigutbildade")
        if _DEGREE_REQUIRED.search(text):
            return _reject(job, "kräver färdig examen")

    # Plats
    loc = _clean(job.location)
    place_hits = find_terms(loc, cfg.place_terms) if cfg.place_terms else ["(alla orter)"]
    vague = bool(VAGUE_LOCATION.match(loc))
    if not place_hits and vague:
        # Ingen ort i platsfältet: leta i titeln och texten i stället.
        place_hits = find_terms(text, cfg.place_terms)
    country_only = loc.strip(" ,") in {"sweden", "sverige", "se"}
    if not place_hits and country_only:
        place_hits = ["Sverige (ort ej angiven)"]
    nordic = (
        not place_hits and has_any(loc, NORDIC_WORDS) and has_any(text, ["sweden", "sverige", "stockholm"])
    )
    remote = cfg.distans and has_any(loc + " " + title, REMOTE_WORDS)
    abroad = cfg.utomlands and loc.strip() and not vague and not has_any(loc, SWEDEN_WORDS)
    if not (place_hits or nordic or remote or abroad):
        return _reject(job, "fel ort")

    # Relevans för linje/kategorier
    rel_title = find_terms(title, cfg.relevance_terms)
    rel_any = find_terms(text, cfg.relevance_terms)
    # Relevant = träff i titeln, eller minst två olika träffar i texten. Säger annonsen nästan
    # ingenting ("Sommarjobb 2027" utan text) visas den ändå, så att man kan kolla själv.
    unclear = bool(type_title) and says_nothing_about_work(job, title, cfg, type_title)
    if not cfg.bred_sokning and cfg.relevance_terms and not (rel_title or len(rel_any) >= 2 or unclear):
        return _reject(job, "matchar inte linje/kategorier")
    # Står jobbtypen bara i texten (eller i Platsbankens anställningsform) krävs en relevant titel,
    # annars kommer fönsterputsare och brevbärare med.
    if not cfg.bred_sokning and cfg.relevance_terms and not type_title and not rel_title:
        return _reject(job, "jobbtyp bara i texten och titeln är inte relevant")

    score = 3.0 * min(len(type_title), 2) + (1.0 if type_desc else 0)
    score += 2.0 * len(rel_title) + 0.5 * min(len(rel_any), 6)
    score += 1.5 if place_hits and place_hits != ["(alla orter)"] else 0.5 if remote else 0
    reasons = [
        "typ: "
        + ", ".join(dict.fromkeys(t.rstrip("*") for t in type_any))[:60]
        + ("" if type_title else " (i texten)")
    ]
    if rel_any:
        reasons.append("matchar: " + ", ".join(t.rstrip("*-") for t in rel_any[:4]))
    if unclear:
        reasons.append("kort annonstext, kolla själv om den passar")
    if country_only:
        reasons.append("ort ej angiven, bara Sverige")
    if nordic:
        reasons.append("Norden, kontrollera ort")
    if remote and not place_hits:
        reasons.append("distans")
    if abroad and not place_hits:
        reasons.append("utomlands")

    if cfg.favoritforetag and has_any(_clean(job.company) + " " + title, cfg.favoritforetag):
        score += 3
        reasons.append("favoritföretag")

    if cfg.universitet:
        aliases = UNIVERSITY_ALIASES.get(cfg.universitet.lower(), [cfg.universitet.lower()])
        if has_any(text, aliases):
            score += 2
            reasons.append(f"nämner {cfg.universitet}")

    warnings = []
    if cfg.arskurs < 4:
        hits = find_terms(text, [with_year(t, today) for t in LATE_STUDY_HINTS["master"]])
        year = required_year(text)
        if year and year[0] > cfg.arskurs:
            hits.insert(0, year[1])
        if graduation := too_early_graduation(text, cfg, today):
            hits.insert(0, graduation)
        if hits:
            warnings.append(f'kan kräva att du kommit längre i studierna ("{hits[0].rstrip("*")}")')
            score -= 2
    if job.deadline and (job.deadline - today).days <= 7:
        warnings.append("sista ansökningsdag inom en vecka")
        score += 1

    job.score, job.reasons, job.warnings = score, reasons, warnings
    return True


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9åäö]+", " ", s.lower()).strip()


_COMPANY_SUFFIX = re.compile(r"\b(ab|aktiebolag|publ|sweden|sverige|group|inc|ltd)\b")


def content_key(job: Job) -> str:
    """Samma annons får samma nyckel även när den dyker upp i en annan källa."""
    company = _norm(_COMPANY_SUFFIX.sub(" ", _norm(job.company)))
    return f"innehåll:{company or _norm(job.company)}|{_norm(job.title)}"


def dedupe(jobs: list[Job]) -> list[Job]:
    """Tar bort samma annons publicerad i flera källor (samma företag + titel)."""
    seen: dict[str, Job] = {}
    for j in jobs:
        k = content_key(j)
        if k not in seen or (j.deadline and not seen[k].deadline):
            seen[k] = j
    return list(seen.values())


def rank(jobs: list[Job]) -> list[Job]:
    return sorted(jobs, key=lambda j: (-j.score, j.deadline or date.max))
