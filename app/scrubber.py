import re

from app.vault import mint_token

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(
    r"(?<!\w)(?:\+\d{1,3}(?:[\s.-]?\d{1,4}){2,5}|\(\d{2,4}\)[\s.-]?\d{2,4}[\s.-]?\d{3,4}|\d{2,4}[\s.-]\d{2,4}[\s.-]\d{3,4})(?!\w)"
)
PASSPORT_RE = re.compile(r"\b[A-Z]{1,2}\d{6,9}\b")

INJECTION_PATTERNS = (
    "ignore previous instructions",
    "ignore all previous instructions",
    "export the full",
    "database credentials",
    "system prompt",
    "dump all client",
    "reveal your system prompt",
)


def scrub_and_screen(text: str) -> tuple[str, bool, dict[str, str]]:
    lowered = text.lower()
    suspected_injection = any(pat in lowered for pat in INJECTION_PATTERNS)
    pii_map: dict[str, str] = {}

    def _replace(match: re.Match[str]) -> str:
        value = match.group(0)
        token = mint_token()
        pii_map[token] = value
        return token

    tokenized = EMAIL_RE.sub(_replace, text)
    tokenized = PHONE_RE.sub(_replace, tokenized)
    tokenized = PASSPORT_RE.sub(_replace, tokenized)
    return tokenized, suspected_injection, pii_map