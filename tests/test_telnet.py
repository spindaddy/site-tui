"""Unit tests for telnet bind parsing and IAC handling."""

from __future__ import annotations

import socket
import time

from site_tui.classic import ClassicConfig, ClassicSession
from site_tui.model import Block, BlockKind, Page
from site_tui.telnet_server import TelnetStream, parse_bind


def test_parse_bind():
    assert parse_bind("2323") == ("0.0.0.0", 2323)
    assert parse_bind("127.0.0.1:9999") == ("127.0.0.1", 9999)
    assert parse_bind(":2323") == ("0.0.0.0", 2323)


def test_telnet_naws_and_payload():
    server, client = socket.socketpair()
    try:
        stream = TelnetStream(server)
        # Fake NAWS: IAC SB NAWS 0 80 0 24 IAC SE
        naws = bytes([255, 250, 31, 0, 80, 0, 24, 255, 240])
        # Plus a letter 'q' after
        client.sendall(naws + b"q")
        time.sleep(0.05)
        data = server.recv(4096)
        stream._ingest(data)
        assert stream.cols == 80
        assert stream.rows == 24
        assert stream.read(1) == b"q"
    finally:
        server.close()
        client.close()


def test_classic_build_lines_number_links():
    from site_tui.classic import ClassicSession
    import io

    page = Page(
        url="https://example.com/",
        title="Example",
        blocks=[
            Block(BlockKind.HEADING, "Example", level=1),
            Block(BlockKind.PARAGRAPH, "Hello world."),
            Block(BlockKind.LINK, "Next", href="https://example.com/next"),
        ],
        links=[("Next", "https://example.com/next")],
    )
    sess = ClassicSession(
        start_url="https://example.com/",
        reader=io.BytesIO(),
        writer=io.BytesIO(),
        config=ClassicConfig(cols=40, rows=24, color=False),
    )
    lines, link_map = sess._build_lines(page)
    text = "\n".join(lines)
    assert "Example" in text
    assert "Hello world." in text
    assert "[1]" in text
    assert link_map[1] == "https://example.com/next"


def test_classic_follow_link_number(monkeypatch):
    import io

    pages = {
        "https://example.com/": Page(
            url="https://example.com/",
            title="Home",
            blocks=[
                Block(BlockKind.PARAGRAPH, "Home page"),
                Block(BlockKind.LINK, "About", href="https://example.com/about"),
            ],
            links=[("About", "https://example.com/about")],
        ),
        "https://example.com/about": Page(
            url="https://example.com/about",
            title="About",
            blocks=[Block(BlockKind.PARAGRAPH, "About page")],
            links=[],
        ),
    }

    def fake_load(url: str) -> Page:
        key = url if url in pages else url.rstrip("/")
        if key not in pages and key + "/" in pages:
            key = key + "/"
        return pages[key]

    monkeypatch.setattr("site_tui.classic.load_page", fake_load)

    # Commands: follow link 1, then quit
    inbound = io.BytesIO(b"1\rq\r")
    outbound = io.BytesIO()
    sess = ClassicSession(
        start_url="https://example.com/",
        reader=inbound,
        writer=outbound,
        config=ClassicConfig(cols=40, rows=24, color=False),
    )
    rc = sess.run()
    assert rc == 0
    out = outbound.getvalue().decode("utf-8", errors="replace")
    assert "About page" in out
