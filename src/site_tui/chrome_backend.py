"""Drive a real Chrome browser session via Playwright.

The Linux box runs headed (or headless) Chrome; site-tui's TUI / telnet /
serial clients remote-control that same session — navigate, back, forward,
reload — and mirror the rendered DOM as a terminal document.

All Playwright calls run on a dedicated thread so telnet worker threads and
Textual workers can safely share one Chrome session.
"""

from __future__ import annotations

import logging
import queue
import threading
from concurrent.futures import Future
from dataclasses import dataclass
from typing import Any

from site_tui.model import Page, blank_page
from site_tui.parse import parse_html

log = logging.getLogger("site_tui.chrome")

DEFAULT_WAIT = "domcontentloaded"
SETTLE_MS = 400


@dataclass
class ChromeOptions:
    headed: bool = True
    cdp_url: str | None = None  # e.g. http://127.0.0.1:9222
    channel: str = "chrome"
    user_data_dir: str | None = None
    timeout_ms: int = 30_000


class _SyncChrome:
    """Playwright sync session — must stay on one thread."""

    def __init__(self, options: ChromeOptions) -> None:
        self.options = options
        self._pw: Any = None
        self._browser: Any = None
        self._context: Any = None
        self._page: Any = None
        self._own_browser = False

    def start(self) -> None:
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        opts = self.options

        if opts.cdp_url:
            log.info("connecting to Chrome via CDP %s", opts.cdp_url)
            self._browser = self._pw.chromium.connect_over_cdp(opts.cdp_url)
            self._own_browser = False
            if self._browser.contexts:
                self._context = self._browser.contexts[0]
                self._page = (
                    self._context.pages[0]
                    if self._context.pages
                    else self._context.new_page()
                )
            else:
                self._context = self._browser.new_context()
                self._page = self._context.new_page()
        elif opts.user_data_dir:
            log.info(
                "launching persistent Chrome (%s, headed=%s)",
                opts.user_data_dir,
                opts.headed,
            )
            self._context = self._pw.chromium.launch_persistent_context(
                opts.user_data_dir,
                channel=opts.channel,
                headless=not opts.headed,
                viewport={"width": 1280, "height": 800},
                ignore_https_errors=True,
            )
            self._browser = self._context.browser
            self._own_browser = True
            self._page = (
                self._context.pages[0] if self._context.pages else self._context.new_page()
            )
        else:
            log.info("launching Chrome (headed=%s)", opts.headed)
            try:
                self._browser = self._pw.chromium.launch(
                    channel=opts.channel,
                    headless=not opts.headed,
                )
            except Exception as exc:
                log.warning(
                    "channel=%s failed (%s); trying bundled chromium",
                    opts.channel,
                    exc,
                )
                self._browser = self._pw.chromium.launch(headless=not opts.headed)
            self._own_browser = True
            self._context = self._browser.new_context(
                viewport={"width": 1280, "height": 800},
                ignore_https_errors=True,
            )
            self._page = self._context.new_page()

        self._page.set_default_timeout(opts.timeout_ms)
        log.info("Chrome session ready")

    def go(self, url: str) -> Page:
        from site_tui.parse import normalize_url

        url = normalize_url(url)
        try:
            self._page.goto(url, wait_until=DEFAULT_WAIT)
            self._page.wait_for_timeout(SETTLE_MS)
            return self._snapshot()
        except Exception as exc:  # noqa: BLE001
            log.exception("navigate failed")
            return blank_page(url, f"Chrome navigation error: {exc}")

    def back(self) -> Page | None:
        try:
            response = self._page.go_back(wait_until=DEFAULT_WAIT)
            self._page.wait_for_timeout(SETTLE_MS)
            if response is None and self._page.url.startswith(
                ("about:blank", "chrome://")
            ):
                return None
            return self._snapshot()
        except Exception:
            log.exception("back failed")
            return None

    def forward(self) -> Page | None:
        try:
            self._page.go_forward(wait_until=DEFAULT_WAIT)
            self._page.wait_for_timeout(SETTLE_MS)
            return self._snapshot()
        except Exception:
            log.exception("forward failed")
            return None

    def reload(self) -> Page:
        try:
            self._page.reload(wait_until=DEFAULT_WAIT)
            self._page.wait_for_timeout(SETTLE_MS)
            return self._snapshot()
        except Exception as exc:  # noqa: BLE001
            return blank_page(self._page.url, f"Chrome reload error: {exc}")

    def click_href(self, href: str) -> Page:
        """Click a real anchor in Chrome when possible; else goto."""
        page = self._page
        try:
            locator = page.locator(f'a[href="{href}"]')
            if locator.count() == 0:
                tail = href.split("://", 1)[-1]
                locator = page.locator(f'a[href*="{tail}"]')
            if locator.count() > 0:
                try:
                    with page.expect_navigation(
                        wait_until=DEFAULT_WAIT,
                        timeout=self.options.timeout_ms,
                    ):
                        locator.first.click(timeout=5_000)
                except Exception:
                    # SPA soft-nav: click without a full navigation event
                    locator.first.click(timeout=5_000)
                page.wait_for_timeout(SETTLE_MS)
                return self._snapshot()
        except Exception:
            log.info("click missed for %s — using goto", href)
        return self.go(href)

    def _snapshot(self) -> Page:
        page = self._page
        url = page.url
        try:
            html = page.content()
            title = page.title() or ""
            parsed = parse_html(url, html)
            if title:
                parsed.title = title
            return parsed
        except Exception as exc:  # noqa: BLE001
            log.exception("snapshot failed")
            return blank_page(url, f"Chrome snapshot error: {exc}")

    def current_url(self) -> str:
        return self._page.url if self._page else ""

    def close(self) -> None:
        try:
            if self._own_browser:
                if self._context and self.options.user_data_dir:
                    self._context.close()
                elif self._browser:
                    self._browser.close()
        except Exception:
            log.exception("error closing chrome")
        try:
            if self._pw:
                self._pw.stop()
        except Exception:
            pass
        self._page = None
        self._context = None
        self._browser = None
        self._pw = None
        log.info("Chrome session closed")


class ChromeBackend:
    """Thread-safe facade: one real Chrome, callable from any thread."""

    name = "chrome"

    def __init__(self, options: ChromeOptions | None = None) -> None:
        self.options = options or ChromeOptions()
        self._q: queue.Queue = queue.Queue()
        self._thread = threading.Thread(
            target=self._loop, name="site-tui-chrome", daemon=True
        )
        self._ready = threading.Event()
        self._start_error: BaseException | None = None
        self._closed = False

    def start(self) -> None:
        if self._thread.is_alive():
            return
        self._thread.start()
        if not self._ready.wait(timeout=60):
            raise RuntimeError("Chrome failed to start (timeout)")
        if self._start_error:
            raise SystemExit(f"Chrome failed to start: {self._start_error}")

    def _loop(self) -> None:
        try:
            try:
                from playwright.sync_api import sync_playwright  # noqa: F401
            except ImportError as exc:
                self._start_error = SystemExit(
                    "Playwright is required for --chrome.\n"
                    "  pip install 'site-tui[chrome]'\n"
                    "  python -m playwright install chrome"
                )
                self._ready.set()
                return
            backend = _SyncChrome(self.options)
            backend.start()
        except BaseException as exc:  # noqa: BLE001
            self._start_error = exc
            self._ready.set()
            return

        self._ready.set()
        while True:
            item = self._q.get()
            if item is None:
                backend.close()
                return
            op, args, kwargs, fut = item
            try:
                result = getattr(backend, op)(*args, **kwargs)
                fut.set_result(result)
            except BaseException as exc:  # noqa: BLE001
                fut.set_exception(exc)

    def _call(self, op: str, *args: Any, **kwargs: Any) -> Any:
        if self._closed:
            raise RuntimeError("Chrome session closed")
        if not self._thread.is_alive():
            self.start()
        fut: Future = Future()
        self._q.put((op, args, kwargs, fut))
        return fut.result()

    def go(self, url: str) -> Page:
        return self._call("go", url)

    def back(self) -> Page | None:
        return self._call("back")

    def forward(self) -> Page | None:
        return self._call("forward")

    def reload(self) -> Page:
        return self._call("reload")

    def click_href(self, href: str) -> Page:
        return self._call("click_href", href)

    def current_url(self) -> str:
        return self._call("current_url")

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._thread.is_alive():
            self._q.put(None)
            self._thread.join(timeout=15)


def open_chrome_backend(
    *,
    headed: bool = True,
    cdp_url: str | None = None,
    user_data_dir: str | None = None,
) -> ChromeBackend:
    backend = ChromeBackend(
        ChromeOptions(
            headed=headed,
            cdp_url=cdp_url,
            user_data_dir=user_data_dir,
        )
    )
    backend.start()
    return backend
