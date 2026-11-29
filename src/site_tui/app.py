"""Textual application: browse translated sites in the terminal."""

from __future__ import annotations

from urllib.parse import urlparse

from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.reactive import reactive
from textual.widgets import Button, Footer, Input, Label, LoadingIndicator, Static

from site_tui.backend import HttpBackend, PageBackend
from site_tui.model import Block, BlockKind, Page
from site_tui.parse import normalize_url
from site_tui.styles import APP_CSS


def _heading_class(level: int) -> str:
    if level <= 1:
        return "heading-1"
    if level == 2:
        return "heading-2"
    return "heading-3"


class LinkButton(Button):
    """A compact link styled as terminal hypertext."""

    def __init__(self, label: str, href: str, **kwargs) -> None:
        super().__init__(f"▸ {label}", classes="link-btn", **kwargs)
        self.href = href


class SiteTuiApp(App[None]):
    """Retro terminal browser that renders pages as interactive TUIs."""

    TITLE = "site-tui"
    CSS = APP_CSS
    BINDINGS = [
        Binding("q", "quit", "Quit", show=True),
        Binding("b", "back", "Back", show=True),
        Binding("f", "forward", "Forward", show=False),
        Binding("r", "reload", "Reload", show=True),
        Binding("g", "toggle_goto", "Goto", show=True),
        Binding("escape", "cancel_goto", "Cancel", show=False),
        Binding("j", "scroll_down", "Down", show=False),
        Binding("k", "scroll_up", "Up", show=False),
    ]

    current_url: reactive[str] = reactive("")
    page_title: reactive[str] = reactive("site-tui")
    status_text: reactive[str] = reactive("Ready")

    def __init__(
        self,
        start_url: str,
        backend: PageBackend | None = None,
    ) -> None:
        super().__init__()
        self.start_url = normalize_url(start_url)
        self._backend: PageBackend = backend or HttpBackend()
        self._page: Page | None = None
        self._loading = False

    def compose(self) -> ComposeResult:
        engine = getattr(self._backend, "name", "http")
        with Vertical(id="chrome"):
            with Horizontal():
                yield Label("SITE-TUI", id="brand")
                yield Label(self.start_url, id="url-display")
                yield Label(engine, id="meta")
        with Vertical(id="goto-bar"):
            yield Input(
                placeholder="Enter URL and press Enter…",
                id="goto-input",
            )
        yield VerticalScroll(id="body")
        yield Label("Ready", id="status")
        yield Footer()

    def on_mount(self) -> None:
        self._navigate(self.start_url)

    def on_unmount(self) -> None:
        try:
            self._backend.close()
        except Exception:
            pass

    def watch_current_url(self, url: str) -> None:
        try:
            self.query_one("#url-display", Label).update(url)
        except Exception:
            pass

    def watch_page_title(self, title: str) -> None:
        self.sub_title = title

    def watch_status_text(self, text: str) -> None:
        try:
            self.query_one("#status", Label).update(text)
        except Exception:
            pass

    def _navigate(self, url: str) -> None:
        self.current_url = normalize_url(url)
        self._load_go(url)

    @work(exclusive=True, thread=True)
    def _load_go(self, url: str) -> None:
        self.call_from_thread(self._show_loading, url)
        page = self._backend.go(url)
        self.call_from_thread(self._render_page, page)

    @work(exclusive=True, thread=True)
    def _load_follow(self, href: str) -> None:
        self.call_from_thread(self._show_loading, href)
        click = getattr(self._backend, "click_href", None)
        page = click(href) if callable(click) else self._backend.go(href)
        self.call_from_thread(self._render_page, page)

    @work(exclusive=True, thread=True)
    def _load_back(self) -> None:
        self.call_from_thread(self._show_loading, "back")
        page = self._backend.back()
        if page is None:
            self.call_from_thread(setattr, self, "status_text", "No history")
            return
        self.call_from_thread(self._render_page, page)

    @work(exclusive=True, thread=True)
    def _load_forward(self) -> None:
        self.call_from_thread(self._show_loading, "forward")
        page = self._backend.forward()
        if page is None:
            self.call_from_thread(setattr, self, "status_text", "No forward history")
            return
        self.call_from_thread(self._render_page, page)

    @work(exclusive=True, thread=True)
    def _load_reload(self) -> None:
        self.call_from_thread(self._show_loading, self.current_url or "reload")
        page = self._backend.reload()
        self.call_from_thread(self._render_page, page)

    def _show_loading(self, url: str) -> None:
        engine = getattr(self._backend, "name", "http")
        label = urlparse(url).netloc or url
        self.status_text = f"[{engine}] Loading {label}…"
        body = self.query_one("#body", VerticalScroll)
        body.remove_children()
        body.mount(LoadingIndicator())

    def _render_page(self, page: Page) -> None:
        self._page = page
        self.current_url = page.url
        self.page_title = page.title
        engine = getattr(self._backend, "name", "http")
        self.status_text = f"[{engine}] {page.summary_line()}"

        try:
            self.query_one("#meta", Label).update(f"{engine} · {page.title[:40]}")
        except Exception:
            pass

        body = self.query_one("#body", VerticalScroll)
        body.remove_children()

        widgets: list = []
        widgets.append(Static(f"[bold]{page.title}[/bold]", classes="heading-1"))
        widgets.append(Static(""))

        for block in page.blocks:
            widgets.extend(self._widgets_for(block))

        if page.links:
            widgets.append(Static(""))
            widgets.append(Static("─" * 40, classes="rule"))
            widgets.append(Static("[bold]LINKS[/bold]", classes="heading-3"))
            for label, href in page.links[:80]:
                short = label if len(label) <= 72 else label[:69] + "…"
                widgets.append(LinkButton(short, href))

        if not page.blocks and not page.links and page.ok:
            widgets.append(Static("(no extractable content)", classes="paragraph"))

        body.mount(*widgets)
        body.scroll_home(animate=False)

    def _widgets_for(self, block: Block) -> list:
        if block.kind == BlockKind.HEADING:
            return [Static(block.text, classes=_heading_class(block.level))]
        if block.kind == BlockKind.PARAGRAPH:
            return [Static(block.text, classes="paragraph")]
        if block.kind == BlockKind.LIST_ITEM:
            return [Static(block.text, classes="list-item")]
        if block.kind == BlockKind.QUOTE:
            return [Static(block.text, classes="quote")]
        if block.kind == BlockKind.CODE:
            return [Static(block.text, classes="code")]
        if block.kind == BlockKind.RULE:
            return [Static("─" * 48, classes="rule")]
        if block.kind == BlockKind.BLANK:
            return [Static("")]
        if block.kind == BlockKind.LINK and block.href:
            label = block.text if len(block.text) <= 72 else block.text[:69] + "…"
            return [LinkButton(label, block.href)]
        return []

    @on(Button.Pressed, ".link-btn")
    def on_link_pressed(self, event: Button.Pressed) -> None:
        btn = event.button
        if isinstance(btn, LinkButton):
            self._load_follow(btn.href)

    def action_back(self) -> None:
        self._load_back()

    def action_forward(self) -> None:
        self._load_forward()

    def action_reload(self) -> None:
        self._load_reload()

    def action_toggle_goto(self) -> None:
        bar = self.query_one("#goto-bar")
        bar.toggle_class("visible")
        if bar.has_class("visible"):
            inp = self.query_one("#goto-input", Input)
            inp.value = self.current_url
            inp.focus()
            inp.cursor_position = len(inp.value)
        else:
            self.query_one("#body").focus()

    def action_cancel_goto(self) -> None:
        bar = self.query_one("#goto-bar")
        if bar.has_class("visible"):
            bar.remove_class("visible")
            self.query_one("#body").focus()

    def action_scroll_down(self) -> None:
        self.query_one("#body", VerticalScroll).scroll_relative(y=3, animate=False)

    def action_scroll_up(self) -> None:
        self.query_one("#body", VerticalScroll).scroll_relative(y=-3, animate=False)

    @on(Input.Submitted, "#goto-input")
    def on_goto_submitted(self, event: Input.Submitted) -> None:
        url = event.value.strip()
        if not url:
            return
        self.query_one("#goto-bar").remove_class("visible")
        self._navigate(url)
