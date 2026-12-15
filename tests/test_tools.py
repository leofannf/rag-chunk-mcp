import os
import tempfile
import unittest

from rag_chunk_mcp.tools import (
    chunk_file,
    chunk_text,
    compare_strategies,
    estimate_tokens,
    explain_strategy,
)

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


POLICY_MD = (
    "# 考勤管理制度（演示样本）\n\n"
    "## 第一章 总则\n\n"
    "第一条 为规范公司考勤管理，维护正常的工作秩序，结合公司实际情况，制定本制度。本制度适用于公司全体员工，"
    "各部门应当组织员工学习并遵照执行，考勤结果与绩效考核及薪酬发放挂钩。\n\n"
    "## 第四章 迟到、早退与旷工\n\n"
    "第十条 员工应当按规定的作息时间上下班。因故迟到或早退的，应当在当日通过考勤系统补办说明，"
    "经直属主管确认后交人力资源部备案；无正当理由迟到、早退的，按本章规定处理。各部门考勤员应当逐日核对打卡记录，"
    "发现异常及时提醒员工本人确认，月末汇总后报人力资源部复核。人力资源部对考勤数据实行月度抽查，"
    "抽查结果在部门例会上通报；对弄虚作假的，按公司奖惩制度处理。考勤原始记录保存期限不少于两年，"
    "员工对考勤结果有异议的，可以在公示后三个工作日内提出申诉，人力资源部应当在五个工作日内答复。"
    "申诉处理结果应当书面告知申诉人本人，并归入当月考勤档案备查，相关部门不得以申诉为由对员工作出不利评价。\n\n"
    "第十一条 迟到、早退月累计达到 3 次的，给予书面警告；月累计达到 5 次的，给予记过处分，"
    "并扣减当月绩效奖金。旷工一天扣减三天工资，连续旷工三天以上的，按严重违纪处理。\n\n"
    "## 第五章 附则\n\n"
    "第十二条 本制度自发布之日起施行，由人力资源部负责解释。\n"
)

PAYROLL_MD = (
    "# 薪酬管理制度（演示样本）\n\n"
    "## 第三章 绩效与提成\n\n"
    "第八条 销售人员的提成按回款额计算，提成比例为回款额的 1.2%；"
    "单月回款超过目标额的部分，超出部分提成比例上浮至 1.5%。提成于次月随工资一并发放。\n"
)


class TestChunkFile(unittest.TestCase):
    def _write(self, name, content, encoding="utf-8"):
        fd, path = tempfile.mkstemp(suffix=os.path.splitext(name)[1])
        with os.fdopen(fd, "w", encoding=encoding, newline="") as fh:
            fh.write(content)
        self.addCleanup(os.unlink, path)
        return path

    def test_clause_integrity_and_citation(self):
        path = self._write("policy.md", POLICY_MD)
        result = chunk_file(path, strategy="recursive", size=200)
        probe = "迟到、早退月累计达到 3 次的，给予书面警告"
        hits = [c for c in result["chunks"] if probe in c["text"]]
        self.assertEqual(len(hits), 1)
        chunk = hits[0]
        self.assertEqual(chunk["article"], "第十一条")
        self.assertEqual(chunk["heading_path"][-1], "第四章 迟到、早退与旷工")
        self.assertTrue(chunk["citation"].endswith("第十一条"))

    def test_related_rules_stay_in_one_chunk(self):
        path = self._write("payroll.md", PAYROLL_MD)
        result = chunk_file(path, strategy="recursive", size=200)
        hits = [c for c in result["chunks"] if "提成比例为回款额的 1.2%" in c["text"]]
        self.assertEqual(len(hits), 1)
        self.assertIn("超出部分提成比例上浮至 1.5%", hits[0]["text"])

    def test_offsets_round_trip_and_match_chunk_text(self):
        path = self._write("policy.md", POLICY_MD)
        from_file = chunk_file(path, strategy="recursive", size=200)
        from_text = chunk_text(POLICY_MD, strategy="recursive", size=200)
        self.assertEqual(
            [(c["start"], c["end"], c["text"]) for c in from_file["chunks"]],
            [(c["start"], c["end"], c["text"]) for c in from_text["chunks"]],
        )
        for chunk in from_file["chunks"]:
            self.assertEqual(chunk["text"], POLICY_MD[chunk["start"] : chunk["end"]])

    def test_plain_txt_has_no_heading_but_keeps_article(self):
        text = (
            "说明\n\n"
            "本说明用于规范公司日常考勤管理，维护正常的工作秩序，保障员工的合法权益，"
            "各部门应当组织员工认真学习本说明的全部内容，并在日常工作中遵照执行。"
            "考勤结果与绩效考核及薪酬发放直接挂钩，员工对考勤结果有异议的，"
            "可以在公示后三个工作日内向人力资源部提出申诉。"
            "人力资源部应当在收到申诉后五个工作日内完成核查，并将处理结果书面告知申诉人本人，"
            "申诉材料与处理记录一并归入当月考勤档案，保存期限不少于两年备查。\n\n"
            "第一条 本说明适用于全体员工。员工应当遵守考勤纪律，按时打卡。\n"
        )
        path = self._write("note.txt", text)
        result = chunk_file(path, strategy="recursive", size=200)
        self.assertGreater(result["stats"]["count"], 0)
        for chunk in result["chunks"]:
            self.assertEqual(chunk["heading_path"], [])
            self.assertIsNone(chunk["heading"])
        hits = [c for c in result["chunks"] if "第一条" in c["text"]]
        self.assertTrue(hits)
        self.assertEqual(hits[0]["article"], "第一条")
        self.assertEqual(hits[0]["citation"], "第一条")

    def test_fenced_code_heading_ignored(self):
        text = (
            "# 真标题\n\n```\n# 不是标题\n```\n\n正文内容，足够长以便分块。员工应当遵守考勤纪律，按时打卡。\n"
        )
        path = self._write("fence.md", text)
        result = chunk_file(path, strategy="recursive", size=200)
        for chunk in result["chunks"]:
            self.assertNotIn("不是标题", chunk["heading_path"])

    def test_fence_closing_must_match_and_articles_ignored_inside(self):
        text = (
            "# 考勤制度\n\n```\n~~~\n# 围栏内标题\n第九条 围栏内条款不应生效。\n```\n\n"
            "第一条 本制度适用于全体员工。员工应当遵守考勤纪律，按时打卡，维护正常的工作秩序。\n"
        )
        path = self._write("fence2.md", text)
        result = chunk_file(path, strategy="recursive", size=40)
        for chunk in result["chunks"]:
            self.assertNotIn("围栏内标题", chunk["heading_path"])
            self.assertNotEqual(chunk["article"], "第九条")
        hits = [c for c in result["chunks"] if "第一条" in c["text"]]
        self.assertTrue(hits)
        self.assertEqual(hits[0]["article"], "第一条")

    def test_md_heading_paths(self):
        text = (
            "前言段落，没有标题。员工应当遵守考勤纪律，按时打卡，维护正常的工作秩序，保障员工合法权益。\n\n"
            "# 考勤制度\n\n## 第一章 总则\n\n第一条 本制度适用于全体员工。员工应当遵守考勤纪律，按时打卡。\n\n"
            "## 第二章 请假\n\n第二条 请假需提前提交申请，经直属主管审批后生效；病假需提供证明。\n\n"
            "### 请假流程\n\n第三条 请假流程包括申请、审批、备案三个环节，缺一不可，特殊情况另行说明。\n"
        )
        path = self._write("headings.md", text)
        result = chunk_file(path, strategy="recursive", size=45)
        by_article = {c["article"]: c for c in result["chunks"] if c["article"]}
        self.assertEqual(by_article["第一条"]["heading_path"], ["考勤制度", "第一章 总则"])
        self.assertEqual(by_article["第一条"]["heading"], "考勤制度 > 第一章 总则")
        self.assertEqual(by_article["第二条"]["heading_path"], ["考勤制度", "第二章 请假"])
        self.assertEqual(
            by_article["第三条"]["heading_path"],
            ["考勤制度", "第二章 请假", "请假流程"],
        )
        self.assertEqual(
            by_article["第三条"]["citation"], "考勤制度 > 第二章 请假 > 请假流程 > 第三条"
        )

    def test_chunk_before_first_heading(self):
        text = (
            "前言段落，没有标题。员工应当遵守考勤纪律，按时打卡，维护正常的工作秩序，保障员工合法权益。\n\n"
            "# 考勤制度\n\n第一条 本制度适用于全体员工。\n"
        )
        path = self._write("preamble.md", text)
        result = chunk_file(path, strategy="recursive", size=60)
        first = result["chunks"][0]
        self.assertEqual(first["heading_path"], [])
        self.assertIsNone(first["heading"])
        self.assertIsNone(first["article"])
        self.assertEqual(first["citation"], "")

    def test_missing_file_raises(self):
        with self.assertRaises(FileNotFoundError):
            chunk_file("/nonexistent/definitely-not-here.md")

    def test_unsupported_suffix_raises(self):
        path = self._write("doc.pdf", "fake")
        with self.assertRaises(ValueError):
            chunk_file(path)

    def test_directory_raises(self):
        with self.assertRaises(ValueError):
            chunk_file(tempfile.gettempdir())

    def test_oversized_file_raises(self):
        fd, path = tempfile.mkstemp(suffix=".md")
        with os.fdopen(fd, "wb") as fh:
            fh.write(b"x" * (10 * 1024 * 1024 + 1))
        self.addCleanup(os.unlink, path)
        with self.assertRaises(ValueError):
            chunk_file(path)

    def test_empty_file_returns_zero_chunks(self):
        path = self._write("empty.md", "")
        result = chunk_file(path)
        self.assertEqual(result["stats"]["count"], 0)
        self.assertEqual(result["chunks"], [])
        blank = self._write("blank.md", "   \n\n  \t \n")
        result = chunk_file(blank)
        self.assertEqual(result["stats"]["count"], 0)
        self.assertEqual(result["chunks"], [])

    def test_gbk_file_with_encoding(self):
        text = "# 制度\n\n第一条 本制度适用于全体员工。\n"
        path = self._write("gbk.md", text, encoding="gbk")
        result = chunk_file(path, encoding="gb18030")
        self.assertGreater(result["stats"]["count"], 0)
        self.assertEqual(result["source"]["encoding"], "gb18030")


class TestTokenSizing(unittest.TestCase):
    def test_estimate_tokens_ranges(self):
        self.assertTrue(80 <= estimate_tokens("考" * 100) <= 120)
        english = "chunking policy documents for retrieval " * 10
        self.assertTrue(80 <= estimate_tokens(english) <= 120)
        self.assertEqual(estimate_tokens(""), 0)

    def test_chunk_text_token_budget(self):
        result = chunk_text(POLICY_MD, strategy="recursive", size=50, size_unit="tokens")
        self.assertEqual(result["size_unit"], "tokens")
        self.assertGreater(result["stats"]["count"], 1)
        for chunk in result["chunks"]:
            self.assertLessEqual(chunk["est_tokens"], 65)
        self.assertLessEqual(result["stats"]["max_est_tokens"], 65)

    def test_default_call_keeps_v020_core_fields(self):
        result = chunk_text(SAMPLE, strategy="recursive", size=60)
        self.assertEqual(result["strategy"], "recursive")
        self.assertEqual(result["size"], 60)
        self.assertEqual(result["size_unit"], "chars")
        for chunk in result["chunks"]:
            self.assertEqual(chunk["text"], SAMPLE[chunk["start"] : chunk["end"]])
            self.assertLessEqual(chunk["chars"], 60)

    def test_chunk_file_tokens_keeps_citation(self):
        fd, path = tempfile.mkstemp(suffix=".md")
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(POLICY_MD)
        self.addCleanup(os.unlink, path)
        result = chunk_file(path, strategy="recursive", size=80, size_unit="tokens")
        probe = "迟到、早退月累计达到 3 次的，给予书面警告"
        hits = [c for c in result["chunks"] if probe in c["text"]]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["article"], "第十一条")
        self.assertTrue(hits[0]["citation"].endswith("第十一条"))

    def test_compare_strategies_tokens(self):
        result = compare_strategies(POLICY_MD, size=80, size_unit="tokens")
        self.assertEqual(result["size_unit"], "tokens")
        self.assertEqual(set(result["results"]), {"fixed", "sentence", "recursive"})
        for stats in result["results"].values():
            self.assertIn("avg_est_tokens", stats)
            self.assertIn("max_est_tokens", stats)

    def test_unknown_size_unit_raises(self):
        with self.assertRaises(ValueError):
            chunk_text(SAMPLE, size_unit="words")
        with self.assertRaises(ValueError):
            compare_strategies(SAMPLE, size_unit="words")

    def test_offsets_hold_in_token_mode(self):
        result = chunk_text(POLICY_MD, strategy="recursive", size=50, size_unit="tokens")
        for chunk in result["chunks"]:
            self.assertEqual(chunk["text"], POLICY_MD[chunk["start"] : chunk["end"]])


if __name__ == "__main__":
    unittest.main()
