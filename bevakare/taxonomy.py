"""Ordlistor som översätter användarens val till sökord.

Allt är gemener. Ord matchas som hela ord; avsluta med * för att matcha början av ord
(t.ex. "bygg*" matchar "byggprojekt"). Lägg gärna till fler linjer/kategorier via en pull request.
"""

# Vilken typ av jobb man söker -> ord som ska finnas i annonsen
JOB_TYPES: dict[str, list[str]] = {
    "sommarjobb": ["sommarjobb", "sommarvikari", "summer job", "sommarjobba", "feriejobb"],
    "internship": ["internship", "intern", "interns", "summer intern", "sommarpraktik",
                   "praktik", "summer analyst", "summer associate", "praktikant"],
    "trainee": ["trainee", "graduate program", "graduate programme", "traineeprogram"],
    "exjobb": ["exjobb", "examensarbete", "master thesis", "master's thesis", "thesis worker"],
    "deltid": ["extrajobb", "deltid student", "student assistant", "studentmedarbetare",
               "studentjobb", "part-time student", "part time student"],
}

# Sökfraser som skickas till JobTech per jobbtyp (fritextsökning)
JOB_TYPE_QUERIES: dict[str, list[str]] = {
    "sommarjobb": ["sommarjobb student", "sommarjobb 2027", "summer job student"],
    "internship": ["summer internship", "sommarpraktik", "internship", "summer analyst"],
    "trainee": ["trainee", "graduate program"],
    "exjobb": ["exjobb", "examensarbete", "master thesis"],
    "deltid": ["extrajobb student", "studentmedarbetare"],
}

# Studieinriktning -> relevanta ord (ger poäng, krävs inte vid bred sökning)
PROGRAMS: dict[str, list[str]] = {
    "industriell ekonomi": ["industriell ekonomi", "industrial engineering", "engineering management",
                            "business", "operations", "supply chain", "logistik", "analys", "analyst",
                            "consulting", "konsult", "strategy", "finance", "inköp", "procurement",
                            "produktion", "project", "projekt"],
    "datateknik": ["software", "mjukvara", "developer", "utvecklare", "programmering", "backend",
                   "frontend", "fullstack", "data engineer", "devops", "cloud", "it-*", "systemutveckl*"],
    "datavetenskap": ["software", "developer", "utvecklare", "machine learning", "artificial intelligence", "data science",
                      "algorithm", "backend", "computer science"],
    "teknisk fysik": ["physics", "fysik", "quant", "modellering", "simulation", "machine learning",
                      "data science", "r&d", "research", "optimering"],
    "elektroteknik": ["electrical", "elektro*", "elkraft", "hardware", "hårdvara", "embedded", "inbyggda",
                      "power", "kraft", "automation", "signal processing", "rf"],
    "maskinteknik": ["mechanical", "maskin*", "konstruktion", "design engineer", "cad", "produktion",
                     "manufacturing", "tillverkning", "fordon", "automotive"],
    "teknisk kemi": ["chemistry", "kemi", "process", "pharma", "läkemedel", "laboratory", "labb"],
    "bioteknik": ["biotech", "bioteknik", "life science", "läkemedel", "pharma", "lab"],
    "samhällsbyggnad": ["bygg*", "construction", "infrastruktur", "infrastructure", "anläggning",
                        "väg", "projektering", "fastighet", "civil engineer"],
    "energi och miljö": ["energi", "energy", "hållbarhet", "sustainability", "miljö", "renewable",
                         "climate", "klimat"],
    "medicinsk teknik": ["medtech", "medicinteknik", "medical device", "health", "hälsa"],
    "ekonomi": ["ekonomi", "finance", "finans", "accounting", "redovisning", "audit", "revision",
                "controller", "business", "bank", "analyst", "analytiker"],
    "nationalekonomi": ["economist", "ekonom", "analyst", "analytiker", "research", "policy", "bank"],
    "systemvetenskap": ["it-*", "system*", "business analyst", "verksamhetsutveckl*", "developer",
                        "digital", "data"],
    "statistik": ["statistik", "statistics", "data", "analyst", "data science", "quant"],
    "juridik": ["jurist", "legal", "law", "advokat", "notarie", "compliance"],
}

# Bransch/inriktning man vill jobba inom
CATEGORIES: dict[str, list[str]] = {
    "ingenjör": ["engineer", "ingenjör", "engineering", "r&d", "teknik", "technical", "konstruktion"],
    "tech": ["software", "developer", "utvecklare", "data engineer*", "data scien*", "it-*", "tech", "artificial intelligence", "machine learning", "cloud",
             "product", "produkt", "cyber"],
    "finans": ["finance", "finans", "bank", "investment", "asset management", "kapitalförvaltning",
               "trading", "markets", "private equity", "venture", "corporate finance", "m&a",
               "analyst", "fintech", "insurance", "försäkring"],
    "konsult": ["consulting", "konsult", "consultant", "advisory", "strategy"],
    "ekonomi": ["ekonomi", "accounting", "redovisning", "controller", "audit", "revision", "tax", "skatt"],
    "industri": ["manufacturing", "produktion", "industri", "supply chain", "logistik", "operations"],
    "energi": ["energi", "energy", "kraft", "power", "renewable", "nuclear", "kärnkraft"],
    "life science": ["pharma", "läkemedel", "life science", "medtech", "biotech"],
    "offentlig sektor": ["kommun", "region", "myndighet", "statlig", "government"],
}

# Ord som tyder på att jobbet INTE är för studenter
SENIOR_WORDS = ["senior", "lead", "principal", "head of", "chef", "manager", "director",
                "erfaren", "experienced", "5+ years", "minst 5 år", "minst 3 års erfarenhet"]

# Ord som tyder på att annonsen kräver att man kommit längre i studierna
LATE_STUDY_HINTS = {
    "master": ["master's student", "masterstudent", "master student", "final year", "sista året",
               "penultimate year", "näst sista", "avslutande studier", "på masternivå",
               "minst tre år", "minst 3 år", "at least 3 years of", "civilingenjör år 4",
               "årskurs 4", "år 4", "year 4", "4th year", "graduating in 2027", "graduating 2027",
               "examen 2027", "examen våren 2027"],
}
