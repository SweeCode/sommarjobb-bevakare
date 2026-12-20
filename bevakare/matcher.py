from __future__ import annotations

import re
from datetime import date

from .config import Config
from .models import Job
from .taxonomy import LATE_STUDY_HINTS, SENIOR_WORDS
from .textmatch import find_terms, has_any

STRONG_DESC = re.compile(
    r"(sommarjobb|sommarpraktik|summer internship|summer job|internship|praktikplats)"
    r"\s+(20\d\d|för studenter|for students|sommaren|summer 20\d\d)")

REMOTE_WORDS = ["distans", "remote", "hybrid", "på distans", "work from home"]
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


def _clean(s: str) -> str:
    return s.lower()


def evaluate(job: Job, cfg: Config, today: date) -> bool:
    """Bedömer en annons. Sätter score/reasons/warnings och returnerar om den ska visas."""
    title = _clean(job.title)
    text = job.text

    if job.deadline and job.deadline < today:
        return False
    if cfg.uteslut_ord and has_any(title, cfg.uteslut_ord):
        return False

    # Studentrollen måste synas i titeln. I brödtexten står "sommarjobb" och "praktik"
    # oftast som meriter ("erfarenhet från sommarjobb är meriterande"), så där räknas
    # bara tydliga formuleringar som "summer internship 2027" eller "sommarjobb för studenter".
    type_title = find_terms(title, cfg.type_terms)
    type_any = type_title or [m.group(0) for m in [STRONG_DESC.search(text)] if m]
    if not type_any:
        return False
    if not type_title and has_any(title, SENIOR_WORDS):
        return False

    # Plats
    loc = _clean(job.location)
    place_hits = find_terms(loc, cfg.place_terms) if cfg.place_terms else ["(alla orter)"]
    if not place_hits and not loc.strip():
        place_hits = find_terms(text, cfg.place_terms)
    country_only = loc.strip(" ,") in {"sweden", "sverige", "se"}
    if not place_hits and country_only:
        place_hits = ["Sverige (ort ej angiven)"]
    remote = cfg.distans and has_any(loc + " " + title, REMOTE_WORDS)
    abroad = cfg.utomlands and loc.strip() and not has_any(loc, SWEDEN_WORDS)
    if not (place_hits or remote or abroad):
        return False

    # Relevans för linje/kategorier
    rel_title = find_terms(title, cfg.relevance_terms)
    rel_any = find_terms(text, cfg.relevance_terms)
    # Relevant = träff i titeln, eller minst två olika träffar i texten.
    if not cfg.bred_sokning and cfg.relevance_terms and not (rel_title or len(rel_any) >= 2):
        return False

    score = 3.0 * len(type_title) + (1.0 if type_any else 0)
    score += 2.0 * len(rel_title) + 0.5 * min(len(rel_any), 6)
    score += 1.5 if place_hits and place_hits != ["(alla orter)"] else 0.5 if remote else 0
    reasons = [f"typ: {', '.join(dict.fromkeys(type_any))[:60]}"]
    if rel_any:
        reasons.append("matchar: " + ", ".join(t.rstrip("*-") for t in rel_any[:4]))
    if country_only:
        reasons.append("ort ej angiven, bara Sverige")
    if remote and not place_hits:
        reasons.append("distans")
    if abroad and not place_hits:
        reasons.append("utomlands")

    if cfg.universitet:
        aliases = UNIVERSITY_ALIASES.get(cfg.universitet.lower(), [cfg.universitet.lower()])
        if has_any(text, aliases):
            score += 2
            reasons.append(f"nämner {cfg.universitet}")

    warnings = []
    if cfg.arskurs < 4:
        hits = find_terms(text, LATE_STUDY_HINTS["master"])
        if hits:
            warnings.append(f"kan kräva att du kommit längre i studierna (\"{hits[0]}\")")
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
