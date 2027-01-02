"""Vilken CV-mall som föreslås för en annons."""

from datetime import date
from pathlib import Path

import pytest

from bevakare import notify
from bevakare.config import Config
from bevakare.models import Job
from bevakare.template import TEMPLATES, suggest_template


def _job(title, company="Acme", description=""):
    return Job("x", "1", title, company, "https://x.se/1", "Stockholm", description)


@pytest.mark.parametrize(
    ("title", "template"),
    [
        ("Summer Internship 2027 Stockholm Business & Operations", "industri-teknik"),
        ("Summer Internship 2027 Stockholm R&D", "industri-teknik"),
        ("Summer Technology Program 2027", "industri-teknik"),
        ("Software Engineer Intern", "tech"),
        ("Intern – Data Scientist", "tech"),
        ("Sommarjobb 2027 Treasury Operations", "finans"),
        ("Summer Internship hos Swedbank Robur", "finans"),
        ("Summer Internship 2027 i Consulting Stockholm", "konsult"),
    ],
)
def test_titeln_avgor(title, template):
    assert suggest_template(_job(title)) == template


def test_texten_anvands_nar_titeln_inte_sager_nagot():
    assert (
        suggest_template(_job("Summer Intern", description="Equity research and asset management."))
        == "finans"
    )
    assert suggest_template(_job("Summer Intern", description="Vi har kontor nära en bank.")) == ""


def test_alla_forslag_har_en_mall_i_skillen():
    mallar = Path(__file__).parents[1] / ".claude/skills/ansokan/mallar"
    assert {p.stem for p in mallar.glob("*.md")} == set(TEMPLATES)


def test_forslaget_syns_i_utskicket():
    jobs = [_job("Software Intern"), _job("Summer Intern")]
    md = notify.render_markdown(jobs, Config(), date(2027, 1, 1), 2)
    assert md.count("CV-mall: ") == 1 and "CV-mall: tech" in md
    assert "CV-mall: tech" in notify.render_html(jobs, date(2027, 1, 1))
