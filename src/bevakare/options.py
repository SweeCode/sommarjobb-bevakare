"""Valmöjligheterna som webbsidans formulär visar, byggda från ordlistorna."""

from __future__ import annotations

import json
from typing import Any

from . import taxonomy
from .schedule import DAYS, INTERVALS

REGIONS: dict[str, dict[str, list[str]]] = {
    "Stockholm": {
        "orter": [
            "Stockholm",
            "Solna",
            "Sundbyberg",
            "Kista",
            "Nacka",
            "Lidingö",
            "Danderyd",
            "Täby",
            "Sollentuna",
            "Järfälla",
            "Huddinge",
            "Södertälje",
            "Upplands Väsby",
            "Sigtuna",
            "Märsta",
        ],
        "lan": ["Stockholms län"],
    },
    "Uppsala": {"orter": ["Uppsala", "Enköping", "Knivsta"], "lan": ["Uppsala län"]},
    "Göteborg": {
        "orter": ["Göteborg", "Mölndal", "Partille", "Kungälv", "Lerum", "Borås"],
        "lan": ["Västra Götalands län"],
    },
    "Malmö/Lund": {
        "orter": ["Malmö", "Lund", "Helsingborg", "Landskrona", "Trelleborg"],
        "lan": ["Skåne län"],
    },
    "Linköping/Norrköping": {"orter": ["Linköping", "Norrköping"], "lan": ["Östergötlands län"]},
    "Västerås/Örebro": {"orter": ["Västerås", "Örebro", "Eskilstuna"], "lan": []},
    "Umeå": {"orter": ["Umeå"], "lan": ["Västerbottens län"]},
    "Luleå": {"orter": ["Luleå", "Boden", "Piteå", "Kiruna"], "lan": ["Norrbottens län"]},
    "Jönköping": {"orter": ["Jönköping"], "lan": ["Jönköpings län"]},
    "Karlstad": {"orter": ["Karlstad"], "lan": ["Värmlands län"]},
    "Gävle": {"orter": ["Gävle", "Sandviken"], "lan": ["Gävleborgs län"]},
    "Sundsvall": {"orter": ["Sundsvall"], "lan": []},
}

UNIVERSITIES = ["KTH", "LTU", "Chalmers", "LTH", "LiU", "UU", "SU", "HHS", "UmU", "GU", "KI", "MDU", "ORU"]


# Standardvärden som formuläret skriver in. Samma som i config.yaml (kontrolleras av ett test).
DEFAULT_COMPANIES: dict[str, list[str]] = {
    "greenhouse": ["truecaller", "mentimeter", "yubico", "wolt", "databricks", "adyen", "nasdaq", "betsson"],
    "lever": ["netlight", "eu:seb"],
    "smartrecruiters": ["AFRY", "Vattenfall", "NCC", "Sobi", "RolandBerger"],
    "teamtailor": ["paretosecurities", "career.teamtailor.com", "precisdigital"],
    "recruitee": [],
    "workday": [],
    "ashby": [],
    "workable": [],
    "eightfold": [],
}

DEFAULT_EXCLUDE = [
    "undersköterska",
    "sjuksköterska",
    "vårdbiträde",
    "lokalvård*",
    "städ*",
    "barnskötare",
    "personlig assistent",
    "lager",
    "lagerarbet*",
    "lagermedarbet*",
    "lagerpersonal",
    "lagerbiträd*",
    "lagerplock*",
    "lageroperatör*",
    "lageransvarig*",
    "kassa",
    "kassör*",
    "kassabiträd*",
    "kassapersonal",
    "kassamedarbet*",
    "butik*",
    "säljare",
    "telefonförsäljning",
    "chaufför*",
    "budbil*",
    "väktare",
    "skyddsvakt*",
    "vaktmästare",
    "servitör*",
    "kock",
    "diskare",
    "truckförare",
    "militär*",
    "lärare",
    "förskollärare",
    "fritidsledare",
    "dishwasher",
    "kitchen*",
    "cleaner",
    "waiter",
    "waitress",
    "bartender",
    "cashier",
]


def build_options() -> dict[str, Any]:
    return {
        "linjer": sorted(taxonomy.PROGRAMS),
        "kategorier": sorted(taxonomy.CATEGORIES),
        "jobbtyper": list(taxonomy.JOB_TYPES),
        "intervall": INTERVALS,
        "veckodagar": DAYS,
        "regioner": REGIONS,
        "universitet": UNIVERSITIES,
        "standard_foretag": DEFAULT_COMPANIES,
        "standard_uteslut": DEFAULT_EXCLUDE,
    }


def to_json() -> str:
    return json.dumps(build_options(), ensure_ascii=False, indent=2) + "\n"
