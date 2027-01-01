from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from . import taxonomy
from .places import LAN_PLACES
from .schedule import DAYS, INTERVALS

log = logging.getLogger(__name__)


class ConfigError(ValueError):
    """Fel i config.yaml som användaren behöver rätta."""


@dataclass
class Config:
    linje: str = ""
    universitet: str = ""
    arskurs: int = 1
    orter: list[str] = field(default_factory=list)
    lan: list[str] = field(default_factory=list)
    distans: bool = True
    utomlands: bool = False
    jobbtyper: list[str] = field(default_factory=lambda: ["sommarjobb", "internship"])
    kategorier: list[str] = field(default_factory=list)
    extra_sokord: list[str] = field(default_factory=list)
    uteslut_ord: list[str] = field(default_factory=list)
    favoritforetag: list[str] = field(default_factory=list)
    bred_sokning: bool = False
    max_per_utskick: int = 40
    kallor: dict[str, Any] = field(default_factory=dict)
    utskick: dict[str, Any] = field(default_factory=dict)
    uppdatering: dict[str, Any] = field(default_factory=dict)
    kommande: list[dict[str, Any]] = field(default_factory=list)
    bevaka_sidor: list[dict[str, Any]] = field(default_factory=list)

    # --- härledda listor ---
    @property
    def type_terms(self) -> list[str]:
        out: list[str] = []
        for t in self.jobbtyper:
            out += taxonomy.JOB_TYPES.get(t, [t])
        return out

    @property
    def relevance_terms(self) -> list[str]:
        out: list[str] = list(self.extra_sokord)
        out += taxonomy.PROGRAMS.get(self.linje, [self.linje] if self.linje else [])
        for k in self.kategorier:
            out += taxonomy.CATEGORIES.get(k, [k])
        return list(dict.fromkeys(t.lower() for t in out if t))

    @property
    def place_terms(self) -> list[str]:
        out = [o.lower() for o in self.orter] + [county.lower() for county in self.lan]
        for county in self.lan:
            out += LAN_PLACES.get(county.lower(), [])
        return list(dict.fromkeys(out))


def _as_list(v: object) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        return [v]
    if isinstance(v, (list, tuple, set)):
        return [str(x) for x in v]
    return [str(v)]


def load_config(path: str | Path) -> Config:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    profil = raw.get("profil", {}) or {}
    plats = raw.get("plats", {}) or {}
    cfg = Config(
        linje=str(profil.get("linje", "")).strip().lower(),
        universitet=str(profil.get("universitet", "")).strip(),
        arskurs=int(profil.get("arskurs", 1) or 1),
        orter=_as_list(plats.get("orter")),
        lan=_as_list(plats.get("lan")),
        distans=bool(plats.get("distans", True)),
        utomlands=bool(plats.get("utomlands", False)),
        jobbtyper=[s.lower() for s in _as_list(raw.get("jobbtyper") or ["sommarjobb", "internship"])],
        kategorier=[s.lower() for s in _as_list(raw.get("kategorier"))],
        extra_sokord=[s.lower() for s in _as_list(raw.get("extra_sokord"))],
        uteslut_ord=[s.lower() for s in _as_list(raw.get("uteslut_ord"))],
        favoritforetag=[s.lower() for s in _as_list(raw.get("favoritforetag"))],
        bred_sokning=bool(raw.get("bred_sokning", False)),
        max_per_utskick=int(raw.get("max_per_utskick", 40)),
        kallor=raw.get("kallor", {}) or {},
        utskick=raw.get("utskick", {}) or {},
        uppdatering=raw.get("uppdatering", {}) or {},
        kommande=[k for k in raw.get("kommande_oppningar") or [] if isinstance(k, dict)],
        bevaka_sidor=[k for k in raw.get("bevaka_sidor") or [] if isinstance(k, dict)],
    )
    _validate(cfg)
    return cfg


def _validate(cfg: Config) -> None:
    unknown_types = [t for t in cfg.jobbtyper if t not in taxonomy.JOB_TYPES]
    if unknown_types:
        log.warning(
            "Okända jobbtyper %s används som fritext. Kända: %s", unknown_types, sorted(taxonomy.JOB_TYPES)
        )
    if cfg.linje and cfg.linje not in taxonomy.PROGRAMS:
        log.warning("Linjen '%s' finns inte i ordlistan och används som fritext.", cfg.linje)
    interval = str(cfg.uppdatering.get("intervall", "dagligen")).lower().replace(" ", "_")
    if interval not in INTERVALS:
        raise ConfigError(
            f"uppdatering.intervall '{interval}' finns inte. Välj en av: {', '.join(INTERVALS)}"
        )
    if str(cfg.uppdatering.get("veckodag", "måndag")).lower() not in DAYS:
        raise ConfigError(f"uppdatering.veckodag måste vara en av: {', '.join(DAYS)}")
