# site-tui

Translate HTTPS websites into interactive terminal (TUI) applications.

`site-tui` fetches a page, extracts its readable structure (headings, paragraphs, lists, links), and renders it as a navigable phosphor-green terminal app — follow links, go back, jump to a new URL, all from your CLI.

![site-tui demo](docs/demo.svg)

## Install

```bash
pip install -e .
```

Requires Python 3.10+ and an interactive terminal.

## Usage

```bash
# Open a site as a TUI
site-tui https://example.com

# Or as a module
python -m site_tui https://info.cern.ch

# Dump the parsed document (no TUI; useful for pipes / debugging)
site-tui --dump https://example.com
```

### Keys

| Key | Action |
|-----|--------|
| `Tab` / `Enter` | Focus and follow a link |
| `g` | Goto URL |
| `b` | Back |
| `r` | Reload |
| `j` / `k` | Scroll down / up |
| `q` | Quit |

## How it works

1. **Fetch** — `httpx` retrieves the HTTPS page (follows redirects).
2. **Extract** — `readability-lxml` isolates main content; BeautifulSoup walks the DOM into a terminal document model.
3. **Render** — Textual draws a CRT-styled TUI with focusable link buttons and history.

This is a *site → TUI translator*, not a full browser: no JavaScript execution, no CSS layout, no images. The goal is a usable text application shaped by the page’s structure.

## Development

```bash
pip install -e .
site-tui --dump https://example.com
site-tui https://example.com
```

## License

MIT
