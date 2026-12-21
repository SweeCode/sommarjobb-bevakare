"""Tar bort hemligheter ur text som kan hamna i issues, sammanställningar eller loggar.

Felmeddelanden från `requests` innehåller hela adressen, och för SerpApi står API-nyckeln
i adressen. GitHub döljer bara secrets i loggarna, inte i issues eller filer som committas.
"""

from __future__ import annotations

import os
import re

SECRET_ENV = (
    "SERPAPI_KEY",
    "GITHUB_TOKEN",
    "SMTP_PASSWORD",
    "IMAP_PASSWORD",
    "WEBHOOK_URL",
)
_QUERY_SECRET = re.compile(r"(?i)\b(api_key|apikey|key|token|access_token|password|secret)=[^&\s#'\"]+")


def redact(text: str) -> str:
    text = _QUERY_SECRET.sub(r"\1=***", text)
    for name in SECRET_ENV:
        value = os.getenv(name)
        if value and len(value) >= 4:
            text = text.replace(value, "***")
    return text
