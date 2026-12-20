"""Formaterar resultatet och skickar det via GitHub-issue, e-post och/eller webhook."""

from __future__ import annotations

import html
import logging
import os
import smtplib
from datetime import date
from email.message import EmailMessage

import requests

from .config import Config
from .models import Job

log = logging.getLogger(__name__)

GITHUB_API = "https://api.github.com"
DISCORD_LIMIT = 1900


def _deadline(j: Job) -> str:
    return j.deadline.isoformat() if j.deadline else "ej angiven"


def stars(j: Job) -> str:
    """Relevans som 1-3 stjärnor, utifrån poängen i matcher.evaluate."""
    n = 3 if j.score >= 9 else 2 if j.score >= 5.5 else 1
    return "★" * n + "☆" * (3 - n)


def render_markdown(jobs: list[Job], cfg: Config, today: date, total_new: int) -> str:
    profile = ", ".join(x for x in [cfg.linje, cfg.universitet, f"åk {cfg.arskurs}"] if x)
    places = ", ".join(cfg.orter + cfg.lan) or "alla"
    lines = [
        f"# Sommarjobb {today.isoformat()}: {len(jobs)} nya annonser",
        "",
        f"Profil: {profile}. Orter: {places}. Typer: {', '.join(cfg.jobbtyper)}."
        + (" Bred sökning." if cfg.bred_sokning else ""),
        "",
    ]
    if not jobs:
        lines.append("Inga nya annonser idag.")
        return "\n".join(lines) + "\n"
    for j in jobs:
        lines.append(f"- {stars(j)} **[{j.title}]({j.url})** – {j.company}")
        lines.append(
            f"  {j.location or 'ort ej angiven'} · sista dag: {_deadline(j)} · {'; '.join(j.reasons)}"
        )
        lines.extend(f"  ⚠️ {w}" for w in j.warnings)
    if total_new > len(jobs):
        lines.append(f"\n_…och {total_new - len(jobs)} till som kommer nästa gång (höj max_per_utskick)._")
    return "\n".join(lines) + "\n"


def render_html(jobs: list[Job], today: date) -> str:
    rows = []
    for j in jobs:
        warn = "".join(f"<div style='color:#b45309'>⚠️ {html.escape(w)}</div>" for w in j.warnings)
        rows.append(
            "<li style='margin-bottom:12px'>"
            f"{stars(j)} <a href='{html.escape(j.url)}'><b>{html.escape(j.title)}</b></a>"
            f" – {html.escape(j.company)}<br>"
            f"<span style='color:#555'>{html.escape(j.location or 'ort ej angiven')}"
            f" · sista dag: {_deadline(j)}</span>{warn}</li>"
        )
    body = "<ul>" + "".join(rows) + "</ul>" if rows else "<p>Inga nya annonser idag.</p>"
    return f"<h2>Sommarjobb {today.isoformat()}: {len(jobs)} nya</h2>{body}"


def send_all(jobs: list[Job], cfg: Config, today: date, markdown: str) -> None:
    opts = cfg.utskick
    if not jobs and not opts.get("skicka_tomma", False):
        log.info("Inga nya annonser, skickar inget.")
        return
    title = f"Sommarjobb {today.isoformat()}: {len(jobs)} nya"
    if opts.get("github_issue", True):
        send_github_issue(title, markdown)
    if opts.get("epost", False):
        send_email(title, markdown, render_html(jobs, today))
    if opts.get("webhook", False):
        send_webhook(title, jobs)


def send_github_issue(title: str, body: str) -> None:
    repo, token = os.getenv("GITHUB_REPOSITORY"), os.getenv("GITHUB_TOKEN")
    if not (repo and token):
        log.info("GitHub-issue hoppas över (GITHUB_REPOSITORY/GITHUB_TOKEN saknas, körs lokalt?)")
        return
    url = f"{GITHUB_API}/repos/{repo}/issues"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    payload: dict[str, object] = {"title": title, "body": body[:65000], "labels": ["sommarjobb"]}
    if owner := os.getenv("GITHUB_REPOSITORY_OWNER"):
        payload["assignees"] = [owner]
    r = requests.post(url, json=payload, headers=headers, timeout=30)
    if r.status_code == 422 and "assignees" in payload:  # t.ex. en organisation äger repot
        payload.pop("assignees")
        r = requests.post(url, json=payload, headers=headers, timeout=30)
    r.raise_for_status()
    log.info("Skapade issue: %s", r.json().get("html_url"))


def send_email(subject: str, text: str, html_body: str) -> None:
    to, user, password = os.getenv("MAIL_TO"), os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD")
    if not (to and user and password):
        log.warning("E-post hoppas över: sätt SMTP_USER, SMTP_PASSWORD och MAIL_TO som secrets.")
        return
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, os.getenv("MAIL_FROM", user), to
    msg.set_content(text)
    msg.add_alternative(html_body, subtype="html")
    host = os.getenv("SMTP_HOST") or "smtp.gmail.com"
    port = int(os.getenv("SMTP_PORT") or "465")
    with smtplib.SMTP_SSL(host, port, timeout=30) as smtp:
        smtp.login(user, password)
        smtp.send_message(msg)
    log.info("Skickade e-post till %s", to)


def send_webhook(title: str, jobs: list[Job]) -> None:
    url = os.getenv("WEBHOOK_URL")
    if not url:
        log.warning("Webhook hoppas över: sätt WEBHOOK_URL som secret.")
        return
    lines = [f"**{title}**"]
    lines += [f"• [{j.title}]({j.url}) – {j.company} (sista dag {_deadline(j)})" for j in jobs]
    chunk = ""
    for line in lines:  # Discord tillåter 2000 tecken per meddelande
        if len(chunk) + len(line) > DISCORD_LIMIT:
            _post_webhook(url, chunk)
            chunk = ""
        chunk += line + "\n"
    if chunk:
        _post_webhook(url, chunk)


def _post_webhook(url: str, text: str) -> None:
    payload = {"content": text} if "discord" in url else {"text": text}
    requests.post(url, json=payload, timeout=30).raise_for_status()
