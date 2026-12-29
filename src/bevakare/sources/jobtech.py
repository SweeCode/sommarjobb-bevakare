"""Arbetsförmedlingens öppna annons-API (JobTech JobSearch). Kräver ingen nyckel."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from ..config import Config
from ..models import Job
from ..season import with_year
from ..taxonomy import JOB_TYPE_QUERIES
from .http import parse_date, session

URL = "https://jobsearch.api.jobtechdev.se/search"
PAGE = 100
WORKERS = 4  # samtidiga sökningar. En i taget tog 5-9 minuter.

# Länskoder i JobTech (samma som SCB:s). Används för att söka i rätt län, annars fylls
# varje sökning upp av annonser från hela landet innan Stockholmsannonserna hinns med.
LAN_CODES = {
    "stockholm": "01",
    "uppsala": "03",
    "södermanland": "04",
    "östergötland": "05",
    "jönköping": "06",
    "kronoberg": "07",
    "kalmar": "08",
    "gotland": "09",
    "blekinge": "10",
    "skåne": "12",
    "halland": "13",
    "västra götaland": "14",
    "värmland": "17",
    "örebro": "18",
    "västmanland": "19",
    "dalarna": "20",
    "gävleborg": "21",
    "västernorrland": "22",
    "jämtland": "23",
    "västerbotten": "24",
    "norrbotten": "25",
}
# Vanliga orter -> län, så att man inte måste skriva länet själv.
CITY_LAN = {
    "stockholm": "01", "solna": "01", "sundbyberg": "01", "kista": "01", "nacka": "01",
    "lidingö": "01", "danderyd": "01", "täby": "01", "sollentuna": "01", "järfälla": "01",
    "huddinge": "01", "södertälje": "01", "upplands väsby": "01", "sigtuna": "01",
    "märsta": "01", "arlanda": "01", "haninge": "01", "botkyrka": "01", "tyresö": "01",
    "uppsala": "03", "enköping": "03", "knivsta": "03",
    "eskilstuna": "04", "nyköping": "04", "strängnäs": "04",
    "linköping": "05", "norrköping": "05", "jönköping": "06", "växjö": "07",
    "kalmar": "08", "visby": "09", "karlskrona": "10", "malmö": "12", "lund": "12",
    "helsingborg": "12", "halmstad": "13", "göteborg": "14", "gothenburg": "14",
    "borås": "14", "trollhättan": "14", "karlstad": "17", "örebro": "18",
    "västerås": "19", "falun": "20", "borlänge": "20", "gävle": "21",
    "sundsvall": "22", "östersund": "23", "umeå": "24", "skellefteå": "24",
    "luleå": "25", "kiruna": "25",
}  # fmt: skip


def region_codes(cfg: Config) -> list[str]:
    """Länskoder att söka i, utifrån `lan` och `orter` i config."""
    codes: list[str] = []
    for lan in cfg.lan:
        name = lan.lower().removesuffix(" län").removesuffix("s").strip()
        code = LAN_CODES.get(name) or LAN_CODES.get(lan.lower().removesuffix(" län").strip())
        if code:
            codes.append(code)
    for ort in cfg.orter:
        if ort.lower() in CITY_LAN:
            codes.append(CITY_LAN[ort.lower()])
    return list(dict.fromkeys(codes))


def build_queries(cfg: Config) -> list[str]:
    qs: list[str] = []
    for t in cfg.jobbtyper:
        qs += JOB_TYPE_QUERIES.get(t, [t])
    qs += (
        cfg.kallor.get("jobtech", {}).get("extra_fragor", [])
        if isinstance(cfg.kallor.get("jobtech"), dict)
        else []
    )
    return list(dict.fromkeys(with_year(q) for q in qs))


def fetch(cfg: Config) -> list[Job]:
    opts = cfg.kallor.get("jobtech", True)
    if opts is False:
        return []
    opts = opts if isinstance(opts, dict) else {}
    days = int(opts.get("dagar_bakat", 120))
    max_per_query = int(opts.get("max_per_fraga", 1000))
    since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%dT00:00:00")
    regions = [str(r) for r in _as_list(opts.get("regioner"))] or region_codes(cfg)

    def search(task: tuple[str, list[str], int]) -> list[Job]:
        q, region, limit = task
        s = session()
        found: list[Job] = []
        offset = 0
        while offset < limit:
            params: dict[str, str | int | list[str]] = {
                "q": q,
                "limit": PAGE,
                "offset": offset,
                "published-after": since,
            }
            if region:
                params["region"] = region
            r = s.get(URL, params=params, timeout=30)
            r.raise_for_status()
            hits = r.json().get("hits", [])
            found += [_to_job(h) for h in hits]
            if len(hits) < PAGE:
                break
            offset += PAGE
        return found

    tasks: list[tuple[str, list[str], int]] = []
    for q in build_queries(cfg):
        if regions:
            # Först i de valda länen (där vill vi ha allt), sedan en kortare runda i hela
            # landet för annonser utan ort, på distans eller utomlands.
            tasks.append((q, regions, max_per_query))
            tasks.append((q, [], int(opts.get("max_per_fraga_hela_landet", 200))))
        else:
            tasks.append((q, [], max_per_query))
    jobs: dict[str, Job] = {}
    with ThreadPoolExecutor(WORKERS) as pool:
        for found in pool.map(search, tasks):
            for job in found:
                jobs.setdefault(job.key, job)
    return list(jobs.values())


def _as_list(v: object) -> list[object]:
    if v in (None, "", False):
        return []
    return list(v) if isinstance(v, (list, tuple)) else [v]


def _to_job(h: dict) -> Job:
    addr = h.get("workplace_address") or {}
    loc = ", ".join(
        x
        for x in [addr.get("municipality") or addr.get("city"), addr.get("region"), addr.get("country")]
        if x
    )
    app = h.get("application_details") or {}
    url = (
        h.get("webpage_url")
        or app.get("url")
        or f"https://arbetsformedlingen.se/platsbanken/annonser/{h.get('id')}"
    )
    return Job(
        source="jobtech",
        id=str(h.get("id")),
        title=h.get("headline") or "",
        company=(h.get("employer") or {}).get("name") or "",
        url=url,
        location=loc,
        description=" ".join(
            filter(
                None,
                [
                    (h.get("description") or {}).get("text"),
                    "anställningsform: " + ((h.get("employment_type") or {}).get("label") or ""),
                    (h.get("duration") or {}).get("label"),
                ],
            )
        ),
        deadline=parse_date(h.get("application_deadline")),
        published=parse_date(h.get("publication_date")),
    )
