from pathlib import Path

from bevakare.options import to_json

DOCS = Path(__file__).resolve().parent.parent / "docs" / "options.json"


def test_docs_options_are_up_to_date():
    assert DOCS.read_text(encoding="utf-8") == to_json(), "Kör: python scripts/build_options.py"


def test_defaults_match_config_yaml():
    """config.yaml får ha fler företag och uteslutna ord än webbformulärets standard, inte färre."""
    import yaml

    from bevakare.options import DEFAULT_COMPANIES, DEFAULT_EXCLUDE

    raw = yaml.safe_load((DOCS.parent.parent / "config.yaml").read_text(encoding="utf-8"))
    for name, companies in DEFAULT_COMPANIES.items():
        assert set(companies) <= set(raw["kallor"][name] or []), name
    assert raw["uteslut_ord"][: len(DEFAULT_EXCLUDE)] == DEFAULT_EXCLUDE
