"""Retrieve short, attributable excerpts from one story's archived dialogue."""

import re
from typing import NamedTuple


class Quote(NamedTuple):
    index: int
    role: str
    text: str


def terms(text):
    words = re.findall(r"[\u3400-\u9fff]+|[a-zA-Z0-9]+", text.lower())
    return {w[i : i + 2] for w in words for i in range(len(w) - 1)}


# Pair common questions with the corresponding forms in earlier statements.
TOPICS = [
    (
        r"哪天|哪一天|星期几|几点|时辰|何时|什么时候|碰头|约在哪|最终安排",
        r"约在|定在|改约|周[一二三四五六日天]|星期|[点时]半|[子丑寅卯辰巳午未申酉戌亥]时|[0-9一二三四五六七八九十两]点",
    ),
    (
        r"分工|谁负责|谁拿|谁带|带哪|带什么|带啥|谁来做|各自负责",
        r"[你我他她](?:来|负责|记得|要)?(?:携?带|拿|负责|保管|准备|去取)|分工(?:不变|照旧)",
    ),
    (
        r"放哪|放在|藏|收在|收哪|装在|装进|容器|搁在|存放|放到|放的|收的",
        r"放[进在到]|装[进在入]|收[进在好]|藏[进在到]|搁[在到回]|塞[进在入]|保管|底下",
    ),
    (
        r"欠|还多少|还给|账(?!簿)|债|借了|利息",
        r"欠|借给|借了|借走|还[你我他她]|还清|利息|债|结清",
    ),
    (
        r"名字|取名|叫什么|署名|笔名|称呼|代号|外号",
        r"称为|取名|名叫|叫[它他她我做]|名字|署名|笔名|代号|外号|暂名",
    ),
    (
        r"答应|承诺|怎么处理|怎么交代|规矩|允许|同意|禁止|要求",
        r"答应|承诺|交代|约法|规矩|同意|禁止|不许|不能|不准|不得|一律|允许|绝不|先不",
    ),
]
TOPICS = [(re.compile(a), re.compile(b)) for a, b in TOPICS]
UPDATE = re.compile(
    r"改[在成为到]|改约|更正|重新定|取消|作废|不再|已还|还清|撤销|换成|改口|推迟"
)
ASK = re.compile(
    r"[?？]|记得|来着|告诉我|提醒我|回忆|复述|忘了|哪[里个天儿]|几[点时]|多少|怎么说|谁[的带拿欠]|什么|核对"
)
FACT_QUERY = re.compile(
    r"记得|之前|当初|原[来先]|最初|来着|先前|说好|约好|最终|最后定|谁|哪|几点|多少|忘了|分工|带什么|复述|核对"
)
CREATIVE = re.compile(
    r"续写|展开|详细|长篇|想象|假[如设]|如果|要是|编[个一]|写[一首段个]|多说|多讲|独白|讲讲|聊聊|为什么|觉得|故事"
)
NOISE = terms(
    "之前 记得 说过 还记得 当初 最后 现在 到底 以前 时候 什么 咱们 我们 这个 那个 怎么 你说 你我 一下 你还 了吗 是不 是我 最初 哪个 有没有 哪儿 还是 你会 咱俩 一样 了一 原来的 一个 先前 到了"
)
ASSIGNMENT = re.compile(r"[你我](?:来|负责|记得|要)?(?:携?带|拿|负责|保管|准备|去取)")
DEBT = re.compile(r"欠|还多少|还给|债|借了|利息")
RESTRICTION = re.compile(r"同意|允许|禁止|不得|不许|一律|不准|许可")


def excerpts(text):
    """Keep whole short sentences with nearby context, including action beats."""
    text = re.sub(r"【[^】]*(?:】|$)", "\n", text)
    group = ""
    for sentence in re.findall(r"[^。！？!?\n]+[。！？!?]?", text):
        sentence = sentence.strip()
        if len(group) + len(sentence) > 120 or sentence.endswith(("?", "？")):
            if group:
                yield group
            group = ""
        if len(sentence) <= 120 and not sentence.endswith(("?", "？")):
            group += sentence
    if group:
        yield group


def evidence(lines, question):
    """Return at most three related quotes, in story order. No cross-story cache."""
    if not ASK.search(question):
        return []
    focus = question[: max(question.rfind("？"), question.rfind("?")) + 1] or question
    wanted = [pattern for cue, pattern in TOPICS if cue.search(focus)]
    keys = terms(focus) - NOISE
    ranked = []
    for i, line in enumerate(lines):
        user = line["role"] == "user"
        # Only recall spoken dialogue for the character, never private narration.
        texts = (
            [line["text"]]
            if user
            else re.findall(
                r"“([^”]{1,120})”", re.sub(r"【[^】]*(?:】|$)", "", line["text"])
            )
        )
        for text in texts:
            for quote in excerpts(text):
                shared = len(keys & terms(quote))
                hits = sum(min(2, len(pattern.findall(quote))) for pattern in wanted)
                if not shared and (not hits or not FACT_QUERY.search(focus)):
                    continue
                changed = bool(UPDATE.search(quote))
                score = shared * 3 + hits * 5 + 6 * changed + 4 * user
                if TOPICS[0][1] in wanted and changed and TOPICS[0][1].search(quote):
                    score += 13
                if score >= 6 and (wanted or shared >= 2 or FACT_QUERY.search(focus)):
                    ranked.append((score, i, quote))
    ranked.sort(reverse=True)
    chosen = {}
    for score, i, quote in ranked:
        if len(chosen) == 3 or score < ranked[0][0] * 0.7:
            break
        if quote not in chosen:
            chosen[quote] = i
    return [
        Quote(i, lines[i]["role"], quote)
        for quote, i in sorted(chosen.items(), key=lambda pair: pair[1])
    ]


def direct_statement(quote):
    return not re.search(
        r"假如|如果|要是|原本|原来|“|「|说[，：]|还清|不欠|不用|不再|取消|作废|已经|还了|也许|可能|不必|没欠|结清|免了|一笔勾销",
        quote,
    )


def repayment(quote):
    debt = re.search(
        r"([我你])(?:记得还|要还|得还|欠)([我你])([一二两三四五六七八九十百\d]+[^，。！；\n]{1,10})",
        quote,
    )
    if debt and debt[1] != debt[2] and direct_statement(quote):
        return debt


def reference(role, quote, user, character):
    speaker = user if role == "user" else character
    label = f"{speaker}说" if speaker != "我" else "用户说"
    # Disambiguate first/second person only for direct assignments, never rewrite the source.
    if role == "user" and direct_statement(quote):
        owners = {"我": user if user != "我" else "用户", "你": character}
        # Only label unambiguous, positive statements outside reported speech.
        tasks = re.findall(
            r"(?:^|[。，、！\s])([你我])((?:负责)?(?:带|拿|携带|保管|准备)[^，。！；？\n]{1,18})(?=[，。！；\n]|$)",
            quote,
        )
        if tasks:
            label += "（" + "，".join(owners[p] + job for p, job in tasks) + "）"
        elif debt := repayment(quote):
            label += f"（{owners[debt[1]]}应还{owners[debt[2]]}{debt[3]}）"
    return f"{label}「{quote}」"


SETTLED = re.compile(
    r"还清|结清|还了|两清|已还|已付|付清|结了|免了|一笔勾销|不欠|不必还|不用.{0,2}还|归还|抵消|还给|还完"
)


def answer_hint(question, refs, story):
    if not FACT_QUERY.search(question) or CREATIVE.search(question):
        return ""
    # Quoted pronouns refer to the original speaker. Suggest the reverse perspective
    # only for a single explicit amount with no later evidence of a change.
    if DEBT.search(question) and len(refs) == 1 and refs[0].role == "user":
        debt = repayment(refs[0].text)
        if (
            debt
            and not story.get("pinned")
            and not any(
                SETTLED.search(line["text"])
                or (
                    line["role"] == "user"
                    and (UPDATE.search(line["text"]) or repayment(line["text"]))
                )
                for line in story["messages"][refs[0].index + 1 :]
            )
        ):
            direction = "我欠你" if debt[1] == "你" else "你欠我"
            return f"仅输出角色的一句直接台词，若无后续更正，请用“是{direction}{debt[3]}”开头，接着说出物品名称。"
    focus = ""
    if any(RESTRICTION.search(q.text) for q in refs) and re.search(
        r"交代|商量|处理|同意|允许|可以|能否|规矩|限制|答应|怎么办|约定", question
    ):
        focus = "明确说出原先约定的限制和生效条件，只回答所问的事。"
    return f"仅输出角色的一句直接台词，{focus}逐项说清事实和人物归属，准确保留原名、具体物品、数量、约定和限制。不要补充未知内容、动作、分析或反问。"


def merge_clues(lines):
    """Supplement the two summaries with short user commitments at risk of omission."""
    for line in reversed(lines):
        if line["role"] != "user":
            continue
        for quote in reversed(list(excerpts(line["text"]))):
            if ASSIGNMENT.search(quote) or re.search(
                r"答应|约好|承诺|欠|还我|还你|不得|不能|不许|同意|藏在|装进|放在|暗号|暗语|署名|作废|取消",
                quote,
            ):
                yield quote
