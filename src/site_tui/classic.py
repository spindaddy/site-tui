"""VT100/ANSI classic browser for serial and telnet sessions.

Designed for real retro terminals: numbered links, CR/LF tolerant input,
optional green mono ANSI, no mouse, fixed geometry.
"""

from __future__ import annotations

import re
import sys
import time
from dataclasses import dataclass, field
from typing import BinaryIO, Callable
from urllib.parse import urlparse

from site_tui.backend import HttpBackend, PageBackend
from site_tui.model import Block, BlockKind, Page
from site_tui.parse import normalize_url

# ANSI helpers (safe no-ops if the client ignores them)
ESC = "\x1b"
CLEAR = f"{ESC}[2J{ESC}[H"
SHOW_CURSOR = f"{ESC}[?25h"
GREEN = f"{ESC}[32m"
BRIGHT = f"{ESC}[1;32m"
DIM = f"{ESC}[2;32m"
RESET = f"{ESC}[0m"

_CTRL_C = b"\x03"
_CTRL_D = b"\x04"
_BS = {0x08, 0x7F}


@dataclass
class ClassicConfig:
    cols: int = 80
    rows: int = 24
    color: bool = True
    baud_hint: int | None = None  # if set, pace output a little
    term: str = "vt100"


@dataclass
class ClassicSession:
    start_url: str
    reader: BinaryIO
    writer: BinaryIO
    config: ClassicConfig = field(default_factory=ClassicConfig)
    backend: PageBackend | None = None
    log: Callable[[str], None] = field(default=lambda _m: None)

    def __post_init__(self) -> None:
        self.start_url = normalize_url(self.start_url)
        self._backend: PageBackend = self.backend or HttpBackend()
        self._page: Page | None = None
        self._url = self.start_url
        self._scroll = 0
        self._lines: list[str] = []
        self._link_map: dict[int, str] = {}

    # --- I/O -------------------------------------------------------------

    def _write(self, text: str) -> None:
        data = text.replace("\n", "\r\n").encode("utf-8", errors="replace")
        if self.config.baud_hint and self.config.baud_hint <= 2400 and len(data) > 64:
            # Pace large paints on very slow links so the terminal keeps up.
            chunk = max(16, self.config.baud_hint // 60)
            for i in range(0, len(data), chunk):
                self.writer.write(data[i : i + chunk])
                self.writer.flush()
                time.sleep(chunk * 8 / self.config.baud_hint)
        else:
            self.writer.write(data)
            self.writer.flush()

    def _c(self, on: str, off: str = RESET) -> tuple[str, str]:
        if self.config.color:
            return on, off
        return "", ""

    def _read_line(self, prompt: str) -> str | None:
        """Read a line; treat CR, LF, or CRLF as end. Return None on disconnect."""
        self._write(prompt)
        buf = bytearray()
        while True:
            ch = self.reader.read(1)
            if not ch:
                return None
            if ch in (_CTRL_C, _CTRL_D):
                return None
            b = ch[0]
            if b in (0x0D, 0x0A):  # CR or LF
                # Swallow the other half of CRLF if present
                if b == 0x0D:
                    pass  # peeking is awkward on raw serial; tolerate lone CR
                self._write("\n")
                return buf.decode("utf-8", errors="replace")
            if b in _BS:
                if buf:
                    buf.pop()
                    self._write("\b \b")
                continue
            if b < 0x20:
                continue
            buf.append(b)
            self.writer.write(ch)
            self.writer.flush()

    def _read_command(self) -> str | None:
        """Single-key command, or a typed number/URL line ending in CR."""
        self._write(self._prompt_text())
        buf = bytearray()
        while True:
            ch = self.reader.read(1)
            if not ch:
                return None
            if ch in (_CTRL_C, _CTRL_D):
                return None
            b = ch[0]
            if b in (0x0D, 0x0A):
                self._write("\n")
                return buf.decode("utf-8", errors="replace").strip()
            if b in _BS:
                if buf:
                    buf.pop()
                    self._write("\b \b")
                continue
            if b < 0x20:
                continue
            # First printable char: if it's a letter command and buffer empty,
            # accept immediately for snappy VT100 feel — unless it's a digit
            # (link numbers can be multi-digit).
            char = chr(b)
            if not buf and char.isalpha() and char.lower() in "qbfrgnuhjk?":
                self._write(char + "\n")
                return char.lower()
            buf.append(b)
            self.writer.write(ch)
            self.writer.flush()

    def _prompt_text(self) -> str:
        g, r = self._c(GREEN)
        d, _ = self._c(DIM)
        return f"{g}CMD>{r} {d}# link  b back  g goto  n/p page  r reload  q quit{r}\r\n> "

    # --- page paint ------------------------------------------------------

    def _wrap(self, text: str, width: int | None = None) -> list[str]:
        width = width or max(20, self.config.cols - 1)
        lines: list[str] = []
        for raw in text.splitlines() or [""]:
            raw = raw.replace("\t", " ")
            while len(raw) > width:
                cut = raw.rfind(" ", 0, width + 1)
                if cut < width // 2:
                    cut = width
                lines.append(raw[:cut].rstrip())
                raw = raw[cut:].lstrip()
            lines.append(raw)
        return lines

    def _build_lines(self, page: Page) -> tuple[list[str], dict[int, str]]:
        cols = self.config.cols
        g, r = self._c(GREEN)
        b, _ = self._c(BRIGHT)
        d, _ = self._c(DIM)
        lines: list[str] = []
        link_map: dict[int, str] = {}
        link_n = 0

        host = urlparse(page.url).netloc or page.url
        title = page.title[: max(10, cols - 12)]
        engine = getattr(self._backend, "name", "http")
        lines.append(f"{b}SITE-TUI{r}  {d}{host}{r}  [{engine}]")
        lines.append(f"{g}{title}{r}")
        lines.append(g + "-" * min(cols - 1, 78) + r)
        lines.append("")

        def add_link(label: str, href: str) -> None:
            nonlocal link_n
            link_n += 1
            link_map[link_n] = href
            short = label if len(label) <= cols - 8 else label[: cols - 11] + "..."
            wrapped = self._wrap(f"[{link_n}] {short}", cols - 4)
            for i, wl in enumerate(wrapped):
                lines.append((f"{g}->{r}" if i == 0 else "  ") + wl)

        for block in page.blocks:
            if block.kind == BlockKind.HEADING:
                lvl = max(1, min(block.level, 3))
                prefix = "#" * lvl + " "
                for wl in self._wrap(prefix + block.text):
                    lines.append(f"{b}{wl}{r}")
                lines.append("")
            elif block.kind == BlockKind.PARAGRAPH:
                for wl in self._wrap(block.text):
                    lines.append(wl)
                lines.append("")
            elif block.kind == BlockKind.LIST_ITEM:
                for wl in self._wrap(block.text):
                    lines.append(wl)
            elif block.kind == BlockKind.QUOTE:
                for wl in self._wrap(block.text, cols - 3):
                    lines.append(f"{d}| {wl}{r}")
                lines.append("")
            elif block.kind == BlockKind.CODE:
                for wl in block.text.splitlines() or [""]:
                    lines.append(f"{d}  {wl[: cols - 3]}{r}")
                lines.append("")
            elif block.kind == BlockKind.RULE:
                lines.append(d + "-" * min(cols - 1, 40) + r)
            elif block.kind == BlockKind.LINK and block.href:
                add_link(block.text, block.href)
            elif block.kind == BlockKind.BLANK:
                lines.append("")

        # Index of unique links (also those collected by parser)
        seen = set(link_map.values())
        extra = [(t, h) for t, h in page.links if h not in seen]
        if extra:
            lines.append("")
            lines.append(f"{b}LINKS{r}")
            for label, href in extra[:60]:
                add_link(label, href)

        if page.error:
            lines.append(f"ERROR: {page.error}")

        # Trim trailing blanks
        while lines and not lines[-1].strip():
            lines.pop()
        return lines, link_map

    def _page_window(self) -> int:
        # Leave room for chrome + prompt (about 5 rows)
        return max(5, self.config.rows - 6)

    def _paint(self) -> None:
        assert self._page is not None
        win = self._page_window()
        total = len(self._lines)
        max_scroll = max(0, total - win)
        self._scroll = max(0, min(self._scroll, max_scroll))
        slice_ = self._lines[self._scroll : self._scroll + win]

        g, r = self._c(GREEN)
        d, _ = self._c(DIM)
        self._write(CLEAR)
        for line in slice_:
            self._write(line + "\n")
        # Pad to stable prompt position
        for _ in range(win - len(slice_)):
            self._write("\n")
        more = ""
        if total > win:
            more = f"  lines {self._scroll + 1}-{self._scroll + len(slice_)}/{total}"
        self._write(f"{d}{more}{r}\n")

    def _apply_page(self, page: Page) -> None:
        self._page = page
        self._url = page.url
        self._lines, self._link_map = self._build_lines(page)
        self._scroll = 0
        self._paint()

    def _go(self, url: str) -> None:
        url = normalize_url(url)
        g, r = self._c(GREEN)
        self._write(CLEAR + f"{g}Loading {url} ...{r}\n")
        page = self._backend.go(url)
        self._apply_page(page)

    def _follow(self, href: str) -> None:
        g, r = self._c(GREEN)
        self._write(CLEAR + f"{g}Following link ...{r}\n")
        click = getattr(self._backend, "click_href", None)
        page = click(href) if callable(click) else self._backend.go(href)
        self._apply_page(page)

    # --- main loop -------------------------------------------------------

    def run(self) -> int:
        engine = getattr(self._backend, "name", "http")
        self.log(
            f"classic session start url={self.start_url} "
            f"term={self.config.term} backend={engine}"
        )
        try:
            self._write(SHOW_CURSOR)
            self._go(self.start_url)
            while True:
                cmd = self._read_command()
                if cmd is None:
                    break
                if not self._dispatch(cmd):
                    break
        except BrokenPipeError:
            self.log("client disconnected")
        finally:
            try:
                self._write(SHOW_CURSOR + RESET + "\n")
            except Exception:
                pass
        return 0

    def _dispatch(self, cmd: str) -> bool:
        """Handle a command. Return False to end the session."""
        c = cmd.strip()
        if not c:
            self._paint()
            return True

        low = c.lower()

        if low in {"q", "quit"}:
            self._write("Bye.\n")
            return False
        if low in {"b", "back"}:
            page = self._backend.back()
            if page is None:
                self._write("No history.\n")
                time.sleep(0.4)
                self._paint()
                return True
            self._apply_page(page)
            return True
        if low in {"f", "forward"}:
            page = self._backend.forward()
            if page is None:
                self._write("No forward history.\n")
                time.sleep(0.4)
                self._paint()
                return True
            self._apply_page(page)
            return True
        if low in {"r", "reload"}:
            page = self._backend.reload()
            self._apply_page(page)
            return True
        if low in {"n", "pgdn", "j"}:
            self._scroll += self._page_window()
            self._paint()
            return True
        if low in {"p", "pgup", "k", "u"}:
            self._scroll -= self._page_window()
            self._paint()
            return True
        if low in {"h", "?", "help"}:
            self._help()
            return True
        if low in {"g", "goto"}:
            url = self._read_line("URL: ")
            if url is None:
                return False
            url = url.strip()
            if url:
                self._go(url)
            else:
                self._paint()
            return True
        if re.fullmatch(r"\d+", c):
            n = int(c)
            href = self._link_map.get(n)
            if not href:
                self._write(f"No link [{n}].\n")
                time.sleep(0.5)
                self._paint()
                return True
            self._follow(href)
            return True
        if "://" in c or c.startswith("www."):
            self._go(c)
            return True

        self._write(f"Unknown command: {c!r}  (h for help)\n")
        time.sleep(0.5)
        self._paint()
        return True

    def _help(self) -> None:
        g, r = self._c(GREEN)
        b, _ = self._c(BRIGHT)
        engine = getattr(self._backend, "name", "http")
        self._write(CLEAR)
        self._write(f"{b}SITE-TUI HELP{r}  [{engine}]\n\n")
        self._write(f"{g}  <number>{r}   Follow numbered link (drives Chrome when --chrome)\n")
        self._write(f"{g}  g{r}          Goto URL\n")
        self._write(f"{g}  b / f{r}      Back / Forward\n")
        self._write(f"{g}  n / p{r}      Next / previous page of text\n")
        self._write(f"{g}  r{r}          Reload\n")
        self._write(f"{g}  q{r}          Quit session\n")
        self._write("\nPress Enter to return...")
        self._read_line("")
        self._paint()


def run_classic_stdio(
    url: str,
    config: ClassicConfig | None = None,
    backend: PageBackend | None = None,
) -> int:
    """Run classic browser on stdin/stdout (local or inetd-style)."""
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer
    session = ClassicSession(
        start_url=url,
        reader=stdin,
        writer=stdout,
        config=config or ClassicConfig(),
        backend=backend,
    )
    return session.run()
