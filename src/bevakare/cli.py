"""Kommandoradsgränssnitt: `sommarjobb-bevakare` eller `python -m bevakare`."""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date
from pathlib import Path

from . import taxonomy
from .pipeline import RunOptions, run

log = logging.getLogger("bevakare")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="sommarjobb-bevakare",
        description="Bevakar sommarjobb och internships för studenter.",
    )
    p.add_argument("-c", "--config", default="config.yaml", type=Path)
    p.add_argument("--state", default="data/seen.json", type=Path)
    p.add_argument("--digests", default="digests", help="mapp för sammanställningar ('' = av)")
    p.add_argument("--dry-run", action="store_true", help="visa resultatet, skicka och spara inget")
    p.add_argument("--date", type=date.fromisoformat, help="låtsas att det är detta datum (ÅÅÅÅ-MM-DD)")
    p.add_argument(
        "--schema",
        action="store_true",
        help="kör bara om det är dags enligt 'uppdatering' i config (används av GitHub Actions)",
    )
    p.add_argument(
        "--forklara",
        action="store_true",
        help="skriv ut varför annonser sållades bort (bra ihop med --dry-run)",
    )
    p.add_argument(
        "--hitta-foretag",
        nargs="+",
        metavar="FÖRETAG",
        help="ta reda på vilket rekryteringssystem ett företag använder och vad du ska skriva i config",
    )
    p.add_argument("--alternativ", action="store_true", help="lista linjer, kategorier och jobbtyper")
    p.add_argument("-v", "--verbose", action="store_true", help="mer loggning")
    return p


def print_options() -> None:
    for name, values in [
        ("Linjer", taxonomy.PROGRAMS),
        ("Kategorier", taxonomy.CATEGORIES),
        ("Jobbtyper", taxonomy.JOB_TYPES),
    ]:
        print(f"{name}: {', '.join(sorted(values))}")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    if args.alternativ:
        print_options()
        return 0
    if args.hitta_foretag:
        from . import discover

        return discover.run(args.hitta_foretag)
    try:
        return run(
            RunOptions(
                config_path=args.config,
                state_path=args.state,
                digest_dir=Path(args.digests) if args.digests else None,
                dry_run=args.dry_run,
                today=args.date,
                respect_schedule=args.schema,
                explain=args.forklara,
            )
        )
    except Exception:
        log.exception("Körningen misslyckades")
        return 2


if __name__ == "__main__":
    sys.exit(main())
