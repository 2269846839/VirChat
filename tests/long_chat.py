"""Create a new long-chat test story on local VirChat. Only local Ollama presets are allowed."""

import argparse
import json
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "examples" / "long-chat"


def play(chapter):
    case = json.loads((SAMPLES / f"{chapter}.json").read_text(encoding="utf8"))
    with httpx.Client(
        base_url="http://127.0.0.1:8080/api/",
        headers={"x-virchat": "1"},
        trust_env=False,
        timeout=300,
    ) as client:

        def get(path):
            return client.get(path).raise_for_status().json()

        def post(path, data):
            return client.post(path, json=data).raise_for_status().json()

        idx = get("index")
        conf = idx["config"]
        if conf["presets"][conf["active"]]["provider"] != "local":
            raise RuntimeError("请先选择本地预设")
        name = case["card"]["name"]
        matches = [c for c in idx["cards"] if c["name"] == name]
        if len(matches) > 1 or (
            matches and matches[0]["description"] != case["card"]["description"]
        ):
            raise RuntimeError("角色名冲突")
        if not matches:
            card = case["card"].copy()
            image = SAMPLES / (chapter + ".png")
            if image.exists():
                with image.open("rb") as f:
                    card["image"] = (
                        client.post(
                            "import/avatar",
                            files={"file": (image.name, f, "image/png")},
                        )
                        .raise_for_status()
                        .json()["image"]
                    )
            matches = [post("card", card)]
        item = post(
            "story",
            {
                "title": case["title"],
                "user": case["user"],
                "persona": case["persona"],
                "card": matches[0]["id"],
            },
        )
        path = "story/" + item["id"]
        folder = ROOT / "tmp" / "long-chat" / item["id"]
        folder.mkdir(parents=True)
        print(name, path, flush=True)
        s = get(path)
        opts = s["effective"]
        meta = {
            k: opts[k]
            for k in (
                "provider",
                "model",
                "ctx",
                "summary_model",
                "summary_ctx",
                "output",
                "temperature",
            )
        }
        baseline = len(s["messages"])

        def call(mode, number, prompt=""):
            nonlocal s
            before = s["preview"]["used"]
            if s["effective"]["provider"] != "local" or any(
                s["effective"][k] != v for k, v in meta.items()
            ):
                raise RuntimeError("模型配置已变化，停止测试")
            payload = {
                "mode": mode,
                "rev": s["rev"],
                "text": prompt,
                "provider": "local",
                "model": meta["model"],
            }
            started = time.monotonic()
            stages = []
            first = None
            done = False
            with client.stream("POST", path + "/generate", json=payload) as r:
                r.raise_for_status()
                for ln in r.iter_lines():
                    if not ln.startswith("data:"):
                        continue
                    ev = json.loads(ln[5:])
                    if "error" in ev:
                        raise RuntimeError(ev["error"])
                    if ev.get("status"):
                        stages.append(ev["status"])
                    if ev.get("delta") and first is None:
                        first = round(time.monotonic() - started, 2)
                    if ev.get("done"):
                        done = True
            if not done:
                raise RuntimeError("incomplete response")
            elapsed = round(time.monotonic() - started, 2)
            old = len(s["checkpoints"])
            s = get(path)
            assert len(s["messages"]) == baseline + 2 * number
            answer = s["messages"][-1]["text"] if mode == "send" else ""
            result = {
                "turn": number,
                "mode": mode,
                "question": prompt,
                "answer": answer,
                "seconds": elapsed,
                "first": first,
                "before": before,
                "after": s["preview"]["used"],
                "stats": s["stats"],
                "stages": stages,
                "new": s["checkpoints"][old:],
                "archived": s["preview"]["archived"],
            }
            with (folder / "run.jsonl").open("a", encoding="utf8") as f:
                print(json.dumps(result, ensure_ascii=False), file=f)
            print(
                number,
                mode,
                elapsed,
                result["after"],
                result["archived"],
                answer[:36].replace("\n", " "),
                flush=True,
            )

        (folder / "info.json").write_text(
            json.dumps(
                {"model": meta, "chapter": chapter, "id": item["id"], "name": name},
                ensure_ascii=False,
            ),
            encoding="utf8",
        )
        for i, prompt in enumerate(case["turns"], 1):
            call("send", i, prompt)
            if i in case["compress_at"] and i * 2 - s["preview"]["archived"] >= 4:
                call("compress", i)
        (folder / "result.json").write_text(
            json.dumps(
                {k: s[k] for k in ("title", "messages", "checkpoints")},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf8",
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="新建角色和测试会话，运行本地长聊")
    p.add_argument("chapter", choices=["radio", "books", "sea"])
    play(p.parse_args().chapter)
