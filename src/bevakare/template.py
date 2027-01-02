"""Föreslår vilken mall i skillen ansokan som passar en annons, utifrån orden i titel och text."""

from __future__ import annotations

from .models import Job
from .textmatch import find_terms

# Mallarna ligger i .claude/skills/ansokan/mallar/. Vid lika många träffar vinner den som står först.
TEMPLATES: dict[str, list[str]] = {
    "konsult": [
        "consulting",
        "management consult*",
        "managementkonsult*",
        "strategy",
        "strategi",
        "advisory",
        "rådgivning",
        "business analyst",
        "affärsutveckl*",
        "business development",
    ],
    "finans": [
        "finance",
        "finans*",
        "financial",
        "bank*",
        "swedbank",
        "investment*",
        "investering*",
        "asset management",
        "kapitalförvaltning",
        "fond*",
        "equity",
        "equities",
        "trading",
        "treasury",
        "quant*",
        "m&a",
        "audit",
        "revision",
        "revisor*",
        "redovisning*",
        "accounting",
        "controller",
        "ekonomiassistent*",
        "försäkring*",
        "insurance",
    ],
    "tech": [
        "software",
        "mjukvar*",
        "developer*",
        "utvecklare",
        "systemutveckl*",
        "programmer*",
        "backend",
        "frontend",
        "fullstack",
        "full stack",
        "devops",
        "cloud",
        "data engineer*",
        "data scien*",
        "data analyst",
        "machine learning",
        "ai",
        "cyber*",
        "it-*",
        "product manage*",
    ],
    "industri-teknik": [
        "engineer*",
        "ingenjör*",
        "civilingenjör*",
        "teknik*",
        "technical",
        "technology",
        "r&d",
        "operations",
        "supply chain",
        "logisti*",
        "inköp*",
        "procurement",
        "produktion*",
        "production",
        "manufacturing",
        "industri*",
        "konstruktion*",
        "construction",
        "underhåll*",
        "kvalitet*",
        "bygg*",
        "energi*",
        "energy",
    ],
}


def suggest_template(job: Job) -> str:
    """Mallens namn, eller tom sträng om annonsen inte ger någon ledtråd.

    Titeln avgör om den säger något. Annars räknas orden i företagsnamn och text, och minst två olika krävs
    eftersom enstaka ord i en lång text ofta är en slump.
    """
    for text, needed in ((job.title, 1), (f"{job.company}\n{job.description}", 2)):
        hits = {name: len(find_terms(text.lower(), terms)) for name, terms in TEMPLATES.items()}
        best = max(hits, key=lambda name: hits[name])
        if hits[best] >= needed:
            return best
    return ""
