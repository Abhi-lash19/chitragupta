"""Heading- and paragraph-aware passage splitting with exact spans (no model, no I/O).

A passage is a run of whole blocks (paragraphs, list runs, fenced code) of about ``TARGET`` characters. A
Markdown heading starts a new passage and becomes the heading of the passages under it ("Install > Docker"). A
block longer than ``MAX`` (a huge paragraph or code listing) is split at line, then sentence, then word
boundaries. Every passage records ``start``/``end`` offsets into the text it came from, and its ``text`` is
exactly ``source[start:end]``, so a quote found in a passage is also found, at a known place, in its source.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

TARGET = 1200
MAX = 2000
MIN_MERGE = 200           # a section shorter than this joins the next one instead of standing alone
HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)[ \t#]*$")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_BREAKS = (re.compile(r"\n"), re.compile(r"(?<=[.!?])\s+"), re.compile(r"\s+"))


@dataclass(frozen=True)
class Passage:
    start: int
    end: int
    heading: str | None
    text: str


def _blocks(text: str) -> list[tuple[int, int, str | None]]:
    """(start, end, heading-or-None) for each block; a heading block carries its title."""
    out: list[tuple[int, int, str | None]] = []
    lines = text.splitlines(keepends=True)
    position, index = 0, 0
    block_start: int | None = None

    def close(end: int):
        nonlocal block_start
        if block_start is not None and text[block_start:end].strip():
            out.append((block_start, end, None))
        block_start = None

    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        fence = FENCE.match(line)
        heading = HEADING.match(line.rstrip("\r\n"))
        if fence:
            close(position)
            start, marker = position, fence.group(1)
            position += len(line)
            index += 1
            while index < len(lines):
                closing = lines[index]
                position += len(closing)
                index += 1
                if closing.strip().startswith(marker[0] * len(marker)):
                    break
            out.append((start, position, None))
            continue
        if heading:
            close(position)
            out.append((position, position + len(line), heading.group(2).strip()[:120]))
        elif not stripped:
            close(position)
        elif block_start is None:
            block_start = position
        position += len(line)
        index += 1
    close(position)
    return out


def _split_long(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """Spans of at most MAX characters covering text[start:end], cut at the gentlest boundary available."""
    pieces = []
    while end - start > MAX:
        window = text[start:start + MAX]
        cut = None
        for pattern in _BREAKS:
            found = [m.end() for m in pattern.finditer(window) if m.end() >= MAX // 2]
            if found:
                cut = found[-1]
                break
        cut = cut or MAX
        pieces.append((start, start + cut))
        start += cut
    if text[start:end].strip():
        pieces.append((start, end))
    return pieces


def _trim(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def chunk(text: str) -> list[Passage]:
    """The passages of ``text`` in order. Empty or whitespace-only text has none."""
    text = text or ""
    path: list[tuple[int, str]] = []          # (level, title) of the enclosing headings
    passages: list[Passage] = []
    current: list[tuple[int, int]] = []
    current_heading: str | None = None

    def heading_label() -> str | None:
        return " > ".join(title for _, title in path)[:300] or None

    def flush():
        nonlocal current
        if current:
            for piece_start, piece_end in _split_long(text, current[0][0], current[-1][1]):   # long headings
                start, end = _trim(text, piece_start, piece_end)
                if end > start:
                    passages.append(Passage(start, end, current_heading, text[start:end]))
        current = []

    def size() -> int:
        return current[-1][1] - current[0][0] if current else 0

    for start, end, title in _blocks(text):
        if title is not None:
            level = len(HEADING.match(text[start:end].rstrip("\r\n")).group(1))
            if size() >= MIN_MERGE:
                flush()
            path[:] = [p for p in path if p[0] < level] + [(level, title)]
            if not current:
                current_heading = heading_label()
            current.append((start, end))
            continue
        for piece_start, piece_end in _split_long(text, start, end):
            if current and size() + (piece_end - current[-1][1]) > TARGET and size() >= MIN_MERGE:
                flush()
            if current and piece_end - current[0][0] > MAX:
                flush()
            if not current:
                current_heading = heading_label()
            current.append((piece_start, piece_end))
    flush()
    return passages
