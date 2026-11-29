"""Command-line entry point."""

from __future__ import annotations

import argparse
import sys

from site_tui import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="site-tui",
        description=(
            "Translate an HTTPS website into an interactive terminal (TUI) app. "
            "Fetches the page, extracts readable structure, and renders it as "
            "navigable hypertext in your terminal."
        ),
    )
    parser.add_argument(
        "url",
        nargs="?",
        default="https://example.com",
        help="HTTPS URL to open (default: https://example.com)",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"site-tui {__version__}",
    )
    parser.add_argument(
        "--dump",
        action="store_true",
        help="Print the parsed terminal document to stdout instead of opening the TUI",
    )
    return parser


def dump_page(url: str) -> int:
    from site_tui.parse import load_page
    from site_tui.model import BlockKind

    page = load_page(url)
    print(f"# {page.title}")
    print(f"# URL: {page.url}")
    if page.error:
        print(f"# ERROR: {page.error}")
        return 1
    print()
    for block in page.blocks:
        if block.kind == BlockKind.HEADING:
            print(f"{'#' * block.level} {block.text}")
        elif block.kind == BlockKind.PARAGRAPH:
            print(block.text)
            print()
        elif block.kind == BlockKind.LIST_ITEM:
            print(block.text)
        elif block.kind == BlockKind.QUOTE:
            print(f"> {block.text}")
        elif block.kind == BlockKind.CODE:
            print("```")
            print(block.text)
            print("```")
        elif block.kind == BlockKind.LINK:
            print(f"→ [{block.text}]({block.href})")
        elif block.kind == BlockKind.RULE:
            print("---")
        elif block.kind == BlockKind.BLANK:
            print()
    if page.links:
        print()
        print("## Links")
        for label, href in page.links:
            print(f"- {label}: {href}")
    return 0


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.dump:
        raise SystemExit(dump_page(args.url))

    # Textual needs a real TTY; give a clear error otherwise.
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print(
            "site-tui needs an interactive terminal.\n"
            "Try: site-tui https://example.com\n"
            "Or use --dump to print the parsed document.",
            file=sys.stderr,
        )
        raise SystemExit(2)

    from site_tui.app import SiteTuiApp

    app = SiteTuiApp(args.url)
    app.run()


if __name__ == "__main__":
    main()
