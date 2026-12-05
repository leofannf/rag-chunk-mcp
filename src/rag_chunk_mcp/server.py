"""MCP server exposing RAG text-chunking tools to agents.

Compatible with both the v1 (FastMCP) and v2 (MCPServer) Python SDK APIs.
Run over stdio with ``rag-chunk-mcp`` or ``python -m rag_chunk_mcp``.
"""

from __future__ import annotations

try:  # MCP Python SDK v1
    from mcp.server.fastmcp import FastMCP as _Server
except ImportError:  # MCP Python SDK v2 renamed FastMCP to MCPServer
    from mcp.server.mcpserver import MCPServer as _Server

from . import tools as _tools

mcp = _Server("rag-chunk-mcp")


@mcp.tool()
def chunk_text(
    text: str,
    strategy: str = "recursive",
    size: int = 500,
    overlap: int = 50,
    overlap_sentences: int = 1,
) -> dict:
    """Split a document into RAG chunks with source offsets for citations.

    strategy is one of "fixed", "sentence", "recursive". size is the max
    characters per chunk. overlap applies to "fixed"; overlap_sentences
    applies to "sentence".
    """
    return _tools.chunk_text(
        text,
        strategy=strategy,
        size=size,
        overlap=overlap,
        overlap_sentences=overlap_sentences,
    )


@mcp.tool()
def chunk_file(
    path: str,
    strategy: str = "recursive",
    size: int = 500,
    overlap: int = 50,
    overlap_sentences: int = 1,
    encoding: str = "utf-8",
) -> dict:
    """Chunk a local .txt or .md file with heading-path metadata and source offsets for citations.

    Returns chunks with start/end offsets plus heading_path, article
    (第X条), and a ready-to-cite citation string, so answers can cite the
    exact chapter and article. encoding defaults to utf-8; pass
    "gb18030" for GBK-family files.
    """
    return _tools.chunk_file(
        path,
        strategy=strategy,
        size=size,
        overlap=overlap,
        overlap_sentences=overlap_sentences,
        encoding=encoding,
    )


@mcp.tool()
def compare_strategies(text: str, size: int = 500) -> dict:
    """Compare fixed, sentence, and recursive chunking on the same text.

    Returns per-strategy chunk counts, size statistics, and source coverage
    so an agent can pick a strategy before embedding.
    """
    return _tools.compare_strategies(text, size=size)


@mcp.tool()
def explain_strategy(strategy: str) -> dict:
    """Explain when to use the "fixed", "sentence", or "recursive" strategy."""
    return _tools.explain_strategy(strategy)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
