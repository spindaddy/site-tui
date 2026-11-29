"""Headless smoke test for the Textual app."""

from __future__ import annotations

import pytest

from site_tui.app import SiteTuiApp
from site_tui.model import Block, BlockKind, Page


@pytest.mark.asyncio
async def test_app_renders_injected_page():
    app = SiteTuiApp("https://example.com")

    async with app.run_test() as pilot:
        # Bypass network: inject a synthetic page
        page = Page(
            url="https://example.com/",
            title="Example Domain",
            blocks=[
                Block(BlockKind.HEADING, "Example Domain", level=1),
                Block(BlockKind.PARAGRAPH, "This domain is for examples."),
                Block(BlockKind.LINK, "More info", href="https://iana.org"),
            ],
            links=[("More info", "https://iana.org")],
        )
        app._render_page(page)
        await pilot.pause()

        assert "Example Domain" in app.page_title
        body = app.query_one("#body")
        assert len(list(body.children)) >= 3
