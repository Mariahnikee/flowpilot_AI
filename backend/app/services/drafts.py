"""Rules a customer-facing draft must pass before a reviewer sees it."""

import re

_AMOUNT = re.compile(
    r"[£$€]\s?(\d[\d,]*(?:\.\d+)?)"
    r"|(\d[\d,]*(?:\.\d+)?)\s?(?:pounds|dollars|euros|gbp|usd|eur)\b",
    re.IGNORECASE,
)
# Bare domains count too, because mail apps turn them into links. Only common endings are
# matched, so a missing space after a full stop ("tomorrow.Thanks") is not a domain.
_LINK = re.compile(
    r"(?:https?://|www\.)[^\s<>()\"']+"
    r"|[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
    r"|\b(?:[a-z0-9-]+\.)+(?:com|net|org|info|biz|io|co|ai|app|dev|me|uk|eu|us|de|fr|ru|cn|in"
    r"|shop|store|online|site|website|xyz|top|link|click|live|pro|page)\b(?:/[^\s<>()\"']*)?",
    re.IGNORECASE,
)


def _amounts(text: str) -> set[float]:
    return {float((symbol or word).replace(",", "")) for symbol, word in _AMOUNT.findall(text)}


def _links(text: str) -> set[str]:
    """Ignores differences that lead to the same place: case, https://, www. and a final /."""
    return {
        re.sub(r"^(?:https?://)?(?:www\.)?", "", match.casefold()).rstrip(".,;:!?/")
        for match in _LINK.findall(text)
    }


def unsupported_amounts(draft: str, *, sources: str) -> list[str]:
    """Prices the business did not give and the customer did not mention."""
    return [f"{amount:g}" for amount in sorted(_amounts(draft) - _amounts(sources))]


def unapproved_links(draft: str, *, sources: str) -> list[str]:
    """Links and addresses that are not in the business's own instructions.

    A customer's message is not a source here, so it cannot plant a link in our email.
    """
    return sorted(_links(draft) - _links(sources))
