"""Basic SillyTavern cards and lorebooks. Imported text is never executed."""

import base64
import io
import json
import uuid
from pathlib import Path

from PIL import Image, PngImagePlugin, ImageOps
from pydantic import BaseModel, Field

Image.MAX_IMAGE_PIXELS = 16_000_000
ROOT = Path(__file__).parent


class Entry(BaseModel):
    name: str = ""
    keys: list[str] = []
    content: str = ""
    priority: int = 100
    constant: bool = False
    enabled: bool = True


class Card(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: str = ""
    personality: str = ""
    scenario: str = ""
    first_mes: str = ""
    alternate_greetings: list[str] = []
    mes_example: str = ""
    image: str = Field(default="", pattern=r"^(?:wanqing|[0-9a-f]{32})?$")
    book: list[Entry] = []


def starter():
    return Card(
        name="林晚晴",
        image="wanqing",
        description="25 岁，老城区「半日闲」咖啡店的店主。喜欢雨天、胶片摄影和猫。和你认识了三年，熟悉彼此点单的习惯。",
        personality="温和慢热，擅长观察，喜欢用玩笑掩饰心事。紧张时会反复整理手边的小物件。说话简短自然。",
        scenario="雨夜，老城区。打烊后的咖啡店里只剩下吧台上方一盏灯。",
        first_mes="*雨点沿着玻璃窗慢慢滑落。门口的风铃响了，晚晴从吧台后抬起头，手里还捧着一杯冒着热气的咖啡。*\n\n“你怎么现在才来？”\n\n*她看了一眼墙上的钟，把杯子往你面前推了推，声音里藏着一点笑意。*\n\n“再晚五分钟，我可就真的打烊了。”",
        alternate_greetings=[
            "*一只橘猫趴在咖啡店门口，晚晴在窗边朝你挥了挥手。*\n\n“快进来，外面下雨了。”"
        ],
        book=[
            Entry(
                name="橘子",
                keys=["橘子", "猫"],
                content="橘子是晚晴收养的橘猫，常睡在窗边的藤椅上。",
            ),
            Entry(
                name="初遇",
                keys=["初遇", "第一次见面", "蓝伞"],
                content="三年前下暴雨，你把一把深蓝色的伞借给了晚晴。她一直把伞放在储物柜里。",
            ),
        ],
    )


def read_book(data):
    entries = data.get("entries", data)
    if isinstance(entries, dict):
        entries = list(entries.values())
    if not isinstance(entries, list):
        raise ValueError("世界书格式不正确")
    result = []
    for e in entries:
        keys = e.get("keys", e.get("key", []))
        result.append(
            Entry(
                name=e.get("name") or e.get("comment") or "",
                keys=keys if isinstance(keys, list) else keys.split(","),
                content=e["content"],
                constant=e.get("constant", False),
                enabled=e.get("enabled", not e.get("disable", False)),
                priority=e.get(
                    "priority", e.get("order", e.get("insertion_order", 100))
                ),
            )
        )
    return result


def read_card(body, directory, avatar=False):
    image = ""
    if avatar or body.startswith(b"\x89PNG"):
        with Image.open(io.BytesIO(body), formats=["JPEG", "PNG", "WEBP"]) as src:
            if not avatar:
                encoded = src.info.get("chara") or src.info.get("ccv3")
                if not encoded:
                    raise ValueError("没有找到角色卡信息，纯图片请在角色编辑中上传")
                body = base64.b64decode(encoded)
            clean = ImageOps.exif_transpose(src).convert("RGBA")
            clean.thumbnail((1536, 2048))
            image = uuid.uuid4().hex
            clean.save(directory / f"{image}.png")
            if avatar:
                return {"image": image}
    data = json.loads(body)
    data = data.get("data", data)
    return Card(
        **{
            k: data[k]
            for k in Card.model_fields
            if k in data and k not in ("book", "image")
        },
        image=image,
        book=read_book(data.get("character_book") or {"entries": []}),
    )


def image_path(directory, name):
    if name == "wanqing":
        return ROOT / "assets" / "wanqing.png"
    return directory / f"{name}.png"


def export_card(card, directory, png):
    data = card.model_dump(exclude={"image", "book"})
    entries = [
        dict(e.model_dump(), id=i, insertion_order=e.priority, extensions={})
        for i, e in enumerate(card.book)
    ]
    data.update(
        character_book={"entries": entries},
        creator_notes="",
        system_prompt="",
        post_history_instructions="",
        tags=[],
        creator="VirChat",
        character_version="1",
        extensions={},
    )
    raw = json.dumps(
        dict(spec="chara_card_v2", spec_version="2.0", data=data), ensure_ascii=False
    ).encode()
    if not png:
        return raw
    info = PngImagePlugin.PngInfo()
    info.add_text("chara", base64.b64encode(raw).decode())
    out = io.BytesIO()
    with (
        Image.open(image_path(directory, card.image))
        if card.image
        else Image.new("RGB", (400, 600), "#252536") as source
    ):
        source.save(out, "PNG", pnginfo=info)
    return out.getvalue()
