from __future__ import annotations

import re
from functools import lru_cache


@lru_cache(maxsize=4096)
def _pattern(term: str) -> re.Pattern[str]:
    term = term.strip().lower()
    prefix = term.endswith("*")
    if prefix:
        term = term[:-1]
    body = re.escape(term)
    start = r"(?<![\wåäö])" if term[:1].isalnum() else ""
    end = "" if prefix or not term[-1:].isalnum() else r"(?![\wåäö])"
    return re.compile(start + body + end)


def find_terms(text: str, terms: list[str]) -> list[str]:
    """Returnerar de termer som förekommer i texten (texten ska vara gemener)."""
    return [t for t in terms if t.strip() and _pattern(t).search(text)]


def has_any(text: str, terms: list[str]) -> bool:
    return any(_pattern(t).search(text) for t in terms if t.strip())
