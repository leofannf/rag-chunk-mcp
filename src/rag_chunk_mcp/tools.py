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
SIZE_UNITS = ("chars", "tokens")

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

_CJK_RE = re.compile(
    "[\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7a3]"
)


def estimate_tokens(text: str) -> int:
    """Rough token count for ``text``, with no tokenizer dependency.

    CJK characters count as about one token each. Other non-whitespace
    characters count as about four characters per token. This is an
    estimate only. Real tokenizers differ by model, and the same text
    can come out noticeably higher or lower.
    """
    if not text:
        return 0
    cjk = len(_CJK_RE.findall(text))
    rest = _CJK_RE.sub("", text)
    other = sum(1 for ch in rest if not ch.isspace())
    if cjk == 0 and other == 0:
        return 0
    return cjk + (other + 3) // 4


def _check_size_unit(size_unit: str) -> None:
    if size_unit not in SIZE_UNITS:
        raise ValueError(
            f"unknown size_unit {size_unit!r}; expected one of {', '.join(SIZE_UNITS)}"
        )


def _to_char_budget(text: str, size: int, overlap: int, size_unit: str):
    """Convert a token budget to a character budget for the strategies.

    The conversion uses the whole text's estimated chars-per-token
    ratio, so a chunk from a denser passage can still run over the
    token budget. Callers can check ``max_est_tokens`` in the stats.
    """
    _check_size_unit(size_unit)
    if size_unit == "chars" or not text:
        return size, overlap
    est = estimate_tokens(text)
    if est == 0:
        return size, overlap
    ratio = len(text) / est
    char_size = max(1, round(size * ratio))
    char_overlap = max(0, round(overlap * ratio))
    if char_overlap >= char_size:
        char_overlap = max(0, char_size - 1)
    return char_size, char_overlap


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
    est = [estimate_tokens(c.text) for c in chunks]
    return {
        "count": stats.count,
        "total_chars": stats.total_chars,
        "min_chars": stats.min_chars,
        "max_chars": stats.max_chars,
        "avg_chars": stats.avg_chars,
        "coverage": stats.coverage,
        "avg_est_tokens": round(sum(est) / len(est), 2) if est else 0,
        "max_est_tokens": max(est) if est else 0,
    }


def chunk_text(
    text: str,
    strategy: str = "recursive",
    size: int = 500,
    overlap: int = 50,
    overlap_sentences: int = 1,
    size_unit: str = "chars",
) -> dict:
    """Chunk ``text`` with one strategy and return chunks plus statistics.

    Every chunk carries ``start``/``end`` character offsets into the source
    text so an agent can cite or highlight the original passage. ``size``
    (and ``overlap``) are in characters by default. With
    ``size_unit="tokens"`` they are treated as an approximate token
    budget, converted with :func:`estimate_tokens`.
    """
    char_size, char_overlap = _to_char_budget(text, size, overlap, size_unit)
    chunks = _run_strategy(text, strategy, char_size, char_overlap, overlap_sentences)
    return {
        "strategy": strategy,
        "size": size,
        "size_unit": size_unit,
        "stats": _stats_dict(chunks, text),
        "chunks": [
            {
                "index": c.index,
                "start": c.start,
                "end": c.end,
                "chars": c.char_count,
                "est_tokens": estimate_tokens(c.text),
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
    size_unit: str = "chars",
) -> dict:
    """Read a local .txt/.md file and chunk it with heading-path metadata.

    Each chunk carries ``heading_path`` (Markdown ATX stack), ``heading``
    (the path joined with " > ", or None), ``article`` (the 第X条 policy
    article in effect, or None), and ``citation`` (heading path plus
    article), alongside the usual ``start``/``end`` offsets. A chunk that
    spans a heading boundary reports the path in effect at its start.
    """
    _check_size_unit(size_unit)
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

    char_size, char_overlap = _to_char_budget(text, size, overlap, size_unit)
    chunks = _run_strategy(text, strategy, char_size, char_overlap, overlap_sentences)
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
                "est_tokens": estimate_tokens(c.text),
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
        "size_unit": size_unit,
        "stats": _stats_dict(chunks, text),
        "chunks": out,
    }


def compare_strategies(text: str, size: int = 500, size_unit: str = "chars") -> dict:
    """Run all three strategies at the same size and compare their statistics.

    With ``size_unit="tokens"`` all three strategies share the same
    approximate token budget, which is the point of comparing them.
    """
    char_size, char_overlap = _to_char_budget(text, size, 50, size_unit)
    results = {}
    for strategy in STRATEGIES:
        chunks = _run_strategy(
            text, strategy, char_size, overlap=char_overlap, overlap_sentences=1
        )
        results[strategy] = _stats_dict(chunks, text)
    return {
        "size": size,
        "size_unit": size_unit,
        "source_chars": len(text),
        "results": results,
    }


def explain_strategy(strategy: str) -> dict:
    """Explain when to use one chunking strategy."""
    if strategy not in _STRATEGY_DESCRIPTIONS:
        raise ValueError(
            f"unknown strategy {strategy!r}; expected one of {', '.join(STRATEGIES)}"
        )
    return {"strategy": strategy, "description": _STRATEGY_DESCRIPTIONS[strategy]}
