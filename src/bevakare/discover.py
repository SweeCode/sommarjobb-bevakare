"""Hittar vilket rekryteringssystem ett företag använder: `sommarjobb-bevakare --hitta-foretag spotify`.

Provar företagsnamnet mot alla rekryteringssystem som bevakaren kan läsa och skriver ut
raden att klistra in under `kallor` i config.yaml.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from .models import Job
from .sources.ats import FETCHERS, STUDENT_TITLE

SWEDEN = re.compile(r"sweden|sverige|stockholm|göteborg|gothenburg|malmö|uppsala|lund|linköping|solna|kista")

# Workday och Eightfold kräver hela adressen och går inte att gissa fram.
GUESSABLE = ["greenhouse", "lever", "ashby", "smartrecruiters", "teamtailor", "recruitee", "workable"]


@dataclass
class Hit:
    system: str
    slug: str
    total: int
    sweden: int
    student_sweden: list[str]


def slug_variants(name: str) -> list[str]:
    base = name.strip().lower()
    words = re.sub(r"[^a-z0-9åäö]+", " ", base).split()
    plain = "".join(words)
    ascii_plain = plain.translate(str.maketrans("åäö", "aao"))
    out = [plain, "-".join(words), ascii_plain, name.strip()]
    return [v for v in dict.fromkeys(out) if v]


def _candidates(system: str, name: str) -> list[str]:
    variants = slug_variants(name)
    if system == "lever":
        return variants + [f"eu:{v}" for v in variants]
    if system == "smartrecruiters":
        # Slugen är skiftlägeskänslig, t.ex. "AFRY" eller "Vattenfall".
        return list(
            dict.fromkeys([name.strip().replace(" ", ""), name.strip().title().replace(" ", ""), *variants])
        )
    return variants


def probe(name: str, fetchers: dict[str, Callable[[str], list[Job]]] | None = None) -> list[Hit]:
    fetchers = fetchers or {k: FETCHERS[k] for k in GUESSABLE}
    hits: list[Hit] = []
    for system, fetch in fetchers.items():
        for slug in _candidates(system, name):
            try:
                jobs = fetch(slug)
            except Exception:
                continue
            if not jobs:
                continue
            se = [j for j in jobs if SWEDEN.search(f"{j.location} {j.title}".lower())]
            student = [j.title for j in se if STUDENT_TITLE.search(j.title.lower())]
            hits.append(Hit(system, slug, len(jobs), len(se), student))
            break
    return hits


def run(names: list[str]) -> int:
    from concurrent.futures import ThreadPoolExecutor

    found = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(probe, names))
    for name, hits in zip(names, results, strict=True):
        if not hits:
            print(f"{name}: hittade inget rekryteringssystem")
            continue
        for h in hits:
            found += 1
            print(
                f"{name}: {h.system}: {h.slug!r}  ({h.total} annonser, {h.sweden} i Sverige, "
                f"{len(h.student_sweden)} studentroller i Sverige)"
            )
            for t in h.student_sweden[:5]:
                print(f"    - {t}")
            print(f'    config.yaml -> kallor: {h.system}: ["{h.slug}"]')
    return 0 if found else 1
