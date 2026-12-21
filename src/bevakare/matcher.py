from __future__ import annotations

import re
from datetime import date

from .config import Config
from .models import Job
from .taxonomy import LATE_STUDY_HINTS, MERIT_CONTEXT, SENIOR_WORDS, TITLE_ONLY_TYPE_TERMS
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


PLATSBANKEN_SUMMER = "sommarjobb / feriearbete"  # Platsbankens anställningsform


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


def _reject(job: Job, reason: str) -> bool:
    job.rejected = reason
    return False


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
    if job.deadline and job.deadline < today:
        return _reject(job, "sista ansökningsdag har passerat")
    if cfg.uteslut_ord and has_any(title, cfg.uteslut_ord):
        return _reject(job, "uteslutet ord i titeln")

    # Jobbtypen kan stå i titeln eller i texten. I texten räknas den bara om den inte
    # står som merit ("erfarenhet från sommarjobb är meriterande").
    type_title = find_terms(title, cfg.type_terms)
    type_desc = [] if type_title else desc_type_hits(text, cfg.type_terms)
    type_any = type_title or type_desc
    if not type_any:
        return _reject(job, "inte en studentroll")
    if not type_title and has_any(title, SENIOR_WORDS):
        return _reject(job, "senior roll")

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
    # Relevant = träff i titeln, eller minst två olika träffar i texten.
    if not cfg.bred_sokning and cfg.relevance_terms and not (rel_title or len(rel_any) >= 2):
        return _reject(job, "matchar inte linje/kategorier")
    # Står jobbtypen bara i texten krävs en relevant titel (eller Platsbankens anställningsform
    # "sommarjobb" plus tydlig relevans i texten), annars blir det för mycket brus.
    strong_type = PLATSBANKEN_SUMMER in text
    if (
        not cfg.bred_sokning
        and cfg.relevance_terms
        and not type_title
        and not rel_title
        and not (strong_type and len(rel_any) >= 2)
    ):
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
        hits = find_terms(text, LATE_STUDY_HINTS["master"])
        if hits:
            warnings.append(f'kan kräva att du kommit längre i studierna ("{hits[0]}")')
            score -= 2
    if job.deadline and (job.deadline - today).days <= 7:
        warnings.append("sista ansökningsdag inom en vecka")
        score += 1

    job.score, job.reasons, job.warnings = score, reasons, warnings
    return True


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9åäö]+", " ", s.lower()).strip()


def dedupe(jobs: list[Job]) -> list[Job]:
    """Tar bort samma annons publicerad i flera källor (samma företag + titel)."""
    seen: dict[tuple[str, str], Job] = {}
    for j in jobs:
        k = (_norm(j.company)[:20], _norm(j.title))
        if k not in seen or (j.deadline and not seen[k].deadline):
            seen[k] = j
    return list(seen.values())


def rank(jobs: list[Job]) -> list[Job]:
    return sorted(jobs, key=lambda j: (-j.score, j.deadline or date.max))
