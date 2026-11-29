# site-tui

Translate HTTPS websites into interactive terminal apps — on a modern shell **or** over **telnet / serial** to a real retro machine.

Your Linux box fetches the page and serves a VT100-friendly text UI. The retro computer is just a terminal.

![site-tui demo](docs/demo.svg)

## Install

```bash
pip install -e .

# serial adapters
pip install -e '.[serial]'
```

Python 3.10+.

## Quick start (local)

```bash
# Modern Textual UI (local tty)
site-tui https://example.com

# VT100 classic UI (same UI used for telnet/serial — good for testing)
site-tui --classic https://example.com

# Dump parsed document
site-tui --dump https://example.com
```

## Serve a real retro machine

### Telnet

On the Linux box:

```bash
site-tui --telnet 2323 https://example.com
# or bind explicitly:
site-tui --telnet 0.0.0.0:2323 --cols 80 --rows 24 https://example.com
```

On the retro machine (or any telnet client):

```text
telnet <linux-box-ip> 2323
```

### Serial (RS-232 / USB-serial)

```bash
site-tui --serial /dev/ttyUSB0 --baud 9600 https://example.com

# common flags for real hardware
site-tui --serial /dev/ttyS0 --baud 2400 --mono --cols 80 --rows 24 \
  https://example.com
```

Wire a null-modem cable (or USB-serial adapter) between the Linux box and the retro machine. Matching baud / 8N1 on both ends.

### Classic keys (telnet, serial, `--classic`)

| Input | Action |
|-------|--------|
| `1` … `N` + Enter | Follow numbered link |
| `g` | Goto URL |
| `b` / `f` | Back / Forward |
| `n` / `p` | Next / previous page of text |
| `r` | Reload |
| `h` | Help |
| `q` | Quit session |

CR-only line endings (common on old gear) are fine.

## Architecture

```text
  Retro machine          Cable / LAN              Linux box
 ┌──────────────┐      telnet or RS-232      ┌─────────────────────┐
 │ VT100 / ANSI │  ←──────────────────────→  │ site-tui             │
 │ terminal     │                             │  · fetch HTTPS       │
 └──────────────┘                             │  · HTML → text model │
                                              │  · classic VT100 UI  │
                                              └─────────────────────┘
```

1. **Fetch** — `httpx` retrieves the page (redirects followed).
2. **Extract** — readability + BeautifulSoup → headings, paragraphs, lists, links.
3. **Serve** — classic VT100 UI over stdio, telnet, or serial (Textual UI for local modern terminals).

No JavaScript, no images, no CSS layout — a usable text application shaped by the page.

## Tips for real hardware

- Prefer `--classic` / `--telnet` / `--serial` over the modern Textual UI.
- Use `--mono` if ANSI color confuses the terminal.
- Match `--cols` / `--rows` to the machine (often 80×24). Telnet clients that send NAWS override these.
- Slow baud (≤2400): site-tui paces large screen paints so the UART stays ahead of the CRT.
- Firewall: open the telnet port (`2323` by default in the examples) on the Linux box.
- Permissions: your user must be in the `dialout` (Debian/Ubuntu) group to open `/dev/ttyUSB*`.

## Development

```bash
pip install -e '.[dev]'
pytest
site-tui --dump https://example.com
site-tui --telnet 2323 https://example.com
```

## License

MIT
