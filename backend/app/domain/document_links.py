"""Eksterne dokumentlinks – URL-validering (01 §13; DOC-001–DOC-004; F7-07; Gate E).

Backend henter aldrig indholdet bag en URL. Validering sker udelukkende syntaktisk, så
links kun kan pege på et eksternt HTTPS-system (02 CHECK `url ~* '^https://'`).
"""

from urllib.parse import urlsplit

# Defensiv øvre grænse for en URL (F7-07); 04 angiver ingen maxLength.
MAX_URL_LENGTH = 2048


def url_issue(url: str) -> str | None:
    """`None` hvis URL'en er en gyldig, absolut HTTPS-URL; ellers en neutral fejltekst."""
    if not url or len(url) > MAX_URL_LENGTH:
        return f"URL must be 1-{MAX_URL_LENGTH} characters"
    if any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in url):
        return "URL must not contain whitespace or control characters"
    try:
        parts = urlsplit(url)
        hostname = parts.hostname
        port = parts.port  # ValueError ved ugyldig port
    except ValueError:
        return "URL is not valid"
    del port
    if parts.scheme.lower() != "https":
        return "URL must use https"
    if not hostname:
        return "URL must include a valid host name"
    if parts.username is not None or parts.password is not None:
        return "URL must not contain credentials"
    return None
