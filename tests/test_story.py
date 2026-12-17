import io
import json
import os
import sqlite3
import tempfile
import unittest
import zipfile
from unittest.mock import patch

import httpx

import cloud
import decision
import group
import recommendations
from cards import export_card, read_card, starter
from story import (
    Digest,
    Preset,
    Segment,
    build,
    compress,
    message,
    new_story,
    segment_text,
    split_history,
)

TEMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["VIRCHAT_DATA"] = TEMP.name
os.environ["VIRCHAT_LAN"] = "0"
import server


async def fake(opts, msgs, summary=False):
    text = (
        '{"summary":"最新约定周日上午九点","state":"她在窗前等候。","pending":[],"facts":["周日北门"]}'
        if summary
        else "“好的。”"
    )
    yield {
        "message": {"content": text},
        "done": True,
        "prompt_eval_count": 502,
        "eval_count": 4,
    }


class Tests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.c = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=server.app),
            base_url="http://127.0.0.1",
            headers={"x-virchat": "1"},
        )
        self.addAsyncCleanup(self.c.aclose)
        self.s = new_story(starter(), "第一章", "林", "", 0)

    async def test_group_flow(self):
        ids = [
            server.put(
                "card", server.Card(name=n, description=n + "专属档案").model_dump()
            )["id"]
            for n in ["晴", "秋"]
        ]
        with self.assertRaises(ValueError):
            await server.create(dict(mode="group", cast=ids[:1]))
        s = await server.create(
            dict(mode="group", cast=ids, scenario="晚上九点，咖啡馆")
        )
        self.assertFalse(s["messages"])

        async def reply(opts, msgs):
            yield dict(message=dict(content="*接过手机*【隐秘】“好。”"))

        async def extract(opts, msgs, schema):
            self.assertNotIn("隐秘", str(msgs))
            if schema is group.Direction:
                yield {
                    "message": {
                        "content": json.dumps(
                            {
                                "impact": "有人递来手机",
                                "emotion": "略有迟疑",
                                "relation": "信任",
                                "intention": "接住",
                                "cue": "先收好手帕",
                            }
                        )
                    }
                }
                return
            yield dict(
                message=dict(
                    content=json.dumps(
                        dict(
                            time="21:05",
                            location="咖啡馆",
                            user="",
                            c1="",
                            c2="接过手机",
                            speaker="c1",
                        )
                    )
                )
            )

        async def run(mode, **kwargs):
            nonlocal s
            resp = await server.chat(s["id"], dict(mode=mode, rev=s["rev"], **kwargs))
            events = [json.loads(e[6:]) async for e in resp.body_iterator]
            self.assertTrue(events[-1].get("done"), events)
            s = server.get("story", s["id"])

        with (
            patch("server.models", return_value=[server.options(s)["model"]]),
            patch("server.generate", reply),
            patch("story.generate", extract),
        ):
            await run("send", text="@秋 你拿一下手机。", target_id=ids[0])
            self.assertEqual(s["messages"][-1]["speaker_id"], ids[1])
            self.assertIn("先收好手帕", str(s["last_prompt"]))
            self.assertNotIn("手帕", str(s["scene_state"]))
            self.assertEqual(s["scene_state"]["time"], "晚上九点")
            self.assertEqual(s["scene_state"]["characters"][ids[1]], "接过手机。")
            prompt = str(build(s, server.options(s), speaker=ids[0]))
            self.assertNotIn("隐秘", prompt)
            self.assertNotIn("略有迟疑", prompt)
            self.assertNotIn("秋专属档案", prompt)
            self.assertIn("晴专属档案", prompt)
            await run("retry")
            self.assertEqual(s["messages"][-1]["speaker_id"], ids[1])
            s = await server.edit(
                s["id"], dict(action="version", rev=s["rev"], index=1, version=0)
            )
            self.assertEqual(s["scene_state"]["location"], "咖啡馆")
            await run("next", auto=True)
            self.assertEqual(s["messages"][-1]["speaker_id"], ids[0])
            await run("send", text="还有呢？", auto=True)
            self.assertEqual(s["messages"][-1]["speaker_id"], ids[0])
            branch = await server.edit(
                s["id"], dict(action="branch", rev=s["rev"], index=1)
            )
            self.assertEqual(branch["scene_state"], s["messages"][1]["scene"])
            self.assertEqual(len(branch["messages"]), 2)
            edited = await server.edit(
                s["id"], dict(action="rewrite", rev=s["rev"], index=0, text="新开场")
            )
            self.assertFalse(edited["scene_state"]["characters"])
            self.assertFalse(any(m.get("directions") for m in edited["messages"]))
            self.assertFalse(any(m.get("scene") for m in edited["messages"]))

    def test_decision_abstains(self):
        names = {"a": "林晚晴", "b": "沈清秋"}
        with patch("decision.engine") as model:
            select = model.return_value.choose
            select.side_effect = [("林晚晴", 0.99), ("沈清秋", 0.99)]
            self.assertIsNone(
                decision.decide("请左边那位说说看", names, "", True, False).speaker
            )
            select.side_effect = [("沈清秋", 0.95), ("沈清秋", 0.95)]
            self.assertEqual(
                decision.decide("请右边那位说说看", names, "", True, False).speaker, "b"
            )
            select.side_effect = [(decision.ROUTE[1][0], 0.99)] * 2
            self.assertTrue(decision.decide("你好", names, "", False, True).quick)
            select.reset_mock()
            for text in [
                "*握住手*",
                "我想你了",
                "你们为什么吵架",
                "老实告诉我，你们两个到底想干什么？",
            ]:
                self.assertFalse(decision.decide(text, names, "", False, True).quick)
            select.assert_not_called()

    async def test_laya_routing(self):
        ids = [
            server.put("card", server.Card(name=n).model_dump())["id"]
            for n in ["小青", "小红"]
        ]
        s = await server.create(dict(mode="group", cast=ids))
        with patch("decision.installed", return_value=True):
            s = await server.edit(
                s["id"], dict(rev=s["rev"], action="laya", enabled=True)
            )

        async def reply(*args):
            yield {"message": {"content": "“你好！”"}}

        with (
            patch("server.models", return_value=[server.options(s)["model"]]),
            patch("server.generate", reply),
            patch("group.update_scene"),
            patch("group.direct", return_value=None) as direct,
            patch(
                "decision.assess", return_value=decision.Result(ids[1], True, 57)
            ) as route,
        ):

            async def send(story, text):
                response = await server.chat(
                    story["id"],
                    dict(mode="send", text=text, auto=True, rev=story["rev"]),
                )
                events = [json.loads(e[6:]) async for e in response.body_iterator]
                self.assertTrue(events[-1].get("done"), events)
                return server.get("story", story["id"])

            s = await send(s, "早上好")
            self.assertTrue(s["stats"]["laya"]["quick"])
            self.assertEqual(s["messages"][-1]["speaker_id"], ids[1])
            direct.assert_not_awaited()
            route.return_value = decision.Result(failed=True)
            s = await send(s, "@小青 你觉得呢？")
            direct.assert_awaited_once()
            self.assertEqual(s["messages"][-1]["speaker_id"], ids[0])
            self.assertTrue(s["stats"]["laya"]["failed"])

    def test_director_stream_filter(self):
        s = {
            "messages": [
                message("assistant", "*抱起沙发上的靠枕*“你又把遥控器藏在哪儿了？”")
            ]
        }
        f = group.ActionFilter(s)
        self.assertEqual(f.feed("*抱起沙发"), "")
        self.assertEqual(f.feed("上的靠枕*“真的？”"), "“真的？”")
        self.assertEqual(f.feed("*抱起手边的毛毯*") + f.finish(), "*抱起手边的毛毯*")
        self.assertFalse(f.pending)
        self.assertEqual(f.feed("“你又把遥控器藏在哪儿了？”"), "")

    async def test_actor_ownership(self):
        s = {
            "cast": [{"id": "a", "name": "林晚晴"}, {"id": "b", "name": "沈清秋"}],
            "scenario": "沈清秋坐在右侧，林晚晴在左边。",
            "user": "阿辰",
        }
        text = "*我把毛毯递给清秋* “清秋，你来评评理。”"
        self.assertEqual(group.target(s, {"auto": True, "text": text}), ["b"])
        self.assertIsNone(group.addressed(s, "*我看向晚晴* 【清秋，你好】"))
        self.assertIsNone(group.addressed(s, "我想问问清秋的看法"))
        s["messages"] = [
            dict(message("user", text), target_ids=["b"]),
            dict(message("assistant", "*抱住靠枕* “当然是电影好看。”"), speaker_id="b"),
        ]
        group.restore(s)

        async def crosswired(*args, **kwargs):
            yield {
                "message": {
                    "content": json.dumps(
                        {
                            "time": "",
                            "location": "",
                            "user": "抱住靠枕",
                            "c1": "沈清秋",
                            "c2": "阿辰 → 递毛毯",
                        }
                    )
                }
            }

        with patch("story.generate", crosswired):
            await group.update_scene(s, {"ctx": 8192})
        chars = s["scene_state"]["characters"]
        self.assertIn("毛毯", chars["user"])
        self.assertNotIn("靠枕", chars["user"])
        self.assertIn("右侧", chars["b"])
        self.assertIn("靠枕", chars["b"])
        self.assertIn("左边", chars["a"])
        self.assertNotIn("电影", str(chars))

    def test_local_profiles(self):
        catalog = recommendations.catalog()
        self.assertFalse(catalog["error"])
        hardware = catalog["default"]
        self.assertGreaterEqual(len(catalog["profiles"][hardware]["models"]), 10)
        p = Preset(model="qwen3:8b", temperature=0.31, recommended=True).model_dump()
        self.assertEqual(recommendations.effective(p, hardware)["ctx"], 4096)
        self.assertEqual(recommendations.effective(p, hardware)["temperature"], 0.7)
        self.assertEqual(p["temperature"], 0.31)
        p["model"] = "qwen3.5:9b"
        self.assertEqual(recommendations.effective(p, hardware)["ctx"], 8192)
        self.assertEqual(
            recommendations.effective(p, "4060ti-8-32-light")["output"], 384
        )
        p["recommended"] = False
        self.assertEqual(recommendations.effective(p, hardware), p)
        p.update(recommended=True, model="unknown-model")
        self.assertEqual(recommendations.effective(p, hardware), p)
        with patch.object(recommendations, "PATH", server.DATA / "missing"):
            self.assertTrue(recommendations.catalog()["error"])
            self.assertEqual(recommendations.effective(p, hardware), p)

    async def test_recommendations_reach_ollama(self):
        opts = recommendations.effective(
            Preset(model="qwen3:8b", recommended=True).model_dump(), "4060ti-8-32"
        )
        requests = []

        def handle(req):
            if req.url.path == "/api/show":
                return httpx.Response(200, json={"capabilities": ["thinking"]})
            requests.append(json.loads(req.content))
            return httpx.Response(
                200, text='{"message":{"content":"你好"},"done":true}\n'
            )

        orig = httpx.AsyncClient

        def mocked(**kwargs):
            return orig(transport=httpx.MockTransport(handle), **kwargs)

        with patch("story.httpx.AsyncClient", mocked):
            async for _ in server.generate(opts, build(self.s, opts)["messages"]):
                pass
        self.assertEqual(
            requests[0]["options"],
            dict(num_ctx=4096, num_predict=640, temperature=0.7, top_p=0.8, top_k=20),
        )
        self.assertFalse(requests[0]["think"])

    async def test_cloud_mock(self):
        secret = "demo-not-real-88"

        def handle(req):
            self.assertEqual(req.headers["Authorization"], "Bearer " + secret)
            data = json.loads(req.content)
            self.assertNotIn("top_k", data)
            self.assertNotIn("num_ctx", data)
            self.assertTrue(data["stream"])
            self.assertTrue(str(req.url).endswith("/chat/completions"))
            self.assertNotIn("response_format", data)
            ans = "“你好。”"
            parts = [
                {"choices": [{"delta": {"reasoning_content": "不要显示"}}]},
                {"choices": [{"delta": {"content": ans}, "finish_reason": "stop"}]},
                {
                    "choices": [],
                    "usage": {"prompt_tokens": 350, "completion_tokens": 24},
                },
            ]
            return httpx.Response(
                200,
                text="".join("data: " + json.dumps(o) + "\n\n" for o in parts)
                + "data: [DONE]\n\n",
            )

        orig = httpx.AsyncClient

        def mocked(**kwargs):
            return orig(transport=httpx.MockTransport(handle), **kwargs)

        with patch("cloud.httpx.AsyncClient", mocked):
            for name in cloud.PROVIDERS:
                p = Preset(provider=name, recommended=True).model_dump()
                opts = recommendations.effective(p, "4060ti-8-32")
                self.assertEqual(opts["model"], cloud.PROVIDERS[name]["models"][0])
                opts["_key"] = secret
                s = new_story(starter(), "测试", "我", "", 0)
                s["messages"].append(message("user", "好久不见"))
                chunks = [
                    o async for o in server.generate(opts, build(s, opts)["messages"])
                ]
                self.assertEqual(chunks[0]["message"]["content"], "“你好。”")
                self.assertEqual(chunks[1]["prompt_eval_count"], 350)
                self.assertNotIn(secret, json.dumps(chunks))

    def test_duplicates_in_summary_only(self):
        turn = [message("user", "喝咖啡"), message("assistant", "点头")]
        lines = (
            turn * 3
            + [message("user", "喝咖啡"), message("assistant", "改喝茶")]
            + turn
        )
        self.assertEqual(segment_text(lines).count("点头"), 2)
        self.assertEqual(segment_text(lines).count("改喝茶"), 1)
        self.assertEqual(len(lines), 10)

    def test_split_history(self):
        lines = [
            message(r, "字" * n)
            for r, n in [
                ("user", 400),
                ("assistant", 200),
                ("user", 100),
                ("assistant", 80),
                ("user", 150),
                ("assistant", 100),
                ("user", 20),
                ("assistant", 40),
            ]
        ]
        self.assertEqual(split_history(lines, 0, 2000, 1200), (2, 6))
        self.assertEqual(split_history(lines, 0, 700, 1200), (1, 2))
        self.assertEqual(split_history(lines, 2, 5000, 1200), (4, 6))
        with self.assertRaises(ValueError):
            split_history(lines, 0, 300, 200)
        with self.assertRaises(ValueError):
            split_history(lines, 5, 300, 800)

    async def test_compress_local_only(self):
        cfg = server.config()
        self.addCleanup(
            lambda: server.put("config", dict(cfg, rev=server.config()["rev"]))
        )
        server.put(
            "config",
            dict(
                cfg,
                presets=[
                    Preset(provider="deepseek", summary_model="local-test").model_dump()
                ],
            ),
        )
        s = self.s
        s["messages"] = [
            message("assistant", "以前的故事"),
            message("user", "货单编号 8822"),
            message("assistant", "收到第一项"),
            message("user", "改成周日去码头"),
            message("assistant", "请带蓝伞"),
            message("user", "不要压缩的原话"),
            message("assistant", "最后一轮"),
        ]
        s["checkpoints"] = [
            dict(end=1, summary="上段前情", state="上段状态", facts=[], at=1)
        ]
        r = server.put("story", s)
        path = "/api/story/" + r["id"]
        calls = []

        async def fake_summary(opts, msgs, summary=False):
            self.assertNotIn("_key", opts)
            self.assertEqual(opts["model"], "local-test")
            self.assertEqual(opts["provider"], "local")
            calls.append((summary, msgs[1]["content"]))
            obj = {
                "pending": ["携带钥匙"],
                "summary": ["首段简报", "次段简报", "合并后的前情"][len(calls) - 1],
            }
            if summary is Digest:
                obj.update(state="最终状态", facts=["带蓝伞"])
            yield {"message": {"content": json.dumps(obj)}, "done": True}

        with (
            patch("story.generate", fake_summary),
            patch("server.keys.read", side_effect=AssertionError()),
            patch("story.online", side_effect=AssertionError()),
        ):
            res = await self.c.post(
                path + "/generate", json=dict(mode="compress", rev=1)
            )
        self.assertIn('"done": true', res.text)
        self.assertEqual([kind for kind, _ in calls], [Segment, Segment, Digest])
        self.assertIn("8822", calls[0][1])
        self.assertNotIn("8822", calls[1][1])
        self.assertIn("蓝伞", calls[1][1])
        self.assertNotIn("蓝伞", calls[0][1])
        merged = calls[-1][1]
        for text in (
            "首段简报",
            "次段简报",
            "携带钥匙",
            "上段前情",
            "上段状态",
            "改成周日去码头",
        ):
            self.assertIn(text, merged)
        for text in ("8822", "不要压缩的原话", "收到第一项", "请带蓝伞"):
            self.assertNotIn(text, merged)
        result = (await self.c.get(path)).json()
        cp = result["checkpoints"][-1]
        self.assertEqual(cp["end"], 5)
        self.assertEqual(len(cp["segments"]), 2)
        self.assertEqual(cp["summary"], "合并后的前情")
        self.assertEqual(result["messages"], r["messages"])
        preview = str(result["preview"]["messages"])
        self.assertIn("不要压缩的原话", preview)
        self.assertIn("合并后的前情", preview)
        self.assertNotIn("首段简报", preview)
        self.assertNotIn("次段简报", preview)
        for i in range(1, 4):
            self.assertIn(f"{i}/3", res.text)
        edited = (
            await self.c.post(
                path + "/edit",
                json=dict(
                    rev=result["rev"],
                    action="note",
                    summary="修正",
                    state="修正",
                    facts=[],
                ),
            )
        ).json()
        self.assertEqual(edited["checkpoints"][-1]["segments"], cp["segments"])
        rolled = (
            await self.c.post(
                path + "/edit", json=dict(rev=edited["rev"], action="rollback")
            )
        ).json()
        self.assertEqual(rolled["checkpoints"], r["checkpoints"])

    async def test_provider_settings(self):
        cfg = server.config()
        self.addCleanup(
            lambda: server.put("config", dict(cfg, rev=server.config()["rev"]))
        )
        fakekey = "fake-key-test-private"
        payload = dict(
            cfg,
            presets=[Preset(provider="qwen").model_dump()],
            new_key=fakekey,
            key_provider="qwen",
            apply_model=True,
        )
        transport = httpx.ASGITransport(app=server.app, client=("192.168.0.25", 1234))
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1", headers={"x-virchat": "1"}
        ) as mobile:
            await mobile.post("/api/login", json={"pin": server.pin})
            self.assertEqual(
                (await mobile.post("/api/config", json=payload)).status_code, 403
            )
            self.assertEqual(
                (await mobile.delete("/api/provider/qwen/key")).status_code, 403
            )
        saved = await self.c.post("/api/config", json=payload)
        self.assertEqual(saved.status_code, 200)
        self.assertNotIn(fakekey, saved.text)
        self.assertEqual(server.keys.read("qwen"), fakekey)
        self.assertNotIn(fakekey.encode(), server.keys.path("qwen").read_bytes())
        for path in ("index", "model-settings"):
            self.assertNotIn(fakekey, (await self.c.get("/api/" + path)).text)
        z = zipfile.ZipFile(io.BytesIO((await self.c.get("/api/backup")).content))
        self.assertNotIn(fakekey.encode(), z.read("stories.db"))
        self.assertFalse(any("provider" in name for name in z.namelist()))
        s = server.put("story", self.s)
        path = "/api/story/" + s["id"] + "/generate"
        stale = await self.c.post(path, json=dict(mode="send", rev=1, text="本地消息"))
        self.assertEqual(stale.status_code, 409)
        orig = httpx.AsyncClient

        def mocked(**kwargs):
            return orig(
                transport=httpx.MockTransport(
                    lambda req: httpx.Response(401, text=fakekey)
                ),
                **kwargs,
            )

        with (
            patch("cloud.httpx.AsyncClient", mocked),
            patch(
                "server.models",
                side_effect=AssertionError("Ollama should not be contacted"),
            ),
        ):
            response = await self.c.post(
                path,
                json=dict(
                    mode="send",
                    provider="qwen",
                    model="qwen-plus",
                    text="在线测试",
                    rev=1,
                ),
            )
        self.assertIn("401", response.text)
        self.assertNotIn(fakekey, response.text)
        self.assertEqual(
            (await self.c.delete("/api/provider/qwen/key")).status_code, 200
        )
        self.assertFalse(server.keys.configured("qwen"))

    def test_round_trip(self):
        for png in [False, True]:
            encoded = export_card(starter(), server.DATA, png)
            parsed = read_card(encoded, server.DATA)
            self.assertEqual(parsed.book, starter().book)
            self.assertEqual(parsed.alternate_greetings, starter().alternate_greetings)
            self.assertEqual(bool(parsed.image), png)

    async def test_independent(self):
        self.s["messages"].extend(
            [
                message("user", "周日约在北门"),
                message("assistant", "嗯"),
                message("user", "来杯茶"),
            ]
        )
        with patch("story.generate", fake):
            await compress(self.s, Preset().model_dump(), True)
        self.assertEqual(self.s["checkpoints"][-1]["end"], 3)
        self.s["pinned"] = ["不要糖"]
        original = server.put("story", self.s)
        path = "/api/story/" + original["id"] + "/edit"
        branch = (
            await self.c.post(path, json={"action": "branch", "index": 1, "rev": 1})
        ).json()
        self.assertFalse(branch["checkpoints"])
        self.assertEqual(len(branch["messages"]), 2)
        self.assertTrue(server.get("story", original["id"])["checkpoints"])
        changed = (
            await self.c.post(
                path,
                json={"action": "rewrite", "index": 0, "text": "新的开场", "rev": 1},
            )
        ).json()
        self.assertFalse(changed["checkpoints"])
        self.assertEqual(changed["pinned"], ["不要糖"])
        self.assertEqual((await self.c.post(path, json={"rev": 1})).status_code, 409)
        self.assertFalse(new_story(starter(), "第二章", "林", "", 0)["pinned"])

    async def test_auto_compress(self):
        opts = Preset().model_dump()
        self.assertLess(build(self.s, opts)["used"], opts["ctx"] * 0.75)
        for _ in range(20):
            self.s["messages"].extend(
                [
                    message("user", "明天见。" * 32),
                    message("assistant", "记住了。" * 36),
                ]
            )
        self.assertGreater(build(self.s, opts)["used"], opts["ctx"] * 0.75)
        r = server.put("story", self.s)
        path = "/api/story/" + r["id"]

        async def available():
            return ["qwen3.5:9b"]

        with (
            patch("story.generate", fake),
            patch("server.generate", fake),
            patch("server.models", available),
        ):
            res = await self.c.post(
                path + "/generate", json=dict(rev=1, mode="send", text="那只猫呢")
            )
        self.assertIn('"done": true', res.text)
        result = (await self.c.get(path)).json()
        self.assertTrue(result["checkpoints"])
        self.assertTrue(all(len(cp["segments"]) == 2 for cp in result["checkpoints"]))
        self.assertEqual(len(result["messages"]), 43)
        prompt = result["last_prompt"][0]["content"]
        self.assertIn("周日上午九点", prompt)
        self.assertIn("藤椅", prompt)
        self.assertNotIn("储物柜", prompt)
        self.assertLess(result["preview"]["used"], 8192 - 1024)

    async def test_invalid_digest(self):
        self.s["messages"].extend(
            [
                message("user", "你好"),
                message("assistant", "下午好"),
                message("user", "最近一轮"),
            ]
        )
        for fail in (1, 2, 3):
            n = 0

            async def bad(*args):
                nonlocal n
                n += 1
                yield {
                    "message": {
                        "content": '{"summary":"段落摘要","pending":[]}'
                        if n < fail
                        else "没能总结"
                    },
                    "done": True,
                }

            with (
                patch("story.generate", bad),
                self.assertRaisesRegex(ValueError, f"{fail}/3"),
            ):
                await compress(self.s, Preset().model_dump(), True)
            self.assertEqual(n, fail)
            self.assertFalse(self.s["checkpoints"])

    async def test_backup(self):
        res = await self.c.get("/api/backup")
        with zipfile.ZipFile(io.BytesIO(res.content)) as z:
            dest = z.extract("stories.db", server.DATA / "restore")
        db = sqlite3.connect(dest)
        self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertGreater(
            db.execute("SELECT count(*) FROM documents").fetchone()[0], 2
        )
        db.close()

    async def test_pairing(self):
        transport = httpx.ASGITransport(app=server.app, client=("192.168.0.25", 1234))
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1", headers={"x-virchat": "1"}
        ) as mobile:
            self.assertEqual((await mobile.get("/api/index")).status_code, 401)
            self.assertEqual(
                (await mobile.post("/api/login", json={"pin": "no"})).status_code, 403
            )
            self.assertEqual(
                (await mobile.post("/api/login", json={"pin": server.pin})).status_code,
                200,
            )
            self.assertEqual((await mobile.get("/api/index")).json()["pin"], "")
            self.assertEqual((await mobile.get("/api/backup")).status_code, 403)


def tearDownModule():
    server.DB.close()
    TEMP.cleanup()
