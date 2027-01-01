"""Kontrollerar att webbsidans formulär skapar en config som bevakaren kan läsa."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from bevakare.config import load_config

SCRIPT = Path(__file__).parent / "js" / "render_config.js"

FORM = {
    "linje": "datateknik",
    "universitet": 'KTH "test"',
    "arskurs": 2,
    "orter": ["Stockholm", "Solna"],
    "lan": ["Stockholms län"],
    "distans": True,
    "utomlands": False,
    "jobbtyper": ["sommarjobb"],
    "kategorier": ["tech"],
    "bred": False,
    "extraOrd": ["quant"],
    "favoriter": ["Spotify"],
    "uteslut": ["lager*"],
    "max": 30,
    "intervall": "veckovis",
    "klockslag": "07:30",
    "veckodag": "måndag",
    "issue": True,
    "epost": False,
    "webhook": False,
    "linkedin": True,
    "google": False,
}


@pytest.mark.skipif(shutil.which("node") is None, reason="kräver Node.js")
def test_generated_config_loads(tmp_path):
    out = tmp_path / "config.yaml"
    subprocess.run(["node", str(SCRIPT), str(out), json.dumps(FORM)], check=True)
    cfg = load_config(out)
    assert cfg.linje == "datateknik"
    assert cfg.universitet == 'KTH "test"'
    assert cfg.orter == ["Stockholm", "Solna"]
    assert cfg.uppdatering == {"intervall": "veckovis", "klockslag": "07:30", "veckodag": "måndag"}
    assert cfg.kallor["linkedin"]["mejl"]["pa"] == "auto"
    assert cfg.favoritforetag == ["spotify"]
