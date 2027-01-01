"""Tester för hemligheter, Markdown-säkerhet och att misslyckade utskick hanteras rätt."""

import json
from datetime import date

import pytest

import bevakare.notify as notify
import bevakare.pipeline as pipeline
from bevakare.config import Config
from bevakare.models import Job
from bevakare.redact import redact
from bevakare.sources import google_jobs


def test_redact_query_and_env(monkeypatch):
    monkeypatch.setenv("SMTP_PASSWORD", "superhemligt")
    msg = "401 for url: https://serpapi.com/search.json?q=x&api_key=ABC123&gl=se (superhemligt)"
    out = redact(msg)
    assert "ABC123" not in out and "superhemligt" not in out
    assert "api_key=***" in out and "gl=se" in out


def test_collect_redacts_source_errors(monkeypatch):
    def boom():
        raise RuntimeError("fel för url: https://serpapi.com/search.json?api_key=NYCKEL42")

    monkeypatch.setattr(pipeline, "source_tasks", lambda cfg: [("google_jobs", boom)])
    result = pipeline.collect(Config())
    assert result.errors and "NYCKEL42" not in result.errors[0]


def _job(title="Summer Intern", company="Acme", url="https://x.se/1"):
    j = Job("x", "1", title, company, url, "Stockholm")
    j.reasons = ["typ: intern"]
    return j


def test_markdown_neutralises_mentions_and_links():
    j = _job("Intern @everyone ](javascript:alert(1))", "Bolag @SweeCode", "javascript:alert(1)")
    md = notify.render_markdown([j], Config(), date(2026, 12, 21), 1)
    assert "@everyone" not in md and "@SweeCode" not in md
    assert "](javascript" not in md
    assert "(javascript:alert" not in md.replace("\\(", "")


def test_markdown_keeps_normal_links():
    md = notify.render_markdown([_job(url="https://x.se/a(b)")], Config(), date(2026, 12, 21), 1)
    assert "[Summer Intern](https://x.se/a%28b%29)" in md
    assert "/ansokan" in md


def test_discord_payload_blocks_mentions(monkeypatch):
    sent = []

    class R:
        def raise_for_status(self):
            pass

    monkeypatch.setattr(notify.requests, "post", lambda url, json, timeout: sent.append(json) or R())
    monkeypatch.setenv("WEBHOOK_URL", "https://discord.com/api/webhooks/1/x")
    assert notify.send_webhook("t", [_job("@everyone kom")])
    assert sent[0]["allowed_mentions"] == {"parse": []}


def test_issue_410_gives_clear_error(monkeypatch):
    class R:
        status_code = 410

    monkeypatch.setenv("GITHUB_REPOSITORY", "a/b")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.delenv("GITHUB_REPOSITORY_OWNER", raising=False)
    monkeypatch.setattr(notify.requests, "post", lambda *a, **k: R())
    with pytest.raises(RuntimeError, match="Issues"):
        notify.send_github_issue("t", "b")


def test_one_failing_channel_does_not_stop_others(monkeypatch):
    calls = []

    def fail(*a):
        raise RuntimeError("smtp nere")

    monkeypatch.setattr(notify, "send_github_issue", lambda *a: calls.append("issue") or True)
    monkeypatch.setattr(notify, "send_email", fail)
    cfg = Config(utskick={"github_issue": True, "epost": True})
    res = notify.send_all([_job()], cfg, date(2026, 12, 21), "md")
    assert calls == ["issue"] and res.delivered == ["github_issue"] and res.failed == ["epost"]


def _setup_run(tmp_path, monkeypatch):
    cfg = tmp_path / "c.yaml"
    cfg.write_text(
        "profil: {linje: datateknik}\nplats: {orter: [Stockholm]}\nkategorier: [tech]\n"
        "kallor: {jobtech: false}\nutskick: {github_issue: true, epost: true}\n",
        encoding="utf-8",
    )
    jobs = [Job("x", "1", "Software Engineering Intern", "Co", "https://x/1", "Stockholm")]
    monkeypatch.setattr(pipeline, "collect", lambda c: pipeline.Collected(list(jobs), []))
    return cfg, tmp_path / "data" / "seen.json"


def test_partial_failure_still_saves_state(tmp_path, monkeypatch):
    cfg, state = _setup_run(tmp_path, monkeypatch)
    monkeypatch.setattr(
        pipeline, "send_all", lambda *a: notify.SendResult(delivered=["github_issue"], failed=["epost"])
    )
    code = pipeline.run(pipeline.RunOptions(cfg, state, None, today=date(2026, 12, 21)))
    assert code == 1
    assert json.loads(state.read_text())
    assert (state.parent / "senaste_korning.json").exists()


def test_total_failure_saves_run_time_but_not_seen(tmp_path, monkeypatch):
    cfg, state = _setup_run(tmp_path, monkeypatch)
    monkeypatch.setattr(pipeline, "send_all", lambda *a: notify.SendResult(failed=["github_issue", "epost"]))
    code = pipeline.run(pipeline.RunOptions(cfg, state, None, today=date(2026, 12, 21)))
    assert code == 1
    assert not state.exists()
    assert (state.parent / "senaste_korning.json").exists()


def test_dry_run_writes_nothing(tmp_path, monkeypatch):
    cfg, state = _setup_run(tmp_path, monkeypatch)
    pipeline.run(pipeline.RunOptions(cfg, state, tmp_path / "d", dry_run=True, today=date(2026, 12, 21)))
    assert not (tmp_path / "d").exists() and not state.exists()


def test_budget_per_day_and_month(tmp_path):
    p = tmp_path / "u.json"
    b = google_jobs.Budget(p, 10, per_day=1, today=date(2026, 12, 21))
    assert b.take() and not b.take()
    b.save()
    # samma dag, ny körning: inga fler sökningar
    assert not google_jobs.Budget(p, 10, per_day=1, today=date(2026, 12, 21)).take()
    # nästa dag: en ny sökning
    b2 = google_jobs.Budget(p, 10, per_day=1, today=date(2026, 12, 22))
    assert b2.take() and b2.used == 2
    # ny månad: nollställt
    assert google_jobs.Budget(p, 10, per_day=1, today=date(2027, 1, 1)).used == 0


def test_budget_reads_old_format(tmp_path):
    p = tmp_path / "u.json"
    p.write_text('{"2026-12": 7}')
    assert google_jobs.Budget(p, 10, today=date(2026, 12, 21)).used == 7
