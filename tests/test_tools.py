import unittest

from rag_chunk_mcp.tools import chunk_text, compare_strategies, explain_strategy

SAMPLE = (
    "第一章 总则\n\n"
    "本制度适用于全体员工。员工应当遵守考勤纪律，按时打卡。\n\n"
    "第二章 请假\n\n"
    "请假需提前提交申请，经直属主管审批后生效；病假需提供证明。"
)


class TestChunkText(unittest.TestCase):
    def test_recursive_chunks_have_offsets(self):
        result = chunk_text(SAMPLE, strategy="recursive", size=60)
        self.assertGreater(result["stats"]["count"], 1)
        for chunk in result["chunks"]:
            self.assertEqual(chunk["text"], SAMPLE[chunk["start"] : chunk["end"]])
            self.assertLessEqual(chunk["chars"], 60)

    def test_sentence_strategy(self):
        result = chunk_text(SAMPLE, strategy="sentence", size=40)
        self.assertGreater(result["stats"]["count"], 1)
        self.assertGreater(result["stats"]["coverage"], 0.9)

    def test_unknown_strategy_raises(self):
        with self.assertRaises(ValueError):
            chunk_text(SAMPLE, strategy="semantic")


class TestCompareStrategies(unittest.TestCase):
    def test_returns_all_strategies(self):
        result = compare_strategies(SAMPLE, size=80)
        self.assertEqual(set(result["results"]), {"fixed", "sentence", "recursive"})
        for stats in result["results"].values():
            self.assertGreater(stats["count"], 0)


class TestExplainStrategy(unittest.TestCase):
    def test_explains_recursive(self):
        info = explain_strategy("recursive")
        self.assertIn("separator", info["description"])

    def test_unknown_raises(self):
        with self.assertRaises(ValueError):
            explain_strategy("nope")


if __name__ == "__main__":
    unittest.main()
