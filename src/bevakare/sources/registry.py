"""Översätter `kallor` i config.yaml till en lista med hämtningsuppgifter."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from functools import partial

from ..config import Config
from ..models import Job
from . import google_jobs, jobtech, linkedin
from .ats import FETCHERS

Fetch = Callable[[], list[Job]]


def _enabled(opts: object) -> bool:
    return isinstance(opts, dict) and bool(opts.get("pa", False))


def source_tasks(cfg: Config) -> Iterator[tuple[str, Fetch]]:
    """Ger (namn, hämtningsfunktion) för varje källa som är påslagen i konfigurationen."""
    if cfg.kallor.get("jobtech", True) is not False:
        yield "jobtech", partial(jobtech.fetch, cfg)

    for name, fetch in FETCHERS.items():
        for slug in cfg.kallor.get(name) or []:
            yield f"{name}/{slug}", partial(fetch, slug)

    li = cfg.kallor.get("linkedin") or {}
    raw_mejl = li.get("mejl")
    mejl: dict = raw_mejl if isinstance(raw_mejl, dict) else {}
    # pa: auto = på så snart IMAP_USER och IMAP_PASSWORD finns som secrets, annars tyst av.
    auto = str(mejl.get("pa", "")).lower() == "auto"
    if (auto and linkedin.has_credentials()) or (not auto and _enabled(mejl)):
        yield "linkedin/mejl", partial(linkedin.fetch_from_email, mejl)
    if _enabled(li.get("direkt")):
        yield "linkedin/direkt", partial(linkedin.fetch_direct, li["direkt"], cfg.orter)

    google = cfg.kallor.get("google_jobs") or {}
    if _enabled(google):
        yield "google_jobs", partial(google_jobs.fetch, google, (cfg.orter or ["Stockholm"])[0])
