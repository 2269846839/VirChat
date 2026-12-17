"""AI-assisted character creation: the card-writing spec and structured generation."""

import json
from pydantic import BaseModel, Field, ValidationError

from cards import Entry
from story import generate


RULES = """你是 VirChat 的角色设定编辑。根据用户要求创建或修改一张角色卡。只输出 JSON，不要输出其他文字。

【硬性写作规则】
- 用中文。台词用中文引号“”，动作与神态用 *星号* 包围，内心独白用【方括号】。
- 只写角色自身的回应，不替用户说话、决定、行动或确定内心想法；给用户留下选择。
- 角色只知道设定中应有的信息，保持知识边界。不虚构未说明的专名、地点和共同经历。
- 不用数值面板、不写旁白解释、不重复描写。

【字段写法】
- name：角色姓名，2–12 字，除非用户指定，用中文人名。
- description：身份、年龄、外貌特征、与用户的关系，2–4 句紧凑陈述。写事实，不写指令。
- personality：性格特质、说话方式（句长、语气、口头禅）、习惯性小动作、情绪触发点，3–5 句。
- scenario：具体时间、地点、当下情境和一件正在发生的事，1–2 句，要有画面感。
- first_mes：开场白。以 *动作* 起笔，接一两句“台词”，可加【内心】；结尾留给用户反应空间，2–4 句。
- alternate_greetings：2–3 个不同切入点或情绪的开场白，格式同 first_mes。用户没有特别说明时也要给出。
- mes_example：1–2 组对话示范，用 <START_OF_CONVERSATION> 分隔，用 {{user}} 与 {{char}} 标注说话人，示范语气、格式和篇幅。
- book：世界书条目数组，每条含 name、keys、content、priority、constant、enabled。
  - content 写成断言式事实（谁/什么/在哪里/约定了什么），不要写成命令或提示词。
  - keys 是触发词数组，命中最近对话时该条才会注入；constant=true 则每轮常驻。
  - priority 数字越大越优先放入（总预算约 600 tokens，通常 3–6 条足够）。
  - 适合放：专有名词、人物关系、物品归属、约定与禁令、时间地点、反复提及的背景。
  - 寒暄、一次性动作、纯景物描写不要写进世界书。

【修改规则】
若提供了“当前角色卡草稿”，这是要修改的基础。根据用户本轮要求只改相关部分，未提及的字段保持原样；用户说“全部重写”时才整体重做。保持已有风格的一致性。

【变量】
文本中可以使用 {{char}} 代表角色名、{{user}} 代表用户名，使用时会自动替换。

【输出格式】
只输出一个 JSON 对象，形如：
{"reply":"用一两句话说明做了什么、可继续怎么调整","card":{"name":"","description":"","personality":"","scenario":"","first_mes":"","alternate_greetings":[],"mes_example":"","book":[{"name":"","keys":[],"content":"","priority":100,"constant":false,"enabled":true}]}}
card 中不要包含 id、rev、image 字段。reply 不要复述整张卡。"""


class DraftCard(BaseModel):
    name: str = Field(default="", max_length=64)
    description: str = ""
    personality: str = ""
    scenario: str = ""
    first_mes: str = ""
    alternate_greetings: list[str] = []
    mes_example: str = ""
    book: list[Entry] = []


class Generated(BaseModel):
    reply: str = ""
    card: DraftCard


ALLOWED = set(DraftCard.model_fields)


def parse(text):
    """Parse a model reply into (reply, DraftCard), tolerating code fences."""
    t = text.strip()
    if "```" in t:
        parts = t.split("```")
        t = next((p for p in parts if "{" in p and "}" in p), t)
    start, end = t.find("{"), t.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("模型没有返回角色卡 JSON，请重试或更换模型。")
    data = json.loads(t[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("模型返回的数据格式不正确。")
    reply = str(data.get("reply", ""))[:400]
    raw = data.get("card") or data
    if not isinstance(raw, dict):
        raise ValueError("模型返回的角色卡格式不正确。")
    clean = {k: v for k, v in raw.items() if k in ALLOWED}
    return reply, DraftCard(**clean)


def system(draft=None):
    text = RULES
    if isinstance(draft, dict) and draft:
        keep = {k: v for k, v in draft.items() if k in ALLOWED}
        text += "\n\n【当前角色卡草稿】\n" + json.dumps(keep, ensure_ascii=False)
    return text


async def create(opts, messages, draft=None):
    """Call the chosen model and return (reply, DraftCard). Messages are user/assistant turns."""
    history = [
        {"role": m["role"], "content": m["content"]}
        for m in messages
        if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)
    ][-30:]
    if not history:
        raise ValueError("请先描述你想要的角色。")
    prompt = [
        {"role": "system", "content": system(draft)},
        *[
            {"role": m["role"], "content": m["content"][:4000]}
            for m in history
        ],
    ]
    text = ""
    async for chunk in generate(opts, prompt, schema=Generated):
        text += chunk.get("message", {}).get("content", "")
    if not text.strip():
        raise ValueError("模型没有生成内容，请重试。")
    try:
        return parse(text)
    except (ValueError, json.JSONDecodeError, ValidationError, TypeError):
        raise ValueError("模型输出不符合角色卡格式，请重试或换一个模型。") from None
