import unittest

from cards import starter
from recommendations import effective
from reply_length import scene_for
from story import Preset, build, message, new_story, total


class ReplyLengthTests(unittest.TestCase):
    def setUp(self):
        self.opts = Preset().model_dump()
        self.s = new_story(starter(), "测试", "叶澄", "", 0)

    def test_scene_selection(self):
        for question, expected in [
            ("早上好。", "日常"),
            ("*我保持沉默。* 早上好。", "日常"),
            ("你喜欢什么？【不要说话】", "日常"),
            ("今晚几点在哪里碰头？", "简答"),
            ("我心里有些不安。", "情感"),
            ("说一段适合收尾的话。", "剧情"),
            ("原谱不得续写。", "日常"),
            ("给故事收个尾，留一句能让人笑的话。", "一句话"),
            ("你别急着说话。*我把门掩上。*", "静默"),
            ("还记得暗语是哪四个字？", "指定字数"),
            ("请只用100字描述。", "自定"),
            ("分工这件事请用300字详细讲。", "自定"),
            ("我很难过，你能详细讲讲自己的故事吗？", "长文"),
            ("详细一点，接着讲。", "长文"),
            ("只要内心独白，别说话。", "自定"),
        ]:
            with self.subTest(question=question):
                self.assertEqual(scene_for(question, "send"), expected)

    def test_preset_and_original_message(self):
        text = "陪我坐坐。"
        self.s["messages"].append(message("user", text))
        for provider in ("local", "deepseek"):
            for enabled in (True, False):
                preset = Preset(
                    provider=provider, recommended=True, adaptive_length=enabled
                )
                opts = effective(preset.model_dump(), "4060ti-8-32")
                prompt = build(self.s, opts)
                content = prompt["messages"][-1]["content"]
                self.assertEqual("40～90字" in content, enabled)
                self.assertEqual(bool(prompt["parts"]["篇幅提示"]), enabled)
                self.assertEqual(prompt["used"], total(prompt["messages"]))
                self.assertEqual(build(self.s, opts, "retry"), prompt)
                self.assertEqual(build(self.s, opts, "answer"), prompt)
                self.assertEqual(self.s["messages"][-1]["text"], text)
                self.assertEqual(self.s["messages"][-1]["versions"], [text])
                if not enabled:
                    self.assertEqual(content, text)

    def test_explicit_format_keeps_sources(self):
        self.s["messages"] = [
            message("user", "取件暗语是落花无声。"),
            message("assistant", "好。"),
            message("user", "你还记得原来约好的暗语是哪四个字？"),
        ]
        self.s["checkpoints"] = [{"end": 2, "summary": "", "state": "", "facts": []}]
        prompt = build(self.s, self.opts)
        last = prompt["messages"][-1]["content"]
        self.assertIn("落花无声", last)
        self.assertIn("不加引号", last)
        self.assertNotIn("一句直接台词", last)
        self.s["messages"][-1] = message("user", "你还记得之前的暗语吗？")
        prompt = build(self.s, self.opts)
        self.assertGreater(prompt["parts"]["追问提示"], 0)
        self.assertEqual(prompt["parts"]["篇幅提示"], 0)

    def test_continuation_and_preview(self):
        self.assertEqual(build(self.s, self.opts)["parts"]["篇幅提示"], 0)
        prompt = build(self.s, self.opts, "continue")
        self.assertIn("80～150字", prompt["messages"][-1]["content"])
        self.assertIn("紧接上文", prompt["messages"][-1]["content"])
        self.s["messages"] = []
        self.assertEqual(len(build(self.s, self.opts)["messages"]), 1)
        self.assertIn(
            "新的开场", build(self.s, self.opts, "retry")["messages"][-1]["content"]
        )

    def test_no_room_for_optional_hint(self):
        self.s["messages"].append(message("user", "你好"))
        opts = dict(self.opts, adaptive_length=False)
        opts["ctx"] = build(self.s, opts)["used"] + opts["output"] + 210
        self.assertEqual(
            build(self.s, opts), build(self.s, dict(opts, adaptive_length=True))
        )
