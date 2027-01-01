"""Skillen ansokan: PDF-skriptet och att privata filer hålls utanför git."""

import importlib.util
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[1]
SKILL = ROOT / ".claude/skills/ansokan"


def _script(name):
    spec = importlib.util.spec_from_file_location(name, SKILL / f"scripts/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


skapa_pdf = _script("skapa_pdf")
logg = _script("logg")


def test_exempel_cv_blir_html():
    cv = yaml.safe_load((SKILL / "mallar/exempel-cv.yaml").read_text(encoding="utf-8"))
    out = skapa_pdf.cv_html(cv)
    assert "<h1>Kim Exempelsson</h1>" in out
    assert "<b>Lagermedarbetare</b>, Exempellager AB" in out
    assert "<b>Programmering:</b> Python, MATLAB" in out


def test_brev_escapas_och_behaller_radbrytningar():
    out = skapa_pdf.letter_html("# Hej\n\nR&D <b>\nrad två", None)
    assert "<h2>Hej</h2>" in out
    assert "R&amp;D &lt;b&gt;<br>rad två" in out


def test_lucka_stoppar_fardig_pdf(tmp_path, capsys):
    brev = tmp_path / "brev.md"
    brev.write_text("Hej\n\n[DINA ORD: varför just\nni]", encoding="utf-8")
    assert skapa_pdf.main([str(brev)]) == 1
    assert "varför just" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == [brev]


@pytest.mark.parametrize("utkast", [True, False])
def test_utan_webblasare_sparas_html(tmp_path, monkeypatch, utkast):
    monkeypatch.setattr(skapa_pdf, "find_browser", lambda: None)
    brev = tmp_path / "brev.md"
    brev.write_text("Hej [DINA ORD: motiv]" if utkast else "Hej", encoding="utf-8")
    assert skapa_pdf.main([str(brev), *(["--utkast"] if utkast else [])]) == 2
    sparad = (tmp_path / ("brev-utkast.html" if utkast else "brev.html")).read_text(encoding="utf-8")
    assert ("<mark>[DINA ORD: motiv]</mark>" in sparad) is utkast


def test_ansokningar_ignoreras_av_git():
    assert "/ansokningar/" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()


def test_mallar_i_skillen_finns():
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    for path in re.findall(r"\]\((mallar/[^)]+)\)", text):
        assert (SKILL / path).is_file()


def _kor(path, *args):
    return logg.main([str(path), *args])


def test_logg_raknar_avslag_efter_intervju_som_vidare(tmp_path, capsys):
    path = tmp_path / "logg.yaml"
    for namn, vinkel in [("a", "affär"), ("b", "affär"), ("c", "teknik")]:
        assert (
            _kor(path, "ny", namn, "--foretag", namn, "--roll", "Intern", "--vinkel", vinkel, "--brev", "ja")
            == 0
        )
        assert _kor(path, "status", namn, "sökt") == 0
    _kor(path, "status", "a", "intervju")
    _kor(path, "status", "a", "avslag", "--notering", "sökte någon äldre")
    _kor(path, "status", "b", "avslag")
    capsys.readouterr()
    _kor(path, "visa")
    out = capsys.readouterr().out
    assert "1 av 2 besvarade gick vidare. 1 väntar på svar." in out
    assert "- affär: 1 av 2 gick vidare" in out
    assert "- teknik" not in out  # inget svar än
    assert "för få" in out


def test_logg_stoppar_dubblett_och_okant_id(tmp_path, capsys):
    path = tmp_path / "logg.yaml"
    assert _kor(path, "ny", "a", "--foretag", "A", "--roll", "R") == 0
    assert _kor(path, "ny", "a", "--foretag", "A", "--roll", "R") == 1
    assert _kor(path, "status", "b", "sökt") == 1
    assert "Finns: a" in capsys.readouterr().err
