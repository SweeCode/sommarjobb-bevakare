from __future__ import annotations

import argparse
import sys
import traceback
from datetime import date, datetime, timezone
from pathlib import Path

from .config import load_config
from .matcher import dedupe, evaluate, rank
from .notify import render_markdown, send_all
from .sources import google_jobs, jobtech, linkedin
from .sources.ats import FETCHERS
from .schedule import is_due, load_last, save_last
from .state import SeenStore


def collect(cfg) -> tuple[list, list[str]]:
    jobs, errors = [], []
    try:
        got = jobtech.fetch(cfg)
        print(f"jobtech: {len(got)} annonser")
        jobs += got
    except Exception as e:  # en trasig källa ska inte stoppa resten
        errors.append(f"jobtech: {e}")
    for name, fetch in FETCHERS.items():
        for slug in cfg.kallor.get(name, []) or []:
            try:
                got = fetch(slug)
                print(f"{name}/{slug}: {len(got)} annonser")
                jobs += got
            except Exception as e:
                errors.append(f"{name}/{slug}: {e}")
    li = cfg.kallor.get("linkedin") or {}
    for mode, fetch in [("mejl", lambda o: linkedin.fetch_from_email(o)),
                        ("direkt", lambda o: linkedin.fetch_direct(o, cfg.orter))]:
        opts = li.get(mode) or {}
        if not opts.get("pa", False):
            continue
        try:
            got = fetch(opts)
            print(f"linkedin/{mode}: {len(got)} annonser")
            jobs += got
        except Exception as e:
            errors.append(f"linkedin/{mode}: {e}")
    g = cfg.kallor.get("google_jobs") or {}
    if g.get("pa", False):
        try:
            got = google_jobs.fetch(g, (cfg.orter or ["Stockholm"])[0])
            print(f"google_jobs: {len(got)} annonser")
            jobs += got
        except Exception as e:
            errors.append(f"google_jobs: {e}")
    return jobs, errors


def run(config_path: str, state_path: str, digest_dir: str | None, dry_run: bool, today: date,
        respect_schedule: bool = False) -> int:
    cfg = load_config(config_path)
    last_path = Path(state_path).parent / "senaste_korning.json"
    now = datetime.now(timezone.utc)
    if respect_schedule and not is_due(cfg.uppdatering, now, load_last(last_path)):
        print(f"Inte dags enligt uppdatering: {cfg.uppdatering or 'dagligen 06:00'}. Avslutar.")
        return 0
    seen = SeenStore(state_path)
    first_run = seen.is_empty

    jobs, errors = collect(cfg)
    for e in errors:
        print(f"VARNING {e}", file=sys.stderr)

    matching = rank(dedupe([j for j in jobs if evaluate(j, cfg, today)]))
    new = [j for j in matching if j.key not in seen]
    shown = new[: cfg.max_per_utskick]
    print(f"{len(jobs)} hämtade, {len(matching)} matchar, {len(new)} nya, visar {len(shown)}")

    md = render_markdown(shown, cfg, today, len(new))
    if errors:
        md += "\n<details><summary>Källor som inte gick att läsa</summary>\n\n" + \
              "\n".join(f"- {e}" for e in errors) + "\n</details>\n"

    if digest_dir:
        d = Path(digest_dir)
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{today.isoformat()}.md").write_text(md, encoding="utf-8")

    if dry_run:
        print(md)
        return 0

    send_all(shown, cfg, today, md)
    # Första körningen: markera allt som sett så att man inte får en jättelista dag två.
    # Annars: markera bara det som visats, resten kommer nästa morgon.
    for j in (new if first_run else shown):
        seen.add(j.key, today)
    seen.save()
    save_last(last_path, now)
    return 1 if errors and not jobs else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Bevakar sommarjobb och internships för studenter.")
    p.add_argument("-c", "--config", default="config.yaml")
    p.add_argument("--state", default="data/seen.json")
    p.add_argument("--digests", default="digests", help="mapp för dagliga sammanställningar ('' = av)")
    p.add_argument("--dry-run", action="store_true", help="skriv ut resultatet, skicka inget, spara inget")
    p.add_argument("--date", help="låtsas att det är detta datum (ÅÅÅÅ-MM-DD)")
    p.add_argument("--schema", action="store_true",
                   help="kör bara om det är dags enligt 'uppdatering' i config (används av GitHub Actions)")
    p.add_argument("--alternativ", action="store_true", help="visa vilka linjer, kategorier och jobbtyper som finns")
    a = p.parse_args(argv)
    if a.alternativ:
        from . import taxonomy
        for name, d in [("Linjer", taxonomy.PROGRAMS), ("Kategorier", taxonomy.CATEGORIES),
                        ("Jobbtyper", taxonomy.JOB_TYPES)]:
            print(f"{name}: {', '.join(sorted(d))}")
        return 0
    today = date.fromisoformat(a.date) if a.date else date.today()
    try:
        return run(a.config, a.state, a.digests or None, a.dry_run, today, a.schema)
    except Exception:
        traceback.print_exc()
        return 2


if __name__ == "__main__":
    sys.exit(main())
