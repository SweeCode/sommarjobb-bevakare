"""Tester för bredare sökning: fler jobbtyper, län-filtrering, vaga orter och nya källor."""

from datetime import date

from bevakare import discover
from bevakare.config import Config
from bevakare.matcher import evaluate
from bevakare.models import Job
from bevakare.pipeline import explain
from bevakare.sources import ats, jobtech

TODAY = date(2026, 12, 21)


def cfg(**kw):
    base = dict(
        linje="industriell ekonomi",
        arskurs=1,
        orter=["Stockholm", "Solna", "Södertälje", "Uppsala"],
        lan=["Stockholms län"],
        jobbtyper=["sommarjobb", "internship"],
        kategorier=["ingenjör", "tech", "finans", "konsult"],
    )
    base.update(kw)
    return Config(**base)


def job(title, desc="", loc="Stockholm, Sweden", company="Acme"):
    return Job("t", title, title, company, "https://x", loc, desc)


def test_programs_and_summer_analysts_count_as_student_roles():
    for title in [
        "Summer Technology Program 2027",
        "Silex Accelerate Program 2027",
        "2027 EMEA Stockholm Engineering Summer Analyst",
        "Business Analyst Internships 2027",
        "Summer Student - Finance",
    ]:
        assert evaluate(job(title, "engineering and finance team"), cfg(), TODAY), title


def test_rejection_reason_is_recorded():
    j = job("Senior Engineer", "experience from summer jobs is meriterande")
    assert not evaluate(j, cfg(), TODAY)
    assert j.rejected == "inte en studentroll"
    j = job("Summer Intern 2027 - Finance", loc="Göteborg, Sweden")
    assert not evaluate(j, cfg(), TODAY)
    assert j.rejected == "fel ort"


def test_workday_multiple_locations_falls_back_to_text():
    j = job("Summer Intern 2027 - Engineering", "Based in our Stockholm office.", loc="3 Locations")
    assert evaluate(j, cfg(), TODAY)


def test_nordic_location_needs_sweden_in_text():
    assert evaluate(job("Finance Intern", "You will work from Stockholm.", loc="Nordics"), cfg(), TODAY)
    assert not evaluate(job("Finance Intern", "You will work from Oslo.", loc="Nordics"), cfg(), TODAY)


def test_region_codes_from_config():
    assert jobtech.region_codes(cfg()) == ["01", "03"]
    assert jobtech.region_codes(cfg(orter=[], lan=["Västra Götalands län"])) == ["14"]


class _Resp:
    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data

    def raise_for_status(self):
        pass


def _session(monkeypatch, responder):
    class Sess:
        def get(self, url, **k):
            return _Resp(responder(url, k.get("params") or {}))

    monkeypatch.setattr(ats, "session", lambda: Sess())


def test_ashby(monkeypatch):
    _session(
        monkeypatch,
        lambda url, p: {
            "jobs": [
                {
                    "id": "a1",
                    "title": "Summer Intern",
                    "location": "Stockholm",
                    "secondaryLocations": [{"location": "Remote"}],
                    "descriptionPlain": "Hej",
                    "jobUrl": "https://jobs.ashbyhq.com/acme/a1",
                    "publishedAt": "2026-12-01T10:00:00Z",
                },
                {"id": "a2", "title": "Hidden", "isListed": False},
            ]
        },
    )
    [j] = ats.ashby("acme")
    assert (j.id, j.location, j.url) == ("acme:a1", "Stockholm, Remote", "https://jobs.ashbyhq.com/acme/a1")


def test_workable(monkeypatch):
    _session(
        monkeypatch,
        lambda url, p: {
            "name": "Acme AB",
            "jobs": [
                {"title": "Intern", "shortcode": "X1", "city": "Solna", "country": "Sweden", "url": "u"}
            ],
        },
    )
    [j] = ats.workable("acme")
    assert (j.company, j.location, j.id) == ("Acme AB", "Solna, Sweden", "acme:X1")


def test_eightfold_paginates_and_dedupes(monkeypatch):
    def responder(url, p):
        assert p["domain"] == "ericsson.com"
        if p["start"] == 0:
            return {
                "positions": [
                    {"id": i, "name": f"Summer Intern {i}", "location": "Stockholm"} for i in range(10)
                ]
            }
        return {
            "positions": [{"id": 99, "name": "Summer Intern 99", "location": "Kista", "t_create": 1765000000}]
        }

    _session(monkeypatch, responder)
    jobs = ats.eightfold("jobs.ericsson.com", search_texts=("intern", "summer"))
    assert len(jobs) == 11
    assert jobs[0].company == "Ericsson"
    assert any(j.published for j in jobs)


def test_discover_reports_sweden_and_student_roles():
    def fake(slug):
        if slug != "acme":
            raise RuntimeError("404")
        return [job("Summer Intern 2027", loc="Stockholm, Sweden"), job("Engineer", loc="Berlin")]

    [hit] = discover.probe("Acme", {"greenhouse": fake})
    assert (hit.slug, hit.total, hit.sweden, hit.student_sweden) == ("acme", 2, 1, ["Summer Intern 2027"])


def test_slug_variants():
    assert discover.slug_variants("Epidemic Sound") == ["epidemicsound", "epidemic-sound", "Epidemic Sound"]


def test_explain_lists_near_misses():
    a = job("Summer Intern 2027", loc="Göteborg")
    b = job("Summer Intern 2027 - Marketing")
    for j in (a, b):
        evaluate(j, cfg(), TODAY)
    out = explain([a, b], [b] if not b.rejected else [])
    assert "fel ort" in out and "Studentroller som nästan kom med" in out


def test_serpapi_budget_refund(tmp_path):
    from bevakare.sources.google_jobs import Budget

    b = Budget(tmp_path / "u.json", limit=90, per_day=1, today=TODAY)
    assert b.take() and not b.take()
    b.refund()
    assert b.take()
