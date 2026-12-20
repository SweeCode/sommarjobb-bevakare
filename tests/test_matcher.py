from datetime import date

from bevakare.config import Config
from bevakare.matcher import dedupe, evaluate, rank
from bevakare.models import Job
from bevakare.sources.jobtech import _to_job
from bevakare.textmatch import find_terms

TODAY = date(2026, 12, 20)


def cfg(**kw):
    base = dict(linje="industriell ekonomi", universitet="LTU", arskurs=1,
                orter=["Stockholm", "Solna", "Södertälje"], lan=["Stockholms län"],
                jobbtyper=["sommarjobb", "internship"], kategorier=["finans", "tech"],
                uteslut_ord=["undersköterska"])
    base.update(kw)
    return Config(**base)


def job(title, desc="", loc="Stockholm, Stockholms län", deadline=None, company="Acme"):
    return Job("t", title, title, company, "https://x", loc, desc, deadline)


def test_textmatch_word_boundaries():
    assert find_terms("international business", ["intern"]) == []
    assert find_terms("summer intern 2027", ["intern"]) == ["intern"]
    assert find_terms("byggprojekt i stockholm", ["bygg*"]) == ["bygg*"]
    assert find_terms("sommarjobb på kraftbolag", ["ai"]) == []


def test_relevant_internship_matches():
    j = job("Summer Internship 2027 – Finance", "Join our corporate finance team")
    assert evaluate(j, cfg(), TODAY)
    assert j.score > 0


def test_non_student_job_rejected():
    assert not evaluate(job("Financial Controller", "Vi söker en erfaren controller"), cfg(), TODAY)


def test_irrelevant_summer_job_only_in_broad_mode():
    j = job("Sommarjobb som vaktmästare", "Sommarjobb för dig som gillar att skruva")
    assert not evaluate(j, cfg(), TODAY)
    assert evaluate(j, cfg(bred_sokning=True), TODAY)


def test_excluded_words():
    assert not evaluate(job("Sommarjobb undersköterska", "finans"), cfg(bred_sokning=True), TODAY)


def test_wrong_location():
    assert not evaluate(job("Summer internship finance", loc="Göteborg, Västra Götalands län"), cfg(), TODAY)
    assert evaluate(job("Summer internship finance", loc="Remote"), cfg(), TODAY)
    assert evaluate(job("Summer internship finance", loc="London, UK"), cfg(utomlands=True), TODAY)


def test_expired_deadline():
    assert not evaluate(job("Summer internship finance", deadline=date(2026, 12, 1)), cfg(), TODAY)


def test_late_study_warning():
    j = job("Summer Internship Tech", "You are a master's student in your final year")
    assert evaluate(j, cfg(), TODAY)
    assert j.warnings
    j2 = job("Summer Internship Tech", "You are a master's student in your final year")
    evaluate(j2, cfg(arskurs=4), TODAY)
    assert not j2.warnings


def test_senior_title_rejected_unless_intern():
    assert not evaluate(job("Senior Software Engineer", "we also have a summer internship"), cfg(), TODAY)
    assert evaluate(job("Software Engineer Intern", "senior mentors"), cfg(), TODAY)


def test_university_bonus_and_rank():
    a = job("Summer internship tech", "för studenter på LTU")
    b = job("Summer internship tech", "")
    for j in (a, b):
        evaluate(j, cfg(), TODAY)
    assert a.score > b.score
    a.id, b.id = "a", "b"
    assert rank([b, a])[0] is a


def test_dedupe_across_sources():
    a = job("Summer Intern 2027", company="Ericsson AB")
    b = job("Summer intern 2027", company="Ericsson AB")
    b.source = "other"
    assert len(dedupe([a, b])) == 1


def test_jobtech_parsing():
    hit = {"id": "123", "headline": "Sommarjobb ingenjör", "webpage_url": "https://af/123",
           "application_deadline": "2027-01-31T23:59:59", "publication_date": "2026-12-01T10:00:00",
           "employer": {"name": "Scania"}, "description": {"text": "Sommarjobb för studenter"},
           "workplace_address": {"municipality": "Södertälje", "region": "Stockholms län", "country": "Sverige"}}
    j = _to_job(hit)
    assert j.deadline == date(2027, 1, 31)
    assert j.location == "Södertälje, Stockholms län, Sverige"
    assert evaluate(j, cfg(kategorier=["ingenjör"]), TODAY)
