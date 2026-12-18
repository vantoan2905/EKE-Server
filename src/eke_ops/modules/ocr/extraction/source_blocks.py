"""Split Markdown into bounded, addressable prompt blocks."""

import json
import re
from collections.abc import Iterator

from .source_block import SourceBlock

MAX_BLOCK_CHARS = 1_400
MAX_BATCH_BYTES = 9_000


def source_blocks(markdown: str) -> list[SourceBlock]:
    blocks = []
    start = 0
    for separator in re.finditer(r"\n[ \t\r]*\n+", markdown):
        _append_blocks(blocks, markdown, start, separator.start())
        start = separator.end()
    _append_blocks(blocks, markdown, start, len(markdown))
    return blocks


def _append_blocks(blocks: list[SourceBlock], markdown: str, start: int, end: int) -> None:
    while start < end:
        stop = min(start + MAX_BLOCK_CHARS, end)
        if stop < end:
            boundary = max(
                markdown.rfind("\n", start, stop), markdown.rfind(" ", start, stop)
            )
            if boundary > start:
                stop = boundary + 1
        text = markdown[start:stop]
        if text.strip():
            blocks.append(SourceBlock(f"block_{len(blocks)}", start, text))
        start = stop


def prompt_batches(blocks: list[SourceBlock]) -> Iterator[tuple[list[SourceBlock], str]]:
    batch = []
    records = []
    size = 2
    for block in blocks:
        record = json.dumps({"source": block.id, "markdown": block.text}, ensure_ascii=False)
        record_size = len(record.encode("utf-8")) + 1
        if batch and size + record_size > MAX_BATCH_BYTES:
            yield batch, "[" + ",".join(records) + "]"
            batch, records, size = [], [], 2
        batch.append(block)
        records.append(record)
        size += record_size
    if batch:
        yield batch, "[" + ",".join(records) + "]"
