"""Fler Google-sökningar, Workday-paus, kända öppningsdatum, mindre brus och LinkedIn auto."""

from datetime import date

from bevakare.config import Config
from bevakare.matcher import evaluate, is_term_internship
from bevakare.models import Job
from bevakare.reminders import due
from bevakare.sources import ats, google_jobs, linkedin
from bevakare.sources.registry import source_tasks

TODAY = date(2027, 1, 12)


def cfg(**kw):
    base = dict(
        linje="industriell ekonomi",
        orter=["Stockholm", "Uppsala"],
        lan=["Stockholms län"],
        jobbtyper=["sommarjobb", "internship"],
        kategorier=["ingenjör", "tech", "finans"],
        uteslut_ord=["bemanning*", "rekryter*"],
    )
    base.update(kw)
    return Config(**base)


def job(title, desc="finance and engineering", loc="Stockholm, Sweden"):
    return Job("t", title, title, "Acme", "https://x", loc, desc)


def test_term_internships_are_noise():
    assert is_term_internship("praktik som ekonomikonsult - höst 2026 & vår 2027", ["internship"])
    assert is_term_internship("lia-praktik ekonomi", ["internship"])
    assert not is_term_internship("summer internship 2027", ["internship"])
    assert not is_term_internship("praktik sommar och höst 2027", ["internship"])
    assert not is_term_internship("praktik höst 2027", ["exjobb"])
    j = job("Praktik som ekonomikonsult - Höst 2026 & Vår 2027")
    assert not evaluate(j, cfg(), TODAY) and "terminen" in j.rejected


def test_recruitment_and_staffing_titles_are_excluded():
    assert not evaluate(job("Sommarjobb på Simplex Bemanning i Stockholm"), cfg(), TODAY)
    assert not evaluate(job("Praktik inom rekrytering och headhunting"), cfg(), TODAY)


def test_reminders_on_opening_day_and_a_week_after():
    c = cfg(
        kommande=[
            {"datum": "2027-01-12", "stanger": "2027-02-21", "foretag": "Scania", "roll": "STP", "url": "u"},
            {"datum": "2027-01-15", "foretag": "Trafikverket", "roll": "Sommarjobb"},
            {"datum": "2027-01-01", "foretag": "Gammal", "roll": "x"},
        ]
    )
    [j] = due(c, TODAY)
    assert j.company == "Scania" and j.title == "Öppnar nu: STP" and str(j.deadline) == "2027-02-21"
    assert {x.company for x in due(c, date(2027, 1, 19))} == {"Scania", "Trafikverket"}
    assert due(c, date(2027, 1, 11)) == []


def test_daily_quota_spreads_remaining_searches():
    assert google_jobs.daily_quota(8, None, TODAY) == 8
    assert google_jobs.daily_quota(8, 240, date(2027, 1, 1)) == 8  # 240 / 31 dagar, uppåt
    assert google_jobs.daily_quota(8, 20, date(2027, 1, 22)) == 2  # 20 / 10 dagar
    assert google_jobs.daily_quota(8, 3, date(2027, 1, 1)) == 1
    assert google_jobs.daily_quota(8, 0, TODAY) == 0


def test_searches_rotate_over_phrases_and_places():
    qs = google_jobs.todays_searches(["summer internship", "sommarjobb"], ["Stockholm", "Uppsala"], 4, TODAY)
    assert sorted(qs) == sorted(
        [
            "summer internship Stockholm",
            "sommarjobb Stockholm",
            "summer internship Uppsala",
            "sommarjobb Uppsala",
        ]
    )


def test_google_fetch_pages_and_respects_account(monkeypatch, tmp_path):
    calls = []

    class Resp:
        ok, status_code, reason = True, 200, "OK"

        def __init__(self, data):
            self._d = data

        def json(self):
            return self._d

    class Sess:
        def get(self, url, params=None, timeout=None):
            if "account" in url:
                return Resp({"total_searches_left": 1})
            calls.append(params.get("next_page_token"))
            n = 10 if not params.get("next_page_token") else 2
            rows = [{"title": f"Intern {len(calls)}-{i}", "job_id": f"{len(calls)}-{i}"} for i in range(n)]
            return Resp({"jobs_results": rows, "serpapi_pagination": {"next_page_token": "t"}})

    monkeypatch.setenv("SERPAPI_KEY", "k")
    monkeypatch.setattr(google_jobs, "session", lambda: Sess())
    opts = {"sokningar": ["a", "b"], "sokningar_per_dag": 8, "sidor_per_sokning": 2, "orter": ["Stockholm"]}
    jobs = google_jobs.fetch(opts, "Stockholm", str(tmp_path))
    # 1 sökning kvar på kontot -> 1 fråga idag, och nästa sida bara om kvoten räcker
    assert calls == [None] and len(jobs) == 10


def test_workday_waits_out_429(monkeypatch):
    monkeypatch.setattr(ats, "WORKDAY_PAUSE", 0)
    monkeypatch.setattr(ats.time, "sleep", lambda s: None)
    seq = iter([429, 429, 200])

    class R:
        def __init__(self, code):
            self.status_code, self.headers = code, {"Retry-After": "1"}

    r = ats._polite(lambda: R(next(seq)))
    assert r.status_code == 200


def test_linkedin_auto_needs_secrets(monkeypatch):
    c = Config(kallor={"jobtech": False, "linkedin": {"mejl": {"pa": "auto"}}})
    for v in ("IMAP_USER", "IMAP_PASSWORD", "SMTP_USER", "SMTP_PASSWORD"):
        monkeypatch.delenv(v, raising=False)
    assert [n for n, _ in source_tasks(c)] == []
    monkeypatch.setenv("IMAP_USER", "a@gmail.com")
    monkeypatch.setenv("IMAP_PASSWORD", "x")
    assert linkedin.has_credentials()
    assert [n for n, _ in source_tasks(c)] == ["linkedin/mejl"]
