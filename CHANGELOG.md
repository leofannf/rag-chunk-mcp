# Changelog

## 0.3.0 - 2026-12-12

- `chunk_text`, `chunk_file`, and `compare_strategies` accept
  `size_unit="tokens"` to size chunks by an approximate token budget
  instead of a character count. The default stays `chars`, so existing
  calls behave as before.
- Token counts come from a small built-in estimate (CJK characters at
  about one token each, other text at about four characters per
  token). No tokenizer dependency was added, and the numbers are
  labelled as estimates in the output.
- Chunks now report `est_tokens`, and the stats report
  `avg_est_tokens` and `max_est_tokens`.
- Seven new unit tests for the estimate, the token budget, citations
  in token mode, and invalid size units.

## 0.2.0 - 2026-12-05

- New `chunk_file` tool: chunk a local .txt or .md file with the same
  strategies and parameters as `chunk_text`.
- Markdown chunks carry `heading_path` / `heading` metadata (ATX
  headings, code fences ignored) alongside the existing start/end
  character offsets, so answers can cite section and passage together.
- Article-level citations: chunks also carry `article` / `citation`,
  resolving a citation down to the exact article (e.g. 第十一条） for
  both .md and .txt files.
- Rejects unsupported suffixes, directories, and files over 10 MB with
  explicit errors; empty files return zero chunks. Non-UTF-8 files can
  be read via the `encoding` parameter (e.g. "gb18030").
- Fourteen new unit tests covering heading paths, article-level
  citations, the offset invariant, and error cases; the server
  registration test now expects four tools.

## 0.1.0 - 2026-12-02

Initial release.

- MCP server (stdio) with three tools: `chunk_text`, `compare_strategies`,
  and `explain_strategy`.
- Chunking delegated to rag-chunk-lab: fixed-window, sentence-aware, and
  recursive separator strategies, each returning per-chunk source offsets
  for citations plus coverage statistics.
- Compatible with both the v1 (FastMCP) and v2 (MCPServer) MCP Python SDKs.
- Unit tests for the tool logic and server tool registration, CI on push.
