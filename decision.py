"""Local Laya choice inference, isolated from Ollama and the event loop."""

import asyncio
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from importlib.util import find_spec

from install_laya import FILES, ROOT, valid

log = logging.getLogger(__name__)
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="laya")


class Engine:
    def __init__(self):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        for name, (size, digest) in FILES.items():
            if not valid(ROOT / name.split("/")[-1], size, digest):
                raise ValueError("Invalid Laya file: " + name)
        self.np = np
        self.tok = Tokenizer.from_file(str(ROOT / "tokenizer.json")).compile()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 6
        options.inter_op_num_threads = 1
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.session = ort.InferenceSession(
            str(ROOT / "model.onnx"), options, providers=["CPUExecutionProvider"]
        )

    def encode(self, text):
        return [
            i for i in self.tok.encode(text, add_special_tokens=False).ids if i != 4
        ]

    def choose(self, state, question, options):
        np = self.np
        ids = [2, *self.encode("choice question: " + question), 1]
        markers = []
        for name in options:
            markers.append(len(ids))
            ids.extend([4, *self.encode(" " + name)[:48]])
        if len(ids) > 256 or len(options) < 2:
            raise ValueError("Invalid choice budget")
        ids += [1, *self.encode(state), 1]
        if len(ids) > 1024:
            raise ValueError("State too long")
        feed = {
            "input_ids": np.array([ids], np.int64),
            "attention_mask": np.ones((1, len(ids)), np.int64),
            "marker_pos": np.array([markers], np.int64),
            "marker_mask": np.ones((1, len(markers)), bool),
            "qtype": np.array([0], np.int64),
        }
        logits = self.session.run(["logits"], feed)[0][0]
        weights = np.exp(logits - logits.max())
        scores = weights / weights.sum()
        index = int(scores.argmax())
        return options[index], float(scores[index])


@lru_cache(maxsize=1)
def engine():
    return Engine()


ROUTE = (
    "这句话属于哪一种对话？",
    ["日常闲聊、问候或简单事实问答", "需要考虑情绪、人物关系、动作互动或复杂剧情"],
)
SCENE = ("是否明确发生了地点或时间的变化？", ["没有变化", "时间或地点发生变化"])
SPEAKER = "根据最后一句话，用户希望谁来回答？"


def installed():
    return all(
        find_spec(pkg) for pkg in ("numpy", "onnxruntime", "tokenizers")
    ) and all(
        (ROOT / n.split("/")[-1]).is_file()
        and (ROOT / n.split("/")[-1]).stat().st_size == size
        for n, (size, _) in FILES.items()
    )


@dataclass(frozen=True)
class Result:
    speaker: str | None = None
    quick: bool = False
    ms: int = 0
    failed: bool = False


def confident(model, text, question, options):
    answer, p = model.choose(text, question, options)
    if not p >= 0.9:
        return None
    reverse, q = model.choose(text, question, options[::-1])
    return answer if reverse == answer and q >= 0.9 else None


def decide(text, names, scene, choose, directed):
    start = time.perf_counter()
    # Constrain fast replies to neutral short utterances. Never skip a marked action.
    short = (
        directed
        and 0 < len(text) <= 12
        and not re.search(
            r"[*【】（）。…~～]|又这样|为什么|难过|对方|分手|结婚|原谅|讨厌|生病|害怕|别|不想|喜欢|恨|爱|吻|抱|伤|哭|气|对不起|想你|走|离开|如果|答应|骗|吵|我把|你们|递|还给",
            text.rstrip("。"),
        )
    )
    speaker = None
    if (
        choose
        and len(names) == 2
        and re.search(
            r"哪位|那位|这位|的人|问|回答|说说|看看|发言|你呢|你觉得|"
            + "|".join(re.escape(n[-2:]) for n in names.values()),
            text,
        )
    ):
        answer = confident(
            engine(),
            (scene[-320:] + "\n" + text).strip(),
            SPEAKER,
            list(names.values()),
        )
        speaker = next((key for key, n in names.items() if n == answer), None)
    quick = bool(short and confident(engine(), text, *ROUTE) == ROUTE[1][0])
    return Result(speaker, quick, round(1000 * (time.perf_counter() - start)))


async def assess(s, choose):
    import group

    line = s["messages"][-1]
    text = group.public(line["text"]).strip()
    for name in sorted(group.members(s).values(), key=len, reverse=True):
        if text.startswith("@" + name):
            text = text[len(name) + 1 :].strip()
            break
    if not text or len(text) > 300:
        return Result()
    scene = group.scene_text(s) or s["scenario"]
    # Remove the room history from direct requests that already name the addressee.
    if any(n in text for n in group.members(s).values()):
        scene = ""
    try:
        if not installed():
            return Result(failed=True)
        job = asyncio.get_running_loop().run_in_executor(
            _worker,
            decide,
            text,
            group.members(s),
            scene,
            choose,
            s.get("directed", True),
        )
        return await asyncio.wait_for(
            job, timeout=6 if not engine.cache_info().currsize else 0.75
        )
    except Exception as exc:  # noqa: BLE001 - optional native runtime has its own exception types
        log.warning("Local Laya decision unavailable (%s)", type(exc).__name__)
        return Result(failed=True)
