"""Formaterar resultatet och skickar det via GitHub-issue, e-post och/eller webhook."""

from __future__ import annotations

import html
import logging
import os
import re
import smtplib
from dataclasses import dataclass, field
from datetime import date
from email.message import EmailMessage

import requests

from .config import Config
from .models import Job
from .redact import redact
from .template import suggest_template

log = logging.getLogger(__name__)

GITHUB_API = "https://api.github.com"
DISCORD_LIMIT = 1900
APPLY_HINT = (
    "✍️ **Vill du söka någon av dem?** Öppna ditt repo i Claude Code och skriv `/ansokan` följt av annonsens "
    "länk, så får du hjälp med CV och personligt brev. Vid annonsen står vilken CV-mall som verkar passa."
)


_MD_SPECIAL = re.compile(r"([\\`*_{}\[\]()<>#|~!])")


def md_escape(s: str) -> str:
    """Gör text från annonser ofarlig i Markdown.

    Specialtecken escapas så att länkar och formatering inte går sönder, och @ följs av ett
    osynligt tecken så att ingen GitHub-användare får en notis för att en annons nämner dem.
    """
    s = _MD_SPECIAL.sub(r"\\\1", s.replace("\n", " "))
    return s.replace("@", "@&#8203;")


def safe_url(url: str) -> str:
    """Bara http(s)-adresser, med tecken som bryter Markdown-länkar kodade."""
    url = url.strip()
    if not re.match(r"(?i)^https?://", url):
        return ""
    return (
        url.replace(" ", "%20")
        .replace("(", "%28")
        .replace(")", "%29")
        .replace("<", "%3C")
        .replace(">", "%3E")
    )


_DISCORD_SPECIAL = re.compile(r"([\\`*_~|\[\]])")


def discord_escape(s: str) -> str:
    """Discord: escapa formatering. Pingar stoppas av allowed_mentions i _post_webhook."""
    return _DISCORD_SPECIAL.sub(r"\\\1", s.replace("\n", " "))


def _md_link(text: str, url: str) -> str:
    u = safe_url(url)
    return f"[{md_escape(text)}]({u})" if u else md_escape(text)


def _deadline(j: Job) -> str:
    return j.deadline.isoformat() if j.deadline else "ej angiven"


def _template(j: Job) -> str:
    """Föreslagen mall för skillen ansokan, om annonsen ger en ledtråd."""
    name = suggest_template(j)
    return f" · CV-mall: {name}" if name else ""


def stars(j: Job) -> str:
    """Relevans som 1-3 stjärnor, utifrån poängen i matcher.evaluate."""
    n = 3 if j.score >= 9 else 2 if j.score >= 5.5 else 1
    return "★" * n + "☆" * (3 - n)


def render_markdown(jobs: list[Job], cfg: Config, today: date, total_new: int) -> str:
    profile = md_escape(", ".join(x for x in [cfg.linje, cfg.universitet, f"åk {cfg.arskurs}"] if x))
    places = md_escape(", ".join(cfg.orter + cfg.lan)) or "alla"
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
        lines.append(f"- {stars(j)} **{_md_link(j.title, j.url)}** – {md_escape(j.company)}")
        lines.append(
            f"  {md_escape(j.location) or 'ort ej angiven'} · sista dag: {_deadline(j)}"
            f" · {md_escape('; '.join(j.reasons))}{_template(j)}"
        )
        lines.extend(f"  ⚠️ {md_escape(w)}" for w in j.warnings)
    if total_new > len(jobs):
        lines.append(f"\n_…och {total_new - len(jobs)} till som kommer nästa gång (höj max_per_utskick)._")
    lines.append(f"\n{APPLY_HINT}")
    return "\n".join(lines) + "\n"


def render_html(jobs: list[Job], today: date) -> str:
    rows = []
    for j in jobs:
        warn = "".join(f"<div style='color:#b45309'>⚠️ {html.escape(w)}</div>" for w in j.warnings)
        rows.append(
            "<li style='margin-bottom:12px'>"
            f"{stars(j)} <a href='{html.escape(safe_url(j.url))}'><b>{html.escape(j.title)}</b></a>"
            f" – {html.escape(j.company)}<br>"
            f"<span style='color:#555'>{html.escape(j.location or 'ort ej angiven')}"
            f" · sista dag: {_deadline(j)}{_template(j)}</span>{warn}</li>"
        )
    body = "<ul>" + "".join(rows) + "</ul>" if rows else "<p>Inga nya annonser idag.</p>"
    return f"<h2>Sommarjobb {today.isoformat()}: {len(jobs)} nya</h2>{body}"


@dataclass
class SendResult:
    """Vilka utskickskanaler som lyckades och vilka som misslyckades."""

    delivered: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)


def send_all(jobs: list[Job], cfg: Config, today: date, markdown: str) -> SendResult:
    """Skickar via alla påslagna kanaler. En kanal som går fel stoppar inte de andra."""
    opts = cfg.utskick
    result = SendResult()
    if not jobs and not opts.get("skicka_tomma", False):
        log.info("Inga nya annonser, skickar inget.")
        result.delivered.append("(inget att skicka)")
        return result
    title = f"Sommarjobb {today.isoformat()}: {len(jobs)} nya"
    channels = []
    if opts.get("github_issue", True):
        channels.append(("github_issue", lambda: send_github_issue(title, markdown)))
    if opts.get("epost", False):
        channels.append(("epost", lambda: send_email(title, markdown, render_html(jobs, today))))
    if opts.get("webhook", False):
        channels.append(("webhook", lambda: send_webhook(title, jobs)))
    if not channels:
        log.warning("Inga utskick är påslagna under 'utskick' i config.yaml.")
        result.delivered.append("(inga kanaler)")
    for name, send in channels:
        try:
            sent = send()
        except Exception as e:
            log.error("%s misslyckades: %s", name, redact(str(e)))
            result.failed.append(name)
            continue
        if sent:
            result.delivered.append(name)
        else:
            result.failed.append(name)
    return result


def send_github_issue(title: str, body: str) -> bool:
    repo, token = os.getenv("GITHUB_REPOSITORY"), os.getenv("GITHUB_TOKEN")
    if not (repo and token):
        log.info("GitHub-issue hoppas över (GITHUB_REPOSITORY/GITHUB_TOKEN saknas, körs lokalt?)")
        return False
    url = f"{GITHUB_API}/repos/{repo}/issues"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    payload: dict[str, object] = {"title": title, "body": body[:65000], "labels": ["sommarjobb"]}
    if owner := os.getenv("GITHUB_REPOSITORY_OWNER"):
        payload["assignees"] = [owner]
    r = requests.post(url, json=payload, headers=headers, timeout=30)
    if r.status_code == 422 and "assignees" in payload:  # t.ex. en organisation äger repot
        payload.pop("assignees")
        r = requests.post(url, json=payload, headers=headers, timeout=30)
    if r.status_code == 410:
        raise RuntimeError(
            "Issues är avstängt i repot (vanligt i forkar). Slå på det under "
            "Settings → General → Features → Issues."
        )
    r.raise_for_status()
    log.info("Skapade issue: %s", r.json().get("html_url"))
    return True


def send_email(subject: str, text: str, html_body: str) -> bool:
    to, user, password = os.getenv("MAIL_TO"), os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD")
    if not (to and user and password):
        log.warning("E-post hoppas över: sätt SMTP_USER, SMTP_PASSWORD och MAIL_TO som secrets.")
        return False
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, os.getenv("MAIL_FROM", user), to
    msg.set_content(text)
    msg.add_alternative(html_body, subtype="html")
    host = os.getenv("SMTP_HOST") or "smtp.gmail.com"
    port = int(os.getenv("SMTP_PORT") or "465")
    with smtplib.SMTP_SSL(host, port, timeout=30) as smtp:
        smtp.login(user, password)
        smtp.send_message(msg)
    log.info("Skickade e-post")
    return True


def send_webhook(title: str, jobs: list[Job]) -> bool:
    url = os.getenv("WEBHOOK_URL")
    if not url:
        log.warning("Webhook hoppas över: sätt WEBHOOK_URL som secret.")
        return False
    slack = "discord" not in url
    lines = [f"*{title}*" if slack else f"**{title}**"]
    for j in jobs:
        link = safe_url(j.url)
        if slack:
            name = _slack_escape(j.title)
            entry = f"<{link}|{name}>" if link else name
            lines.append(f"• {entry} – {_slack_escape(j.company)} (sista dag {_deadline(j)})")
        else:
            name = discord_escape(j.title)
            entry = f"[{name}]({link})" if link else name
            lines.append(f"• {entry} – {discord_escape(j.company)} (sista dag {_deadline(j)})")
    chunk = ""
    for line in lines:  # Discord tillåter 2000 tecken per meddelande
        if len(chunk) + len(line) > DISCORD_LIMIT:
            _post_webhook(url, chunk)
            chunk = ""
        chunk += line + "\n"
    if chunk:
        _post_webhook(url, chunk)
    return True


def _slack_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _post_webhook(url: str, text: str) -> None:
    # Discord: allowed_mentions stoppar @everyone/@here och rollpingar från annonstext.
    payload: dict[str, object] = (
        {"content": text, "allowed_mentions": {"parse": []}} if "discord" in url else {"text": text}
    )
    requests.post(url, json=payload, timeout=30).raise_for_status()
