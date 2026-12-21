"""Själva körningen: hämta, filtrera, rangordna, skicka och spara."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

from .config import Config, load_config
from .matcher import dedupe, evaluate, rank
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

    matching = rank(dedupe([j for j in collected.jobs if evaluate(j, cfg, today)]))
    new = [j for j in matching if j.key not in seen]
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

    md = render_markdown(shown, cfg, today, len(new))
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
        opts.digest_dir.mkdir(parents=True, exist_ok=True)
        (opts.digest_dir / f"{today.isoformat()}.md").write_text(md, encoding="utf-8")

    result = send_all(shown, cfg, today, md)
    # Spara alltid när körningen gjordes, även om ett utskick misslyckades. Annars ser nästa
    # timmes körning ut som att det aldrig har körts och skickar samma lista igen.
    save_last(last_path, now)
    if result.delivered:
        # Första körningen: markera allt som sett så att man inte får en jättelista dag två.
        # Annars: markera bara det som visats, resten kommer nästa gång.
        for j in new if first_run else shown:
            seen.add(j.key, today)
        seen.save(today=today)
    else:
        log.error("Inget utskick lyckades. Annonserna skickas igen vid nästa schemalagda körning.")
    if result.failed:
        return 1
    return 1 if collected.errors and not collected.jobs else 0
