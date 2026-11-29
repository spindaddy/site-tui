"""HTML → terminal document model."""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, NavigableString, Tag
from readability import Document as ReadabilityDocument

from site_tui.model import Block, BlockKind, Page, blank_page, merge_unique_links

SKIP_TAGS = frozenset(
    {
        "script",
        "style",
        "noscript",
        "svg",
        "iframe",
        "canvas",
        "template",
        "nav",
        "footer",
        "aside",
        "form",
        "button",
        "input",
        "select",
        "textarea",
        "header",
    }
)

BLOCK_TAGS = frozenset(
    {
        "p",
        "div",
        "section",
        "article",
        "main",
        "li",
        "blockquote",
        "pre",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "hr",
        "ul",
        "ol",
        "tr",
        "br",
    }
)

_WS = re.compile(r"[ \t\r\f\v]+")
_MULTI_NL = re.compile(r"\n{3,}")


def normalize_url(url: str) -> str:
    if not url.startswith(("http://", "https://")):
        return "https://" + url
    return url


def _clean_text(text: str) -> str:
    text = text.replace("\xa0", " ")
    text = _WS.sub(" ", text)
    text = _MULTI_NL.sub("\n\n", text)
    return text.strip()


def _is_http_url(href: str) -> bool:
    if not href or href.startswith(("#", "javascript:", "mailto:", "tel:", "data:")):
        return False
    parsed = urlparse(href)
    return parsed.scheme in ("", "http", "https")


def _resolve(base: str, href: str) -> str | None:
    if not _is_http_url(href):
        return None
    absolute = urljoin(base, href)
    parsed = urlparse(absolute)
    if parsed.scheme not in ("http", "https"):
        return None
    # Drop fragments for navigation identity
    return absolute.split("#", 1)[0]


def parse_html(url: str, html: str) -> Page:
    """Convert raw HTML into a navigable terminal Page."""
    try:
        readable = ReadabilityDocument(html)
        title = _clean_text(readable.short_title() or "") or _fallback_title(html)
        content_html = readable.summary(html_partial=True)
    except Exception:
        title = _fallback_title(html)
        content_html = html

    soup = BeautifulSoup(content_html, "lxml")
    body = soup.body or soup

    blocks: list[Block] = []
    _walk(body, url, blocks, list_depth=0)

    # If readability emptied the page, fall back to a lighter full-doc pass.
    meaningful = [b for b in blocks if b.kind not in (BlockKind.BLANK, BlockKind.RULE)]
    if len(meaningful) < 2:
        full = BeautifulSoup(html, "lxml")
        for tag in full(["script", "style", "noscript", "svg"]):
            tag.decompose()
        blocks = []
        root = full.body or full
        _walk(root, url, blocks, list_depth=0, permissive=True)
        if not title:
            title = _fallback_title(html)

    # Deduplicate consecutive blanks / identical paragraphs
    blocks = _dedupe_blocks(blocks)
    links = merge_unique_links(blocks)

    if not title:
        title = urlparse(url).netloc or url

    return Page(url=url, title=title, blocks=blocks, links=links)


def load_page(url: str) -> Page:
    """Fetch and parse a URL into a Page (never raises)."""
    from site_tui.fetch import FetchError, fetch_html

    url = normalize_url(url)
    try:
        final_url, html = fetch_html(url)
    except FetchError as exc:
        return blank_page(url, str(exc))
    try:
        return parse_html(final_url, html)
    except Exception as exc:  # noqa: BLE001 — surface parse failures in TUI
        return blank_page(final_url, f"Parse error: {exc}")


def _fallback_title(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    if soup.title and soup.title.string:
        return _clean_text(soup.title.string)
    h1 = soup.find("h1")
    if h1:
        return _clean_text(h1.get_text(" ", strip=True))
    return ""


def _walk(
    node: Tag | NavigableString,
    base: str,
    out: list[Block],
    list_depth: int,
    permissive: bool = False,
) -> None:
    if isinstance(node, NavigableString):
        return

    name = (node.name or "").lower()
    if name in SKIP_TAGS and not permissive:
        return
    if name in ("script", "style", "noscript") and permissive:
        return

    if name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
        level = int(name[1])
        text = _clean_text(node.get_text(" ", strip=True))
        if text:
            out.append(Block(BlockKind.HEADING, text, level=level))
            # Also surface links nested in headings
            for a in node.find_all("a", href=True):
                _emit_link(a, base, out)
        return

    if name == "hr":
        out.append(Block(BlockKind.RULE))
        return

    if name == "br":
        out.append(Block(BlockKind.BLANK))
        return

    if name == "pre":
        text = node.get_text("\n", strip=False).strip("\n")
        if text.strip():
            out.append(Block(BlockKind.CODE, text))
        return

    if name == "blockquote":
        text = _clean_text(node.get_text(" ", strip=True))
        if text:
            out.append(Block(BlockKind.QUOTE, text))
        for a in node.find_all("a", href=True):
            _emit_link(a, base, out)
        return

    if name == "li":
        text = _inline_text(node)
        if text:
            bullet = "  " * list_depth + "• "
            out.append(Block(BlockKind.LIST_ITEM, bullet + text, level=list_depth + 1))
        for a in node.find_all("a", href=True, recursive=False):
            _emit_link(a, base, out)
        # Nested lists
        for child in node.children:
            if isinstance(child, Tag) and child.name in ("ul", "ol"):
                _walk(child, base, out, list_depth + 1, permissive)
        return

    if name in ("ul", "ol"):
        for child in node.children:
            if isinstance(child, Tag):
                _walk(child, base, out, list_depth, permissive)
        out.append(Block(BlockKind.BLANK))
        return

    if name == "a" and node.get("href"):
        _emit_link(node, base, out)
        return

    if name == "p":
        text = _inline_text(node)
        if text:
            out.append(Block(BlockKind.PARAGRAPH, text))
        for a in node.find_all("a", href=True):
            _emit_link(a, base, out)
        return

    # Generic container: recurse, inserting blanks between block children
    for child in node.children:
        if isinstance(child, NavigableString):
            continue
        if isinstance(child, Tag):
            before = len(out)
            _walk(child, base, out, list_depth, permissive)
            if child.name in BLOCK_TAGS and len(out) > before:
                if out and out[-1].kind != BlockKind.BLANK:
                    out.append(Block(BlockKind.BLANK))


def _inline_text(node: Tag) -> str:
    parts: list[str] = []
    for child in node.children:
        if isinstance(child, NavigableString):
            parts.append(str(child))
        elif isinstance(child, Tag):
            if child.name == "br":
                parts.append("\n")
            elif child.name in SKIP_TAGS:
                continue
            else:
                parts.append(child.get_text(" ", strip=False))
    return _clean_text("".join(parts))


_NOISE_LINK_RE = re.compile(
    r"^(edit|\[edit\]|share|cite|listen|view history|talk)$",
    re.I,
)
_MEDIA_EXT_RE = re.compile(
    r"\.(png|jpe?g|gif|webp|svg|ico|mp[34]|webm|pdf)(?:\?|$)",
    re.I,
)


def _emit_link(tag: Tag, base: str, out: list[Block]) -> None:
    href = tag.get("href")
    if not href:
        return
    absolute = _resolve(base, href)
    if not absolute:
        return
    if _MEDIA_EXT_RE.search(absolute):
        return
    # Skip Wikimedia file / special pages
    path = urlparse(absolute).path
    if "/wiki/File:" in path or "/wiki/Special:" in path:
        return
    if "action=edit" in absolute:
        return
    text = _clean_text(tag.get_text(" ", strip=True)) or absolute
    # Skip tiny/boilerplate chrome links when text is empty-ish icons
    if len(text) == 1 and not text.isalnum():
        return
    if _NOISE_LINK_RE.match(text):
        return
    # Skip links whose visible text is just a media URL
    if text.startswith("http") and _MEDIA_EXT_RE.search(text):
        return
    out.append(Block(BlockKind.LINK, text, href=absolute))


def _dedupe_blocks(blocks: list[Block]) -> list[Block]:
    result: list[Block] = []
    prev_key: tuple | None = None
    for b in blocks:
        if b.kind == BlockKind.BLANK:
            if result and result[-1].kind == BlockKind.BLANK:
                continue
            result.append(b)
            prev_key = None
            continue
        key = (b.kind, b.text, b.href, b.level)
        if key == prev_key:
            continue
        result.append(b)
        prev_key = key
    # Trim trailing blanks
    while result and result[-1].kind == BlockKind.BLANK:
        result.pop()
    return result
