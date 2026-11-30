# site-tui

Translate HTTPS websites into interactive terminal apps — on a modern shell **or** over **telnet / serial** to a real retro machine.

Optionally drive a **real Chrome browser** on the Linux box: the TUI remote-controls that session, so JS-heavy sites render in Chrome while the retro terminal sees a text translation.

![site-tui demo](docs/demo.svg)

## Install

```bash
pip install -e .

# serial adapters
pip install -e '.[serial]'

# real Chrome control (Playwright)
pip install -e '.[chrome]'
python -m playwright install chrome

# everything
pip install -e '.[all]'
```

Python 3.10+.

## Chrome-backed browsing (recommended for real sites)

On the Linux box, site-tui launches (or attaches to) Google Chrome. Every goto / link / back / reload in the TUI drives that Chrome window; the terminal shows the rendered DOM as text.

```bash
# Watch Chrome while you browse in the classic VT100 UI
site-tui --chrome --classic https://example.com

# Retro machine over telnet, Chrome on the Linux box
site-tui --chrome --telnet 2323 https://example.com

# Retro machine over RS-232
site-tui --chrome --serial /dev/ttyUSB0 --baud 9600 --mono https://example.com

# Attach to a Chrome you already started with remote debugging
#   google-chrome --remote-debugging-port=9222
site-tui --chrome --cdp http://127.0.0.1:9222 --telnet 2323 https://example.com

# Headless (no window)
site-tui --chrome --headless --dump https://example.com
```

## Quick start (HTTP-only, no Chrome)

```bash
site-tui https://example.com
site-tui --classic https://example.com
site-tui --dump https://example.com
```

## Architecture

```text
  Retro machine          Cable / LAN              Linux box
 ┌──────────────┐      telnet or RS-232      ┌──────────────────────────┐
 │ VT100 / ANSI │  ←──────────────────────→  │ site-tui                 │
 │ terminal     │                             │   ↕ controls             │
 └──────────────┘                             │ Chrome (real session)   │
                                              │   ↕ renders JS/DOM      │
                                              │ https://…               │
                                              └──────────────────────────┘
```

1. **Chrome** (with `--chrome`) navigates for real — cookies, JS, SPAs.
2. **Snapshot** — rendered HTML is extracted into a terminal document (headings, paragraphs, lists, links).
3. **Serve** — classic VT100 UI over stdio / telnet / serial; Textual UI for local modern terminals.

Without `--chrome`, site-tui falls back to a plain HTTP fetch (no JS).

## Classic keys (telnet, serial, `--classic`)

| Input | Action |
|-------|--------|
| `1` … `N` + Enter | Follow numbered link (clicks in Chrome when enabled) |
| `g` | Goto URL |
| `b` / `f` | Back / Forward (Chrome history) |
| `n` / `p` | Next / previous page of text |
| `r` | Reload |
| `h` | Help |
| `q` | Quit session |

## Tips for real hardware

- Prefer `--chrome --telnet` / `--chrome --serial` so the retro box only speaks VT100.
- Use `--mono` if ANSI color confuses the terminal.
- Match `--cols` / `--rows` to the machine (often 80×24).
- Slow baud (≤2400): screen paints are paced.
- User must be in the `dialout` group for `/dev/ttyUSB*`.
- One shared Chrome session is remote-controlled by whatever client is connected.

## Deploy on spindaddy-desktop (Linux)

On the desktop machine:

```bash
curl -fsSL https://raw.githubusercontent.com/spindaddy/site-tui/cursor/site-tui-cli-8678/scripts/install-desktop.sh | bash
# or, from a clone:
./scripts/install-desktop.sh

systemctl --user daemon-reload
systemctl --user enable --now site-tui.service
```

That launches headed Chrome on the desktop and listens for telnet on port **2323**. Point the retro terminal at `telnet <spindaddy-desktop-ip> 2323`.

To have a Cloud Agent finish the install for you: start a worker in the site-tui checkout on that box (`agent worker start --name spindaddy-desktop` from `~/src/site-tui`), then run an agent on **spindaddy-desktop**.

## Development

```bash
pip install -e '.[dev]'
python -m playwright install chrome
pytest
site-tui --chrome --headless --dump https://example.com
```

## License

MIT
