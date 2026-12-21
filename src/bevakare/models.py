from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass
class Job:
    source: str
    id: str
    title: str
    company: str
    url: str
    location: str = ""
    description: str = ""
    deadline: date | None = None
    published: date | None = None
    # Fylls i av matchningen
    score: float = 0.0
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    rejected: str = ""  # varför annonsen sållades bort (för --forklara)

    @property
    def key(self) -> str:
        return f"{self.source}:{self.id}"

    @property
    def text(self) -> str:
        return f"{self.title}\n{self.company}\n{self.location}\n{self.description}".lower()
