"""Själva körningen: hämta, filtrera, rangordna, skicka och spara."""

from __future__ import annotations

import logging
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import reminders, upcoming
from .config import Config, load_config
from .matcher import content_key, dedupe, evaluate, rank
from .models import Job
from .notify import md_escape, render_markdown, send_all
from .redact import redact
from .schedule import is_due, load_last, save_last
from .sources.registry import source_tasks
from .state import SeenStore

log = logging.getLogger(__name__)


@dataclass
class Collected:
    jobs: list[Job] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)  # namn på källor som inte gick att läsa


# Går de här inte att läsa saknas så mycket att körningen ska synas som misslyckad.
CORE_SOURCES = {"jobtech"}
REPOST_AFTER = timedelta(days=180)  # samma rubrik från samma företag räknas som ny efter så här lång tid


def collect(cfg: Config) -> Collected:
    """Hämtar från alla påslagna källor. En trasig källa stoppar inte de andra."""
    result = Collected()
    for name, fetch in source_tasks(cfg):
        try:
            jobs = fetch()
        except Exception as e:
            msg = redact(f"{name}: {e}")
            log.warning("%s", msg)
            result.errors.append(msg)
            result.failed.append(name)
            continue
        log.info("%s: %d annonser", name, len(jobs))
        result.jobs.extend(jobs)
    return result


@dataclass(frozen=True)
class RunOptions:
    config_path: Path
    state_path: Path
    digest_dir: Path | None
    dry_run: bool = False
    today: date | None = None
    respect_schedule: bool = False
    explain: bool = False


NEAR_MISS = {
    "matchar inte linje/kategorier",
    "jobbtyp bara i texten och titeln är inte relevant",
    "senior roll",
}


def explain(jobs: list[Job], matching: list[Job]) -> str:
    """Sammanfattar varför annonser sållades bort, så att man kan justera config.yaml."""
    from collections import Counter

    from .sources.ats import STUDENT_TITLE

    lines = ["## Varför annonser sållades bort", ""]
    per_source = Counter(j.source for j in jobs)
    ok_source = Counter(j.source for j in matching)
    lines += [f"- {src}: {n} hämtade, {ok_source.get(src, 0)} matchar" for src, n in per_source.most_common()]
    lines.append("")
    reasons = Counter(j.rejected for j in jobs if j.rejected)
    lines += [f"- {r}: {n}" for r, n in reasons.most_common()]
    near = [
        j
        for j in jobs
        if j.rejected in NEAR_MISS or (j.rejected == "fel ort" and STUDENT_TITLE.search(j.title.lower()))
    ]
    if near:
        lines += ["", "### Studentroller som nästan kom med", ""]
        lines += [f"- [{j.rejected}] {j.company}: {j.title} ({j.location}) {j.url}" for j in near[:150]]
    return "\n".join(lines) + "\n"


def write_digest(path: Path, md: str, has_jobs: bool) -> None:
    """Sparar dagens lista. En senare körning samma dag lägger till i stället för att skriva över."""
    path.parent.mkdir(parents=True, exist_ok=True)
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    if old and not has_jobs:
        return
    if old and "\n- ★" in old:
        md = f"{old.rstrip()}\n\n{md}"
    path.write_text(md, encoding="utf-8")


def run(opts: RunOptions) -> int:
    cfg = load_config(opts.config_path)
    today = opts.today or date.today()
    last_path = opts.state_path.parent / "senaste_korning.json"
    now = datetime.now(timezone.utc)

    if opts.respect_schedule and not is_due(cfg.uppdatering, now, load_last(last_path)):
        log.info("Inte dags enligt uppdatering %s, avslutar.", cfg.uppdatering or "(dagligen 06:00)")
        return 0

    seen = SeenStore(opts.state_path)
    first_run = seen.is_empty
    collected = collect(cfg)

    accepted = [j for j in collected.jobs if evaluate(j, cfg, today)]
    # En annons som redan skickats från en källa ska inte komma igen från en annan.
    for j in accepted:
        if j.key in seen:
            seen.add(content_key(j), today)
    matching = rank(dedupe(accepted))
    new = [
        j for j in matching if j.key not in seen and not seen.seen_since(content_key(j), today - REPOST_AFTER)
    ]
    # Kommande jobb: bevaka sidor där ansökan inte öppnat än och pinga när de öppnar.
    # Vid en torrkörning läses sidorna men listan sparas på en tillfällig plats.
    state_dir = opts.state_path.parent if not opts.dry_run else Path(tempfile.mkdtemp())
    if opts.dry_run and (opts.state_path.parent / "kommande.json").exists():
        shutil.copy(opts.state_path.parent / "kommande.json", state_dir / "kommande.json")
    plings, upcoming_md = upcoming.run(cfg, matching, state_dir, today)
    plings = [j for j in plings if j.key not in seen]
    done = upcoming.notified_urls(state_dir)
    due = [j for j in reminders.due(cfg, today) if j.key not in seen and j.url not in done]
    new = plings + due + new
    shown = new[: cfg.max_per_utskick]
    log.info(
        "%d hämtade, %d matchar, %d nya, visar %d",
        len(collected.jobs),
        len(matching),
        len(new),
        len(shown),
    )

    if opts.explain:
        print(explain(collected.jobs, matching))

    md = render_markdown(shown, cfg, today, len(new)) + upcoming_md
    if collected.errors:
        md += (
            "\n<details><summary>Källor som inte gick att läsa</summary>\n\n"
            + "\n".join(f"- {md_escape(e)}" for e in collected.errors)
            + "\n</details>\n"
        )

    if opts.dry_run:
        print(md)
        return 0

    if opts.digest_dir:
        write_digest(opts.digest_dir / f"{today.isoformat()}.md", md, bool(shown))

    result = send_all(shown, cfg, today, md)
    # Spara alltid när körningen gjordes, även om ett utskick misslyckades. Annars ser nästa
    # timmes körning ut som att det aldrig har körts och skickar samma lista igen.
    save_last(last_path, now)
    if result.delivered:
        # Första körningen: markera allt som sett så att man inte får en jättelista dag två.
        # Annars: markera bara det som visats, resten kommer nästa gång.
        for j in new if first_run else shown:
            seen.add(j.key, today)
            seen.put(content_key(j), today)
        seen.save(today=today)
    else:
        log.error("Inget utskick lyckades. Annonserna skickas igen vid nästa schemalagda körning.")
    missing = CORE_SOURCES.intersection(collected.failed)
    if missing:
        # Röd körning i Actions, så att GitHub mejlar även när det inte fanns något nytt att skicka.
        log.error("Viktiga källor gick inte att läsa: %s", ", ".join(sorted(missing)))
    if result.failed or missing:
        return 1
    return 1 if collected.errors and not collected.jobs else 0
