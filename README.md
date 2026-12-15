# rag-chunk-mcp

[![Tests](https://github.com/leofannf/rag-chunk-mcp/actions/workflows/test.yml/badge.svg)](https://github.com/leofannf/rag-chunk-mcp/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](pyproject.toml)

An MCP server that gives agents RAG text-chunking tools with source
offsets for citations. Built on
[rag-chunk-lab](https://github.com/JiangChunchao/rag-chunk-lab).

I built this after watching fixed-window chunking slice a policy article
in half during a RAG demo: the model was fine, the chunks were wrong,
and without offsets nothing could be cited. The tools here let an agent
chunk a document, compare the three strategies on the actual text, and
choose based on numbers instead of habit.

## Tools

| Tool | What it does |
|------|--------------|
| `chunk_text` | Chunk text with one strategy (`fixed`, `sentence`, `recursive`); returns chunks with `start`/`end` offsets plus coverage stats |
| `chunk_file` | Chunk a local .txt or .md file; returns chunks with heading-path metadata plus start/end offsets |
| `compare_strategies` | Run all three strategies at the same size and compare counts, sizes, and coverage |
| `explain_strategy` | Explain when to use each strategy |

The three chunking tools take a `size_unit` parameter. It defaults to
`chars`, so `size` is a character count as before. With
`size_unit="tokens"`, `size` and `overlap` are treated as an
approximate token budget instead. Each chunk then still reports its
character offsets, plus an `est_tokens` estimate, and the stats report
`avg_est_tokens` and `max_est_tokens` so you can see whether chunks
stayed near the budget.

Example `compare_strategies` result on a 753-character Chinese policy
document at size 200:

```json
{
  "fixed":     {"count": 5, "avg_chars": 190.4, "min_chars": 152, "max_chars": 200, "coverage": 0.9987},
  "sentence":  {"count": 6, "avg_chars": 159.8, "min_chars": 69,  "max_chars": 194, "coverage": 0.9987},
  "recursive": {"count": 6, "avg_chars": 123.8, "min_chars": 34,  "max_chars": 191, "coverage": 0.9867}
}
```

And a `chunk_text` result keeps whole policy articles together with
offsets an agent can cite:

```json
{"index": 1, "start": 36, "end": 216, "chars": 180, "text": "第一条 为规范公司考勤管理…第三条 考勤管理实行打卡制…"}
```

For files on disk, `chunk_file` also attaches the Markdown heading path
and policy article each chunk came from, so an answer can cite the exact
chapter and article. Chunking a Chinese attendance-policy file at size
200 gives chunks like:

```json
{
  "index": 3, "start": 422, "end": 548, "chars": 126,
  "text": "第十一条 迟到、早退月累计达到 3 次的，给予书面警告；月累计达到 5 次的，给予记过处分，并扣减当月绩效奖金。旷工一天扣减三天工资，连续旷工三天以上的，按严重违纪处理。\n\n## 第五章 附则\n\n第十二条 本制度自发布之日起施行，由人力资源部负责解释。",
  "heading_path": ["考勤管理制度（演示样本）", "第四章 迟到、早退与旷工"],
  "heading": "考勤管理制度（演示样本） > 第四章 迟到、早退与旷工",
  "article": "第十一条",
  "citation": "考勤管理制度（演示样本） > 第四章 迟到、早退与旷工 > 第十一条"
}
```

### Why heading paths

Fixed-window chunking cuts wherever the character count lands. In the
policy samples I tested with, it sliced an article mid-sentence
（月累计达到 3 in one chunk, the rest in the next) and split two related
commission rules (1.2% base, 1.5% uplift) across chunks. Recursive
chunking keeps clauses together, and the heading path makes the citation
land on chapter 4, article 11 instead of "somewhere in the attendance
policy".

### Known limitations

Heading paths resolve to the chapter level and article labels to the
exact 第X条； a chunk that spans a section boundary reports the path in
effect at its start offset (chunks are not split at boundaries). Only
ATX headings (`#` … `######`) are parsed — Setext (underline-style)
headings are not. Plain .txt files get no heading path, though 第X条
articles are still detected. Files over 10 MB and suffixes other than
.txt/.md are rejected.

Token counts are estimates, not a real tokenizer. The estimate counts
CJK characters at about one token each and other text at about four
characters per token, with no extra dependency. A real tokenizer can
land roughly 20 percent higher or lower depending on the model. The
conversion also uses one ratio for the whole text, so a passage that
is denser than the rest can produce a chunk over the token budget.
That is what `max_est_tokens` is for.

## Install

```bash
git clone https://github.com/leofannf/rag-chunk-mcp.git
cd rag-chunk-mcp
pip install -e .
```

## Use with an MCP client

Add the server to your client's MCP configuration (see
[`examples/mcp-config.json`](examples/mcp-config.json)):

```json
{
  "mcpServers": {
    "rag-chunk": {
      "command": "rag-chunk-mcp",
      "args": []
    }
  }
}
```

The server speaks MCP over stdio and works with both the v1 (FastMCP)
and v2 (MCPServer) Python SDKs. You can also run it directly:

```bash
rag-chunk-mcp          # or: python -m rag_chunk_mcp
```

## 中文简介

`rag-chunk-mcp` 是一个 MCP 服务器，把 RAG 文本分块能力提供给智能体调用：固定窗口、按句打包、递归分隔符三种策略，每块带原文字符偏移方便引用溯源，并可一键对比三种策略在同一文档上的块数、大小与覆盖率。支持直接分块本地 txt/md 文件并返回每块的标题路径。分块大小也可以按估算的 token 数给（`size_unit="tokens"`），估算口径见 Known limitations。适合企业制度问答等需要“答得准、引得出”的场景。

## Roadmap

- [x] Token-based sizing alongside character counts
- [ ] Semantic chunking option (split where embedding similarity drops)
- [ ] Streamable HTTP transport option

## Contributing

Issues and pull requests are welcome. Run the tests before submitting:

```bash
python -m unittest discover -s tests -v
```

## License

MIT, see [LICENSE](LICENSE).
