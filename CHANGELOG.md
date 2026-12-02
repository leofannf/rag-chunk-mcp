# Changelog

## 0.1.0 - 2026-12-02

Initial release.

- MCP server (stdio) with three tools: `chunk_text`, `compare_strategies`,
  and `explain_strategy`.
- Chunking delegated to rag-chunk-lab: fixed-window, sentence-aware, and
  recursive separator strategies, each returning per-chunk source offsets
  for citations plus coverage statistics.
- Compatible with both the v1 (FastMCP) and v2 (MCPServer) MCP Python SDKs.
- Unit tests for the tool logic and server tool registration, CI on push.
