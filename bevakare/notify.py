from __future__ import annotations

import html
import os
import smtplib
from datetime import date
from email.message import EmailMessage

import requests

from .config import Config
from .models import Job


def _deadline(j: Job) -> str:
    return j.deadline.isoformat() if j.deadline else "ej angiven"


def render_markdown(jobs: list[Job], cfg: Config, today: date, total_matching: int) -> str:
    head = f"# Sommarjobb {today.isoformat()}: {len(jobs)} nya annonser\n\n"
    prof = ", ".join(x for x in [cfg.linje, cfg.universitet, f"åk {cfg.arskurs}"] if x)
    head += f"Profil: {prof}. Orter: {', '.join(cfg.orter + cfg.lan) or 'alla'}. "
    head += f"Typer: {', '.join(cfg.jobbtyper)}. {'Bred sökning.' if cfg.bred_sokning else ''}\n\n"
    if not jobs:
        return head + "Inga nya annonser idag.\n"
    lines = [head]
    for j in jobs:
        lines.append(f"- **[{j.title}]({j.url})** – {j.company}")
        meta = f"  {j.location or 'ort ej angiven'} · sista dag: {_deadline(j)} · {'; '.join(j.reasons)}"
        lines.append(meta)
        for w in j.warnings:
            lines.append(f"  ⚠️ {w}")
    if total_matching > len(jobs):
        lines.append(f"\n_…och {total_matching - len(jobs)} till som inte fick plats (höj max_per_utskick)._")
    return "\n".join(lines) + "\n"


def render_html(jobs: list[Job], cfg: Config, today: date) -> str:
    rows = []
    for j in jobs:
        warn = "".join(f"<div style='color:#b45309'>⚠️ {html.escape(w)}</div>" for w in j.warnings)
        rows.append(
            f"<li style='margin-bottom:12px'><a href='{html.escape(j.url)}'><b>{html.escape(j.title)}</b></a>"
            f" – {html.escape(j.company)}<br><span style='color:#555'>{html.escape(j.location or 'ort ej angiven')}"
            f" · sista dag: {_deadline(j)}</span>{warn}</li>")
    body = "<ul>" + "".join(rows) + "</ul>" if rows else "<p>Inga nya annonser idag.</p>"
    return f"<h2>Sommarjobb {today.isoformat()}: {len(jobs)} nya</h2>{body}"


def send_all(jobs: list[Job], cfg: Config, today: date, markdown: str) -> None:
    u = cfg.utskick
    if not jobs and not u.get("skicka_tomma", False):
        print("Inga nya annonser, skickar inget.")
        return
    title = f"Sommarjobb {today.isoformat()}: {len(jobs)} nya"
    if u.get("github_issue", True):
        _github_issue(title, markdown)
    if u.get("epost", False):
        _email(title, markdown, render_html(jobs, cfg, today))
    if u.get("webhook", False):
        _webhook(title, jobs)


def _github_issue(title: str, body: str) -> None:
    repo, token = os.getenv("GITHUB_REPOSITORY"), os.getenv("GITHUB_TOKEN")
    if not (repo and token):
        print("GitHub-issue hoppas över (GITHUB_REPOSITORY/GITHUB_TOKEN saknas, körs lokalt?)")
        return
    payload = {"title": title, "body": body[:65000], "labels": ["sommarjobb"]}
    owner = os.getenv("GITHUB_REPOSITORY_OWNER")
    if owner:
        payload["assignees"] = [owner]
    r = requests.post(f"https://api.github.com/repos/{repo}/issues", json=payload, timeout=30,
                      headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    if r.status_code == 422 and "assignees" in payload:  # t.ex. organisation som ägare
        payload.pop("assignees")
        r = requests.post(f"https://api.github.com/repos/{repo}/issues", json=payload, timeout=30,
                          headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    r.raise_for_status()
    print(f"Skapade issue: {r.json().get('html_url')}")


def _email(subject: str, text: str, html_body: str) -> None:
    host, to = os.getenv("SMTP_HOST", "smtp.gmail.com"), os.getenv("MAIL_TO")
    user, pw = os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD")
    if not (to and user and pw):
        print("E-post hoppas över: sätt SMTP_USER, SMTP_PASSWORD och MAIL_TO som secrets.")
        return
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, os.getenv("MAIL_FROM", user), to
    msg.set_content(text)
    msg.add_alternative(html_body, subtype="html")
    with smtplib.SMTP_SSL(host, int(os.getenv("SMTP_PORT", "465")), timeout=30) as s:
        s.login(user, pw)
        s.send_message(msg)
    print(f"Skickade e-post till {to}")


def _webhook(title: str, jobs: list[Job]) -> None:
    url = os.getenv("WEBHOOK_URL")
    if not url:
        print("Webhook hoppas över: sätt WEBHOOK_URL som secret.")
        return
    lines = [f"**{title}**"] + [f"• [{j.title}]({j.url}) – {j.company} (sista dag {_deadline(j)})" for j in jobs]
    # Discord tillåter 2000 tecken, Slack mer. Skicka i bitar.
    chunk = ""
    for line in lines:
        if len(chunk) + len(line) > 1900:
            _post_hook(url, chunk)
            chunk = ""
        chunk += line + "\n"
    if chunk:
        _post_hook(url, chunk)


def _post_hook(url: str, text: str) -> None:
    payload = {"content": text} if "discord" in url else {"text": text}
    requests.post(url, json=payload, timeout=30).raise_for_status()
