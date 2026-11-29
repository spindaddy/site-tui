"""Document model for terminal-rendered pages."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Sequence


class BlockKind(Enum):
    HEADING = auto()
    PARAGRAPH = auto()
    LINK = auto()
    LIST_ITEM = auto()
    CODE = auto()
    QUOTE = auto()
    RULE = auto()
    BLANK = auto()


@dataclass(frozen=True)
class Block:
    kind: BlockKind
    text: str = ""
    href: str | None = None
    level: int = 1  # heading level 1-6, or list nesting


@dataclass
class Page:
    url: str
    title: str
    blocks: list[Block] = field(default_factory=list)
    links: list[tuple[str, str]] = field(default_factory=list)  # (text, href)
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None

    def summary_line(self) -> str:
        if self.error:
            return f"ERROR · {self.error}"
        n_links = len(self.links)
        n_blocks = len([b for b in self.blocks if b.kind != BlockKind.BLANK])
        return f"{n_blocks} blocks · {n_links} links"


def blank_page(url: str, error: str) -> Page:
    return Page(
        url=url,
        title="Error",
        blocks=[
            Block(BlockKind.HEADING, "Failed to load page", level=1),
            Block(BlockKind.PARAGRAPH, error),
        ],
        error=error,
    )


def merge_unique_links(blocks: Sequence[Block]) -> list[tuple[str, str]]:
    seen: set[str] = set()
    out: list[tuple[str, str]] = []
    for b in blocks:
        if b.kind == BlockKind.LINK and b.href and b.href not in seen:
            seen.add(b.href)
            label = b.text.strip() or b.href
            out.append((label, b.href))
    return out
