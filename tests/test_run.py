import json
from datetime import date

import bevakare.pipeline as m
from bevakare.models import Job


def test_full_run_marks_seen(tmp_path, monkeypatch):
    cfg = tmp_path / "c.yaml"
    cfg.write_text(
        "profil: {linje: datateknik}\nplats: {orter: [Stockholm]}\nkategorier: [tech]\n"
        "kallor: {jobtech: false}\nutskick: {github_issue: false}\n",
        encoding="utf-8",
    )
    jobs = [
        Job("x", str(i), f"Software Engineering Intern {i}", "Co", f"https://x/{i}", "Stockholm")
        for i in range(3)
    ]
    monkeypatch.setattr(m, "collect", lambda c: m.Collected(list(jobs), []))
    state = tmp_path / "seen.json"
    assert m.run(m.RunOptions(cfg, state, tmp_path / "d", today=date(2026, 12, 20))) == 0
    saved = json.loads(state.read_text())
    assert {k for k in saved if k.startswith("x:")} == {"x:0", "x:1", "x:2"}
    digest = (tmp_path / "d" / "2026-12-20.md").read_text()
    assert "3 nya annonser" in digest
    # andra körningen: inget nytt
    m.run(m.RunOptions(cfg, state, tmp_path / "d", today=date(2026, 12, 21)))
    assert "0 nya annonser" in (tmp_path / "d" / "2026-12-21.md").read_text()
