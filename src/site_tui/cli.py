"""Command-line entry point."""

from __future__ import annotations

import argparse
import logging
import sys

from site_tui import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="site-tui",
        description=(
            "Translate an HTTPS website into an interactive terminal (TUI) app. "
            "Run locally, or serve over telnet/serial to a real retro machine."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  site-tui https://example.com
  site-tui --classic https://example.com
  site-tui --telnet 2323 https://example.com
  site-tui --serial /dev/ttyUSB0 --baud 9600 https://example.com
  site-tui --dump https://example.com
""",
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
        help="Print the parsed terminal document to stdout instead of opening a UI",
    )

    remote = parser.add_argument_group("retro / remote access")
    remote.add_argument(
        "--telnet",
        metavar="[HOST:]PORT",
        help="Listen for telnet clients (e.g. 2323 or 0.0.0.0:2323)",
    )
    remote.add_argument(
        "--serial",
        metavar="DEVICE",
        help="Serve on a serial port (e.g. /dev/ttyUSB0 or /dev/ttyS0)",
    )
    remote.add_argument(
        "--baud",
        type=int,
        default=9600,
        help="Serial baud rate (default: 9600)",
    )
    remote.add_argument(
        "--cols",
        type=int,
        default=80,
        help="Terminal width (default: 80; telnet NAWS overrides when available)",
    )
    remote.add_argument(
        "--rows",
        type=int,
        default=24,
        help="Terminal height (default: 24; telnet NAWS overrides when available)",
    )
    remote.add_argument(
        "--term",
        default="vt100",
        help="Terminal type profile (default: vt100)",
    )
    remote.add_argument(
        "--mono",
        action="store_true",
        help="Disable ANSI color (best for some real terminals)",
    )
    remote.add_argument(
        "--classic",
        action="store_true",
        help="Use the VT100 classic UI locally (always used for --telnet/--serial)",
    )
    remote.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Log session events to stderr",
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


def _classic_config(args: argparse.Namespace):
    from site_tui.classic import ClassicConfig

    return ClassicConfig(
        cols=args.cols,
        rows=args.rows,
        color=not args.mono,
        baud_hint=args.baud if args.serial else None,
        term=args.term,
    )


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.verbose:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(name)s: %(message)s",
            datefmt="%H:%M:%S",
            stream=sys.stderr,
        )

    if args.dump:
        raise SystemExit(dump_page(args.url))

    if args.telnet and args.serial:
        parser.error("use either --telnet or --serial, not both")

    if args.telnet:
        from site_tui.telnet_server import parse_bind, serve_telnet

        host, port = parse_bind(args.telnet)
        serve_telnet(args.url, host=host, port=port, config=_classic_config(args))
        return

    if args.serial:
        from site_tui.serial_server import serve_serial

        serve_serial(
            args.url,
            device=args.serial,
            baud=args.baud,
            config=_classic_config(args),
        )
        return

    if args.classic:
        from site_tui.classic import run_classic_stdio

        raise SystemExit(run_classic_stdio(args.url, _classic_config(args)))

    # Modern Textual UI — needs a real local TTY.
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print(
            "site-tui needs an interactive terminal.\n"
            "  Local modern UI:  site-tui https://example.com\n"
            "  VT100 classic:    site-tui --classic https://example.com\n"
            "  Telnet server:    site-tui --telnet 2323 https://example.com\n"
            "  Serial:           site-tui --serial /dev/ttyUSB0 --baud 9600 https://example.com\n"
            "  Dump only:        site-tui --dump https://example.com",
            file=sys.stderr,
        )
        raise SystemExit(2)

    from site_tui.app import SiteTuiApp

    app = SiteTuiApp(args.url)
    app.run()


if __name__ == "__main__":
    main()
