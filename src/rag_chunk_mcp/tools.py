"""Pure tool logic for the rag-chunk MCP server.

Kept free of MCP imports so the functions can be unit-tested directly and
reused from plain Python. Chunking itself is delegated to rag-chunk-lab.
"""

from __future__ import annotations

from rag_chunk_lab import fixed_size_chunk, recursive_chunk, sentence_chunk, summarize

STRATEGIES = ("fixed", "sentence", "recursive")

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
