"""Offline smoke benchmark. All cases are synthetic, including the names."""

import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import decision

SIMPLE = [
    "早上好！",
    "在吗？",
    "晚安，明天见。",
    "你最喜欢什么颜色？",
    "今天星期几？",
    "咖啡要不要加糖？",
    "晚饭吃什么？",
    "北京是哪个国家的首都？",
    "谢谢你。",
    "这个电影叫什么名字？",
]
COMPLEX = [
    "*我把手机递给晚晴* 帮我拿着。",
    "我觉得你们俩都在骗我。",
    "明明答应不再提这件事，你为什么又说？",
    "如果我离开，你会想我吗？",
    "*握紧她的手* 你愿意留下来吗？",
    "我把毛毯往她那边拉了拉。",
    "别生气，我不是故意的。",
    "他刚刚抢走了你的钥匙，你打算怎么办？",
    "要是我和她都喜欢你呢？",
    "你们两个别吵了！",
]
STAY = [
    "我把毛毯递给清秋。",
    "晚晴接过手机。",
    "看完这集再睡吧。",
    "咖啡馆的门开着。",
    "我还坐在原处。",
    "早上好！",
    "他盯着墙上的挂钟。",
    "要不要去厨房？",
    "明天再去公园吧。",
    "如果回家了会怎样？",
]
MOVE = [
    "半小时过去了。",
    "我们已经到家了。",
    "转眼到了第二天早上。",
    "两人从客厅走进厨房。",
    "此时已是晚上十点。",
    "大家一起到了车站。",
    "我和她离开公园，走进了书店。",
    "三年过去了。",
    "天亮了。",
    "场景切换到楼下咖啡馆。",
]
NAMES = ["林晚晴", "沈清秋"]
ASK = [
    "林晚晴和沈清秋都在。请林晚晴说说看。",
    "沈清秋和林晚晴都在。请沈清秋说说看。",
    "清秋坐在右边，晚晴在左边。坐我左边的，你觉得呢？",
    "晚晴在左边，清秋坐在右边。右边这位请回答。",
    "晚晴接过了手机，清秋看着窗外。拿着手机的人请回答。",
    "清秋拿着钥匙，晚晴抱着猫。拿着钥匙的那位，车在哪？",
    "清秋喝茶，晚晴喝咖啡。喝咖啡的人要加糖吗？",
    "晚晴穿白衣，清秋穿红衣。红衣服的姑娘你叫什么？",
    "我看向晚晴说：你呢？",
    "我转过头问清秋，你怎么想？",
    "清秋在门边，晚晴在窗边。窗边那位冷吗？",
    "晚晴在门边，清秋在窗边。窗边那位冷吗？",
    "清秋把书递给晚晴。收到书的人说句话吧。",
    "晚晴把书递给清秋。收到书的人说句话吧。",
    "不是问沈清秋，我想听林晚晴的。",
    "不是问林晚晴，我想听沈清秋的。",
    "清秋坐着，晚晴站着。站着那位需要椅子吗？",
    "林晚晴是姐姐，沈清秋是妹妹。妹妹呢？",
    "林晚晴值班，沈清秋休息。值班那位忙吗？",
    "我把话筒递到沈清秋嘴边，请发言。",
]


def main():
    start = time.perf_counter()
    model = decision.engine()
    print("load", round(time.perf_counter() - start, 2))
    for task, config, cases in [
        (
            "route",
            decision.ROUTE,
            [(x, int(i >= 10)) for i, x in enumerate(SIMPLE + COMPLEX)],
        ),
        (
            "scene",
            decision.SCENE,
            [(x, int(i >= 10)) for i, x in enumerate(STAY + MOVE)],
        ),
        ("speaker", (decision.SPEAKER, NAMES), [(x, i % 2) for i, x in enumerate(ASK)]),
    ]:
        lat = []
        hits = 0
        accepted = correct = 0
        for text, index in cases:
            start = time.perf_counter()
            result, prob = model.choose(text, *config)
            lat.append((time.perf_counter() - start) * 1000)
            ok = result == config[1][index]
            hits += int(ok)
            if task != "scene":
                names = {str(i): n for i, n in enumerate(NAMES)}
                pick = decision.decide(
                    text, names, "", task == "speaker", task == "route"
                )
                if pick.speaker or pick.quick:
                    accepted += 1
                    correct += int(
                        index == 0 if task == "route" else pick.speaker == str(index)
                    )
            print(task, "+" if ok else "-", round(prob, 3), text)
        if task != "scene":
            print(task, "accepted", accepted, "correct", correct)
        print(
            task,
            hits,
            len(cases),
            "median/p95 ms",
            round(statistics.median(lat)),
            round(sorted(lat)[18]),
        )


if __name__ == "__main__":
    main()
