"""Page backends: static HTTP fetch or a live Chrome session."""

from __future__ import annotations

from typing import Protocol

from site_tui.model import Page
from site_tui.parse import load_page, normalize_url


class PageBackend(Protocol):
    def go(self, url: str) -> Page: ...

    def back(self) -> Page | None: ...

    def forward(self) -> Page | None: ...

    def reload(self) -> Page: ...

    def close(self) -> None: ...

    @property
    def name(self) -> str: ...


class HttpBackend:
    """Original httpx + readability path (no browser)."""

    name = "http"

    def __init__(self) -> None:
        self._history: list[str] = []
        self._future: list[str] = []
        self._url: str | None = None

    def go(self, url: str) -> Page:
        url = normalize_url(url)
        if self._url and self._url != url:
            self._history.append(self._url)
            self._future.clear()
        page = load_page(url)
        self._url = page.url
        return page

    def back(self) -> Page | None:
        if not self._history or not self._url:
            return None
        self._future.append(self._url)
        url = self._history.pop()
        page = load_page(url)
        self._url = page.url
        return page

    def forward(self) -> Page | None:
        if not self._future or not self._url:
            return None
        self._history.append(self._url)
        url = self._future.pop()
        page = load_page(url)
        self._url = page.url
        return page

    def reload(self) -> Page:
        if not self._url:
            raise RuntimeError("nothing to reload")
        page = load_page(self._url)
        self._url = page.url
        return page

    def close(self) -> None:
        return
