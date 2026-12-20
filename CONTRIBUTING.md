# Bidra

Tack för att du vill hjälpa till! Allt är välkommet: nya linjer, fler företag, nya källor och buggfixar.

## Kom igång

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pre-commit install
pytest
```

Innan du öppnar en pull request ska detta vara grönt (CI kör samma sak):

```bash
ruff check . && ruff format --check . && mypy && pytest
```

## Vanliga ändringar

**Lägga till en linje, kategori eller jobbtyp.** Ändra ordlistorna i `src/bevakare/taxonomy.py` och kör
`python scripts/build_options.py` så att webbsidan får med den. Lägg gärna till ett test i
`tests/test_matcher.py` med en riktig annonstitel som ska matcha.

**Lägga till ett företag i standardlistan.** Lägg till det både i `config.yaml` och i
`DEFAULT_COMPANIES` i `src/bevakare/options.py` (ett test kontrollerar att de är lika), och kör
`python scripts/build_options.py`.

**Lägga till en ny källa.**
1. Skriv en funktion som returnerar `list[Job]` i `src/bevakare/sources/` (se `ats.py` för exempel).
   Använd `http.session()` för anrop och sätt `timeout`.
2. Koppla in den i `sources/registry.py`.
3. Skriv ett test med ett sparat svar, utan nätverk (se `tests/test_registry.py`).
4. Beskriv den i README och lägg till ett exempel i `config.yaml`.

Källor ska använda öppna API:er eller flöden och följa sajtens villkor. Skrapning som bryter mot
villkoren ska vara avstängd som standard och tydligt märkt.

## Stil

- Kod och kommentarer: svenska i texter som användaren ser, engelska identifierare är ok.
- Typannoteringar på alla funktioner (mypy körs i CI).
- Loggning via `logging`, inte `print` (utom för `--dry-run`-utskriften).
- Små, fokuserade commits och pull requests.
