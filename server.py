import hmac
import io
import ipaddress
import json
import os
import re
import secrets
import socket
import sqlite3
import time
import uuid
import zipfile
from collections import defaultdict
from pathlib import Path

import httpx
import qrcode
from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

import decision
import group
from aicar import RULES as CARD_RULES
from aicar import create as create_card
from cards import (
    ROOT,
    Card,
    Entry,
    export_card,
    image_path,
    read_book,
    read_card,
    starter,
)
from cloud import PROVIDERS, KeyStore
from recommendations import catalog, effective
from story import (
    Preset,
    archive_cutoff,
    build,
    checkpoint,
    compression_steps,
    generate,
    invalidate,
    message,
    models,
    new_story,
    now,
)

DATA = Path(os.environ.get("VIRCHAT_DATA", ROOT / "data"))
DATA.mkdir(parents=True, exist_ok=True)
keys = KeyStore(DATA)
DB = sqlite3.connect(DATA / "stories.db", isolation_level=None)
DB.execute("PRAGMA journal_mode=WAL")
DB.execute(
    "CREATE TABLE IF NOT EXISTS documents (kind TEXT, id TEXT PRIMARY KEY, rev INTEGER, updated INTEGER, body TEXT)"
)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
busy = set()
pin = str(secrets.randbelow(100000000)).zfill(8)
token = secrets.token_urlsafe(32)
attempts = defaultdict(list)
PORT = int(os.getenv("VIRCHAT_PORT", "8080"))


def local_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 80))
            ip = sock.getsockname()[0]
            if ipaddress.ip_address(ip).is_private and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return ""


LAN = local_ip() if os.getenv("VIRCHAT_LAN", "1") == "1" else ""
URL = f"http://{LAN}:{PORT}" if LAN else ""


def get(kind, key):
    row = DB.execute(
        "SELECT body,rev FROM documents WHERE kind=? AND id=?", (kind, key)
    ).fetchone()
    if not row:
        raise HTTPException(404, "记录不存在")
    return dict(json.loads(row[0]), id=key, rev=row[1])


def put(kind, obj):
    key = obj.get("id")
    body = json.dumps(
        {k: v for k, v in obj.items() if k not in ("id", "rev")}, ensure_ascii=False
    )
    if not key:
        key = uuid.uuid4().hex
        DB.execute("INSERT INTO documents VALUES(?,?,1,?,?)", (kind, key, now(), body))
    else:
        result = DB.execute(
            "UPDATE documents SET body=?,rev=rev+1,updated=? WHERE kind=? AND id=? AND rev=?",
            (body, now(), kind, key, obj["rev"]),
        )
        if not result.rowcount:
            raise HTTPException(409, "记录已更新，请刷新再试")
    return get(kind, key)


def records(kind):
    return [
        get(kind, key)
        for (key,) in DB.execute(
            "SELECT id FROM documents WHERE kind=? ORDER BY updated DESC", (kind,)
        )
    ]


if not DB.execute("SELECT 1 FROM documents LIMIT 1").fetchone():
    card = starter()
    put("card", card.model_dump())
    put("config", dict(book=[], presets=[Preset().model_dump()], active=0))
    put("story", new_story(card, "雨夜咖啡馆", "我", "晚晴认识三年的老朋友。", 0))


def config():
    conf = records("config")[0]
    if "hardware" not in conf:
        conf["hardware"] = catalog()["default"]
    conf["presets"] = [Preset(**p).model_dump() for p in conf["presets"]]
    return conf


def local(req):
    return req.client.host in ("127.0.0.1", "::1") and req.url.hostname in (
        "localhost",
        "127.0.0.1",
    )


@app.middleware("http")
async def access(req: Request, call_next):
    path = req.url.path
    if req.url.hostname not in {"localhost", "127.0.0.1", LAN}:
        return Response(status_code=403)
    if not local(req) and not ipaddress.ip_address(req.client.host).is_private:
        return Response(status_code=403)
    if path.startswith("/api/"):
        if req.method != "GET" and req.headers.get("x-virchat") != "1":
            return Response(status_code=403)
        if (
            path != "/api/login"
            and not local(req)
            and not hmac.compare_digest(
                req.cookies.get("virchat", "").encode(), token.encode()
            )
        ):
            return JSONResponse({"detail": "请输入电脑端显示的配对码"}, status_code=401)
        if int(req.headers.get("content-length", "0")) > 20 * 1024 * 1024:
            return JSONResponse({"detail": "文件过大"}, status_code=413)
    res = await call_next(req)
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
    )
    res.headers["Cache-Control"] = (
        "no-store" if not path.startswith("/assets/") else "max-age=86400"
    )
    return res


@app.exception_handler(ValueError)
async def bad_data(req, exc):
    return JSONResponse({"detail": str(exc)[:300]}, status_code=400)


@app.post("/api/login")
async def login(req: Request, payload: dict):
    ip = req.client.host
    t = time.monotonic()
    attempts[ip] = [x for x in attempts[ip] if x > t - 60]
    if len(attempts[ip]) >= 6:
        raise HTTPException(429, "请稍后再试")
    if not hmac.compare_digest(str(payload.get("pin")).encode(), pin.encode()):
        attempts[ip].append(t)
        raise HTTPException(403, "配对码不正确")
    res = JSONResponse({"ok": True})
    res.set_cookie("virchat", token, httponly=True, samesite="strict", max_age=604800)
    return res


@app.get("/api/index")
async def index(req: Request):
    rows = DB.execute("""SELECT id,rev,updated,json_extract(body,'$.title'),coalesce(json_extract(body,'$.group_name'),json_extract(body,'$.card.name')),
     json_extract(body,'$.card.image') FROM documents WHERE kind='story' ORDER BY updated DESC""")
    stories = [
        dict(
            id=k, rev=r, updated=t, title=title, name=name, image=image, busy=k in busy
        )
        for k, r, t, title, name, image in rows
    ]
    return dict(
        group_enabled=True,
        laya_available=decision.installed(),
        stories=stories,
        cards=records("card"),
        config=config(),
        lan=URL,
        pin=pin if local(req) else "",
    )


@app.get("/api/models")
async def available():
    try:
        return await models()
    except httpx.HTTPError:
        return []


@app.get("/api/model-settings")
async def model_settings(req: Request):
    return dict(
        **catalog(),
        providers={
            k: dict(**v, configured=keys.configured(k)) for k, v in PROVIDERS.items()
        },
        local=local(req),
    )


@app.delete("/api/provider/{provider}/key")
async def delete_key(provider: str, req: Request):
    if not local(req):
        raise HTTPException(403, "请在电脑本机管理 API Key。")
    keys.path(provider).unlink(missing_ok=True)
    return True


@app.get("/api/qr")
async def qr():
    img = io.BytesIO()
    qrcode.make(URL).save(img, format="PNG")
    return Response(img.getvalue(), media_type="image/png")


@app.get("/api/image/{name}")
async def picture(name: str):
    if not re.fullmatch(r"wanqing|[a-f0-9]{32}", name):
        raise HTTPException(404)
    return FileResponse(image_path(DATA, name), media_type="image/png")


@app.post("/api/import/{kind}")
async def upload(kind: str, file: UploadFile):
    raw = await file.read(20 * 1024 * 1024)
    try:
        if kind == "book":
            return read_book(json.loads(raw))
        return read_card(raw, DATA, kind == "avatar")
    except Exception as exc:
        raise HTTPException(400, "读取失败，请检查图片或 JSON 格式。" + str(exc)[:90])


@app.get("/api/export/{key}/{fmt}")
async def export(key: str, fmt: str):
    card = Card(**get("card", key))
    png = fmt == "png"
    return Response(
        export_card(card, DATA, png),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": "attachment; filename=card."
            + ("png" if png else "json")
        },
    )


@app.post("/api/card")
async def save_card(body: dict):
    card = Card(**body)
    return put("card", dict(card.model_dump(), id=body.get("id"), rev=body.get("rev")))


@app.get("/api/card/rules")
async def card_rules():
    return {"rules": CARD_RULES}


@app.post("/api/card/ai")
async def ai_card(body: dict):
    conf = config()
    choices = conf["presets"]
    idx = int(body.get("preset", conf["active"]))
    if not 0 <= idx < len(choices):
        raise HTTPException(400, "请选择有效的模型预设")
    opts = effective(choices[idx], conf["hardware"])
    # A full card JSON needs a larger budget than a chat reply.
    opts["output"] = min(max(opts["ctx"] // 3, 1024), 4096)
    opts["temperature"] = min(opts.get("temperature", 0.7), 0.7)
    if opts["provider"] != "local":
        opts["_key"] = keys.read(opts["provider"])
    reply, draft = await create_card(opts, body.get("messages", []), body.get("card"))
    return {"reply": reply, "card": draft.model_dump()}


@app.post("/api/config")
async def save_config(body: dict, req: Request):
    previous = config()
    if previous["rev"] != body["rev"]:
        raise HTTPException(409, "预设已更新，请刷新后再试。")
    presets = [Preset(**p).model_dump() for p in body["presets"]]
    if not 0 <= body["active"] < len(presets):
        raise ValueError("请选择可用的预设")
    hardware = body.get("hardware", previous["hardware"])
    if hardware != previous["hardware"] and hardware not in catalog()["profiles"]:
        raise ValueError("未找到硬件配置，请重新打开设置")
    record = dict(
        id=previous["id"],
        rev=body["rev"],
        presets=presets,
        hardware=hardware,
        active=body["active"],
        book=[Entry(**e).model_dump() for e in body["book"]],
    )
    selected = presets[body["active"]]["provider"]
    if body.get("new_key"):
        if not local(req):
            raise HTTPException(403, "请在电脑本机管理 API Key。")
        if selected != body.get("key_provider") or selected not in PROVIDERS:
            raise ValueError("密钥与选中的厂商不匹配。")
        keys.save(selected, body["new_key"])
    if (
        selected != "local"
        and not keys.configured(selected)
        and body.get("apply_model")
    ):
        raise ValueError("请先在电脑本机设置 API Key。")
    return put("config", record)


@app.delete("/api/{kind}/{key}")
async def remove(kind: str, key: str, rev: int):
    if kind not in ("story", "card") or key in busy:
        raise HTTPException(409, "无法删除")
    if not DB.execute(
        "DELETE FROM documents WHERE kind=? AND id=? AND rev=?", (kind, key, rev)
    ).rowcount:
        raise HTTPException(409, "记录已变更")
    return True


@app.post("/api/story")
async def create(body: dict):
    if body.get("mode") == "group":
        ids = body.get("cast", [])
        if (
            not isinstance(ids, list)
            or not 2 <= len(ids) <= 4
            or not all(isinstance(k, str) for k in ids)
            or len(set(ids)) != len(ids)
        ):
            raise ValueError("请选择 2 到 4 个不同的角色。")
        cast = [dict(Card(**get("card", k)).model_dump(), id=k) for k in ids]
        names = [c["name"].strip() for c in cast]
        if len(set(names)) != len(names):
            raise ValueError("群内角色名重复，请先修改角色名以便点名。")
        conf = config()
        title = "、".join(names)
        s = new_story(
            Card(**cast[0]),
            body.get("title") or title,
            body.get("user"),
            body.get("persona", ""),
            conf["active"],
        )
        s.update(
            mode="group",
            cast=cast,
            group_name="群聊 · " + title,
            scenario=str(body.get("scenario", ""))[:2000],
            shared_book=conf["book"],
            messages=[],
        )
        group.restore(s)
        return put("story", s)
    card = Card(**get("card", body["card"]))
    conf = config()
    card.book.extend(Entry(**e) for e in conf["book"])
    return put(
        "story",
        new_story(
            card,
            body.get("title") or card.name,
            body.get("user") or "我",
            body.get("persona", ""),
            conf["active"],
            body.get("opening", 0),
        ),
    )


def options(s):
    conf = config()
    choices = conf["presets"]
    opts = effective(choices[min(s["preset"], len(choices) - 1)], conf["hardware"])
    model = opts["summary_model"] or opts["model"]
    if opts["provider"] == "local" and opts["model"] == model:
        opts["summary_ctx"] = opts["ctx"]
    else:
        profile = catalog()["profiles"].get(conf["hardware"], {})
        opts["summary_ctx"] = profile.get("models", {}).get(model, {}).get("ctx", 8192)
    return opts


@app.get("/api/story/{key}")
async def detail(key: str):
    s = get("story", key)
    opts = options(s)
    return dict(s, preview=build(s, opts), effective=opts, busy=key in busy)


def checked(key, body):
    s = get("story", key)
    if s["rev"] != body["rev"] or key in busy:
        raise HTTPException(409, "另一台设备已更改此会话或正在生成，请刷新后重试。")
    return s


@app.post("/api/story/{key}/edit")
async def edit(key: str, body: dict):
    s = checked(key, body)
    action = body["action"]
    idx = int(body.get("index", -1))
    lines = s["messages"]
    if action == "scene" and s.get("cast"):
        raw = body["scene"]
        scene = dict(
            time=str(raw["time"])[:80],
            location=str(raw["location"])[:160],
            characters={
                k: str(raw["characters"].get(k, ""))[:240]
                for k in ["user", *group.members(s)]
            },
        )
        s["scene_state"] = scene
        if lines:
            lines[-1]["scene"] = scene
        else:
            s["initial_scene"] = scene
    elif action == "laya" and s.get("cast"):
        if body["enabled"] and not decision.installed():
            raise ValueError("本机尚未安装 Laya 模型或依赖。")
        s["laya"] = bool(body["enabled"])
    elif action == "direction" and s.get("cast"):
        s["directed"] = bool(body["enabled"])
    elif action == "profile":
        s.update(
            title=body["title"] or s["title"],
            user=body["user"] or "我",
            persona=body["persona"],
        )
    elif action == "preset" and 0 <= idx < len(config()["presets"]):
        s["preset"] = idx
    elif action == "facts" and 0 <= idx < len(s["checkpoints"]):
        s["checkpoints"][idx]["facts"] = [f.strip() for f in body["facts"] if f.strip()]
    elif action == "note":
        s["pinned"] = [f.strip() for f in body.get("pinned", []) if f.strip()]
        cp = checkpoint(s)
        facts = [x.strip() for x in body["facts"] if x.strip()]
        if s["checkpoints"]:
            s["checkpoints"].pop()
        s["checkpoints"].append(
            dict(
                **{k: cp[k] for k in ("segments", "model") if k in cp},
                end=cp["end"],
                at=now(),
                summary=body["summary"],
                state=body["state"],
                facts=facts,
            )
        )
    elif action == "rollback" and s["checkpoints"]:
        s["checkpoints"].pop()
    elif 0 <= idx < len(lines):
        line = lines[idx]
        if action == "branch":
            s.pop("id")
            s["title"] = body.get("title") or s["title"] + " · 分支"
            del lines[idx + 1 :]
            invalidate(s, idx + 1)
        else:
            if action == "delete":
                lines.pop(idx)
            elif action == "rewrite" and body["text"].strip():
                line["text"] = body["text"]
                line["versions"][line["selected"]] = line["text"]
            elif action == "version":
                old_version = line["selected"]
                line["selected"] = int(body["version"]) % len(line["versions"])
                line["text"] = line["versions"][line["selected"]]
            else:
                raise ValueError("操作无效")
            if s.get("cast"):
                if action == "version" and line.get("scene"):
                    line.setdefault("version_scenes", {})[str(old_version)] = line[
                        "scene"
                    ]
                elif action == "rewrite":
                    line.pop("version_scenes", None)
                    line.pop("directions", None)
                for m in lines[idx + 1 if action != "delete" else idx :]:
                    m.pop("version_scenes", None)
                    m.pop("directions", None)
            invalidate(s, idx)
            if s.get("cast") and action == "version":
                restored = line.get("version_scenes", {}).get(str(line["selected"]))
                if restored:
                    line["scene"] = restored
                    group.restore(s)
    else:
        raise ValueError("操作无效")
    return put("story", s)


def event(**data):
    return "data: " + json.dumps(data, ensure_ascii=False) + "\n\n"


@app.post("/api/story/{key}/generate")
async def chat(key: str, body: dict):
    s = checked(key, body)
    mode = body["mode"]
    opts = options(s)
    if mode != "compress" and opts["provider"] != "local":
        if (body.get("provider"), body.get("model")) != (
            opts["provider"],
            opts["model"],
        ):
            raise HTTPException(409, "当前在线模型已更改，请刷新并确认后再发送。")
        opts["_key"] = keys.read(opts["provider"])
    lines = s["messages"]
    if mode == "send" and body.get("text", "").strip():
        if lines and lines[-1]["role"] == "user":
            raise ValueError("上一条消息尚未回复，请重试或编辑它。")
        entry = message("user", body["text"].strip())
        if s.get("cast"):
            entry["target_ids"] = group.target(s, body)
        lines.append(entry)
    elif (
        mode == "next" and s.get("cast") and lines and lines[-1]["role"] == "assistant"
    ):
        if body.get("target_id") and body["target_id"] not in group.members(s):
            raise ValueError("角色不在本群。")
    elif mode in ("retry", "continue") and lines and lines[-1]["role"] == "assistant":
        pass
    elif mode == "answer" and lines and lines[-1]["role"] == "user":
        pass
    elif mode != "compress":
        raise ValueError("请先输入消息")

    async def run():
        nonlocal s
        if key in busy or get("story", key)["rev"] != s["rev"]:
            yield event(error="会话已更新，请重试")
            return
        busy.add(key)
        try:
            if (
                mode != "compress"
                and opts["provider"] == "local"
                and opts["model"] not in await models()
            ):
                raise ValueError("请选择已安装的本地模型。")
            if mode == "send":
                s = put("story", s)
                yield event(saved=True)
            previous = s["messages"].pop() if mode == "retry" else None
            if previous:
                invalidate(s, len(s["messages"]))
            if mode == "compress":
                async for status in compression_steps(s, opts, True):
                    yield event(status=status)
                put("story", s)
                yield event(done=True)
                return
            limit = opts["ctx"] - opts["output"] - 160
            speaker = None
            direction = None
            routing = None
            if s.get("cast"):
                last = s["messages"][-1] if s["messages"] else {}
                if previous or mode == "continue":
                    speaker = (previous or last)["speaker_id"]
                elif mode == "next":
                    speaker = body.get("target_id")
                else:
                    speaker = (last.get("target_ids") or [last.get("reply_id")])[0]
                if s.get("laya") and mode in ("send", "answer"):
                    yield event(status="正在本机判断对话…")
                    routing = await decision.assess(s, not speaker)
                    if routing.failed:
                        yield event(warning="Laya 不可用，已回到原有导演流程。")
                    elif not speaker and routing.speaker:
                        speaker = routing.speaker
                        last["reply_id"] = speaker
                        s = put("story", s)
                if last and (not speaker or (not last.get("scene") and mode != "send")):
                    yield event(
                        status="正在选择发言人…" if not speaker else "正在更新现场…"
                    )
                    try:
                        if (
                            mode == "next"
                            and not speaker
                            and len(s["cast"]) == 2
                            and last.get("scene")
                        ):
                            selected = next(
                                k for k in group.members(s) if k != last["speaker_id"]
                            )
                        else:
                            selected = await group.update_scene(s, opts, not speaker)
                    except (ValueError, httpx.HTTPError):
                        selected = None
                        yield event(warning="现场提取失败，暂用上次状态和近期原文。")
                    if not speaker:
                        prior = next(
                            (
                                m["speaker_id"]
                                for m in reversed(s["messages"])
                                if m["role"] == "assistant"
                            ),
                            None,
                        )
                        if mode == "next" and selected == prior:
                            selected = None
                        speaker = selected or next(
                            k for k in group.members(s) if k != prior
                        )
                        if last["role"] == "user":
                            last["reply_id"] = speaker
                            s = put("story", s)
                yield event(speaker_id=speaker)
                if s.get("directed", True) and not (routing and routing.quick):
                    yield event(status="正在分析互动与角色反应…")
                    try:
                        direction = await group.direct(s, opts, speaker, mode)
                    except (ValueError, httpx.HTTPError):
                        yield event(warning="导演规划失败，本轮按角色档案直接回复。")
            prompt = build(s, opts, mode, speaker, direction)
            while prompt["used"] > min(limit, opts["ctx"] * 0.75):
                before = prompt["archived"]
                if archive_cutoff(s["messages"]) - before < 2:
                    break
                async for status in compression_steps(s, opts):
                    yield event(status=status)
                prompt = build(s, opts, mode, speaker, direction)
                if prompt["archived"] <= before:
                    break
            if prompt["used"] > limit:
                raise ValueError(
                    "上下文不足，请精简角色设定、摘要或长消息，或提高窗口。"
                )
            yield event(status="正在回应…")
            text = ""
            reply_opts = opts
            if speaker:
                stops = [
                    "\n" + name + sep
                    for name in [*group.members(s).values(), s["user"], "用户"]
                    for sep in ("：", ":")
                ]
                reply_opts = dict(
                    opts, group_stops=stops, output=min(opts["output"], 256)
                )
            requests = prompt["messages"]
            for attempt in range(2 if direction else 1):
                action_filter = group.ActionFilter(s) if direction else None
                async for chunk in generate(reply_opts, requests):
                    part = chunk.get("message", {}).get("content", "")
                    if action_filter:
                        part = action_filter.feed(part)
                    if part:
                        text += part
                        yield event(delta=part)
                if action_filter and action_filter.pending:
                    tail = action_filter.finish()
                    text += tail
                    yield event(delta=tail)
                if text.strip() or not direction or attempt:
                    break
                yield event(status="正在重新组织回应…")
                requests = [
                    *requests,
                    {
                        "role": "user",
                        "content": "用一句全新的简短台词直接回应最后一件事，不写动作。",
                    },
                ]
            if not text.strip():
                raise ValueError("没有生成正文，可关闭思考模式或提高回复上限。")
            if mode == "continue":
                previous = s["messages"].pop()
                invalidate(s, len(s["messages"]))
                text = previous["text"] + text
            if previous:
                if speaker and previous.get("scene"):
                    previous.setdefault("version_scenes", {})[
                        str(previous["selected"])
                    ] = previous["scene"]
                previous["versions"].append(text)
                previous.update(
                    text=text, selected=len(previous["versions"]) - 1, at=now()
                )
                s["messages"].append(previous)
            else:
                s["messages"].append(message("assistant", text))
            if speaker:
                reply = s["messages"][-1]
                reply["speaker_id"] = speaker
                if direction:
                    reply.setdefault("directions", {})[str(reply["selected"])] = (
                        direction
                    )
                reply.pop("scene", None)
                group.restore(s)
            s.update(
                last_prompt=requests,
                stats=dict(
                    laya=dict(
                        ms=routing.ms,
                        selected=bool(routing.speaker),
                        quick=routing.quick,
                        failed=routing.failed,
                    )
                    if routing
                    else None,
                    model=opts["model"],
                    provider=opts["provider"],
                    input=chunk.get("prompt_eval_count"),
                    output=chunk.get("eval_count"),
                    reason=chunk.get("done_reason"),
                ),
            )
            s = put("story", s)
            if speaker:
                yield event(status="正在记录现场…")
                try:
                    await group.update_scene(s, opts)
                except (ValueError, httpx.HTTPError):
                    yield event(
                        warning="回复已保存，现场未更新。可手动校正或等待下轮重试。"
                    )
                else:
                    put("story", s)
            yield event(done=True)
        except httpx.HTTPError:
            yield event(error="无法连接本机 Ollama 或响应超时，请检查服务后重试。")
        except (ValueError, HTTPException) as exc:
            yield event(error=str(exc))
        finally:
            busy.discard(key)

    return StreamingResponse(run(), media_type="text/event-stream")


@app.get("/api/backup")
async def backup(req: Request):
    if not local(req):
        raise HTTPException(403, "请在电脑本机备份")
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("stories.db", DB.serialize())
        for p in DATA.glob("*.png"):
            z.write(p, p.name)
    return Response(
        stream.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=VirChat.zip"},
    )


app.mount(
    "/", StaticFiles(directory=ROOT / "dist", html=True, check_dir=False), name="web"
)


if __name__ == "__main__":
    import uvicorn

    sockets = []
    for address in filter(None, ["127.0.0.1", LAN]):
        sock = socket.socket()
        sock.bind((address, PORT))
        sockets.append(sock)
    if os.getenv("VIRCHAT_OPEN") == "1":
        import threading
        import webbrowser

        threading.Timer(
            1.0, webbrowser.open, args=[f"http://127.0.0.1:{PORT}/"]
        ).start()
    print(f"VirChat   http://127.0.0.1:{PORT}   {URL}", flush=True)
    uvicorn.Server(uvicorn.Config(app, proxy_headers=False, access_log=False)).run(
        sockets=sockets
    )
