#!/usr/bin/env python3
"""Gör en PDF av ett CV (cv.yaml) eller ett brev (brev.md). Kräver PyYAML och Chrome, Edge eller Chromium.

python skapa_pdf.py ansokningar/x/cv.yaml
python skapa_pdf.py ansokningar/x/brev.md --cv ansokningar/x/cv.yaml
"""

from __future__ import annotations

import argparse
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

GAP = re.compile(r"\[DINA ORD:?[^\]]*\]", re.IGNORECASE)

CSS = """
@page { size: A4; margin: 16mm 18mm; }
* { box-sizing: border-box; }
body { font: 10pt/1.38 Calibri, Carlito, Arial, sans-serif; color: #1a1a1a; margin: 0; }
h1 { font-size: 21pt; line-height: 1.1; margin: 0 0 3px; }
.kontakt { color: #444; margin: 0 0 10px; }
h2 { font-size: 11.5pt; margin: 13px 0 6px; padding-bottom: 2px; border-bottom: 1px solid #888; }
.post { margin-bottom: 8px; break-inside: avoid; }
.rad { display: flex; justify-content: space-between; gap: 12px; }
.tid { white-space: nowrap; color: #444; }
ul { margin: 2px 0 0; padding-left: 16px; }
p { margin: 0 0 4px; }
mark { background: #ffe58a; }
.brev { font-size: 11pt; line-height: 1.45; }
.brev p { margin: 0 0 10px; }
.brev h2 { border: 0; font-size: 12pt; margin: 14px 0 4px; }
"""


def esc(value: object) -> str:
    """HTML-säker text, med luckorna markerade."""
    return GAP.sub(lambda m: f"<mark>{m.group()}</mark>", html.escape(str(value)))


def header(cv: dict[str, Any]) -> str:
    kontakt = " · ".join(esc(k) for k in cv.get("kontakt") or [])
    return f"<h1>{esc(cv['namn'])}</h1><p class='kontakt'>{kontakt}</p>"


def cv_html(cv: dict[str, Any]) -> str:
    out = [header(cv)]
    if cv.get("profil"):
        out.append(f"<p>{esc(cv['profil'])}</p>")
    for section in cv["sektioner"]:
        out.append(f"<h2>{esc(section['rubrik'])}</h2>")
        for post in section.get("poster") or []:
            place = f", {esc(post['plats'])}" if post.get("plats") else ""
            out.append(
                f"<div class='post'><div class='rad'><span><b>{esc(post['titel'])}</b>{place}</span>"
                f"<span class='tid'>{esc(post.get('tid', ''))}</span></div>"
            )
            if post.get("punkter"):
                out.append("<ul>" + "".join(f"<li>{esc(p)}</li>" for p in post["punkter"]) + "</ul>")
            out.append("</div>")
        out.extend(f"<p><b>{esc(label)}:</b> {esc(text)}</p>" for label, text in section.get("rader") or [])
    return "".join(out)


def letter_html(text: str, cv: dict[str, Any] | None) -> str:
    """Stycken skiljs av en tom rad, rubriker börjar med #. Enkla radbrytningar behålls."""
    out = [header(cv) if cv else "", "<div class='brev'>"]
    for block in re.split(r"\n\s*\n", text.strip()):
        if block.startswith("#"):
            out.append(f"<h2>{esc(block.lstrip('# '))}</h2>")
        else:
            out.append(f"<p>{esc(block).replace(chr(10), '<br>')}</p>")
    return "".join(out) + "</div>"


def page(body: str, title: str, lang: str) -> str:
    return (
        f"<!doctype html><html lang='{esc(lang)}'><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title><style>{CSS}</style><body>{body}</body></html>"
    )


def find_browser() -> str | None:
    names = ["chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome", "msedge"]
    paths = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        "/opt/pw-browsers/chromium",
    ]
    found = [os.environ.get("CHROME_PATH"), *(shutil.which(n) for n in names), *paths]
    return next((p for p in found if p and Path(p).is_file()), None)


def print_pdf(browser: str, source: Path, target: Path) -> None:
    with tempfile.TemporaryDirectory() as profile:
        cmd = [browser, "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={profile}"]
        if hasattr(os, "geteuid") and os.geteuid() == 0:  # Chromium i en container körs ofta som root
            cmd.append("--no-sandbox")
        cmd += [f"--print-to-pdf={target.resolve()}", source.resolve().as_uri()]
        subprocess.run(cmd, check=True, capture_output=True, timeout=90)


def count_pages(pdf: Path) -> int:
    return len(re.findall(rb"/Type\s*/Page\b", pdf.read_bytes()))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Gör en PDF av cv.yaml eller brev.md.")
    p.add_argument("fil", type=Path)
    p.add_argument("--cv", type=Path, help="cv.yaml att hämta namn och kontaktuppgifter från till brevet")
    p.add_argument("--ut", type=Path, help="PDF-filens namn (standard: samma som källan)")
    p.add_argument("--utkast", action="store_true", help="tillåt luckor, som markeras i gult")
    a = p.parse_args(argv)

    text = a.fil.read_text(encoding="utf-8")
    is_cv = a.fil.suffix in {".yaml", ".yml"}
    cv = yaml.safe_load(text) if is_cv else None
    if not is_cv and a.cv:
        cv = yaml.safe_load(a.cv.read_text(encoding="utf-8"))
    body = cv_html(cv) if is_cv else letter_html(text, cv)

    gaps = re.findall(r"<mark>(.*?)</mark>", body, re.DOTALL)
    if gaps and not a.utkast:
        print("Luckor kvar att fylla i:", *(f"  {html.unescape(g)}" for g in gaps), sep="\n", file=sys.stderr)
        return 1

    target = a.ut or a.fil.with_name(a.fil.stem + ("-utkast.pdf" if a.utkast else ".pdf"))
    title = f"{cv['namn']} {a.fil.stem}" if cv else a.fil.stem
    source = target.with_suffix(".html")
    source.write_text(page(body, title, (cv or {}).get("sprak", "sv")), encoding="utf-8")
    browser = find_browser()
    if not browser:
        print(
            f"Hittar ingen Chrome, Edge eller Chromium. Öppna {source} och skriv ut som PDF.", file=sys.stderr
        )
        return 2
    print_pdf(browser, source, target)
    source.unlink()
    pages = count_pages(target)
    print(f"Skapade {target} ({pages} {'sida' if pages == 1 else 'sidor'})")
    if pages > 1:
        print("VARNING: längre än en sida. Ta bort innehåll.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
