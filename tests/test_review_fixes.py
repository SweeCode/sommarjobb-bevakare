"""Tester för felen som hittades i genomgången i december 2026."""

from datetime import date

import pytest

import bevakare.pipeline as pipeline
from bevakare.config import Config, load_config
from bevakare.matcher import evaluate, required_year
from bevakare.models import Job
from bevakare.notify import SendResult
from bevakare.season import season_year, with_year
from bevakare.sources import jobtech

TODAY = date(2026, 12, 29)


def cfg(**kw):
    base = dict(
        linje="industriell ekonomi",
        arskurs=1,
        orter=["Stockholm"],
        lan=["Stockholms län"],
        jobbtyper=["sommarjobb", "internship"],
        kategorier=["ingenjör", "tech", "finans"],
    )
    base.update(kw)
    return Config(**base)


def job(title, desc="", loc="Stockholm, Sweden", company="Acme AB", source="t", jid="1", deadline=None):
    return Job(source, jid, title, company, "https://x.se/" + jid, loc, desc, deadline)


@pytest.mark.parametrize(
    ("text", "year"),
    [
        ("du läser termin 5, 6 eller 7 på kth", 3),
        ("kräver årskurs 3-4", 3),
        ("you are a third-year student", 3),
        ("öppet för dig i årskurs 1 till årskurs 5", 1),
        ("undervisning i åk 7-9", None),
        ("vi har funnits i 5 år", None),
    ],
)
def test_required_year(text, year):
    got = required_year(text)
    assert (got[0] if got else None) == year


def test_term_requirement_warns_only_when_too_early():
    text = "Finance. Du läser termin 5, 6 eller 7."
    early, late = job("Summer Internship Finance", text), job("Summer Internship Finance", text)
    assert evaluate(early, cfg(), TODAY) and "termin 5" in early.warnings[0]
    assert evaluate(late, cfg(arskurs=3), TODAY) and not late.warnings


def test_started_master_warns():
    j = job("Summer Internship Consulting", "Du har påbörjat en relevant masterutbildning, business.")
    assert evaluate(j, cfg(), TODAY) and j.warnings


def test_bare_summer_job_is_shown_but_named_occupation_is_not():
    bare = job("Sommarjobb 2027", company="Peab")
    assert evaluate(bare, cfg(), TODAY) and any("kolla själv" in r for r in bare.reasons)
    assert not evaluate(job("Sommarjobb som vaktmästare"), cfg(), TODAY)
    assert not evaluate(job("Sommarjobb 2027", "Vi klipper gräs. " * 30), cfg(), TODAY)


def test_towns_in_county_match_without_county_name():
    for town in ["Tumba, Sweden", "Flemingsberg", "Haninge, Sweden"]:
        assert evaluate(job("Summer Intern Engineering", loc=town), cfg(), TODAY), town
    assert not evaluate(job("Summer Intern Engineering", loc="Malmö, Sweden"), cfg(), TODAY)


def test_graduate_programmes_need_trainee_job_type():
    text = "Our graduate program is for engineers in technology and finance."
    j = job("Acme Accelerate Program 2027", text)
    assert not evaluate(j, cfg(), TODAY) and j.rejected == "program för färdigutbildade"
    assert evaluate(
        job("Acme Accelerate Program 2027", text), cfg(jobbtyper=["internship", "trainee"]), TODAY
    )
    # ett riktigt sommarjobb påverkas inte av att texten nämner företagets traineeprogram
    assert evaluate(job("Summer Intern Finance", "Many continue to our trainee program."), cfg(), TODAY)


def test_platsbanken_current_employment_type_counts():
    hit = {
        "id": "1",
        "headline": "Junior analytiker",
        "employment_type": {"label": "Sommarjobb / feriejobb"},
        "description": {"text": "Du arbetar med data och finans."},
        "workplace_address": {"municipality": "Stockholm", "region": "Stockholms län"},
    }
    assert evaluate(jobtech._to_job(hit), cfg(), TODAY)


def test_exclude_words_do_not_hit_engineering_titles():
    words = load_config("config.yaml").uteslut_ord
    c = cfg(uteslut_ord=words)
    assert evaluate(job("Sommarjobb lagerautomation teknik"), c, TODAY)
    assert evaluate(job("Sommarjobb kassaflödesanalys finans"), c, TODAY)
    assert not evaluate(job("Sommarjobb lagermedarbetare logistik"), c, TODAY)
    assert not evaluate(job("Sommarjobb kassabiträde finans"), c, TODAY)


def test_season_year():
    assert season_year(date(2026, 12, 29)) == season_year(date(2027, 3, 1)) == 2027
    assert with_year("sommar ÅÅÅÅ", date(2027, 8, 1)) == "sommar 2028"


def _runner(tmp_path, monkeypatch):
    path = tmp_path / "c.yaml"
    path.write_text(
        "profil: {linje: datateknik}\nplats: {orter: [Stockholm]}\nkategorier: [tech]\n", encoding="utf-8"
    )
    sent = []
    monkeypatch.setattr(
        pipeline, "send_all", lambda jobs, *a: sent.append([j.key for j in jobs]) or SendResult(["x"])
    )

    def go(day, tasks):
        monkeypatch.setattr(pipeline, "source_tasks", lambda c: tasks)
        return pipeline.run(pipeline.RunOptions(path, tmp_path / "data/seen.json", tmp_path / "d", today=day))

    return go, sent


def test_same_job_from_new_source_is_not_sent_again(tmp_path, monkeypatch):
    go, sent = _runner(tmp_path, monkeypatch)
    go(TODAY, [("google", lambda: [job("Software Intern", company="SAAB", source="google")])])
    go(
        date(2026, 12, 30),
        [("jobtech", lambda: [job("Software intern", company="Saab AB", source="jobtech")])],
    )
    assert sent == [["google:1"], []]


def test_core_source_down_fails_the_run(tmp_path, monkeypatch):
    def boom():
        raise RuntimeError("503")

    go, _ = _runner(tmp_path, monkeypatch)
    ok = ("lever/x", lambda: [job("Kock")])
    assert go(TODAY, [("jobtech", boom), ok]) == 1
    assert go(TODAY, [("teamtailor/y", boom), ok]) == 0


def test_second_run_same_day_keeps_the_list(tmp_path, monkeypatch):
    go, _ = _runner(tmp_path, monkeypatch)
    digest = tmp_path / "d" / f"{TODAY}.md"
    go(TODAY, [("a", lambda: [job("Software Intern A")])])
    go(TODAY, [("a", list)])
    assert "Software Intern A" in digest.read_text()
    go(TODAY, [("a", lambda: [job("Software Intern B", jid="2")])])
    assert "Software Intern A" in digest.read_text() and "Software Intern B" in digest.read_text()


def test_graduation_year_and_deadline_in_text():
    text = "Finance. You expect to graduate in 2028–2029. Application deadline: 31/01-2027."
    j = job("Tech Summer Internship", text)
    assert evaluate(j, cfg(), TODAY)
    assert "2028" in j.warnings[0] and j.deadline == date(2027, 1, 31)
    late = job("Tech Summer Internship", text)
    assert evaluate(late, cfg(arskurs=3), TODAY) and not late.warnings
    assert not evaluate(job("Finance Intern", "Ansök senast 2026-12-01."), cfg(), TODAY)


def test_google_query_gets_place():
    from bevakare.sources.google_jobs import with_place

    assert with_place("summer internship", "Stockholm") == "summer internship Stockholm"
    assert with_place("sommarjobb stockholm", "Stockholm") == "sommarjobb stockholm"


def test_last_years_ads_are_rejected():
    assert not evaluate(job("Praktik finans - Höst 2025 & Vår 2026"), cfg(), TODAY)
    assert evaluate(job("Praktik finans - Höst 2026 & Vår 2027"), cfg(), TODAY)
