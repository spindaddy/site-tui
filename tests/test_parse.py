from site_tui.parse import parse_html
from site_tui.model import BlockKind

SAMPLE = """
<!doctype html>
<html><head><title>Retro Lab</title></head>
<body>
  <nav><a href="/ignore">Nav</a></nav>
  <article>
    <h1>Welcome to Retro Lab</h1>
    <p>This is a <a href="https://example.com/docs">docs</a> paragraph.</p>
    <h2>Features</h2>
    <ul>
      <li>Phosphor glow</li>
      <li>Link following</li>
    </ul>
    <pre>print("hello")</pre>
    <blockquote>Stay curious.</blockquote>
  </article>
</body></html>
"""

def test_parse_basic():
    page = parse_html("https://retrolab.test/", SAMPLE)
    assert page.title == "Retro Lab"
    kinds = [b.kind for b in page.blocks]
    assert BlockKind.HEADING in kinds
    assert BlockKind.PARAGRAPH in kinds
    assert BlockKind.LIST_ITEM in kinds
    assert BlockKind.CODE in kinds
    assert BlockKind.QUOTE in kinds
    hrefs = [h for _, h in page.links]
    assert "https://example.com/docs" in hrefs
