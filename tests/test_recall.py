import unittest
from unittest.mock import patch

from cards import starter
from recall import evidence
from story import (
    Digest,
    Preset,
    Segment,
    build,
    compress,
    invalidate,
    message,
    new_story,
)


def archived(text, question):
    s = new_story(starter(), "旧事", "孟竹", "", 0)
    s["card"]["name"] = "宁安"
    s["messages"] = [
        message("user", text),
        message("assistant", "“好。”"),
        message("user", question),
    ]
    s["checkpoints"] = [
        {"end": 2, "summary": "两人约好同行。", "state": "", "facts": []}
    ]
    return s


class RecallTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.opts = Preset(ctx=4096, output=1024).model_dump()

    def test_old_checkpoint_and_parties(self):
        question = "明天谁带什么？"
        s = archived("你负责带火车票，我带雨伞。", question)
        prompt = build(s, self.opts)
        last = prompt["messages"][-1]["content"]
        self.assertIn("宁安负责带火车票，孟竹带雨伞", last)
        self.assertIn("你负责带火车票，我带雨伞。", last)
        self.assertIn(question, last)
        self.assertEqual(s["messages"][-1]["text"], question)
        self.assertEqual(s["messages"][-1]["versions"], [question])
        self.assertEqual(prompt, build(s, self.opts, "retry"))

    def test_rewrite_and_isolation(self):
        question = "你还记得那枚胸针放在哪儿了吗？"
        a = archived("胸针放在二楼书架上。", question)
        b = archived("胸针放在小木箱里。", question)
        self.assertIn("二楼书架", str(build(a, self.opts)))
        self.assertNotIn("二楼书架", str(build(b, self.opts)))
        invalidate(a, 0)
        a["messages"][0] = message("user", "现在放在衣柜。")
        self.assertNotIn("二楼书架", str(build(a, self.opts)))
        self.assertFalse(build(a, self.opts)["parts"]["归档原话"])

    def test_correction_and_privacy(self):
        lines = [
            message("user", "周一八点在公园见。"),
            message("assistant", "【“我偷偷改成周五。”】"),
            message("user", "【我希望是周三。】改成周四九点在咖啡店碰头。"),
        ]
        quotes = str(evidence(lines, "最后约好哪天几点碰头？"))
        self.assertIn("周四九点", quotes)
        for stale in ("周一", "周三", "周五"):
            self.assertNotIn(stale, quotes)

    def test_no_pressure_on_small_context(self):
        s = archived("你欠我三本书。", "谁欠谁多少？")
        prompt = build(s, self.opts)
        self.assertIn("宁安应还孟竹三本书", str(prompt))
        self.assertLessEqual(
            sum(prompt["parts"][k] for k in ("归档原话", "追问提示", "历史片段")), 500
        )
        available = self.opts["ctx"] - self.opts["output"] - prompt["used"] - 170
        s["pinned"] = ["星" * int(available / 1.2)]
        tight = build(s, self.opts)
        self.assertEqual(tight["parts"]["归档原话"], 0)
        self.assertLess(tight["used"], self.opts["ctx"] - self.opts["output"] - 160)

    def test_debt_point_of_view_and_settlement(self):
        question = "之前借的东西，谁欠谁多少？"
        for statement, expected in [
            ("你欠我三本书。", "是我欠你三本书"),
            ("我记得还你五张票。", "是你欠我五张票"),
        ]:
            s = archived(statement, question)
            self.assertIn(expected, build(s, self.opts)["messages"][-1]["content"])
            for update in ("我们已经两清。", "数量改成一份。"):
                s["messages"].insert(-1, message("user", update))
                self.assertNotIn(
                    expected, build(s, self.opts)["messages"][-1]["content"]
                )
                s["messages"].pop(-2)
            s["pinned"] = ["这笔已经还清。"]
            self.assertNotIn(expected, build(s, self.opts)["messages"][-1]["content"])

    def test_no_styling_on_ordinary_and_creative_turns(self):
        s = archived("晚饭约在桥头。", "*我推开窗。* 晚风真好。")
        self.assertEqual(build(s, self.opts)["parts"]["归档原话"], 0)
        s["messages"][-1] = message("user", "还记得桥头吗？详细讲讲那里的故事。")
        self.assertEqual(build(s, self.opts)["parts"]["追问提示"], 0)
        s["messages"].append(message("assistant", "“记得。”"))
        self.assertEqual(build(s, self.opts, "continue")["parts"]["归档原话"], 0)

    async def test_merge_checks_omitted_commitment(self):
        s = archived("你记得还我两本画册。", "下一章")
        s["checkpoints"] = []
        calls = []

        async def mock(opts, instruction, material, schema):
            calls.append((schema, material))
            if schema is Segment:
                return Segment(summary="喝完了茶。", pending=[])
            return Digest(summary="已记录。", state="她在等候。", facts=[])

        with patch("story.summarize", mock):
            await compress(s, self.opts, manual=True)
        self.assertEqual([schema for schema, _ in calls], [Segment, Segment, Digest])
        self.assertIn("还我两本画册", calls[-1][1])
        self.assertNotIn("下一章", calls[-1][1])
