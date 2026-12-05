"""Pure tool logic for the rag-chunk MCP server.

Kept free of MCP imports so the functions can be unit-tested directly and
reused from plain Python. Chunking itself is delegated to rag-chunk-lab.
"""

from __future__ import annotations

import bisect
import re
from pathlib import Path

from rag_chunk_lab import fixed_size_chunk, recursive_chunk, sentence_chunk, summarize

STRATEGIES = ("fixed", "sentence", "recursive")

SUPPORTED_SUFFIXES = (".txt", ".md")
MAX_FILE_BYTES = 10 * 1024 * 1024

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_ARTICLE_RE = re.compile(r"^第[一二三四五六七八九十百零\d]+条")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")

_STRATEGY_DESCRIPTIONS = {
    "fixed": (
        "Sliding character window with overlap. Most uniform chunk sizes, "
        "but cuts wherever the character count lands, including mid-sentence."
    ),
    "sentence": (
        "Packs whole sentences up to a character budget and can repeat the "
        "last sentence(s) as overlap. Never splits a sentence unless one "
        "sentence alone exceeds the budget."
    ),
    "recursive": (
        "Splits on a separator hierarchy (paragraph, line, sentence "
        "punctuation, clause, character) and merges small pieces. Best "
        "preserves document structure such as policy articles and headings."
    ),
}


def _run_strategy(text: str, strategy: str, size: int, overlap: int, overlap_sentences: int):
    if strategy == "fixed":
        return fixed_size_chunk(text, chunk_size=size, overlap=overlap)
    if strategy == "sentence":
        return sentence_chunk(text, max_chars=size, overlap_sentences=overlap_sentences)
    if strategy == "recursive":
        return recursive_chunk(text, max_chars=size)
    raise ValueError(
        f"unknown strategy {strategy!r}; expected one of {', '.join(STRATEGIES)}"
    )


def _stats_dict(chunks, text: str) -> dict:
    stats = summarize(chunks, source_text=text)
    return {
        "count": stats.count,
        "total_chars": stats.total_chars,
        "min_chars": stats.min_chars,
        "max_chars": stats.max_chars,
        "avg_chars": stats.avg_chars,
        "coverage": stats.coverage,
    }


def chunk_text(
    text: str,
    strategy: str = "recursive",
    size: int = 500,
    overlap: int = 50,
    overlap_sentences: int = 1,
) -> dict:
    """Chunk ``text`` with one strategy and return chunks plus statistics.

    Every chunk carries ``start``/``end`` character offsets into the source
    text so an agent can cite or highlight the original passage.
    """
    chunks = _run_strategy(text, strategy, size, overlap, overlap_sentences)
    return {
        "strategy": strategy,
        "size": size,
        "stats": _stats_dict(chunks, text),
        "chunks": [
            {
                "index": c.index,
                "start": c.start,
                "end": c.end,
                "chars": c.char_count,
                "text": c.text,
            }
            for c in chunks
        ],
    }


def _heading_index(text: str, markdown: bool):
    """Return (line_starts, line_states) for heading-path lookup.

    line_states[i] is the (heading_path, article) in effect for line i,
    after applying that line's own heading/article update. Fenced code
    blocks (``` / ~~~) never contribute headings. For plain .txt files
    ATX headings are not recognised, but 第X条 articles still are.
    """
    lines = text.splitlines(keepends=True)
    line_starts = []
    line_states = []
    stack = []  # list of (level, title)
    article = None
    fence_char = None  # "`" or "~" while inside a fenced code block
    offset = 0
    for raw in lines:
        line_starts.append(offset)
        offset += len(raw)
        line = raw.rstrip("\r\n")
        fence = _FENCE_RE.match(line) if markdown else None
        if fence and fence_char is None:
            fence_char = fence.group(1)[0]
        elif fence and fence.group(1)[0] == fence_char:
            fence_char = None
        elif markdown and fence_char is None:
            m = _HEADING_RE.match(line)
            if m:
                title = m.group(2).strip().rstrip("#").strip()
                if title:
                    level = len(m.group(1))
                    while stack and stack[-1][0] >= level:
                        stack.pop()
                    stack.append((level, title))
                    article = None
        if fence_char is None:
            am = _ARTICLE_RE.match(line)
            if am:
                article = am.group(0)
        line_states.append(([t for _, t in stack], article))
    return line_starts, line_states


def _locate(line_starts, line_states, offset):
    if not line_starts:
        return [], None
    idx = bisect.bisect_right(line_starts, offset) - 1
    return line_states[max(idx, 0)]


def chunk_file(
    path: str,
    strategy: str = "recursive",
    size: int = 500,
    overlap: int = 50,
    overlap_sentences: int = 1,
    encoding: str = "utf-8",
) -> dict:
    """Read a local .txt/.md file and chunk it with heading-path metadata.

    Each chunk carries ``heading_path`` (Markdown ATX stack), ``heading``
    (the path joined with " > ", or None), ``article`` (the 第X条 policy
    article in effect, or None), and ``citation`` (heading path plus
    article), alongside the usual ``start``/``end`` offsets. A chunk that
    spans a heading boundary reports the path in effect at its start.
    """
    p = Path(path).expanduser()
    if not p.exists():
        raise FileNotFoundError(f"file not found: {p}")
    if p.is_dir():
        raise ValueError(f"expected a file, got a directory: {p}")
    suffix = p.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError(
            f"unsupported file type {suffix or '(none)'}: chunk_file reads "
            ".txt/.md files only (pdf/docx are roadmap items)"
        )
    nbytes = p.stat().st_size
    if nbytes > MAX_FILE_BYTES:
        raise ValueError(
            f"file too large: {nbytes} bytes exceeds the "
            f"{MAX_FILE_BYTES} byte limit: {p}"
        )
    try:
        with p.open(encoding=encoding, newline="") as fh:
            text = fh.read()
    except UnicodeDecodeError as e:
        raise UnicodeDecodeError(
            e.encoding,
            e.object,
            e.start,
            e.end,
            f"{e.reason}; try encoding='gb18030' for GBK-family files",
        ) from e

    chunks = _run_strategy(text, strategy, size, overlap, overlap_sentences)
    line_starts, line_states = _heading_index(text, markdown=suffix != ".txt")
    out = []
    for c in chunks:
        # A chunk reports the heading path and article in effect at its
        # start offset (a chunk spanning a boundary keeps its start's).
        heading_path, article = _locate(line_starts, line_states, c.start)
        parts = heading_path + ([article] if article else [])
        out.append(
            {
                "index": c.index,
                "start": c.start,
                "end": c.end,
                "chars": c.char_count,
                "text": c.text,
                "heading_path": heading_path,
                "heading": " > ".join(heading_path) if heading_path else None,
                "article": article,
                "citation": " > ".join(parts),
            }
        )
    return {
        "source": {
            "path": str(p),
            "name": p.name,
            "suffix": suffix,
            "chars": len(text),
            "encoding": encoding,
        },
        "strategy": strategy,
        "size": size,
        "stats": _stats_dict(chunks, text),
        "chunks": out,
    }


def compare_strategies(text: str, size: int = 500) -> dict:
    """Run all three strategies at the same size and compare their statistics."""
    results = {}
    for strategy in STRATEGIES:
        chunks = _run_strategy(text, strategy, size, overlap=50, overlap_sentences=1)
        results[strategy] = _stats_dict(chunks, text)
    return {"size": size, "source_chars": len(text), "results": results}


def explain_strategy(strategy: str) -> dict:
    """Explain when to use one chunking strategy."""
    if strategy not in _STRATEGY_DESCRIPTIONS:
        raise ValueError(
            f"unknown strategy {strategy!r}; expected one of {', '.join(STRATEGIES)}"
        )
    return {"strategy": strategy, "description": _STRATEGY_DESCRIPTIONS[strategy]}
