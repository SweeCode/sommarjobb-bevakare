#!/usr/bin/env python3
"""Håller reda på sökta jobb och hur det gick. Kräver PyYAML.

    python logg.py ansokningar/logg.yaml ny 2027-01-10-acme-intern --foretag Acme --roll "Summer Intern" \\
        --mall industri-teknik --vinkel affär --brev ja
    python logg.py ansokningar/logg.yaml status 2027-01-10-acme-intern sökt
    python logg.py ansokningar/logg.yaml visa
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path
from typing import Any

import yaml

STATUSES = ["utkast", "sökt", "vidare", "intervju", "erbjudande", "avslag", "inget svar"]
FORWARD = {"vidare", "intervju", "erbjudande"}
ANSWERED = FORWARD | {"avslag", "inget svar"}
FEW = 5  # färre besvarade ansökningar än så säger nästan ingenting

Entry = dict[str, Any]


def load(path: Path) -> list[Entry]:
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or []) if path.exists() else []


def save(path: Path, entries: list[Entry]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(entries, allow_unicode=True, sort_keys=False), encoding="utf-8")


def reached(entry: Entry) -> set[str]:
    """Alla steg ansökan har nått. Ett avslag efter intervju räknas fortfarande som att den gick vidare."""
    return {h["status"] for h in entry["historik"]}


def outcome(entries: list[Entry], key: str) -> list[str]:
    """En rad per värde på key (t.ex. mall): hur många av de besvarade som gick vidare."""
    groups: dict[str, list[Entry]] = {}
    for e in entries:
        if reached(e) & ANSWERED:
            groups.setdefault(str(e.get(key) or "ej angivet"), []).append(e)
    return [
        f"- {name}: {sum(bool(reached(e) & FORWARD) for e in es)} av {len(es)} gick vidare"
        for name, es in sorted(groups.items())
    ]


def render(entries: list[Entry]) -> str:
    if not entries:
        return "Inga ansökningar än."
    lines = ["| Företag | Roll | Status | Datum | Mall | Vinkel | Brev |", "|---|---|---|---|---|---|---|"]
    for e in entries:
        last = e["historik"][-1]
        cells = [
            e["foretag"],
            e["roll"],
            last["status"],
            last["datum"],
            e.get("mall"),
            e.get("vinkel"),
            e.get("brev"),
        ]
        lines.append("| " + " | ".join(str(c or "–").replace("|", "/") for c in cells) + " |")
    answered = [e for e in entries if reached(e) & ANSWERED]
    waiting = sum("sökt" in reached(e) and not reached(e) & ANSWERED for e in entries)
    forward = sum(bool(reached(e) & FORWARD) for e in answered)
    lines += ["", f"{forward} av {len(answered)} besvarade gick vidare. {waiting} väntar på svar."]
    if answered:
        for title, key in [("Mall", "mall"), ("Vinkel", "vinkel"), ("Brev med", "brev")]:
            lines += ["", f"**{title}**", *outcome(entries, key)]
        if len(answered) < FEW:
            lines += ["", f"Färre än {FEW} svar. Det är för få för att säga vad som fungerar."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Logg över sökta jobb och hur det gick.")
    p.add_argument("logg", type=Path)
    sub = p.add_subparsers(dest="kommando", required=True)
    ny = sub.add_parser("ny", help="lägg till en ansökan som utkast")
    ny.add_argument("id", help="samma namn som ansökans mapp")
    for name in ("foretag", "roll"):
        ny.add_argument(f"--{name}", required=True)
    for name in ("lank", "sista-dag", "mall", "vinkel"):
        ny.add_argument(f"--{name}")
    ny.add_argument("--brev", choices=["ja", "nej"], help="om ett brev skickas med")
    st = sub.add_parser("status", help="uppdatera hur det gick")
    st.add_argument("id")
    st.add_argument("status", choices=STATUSES)
    st.add_argument("--notering", help="t.ex. vad arbetsgivaren sa")
    for cmd in (ny, st):
        cmd.add_argument("--datum", type=date.fromisoformat, default=date.today(), help="ÅÅÅÅ-MM-DD")
    sub.add_parser("visa", help="visa alla ansökningar och vad som gått vidare")
    a = p.parse_args(argv)

    entries = load(a.logg)
    entry = next((e for e in entries if e["id"] == getattr(a, "id", None)), None)
    if a.kommando == "visa":
        print(render(entries))
        return 0
    if a.kommando == "ny":
        if entry:
            print(f"{a.id} finns redan i loggen.", file=sys.stderr)
            return 1
        fields = {
            k: getattr(a, k) for k in ("foretag", "roll", "lank", "sista_dag", "mall", "vinkel", "brev")
        }
        entry = {"id": a.id, **{k: v for k, v in fields.items() if v}}
        entry["historik"] = [{"status": "utkast", "datum": a.datum.isoformat()}]
        entries.append(entry)
    else:
        if not entry:
            known = ", ".join(e["id"] for e in entries) or "loggen är tom"
            print(f"Hittar inte {a.id}. Finns: {known}", file=sys.stderr)
            return 1
        step = {"status": a.status, "datum": a.datum.isoformat()}
        entry["historik"].append(step | ({"notering": a.notering} if a.notering else {}))
    save(a.logg, entries)
    print(f"{a.id}: {entry['historik'][-1]['status']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
