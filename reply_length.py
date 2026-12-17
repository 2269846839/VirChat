"""Lightweight scene selection for the current chat turn only."""

import re

RULES = {
    "静默": "只写一个简短的无声动作，约20字。不要台词、心声或解释。",
    "指定字数": "只给出所问的那几个字，按要求数准字数，不加引号、动作或解释。",
    "自定": "遵循对方指定的篇幅和形式，答完即停。",
    "长文": "按对方要求充分展开，写到一个完整的落点。保留具体细节，避免反复解释。",
    "一句话": "只给出对方要的那一句，保持角色口吻，不加铺垫、动作和解释。",
    "简答": "只用一句台词回答所问，约10～40字。以答全为先，分清双方，保留最新有效的约定。答完即停。",
    "情感": "一两句真切的台词，最多一个短动作或一句心声，约60～120字。让情绪留在话里，别另加解释。",
    "剧情": "直接写对方要听的一小段，约80～150字。只推进一件事，写完即停，不解释构思或另起话题。",
    "日常": "像当面聊天，一两句台词，最多配一个短动作或一句心声，约40～90字。简单回应可以更短，答完即停。",
}

NUM = r"[0-9零〇一二两三四五六七八九十百千万]{1,8}"
EXACT = re.compile(
    r"(?:只(?:要|取|答|回|说|写|用|给)|哪|题|限)\s*[1-9一二两三四五六七八九十]\s*个?字(?!以[上下内]|左右)"
)
LENGTH = re.compile(
    rf"{NUM}\s*个?字|{NUM}\s*(?:句|行诗|段落)|字数|只(?:写|要|用)(?:动作|台词|心声|内心|旁白|独白)|只(?:回答|回复|说)[“「]"
)
SILENT = re.compile(
    r"(?:别|不要|不用|不必|不准|不许)(?:急着|再|先)?(?:说话|开口|出声)|保持(?:安静|沉默)|只用动作"
)
LONG = re.compile(
    r"详细(?:地)?(?:讲|说|写|叙述|描述|描写|展开|一?点|一?些)|展开(?:讲|说|写)|长篇|长一点|写长些|多讲点|多写点|写一封|细说|讲详细|写得长|尽量长"
)
BRIEF = re.compile(
    r"只(?:要|用|说|写|答|留|回|给|取)(?:我)?一句|(?:留|添|给我|来|用|写|想)一句|一句话(?:说|回答|概括)"
)
PLOT = re.compile(
    r"开场白|收个?尾|(?:讲|写|念|听|说|来|读|编|演)一小?段|见闻|讲个故事|讲故事|(?<!不得)(?<!不要)续写|推进剧情|接着(?:写|讲)|接下来发生|后来呢|然后呢"
)
FEELING = re.compile(
    r"想念|想你|想家|心疼|心情|想问他|感受|什么感觉|难过|不安|害怕|紧张|喜欢你|爱你|抱抱|抱紧|伤心|失落|孤独|心事|委屈|担心|想哭|想我吗"
)
DIRECT = re.compile(
    r"复述|分工|最终安排|核对|几点|哪一?天|星期几|什么时候|谁带|带什么|带哪|放在哪|收在哪|暗语|叫什么|多少|想喝什么|想吃什么|是吗|对吗|简短|简洁|直接回答|短一点|别太长"
)

# These turns can still need evidence, but must not get a conflicting one-line
# memory instruction (e.g. an explicit request for a long retelling).
OVERRIDES = {"静默", "指定字数", "自定", "长文", "一句话", "剧情"}


def scene_for(text, mode):
    if mode == "continue" or (mode == "retry" and not text):
        return "剧情"
    if not text:
        return ""
    # Do not treat the user's own actions or thoughts as directions to the character.
    spoken = re.sub(r"\*[^*]*\*|【[^】]*】", "", text).strip()
    if EXACT.search(spoken):
        return "指定字数"
    if BRIEF.search(spoken):
        return "一句话"
    if LENGTH.search(spoken):
        return "自定"
    if SILENT.search(spoken):
        return "静默"
    if LONG.search(spoken):
        return "长文"
    if PLOT.search(spoken):
        return "剧情"
    if DIRECT.search(spoken):
        return "简答"
    if FEELING.search(text):
        return "情感"
    return "日常"


def instruction(scene, character, user):
    if not scene:
        return ""
    who = (
        f"你扮演{character}，对方是{user}。" if user != "我" else f"你扮演{character}。"
    )
    return f"\n\n（本轮写作要求：{who}{RULES[scene]}遵循对方明确要求，不复述提问、不例行反问、不杜撰往事。）"
