"""Chrome backend smoke test (headless, skipped if Playwright unavailable)."""

from __future__ import annotations

import pytest

playwright = pytest.importorskip("playwright")


@pytest.fixture(scope="module")
def chrome():
    from site_tui.chrome_backend import open_chrome_backend

    backend = open_chrome_backend(headed=False)
    yield backend
    backend.close()


def test_chrome_loads_example(chrome):
    page = chrome.go("https://example.com")
    assert page.error is None
    assert "Example" in page.title
    assert page.url.startswith("https://example.com")
    assert any("examples" in b.text.lower() for b in page.blocks if b.text)


def test_chrome_back_forward(chrome):
    home = chrome.go("https://example.com")
    assert home.error is None
    # example.com has no useful outbound same-site links; goto another page
    other = chrome.go("https://example.org")
    assert other.error is None
    assert "example.org" in other.url
    back = chrome.back()
    assert back is not None
    assert "example.com" in back.url
