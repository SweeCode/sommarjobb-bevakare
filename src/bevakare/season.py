"""Vilket år nästa sommar infaller, så att årtal inte behöver bytas för hand varje säsong."""

from __future__ import annotations

from datetime import date

PLACEHOLDER = "ÅÅÅÅ"  # skrivs i config.yaml där årtalet ska stå, t.ex. "summer internship ÅÅÅÅ"


def season_year(today: date | None = None) -> int:
    """Från augusti räknas nästa års sommar, dessförinnan årets."""
    today = today or date.today()
    return today.year + 1 if today.month >= 8 else today.year


def with_year(text: str, today: date | None = None) -> str:
    return text.replace(PLACEHOLDER, str(season_year(today)))
