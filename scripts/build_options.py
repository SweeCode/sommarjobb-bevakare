"""Skriver docs/options.json från ordlistorna i koden. Kör efter ändringar i taxonomy.py.

python scripts/build_options.py
"""

from pathlib import Path

from bevakare.options import to_json

OUT = Path(__file__).resolve().parent.parent / "docs" / "options.json"

if __name__ == "__main__":
    OUT.write_text(to_json(), encoding="utf-8")
    print(f"Skrev {OUT}")
