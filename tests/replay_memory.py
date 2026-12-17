"""Recompress a recorded long_chat run and ask its final questions in memory."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cards import Card
from story import build, compress, generate, message, new_story


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


async def replay(folder):
    info = load(folder / "info.json")
    case = load(ROOT / "examples" / "long-chat" / (info["chapter"] + ".json"))
    old = load(folder / "result.json")
    run = [
        json.loads(line)
        for line in (folder / "run.jsonl").read_text("utf8").splitlines()
    ]
    async with httpx.AsyncClient(trust_env=False) as client:
        response = await client.get(
            "http://127.0.0.1:8080/api/story/" + info["id"],
            headers={"x-virchat": "1"},
        )
    opts = response.raise_for_status().json()["effective"]
    if opts["provider"] != "local" or any(
        opts[k] != v for k, v in info["model"].items()
    ):
        raise ValueError("需要使用原测试的本地模型和参数")
    s = new_story(Card(**case["card"]), case["title"], case["user"], case["persona"], 0)
    # Replay the same archived boundaries, preserving the exact original text.
    for row in run:
        if row["turn"] > 24:
            break
        for cp in row["new"]:
            end = cp["end"]
            s["messages"] = old["messages"][: end + 1]
            await compress(s, opts, manual=True)
            assert s["checkpoints"][-1]["end"] == end
            print(info["name"], "归档", end, flush=True)
    s["messages"] = old["messages"][:49]
    assert s["checkpoints"][-1]["end"] == 47
    results = []
    for n, question in enumerate(case["turns"][24:30], 25):
        s["messages"].append(message("user", question))
        prompt = build(s, opts)
        limit = min(opts["ctx"] - opts["output"] - 160, opts["ctx"] * 0.75)
        while prompt["used"] > limit:
            await compress(s, opts)
            prompt = build(s, opts)
        answer = ""
        async for part in generate(opts, prompt["messages"]):
            answer += part.get("message", {}).get("content", "")
        assert answer.strip() and part.get("done_reason") != "length"
        results.append(
            {
                "turn": n,
                "question": question,
                "input": prompt["messages"][-1]["content"],
                "used": prompt["used"],
                "answer": answer,
            }
        )
        s["messages"].append(message("assistant", answer))
        print(info["name"], n, answer[:100], flush=True)
    (folder / "replay.json").write_text(
        json.dumps(
            {"checkpoints": s["checkpoints"], "turns": results},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="本机内存复测，不修改原存档")
    parser.add_argument("folders", nargs="+", type=Path)
    for folder in parser.parse_args().folders:
        asyncio.run(replay(folder))
