import asyncio
import unittest

try:
    from rag_chunk_mcp.server import mcp
except ImportError:  # MCP SDK not installed; tool-logic tests still cover behavior
    mcp = None


@unittest.skipIf(mcp is None, "mcp SDK not installed")
class TestServer(unittest.TestCase):
    def test_tools_registered(self):
        tools = asyncio.run(mcp.list_tools())
        names = {t.name for t in tools}
        self.assertEqual(
            names,
            {"chunk_text", "compare_strategies", "explain_strategy", "chunk_file"},
        )


if __name__ == "__main__":
    unittest.main()
