"""HTTPS page fetching."""

from __future__ import annotations

import httpx

DEFAULT_HEADERS = {
    "User-Agent": (
        "site-tui/0.1 (+https://github.com/spindaddy/site-tui; "
        "text-mode browser)"
    ),
    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

TIMEOUT = httpx.Timeout(20.0, connect=10.0)


class FetchError(Exception):
    """Raised when a page cannot be retrieved as HTML."""


def fetch_html(url: str) -> tuple[str, str]:
    """Fetch *url* and return ``(final_url, html_text)``.

    Raises:
        FetchError: on network, HTTP, or content-type failures.
    """
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    try:
        with httpx.Client(
            headers=DEFAULT_HEADERS,
            follow_redirects=True,
            timeout=TIMEOUT,
            http2=False,
        ) as client:
            response = client.get(url)
    except httpx.RequestError as exc:
        raise FetchError(f"Network error: {exc}") from exc

    if response.status_code >= 400:
        raise FetchError(f"HTTP {response.status_code} for {response.url}")

    content_type = response.headers.get("content-type", "").lower()
    if "html" not in content_type and "xml" not in content_type:
        # Some servers omit content-type; sniff a little.
        peek = response.text[:200].lstrip().lower()
        if not (peek.startswith("<!doctype") or peek.startswith("<html") or "<html" in peek):
            raise FetchError(
                f"Not an HTML page (content-type: {content_type or 'unknown'})"
            )

    return str(response.url), response.text
