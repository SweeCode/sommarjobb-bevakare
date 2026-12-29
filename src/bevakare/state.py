from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path


class SeenStore:
    """Håller koll på annonser som redan skickats, så att varje morgon bara visar nya."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.data: dict[str, str] = {}
        if self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8") or "{}")

    def __contains__(self, key: str) -> bool:
        return key in self.data

    def seen_since(self, key: str, since: date) -> bool:
        return self.data.get(key, "") >= since.isoformat()

    @property
    def is_empty(self) -> bool:
        return not self.data

    def add(self, key: str, when: date) -> None:
        self.data.setdefault(key, when.isoformat())

    def put(self, key: str, when: date) -> None:
        self.data[key] = when.isoformat()

    def save(self, keep_days: int = 400, today: date | None = None) -> None:
        cutoff = ((today or date.today()) - timedelta(days=keep_days)).isoformat()
        self.data = {k: v for k, v in self.data.items() if v >= cutoff}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.data, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
        )
