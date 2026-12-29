from __future__ import annotations

import html
import re
from datetime import date, datetime, timezone

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

USER_AGENT = "sommarjobb-bevakare/0.2 (+https://github.com/SweeCode/sommarjobb-bevakare)"


def session() -> requests.Session:
    s = requests.Session()
    # Tillfälliga fel (nätverk, 429, 5xx) provas om, så att en hicka inte kostar en hel dags annonser.
    # Bara GET: då kan inget skickas två gånger.
    retry = Retry(
        total=3,
        backoff_factor=1,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        raise_on_status=False,
    )
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.headers["User-Agent"] = USER_AGENT
    s.headers["Accept"] = "application/json"
    return s


_TAG = re.compile(r"<[^>]+>")


def strip_html(s: str | None) -> str:
    if not s:
        return ""
    s = html.unescape(s)  # Greenhouse dubbel-escapar
    s = _TAG.sub(" ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def parse_date(v: object) -> date | None:
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)):  # millisekunder (Lever)
        return datetime.fromtimestamp(v / 1000, tz=timezone.utc).date()
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).date()
    except ValueError:
        try:
            return datetime.strptime(str(v)[:10], "%Y-%m-%d").date()
        except ValueError:
            return None
