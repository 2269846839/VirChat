"""Fixed OpenAI-compatible endpoints. Only this module handles online credentials."""

import ctypes
import json
import os
import uuid
from pathlib import Path

import httpx

PROVIDERS = {
    "deepseek": dict(
        name="DeepSeek",
        base="https://api.deepseek.com",
        models=["deepseek-flash", "deepseek-v4-pro"],
    ),
    "qwen": dict(
        name="阿里云百炼 · 北京",
        base="https://dashscope.aliyuncs.com/compatible-mode/v1",
        models=["qwen-plus", "qwen-flash", "qwen-max"],
    ),
    "glm": dict(
        name="智谱 GLM",
        base="https://open.bigmodel.cn/api/paas/v4",
        models=["glm-4.7", "glm-4.7-flash", "glm-5.4"],
    ),
    "kimi": dict(
        name="月之暗面 Kimi",
        base="https://api.moonshot.cn/v1",
        models=["kimi-k3.1-pro", "kimi-k2.5"],
    ),
    "siliconflow": dict(
        name="硅基流动",
        base="https://api.siliconflow.cn/v1",
        models=["deepseek-ai/DeepSeek-V4-Flash", "Qwen/Qwen3-8B"],
    ),
    "openai": dict(
        name="OpenAI",
        base="https://api.openai.com/v1",
        models=["gpt-4.1-mini", "gpt-4.1", "gpt-4.1-nano"],
    ),
}


class Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def protect(raw: bytes, decrypt=False):
    if os.name != "nt":
        raise ValueError("本机密钥存储需要 Windows。")
    src = ctypes.create_string_buffer(raw)
    source = Blob(len(raw), ctypes.addressof(src))
    dest = Blob()
    lib = ctypes.windll.crypt32
    function = lib.CryptUnprotectData if decrypt else lib.CryptProtectData
    if not function(
        ctypes.byref(source), None, None, None, None, 1, ctypes.byref(dest)
    ):
        raise ValueError("无法读写本机密钥，请在当前 Windows 账户下重新设置。")
    try:
        return ctypes.string_at(dest.data, dest.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dest.data))


class KeyStore:
    def __init__(self, directory: Path):
        self.directory = directory / "provider-keys"

    def path(self, provider):
        if provider not in PROVIDERS:
            raise ValueError("未知在线厂商")
        return self.directory / (provider + ".bin")

    def configured(self, provider):
        return self.path(provider).is_file()

    def read(self, provider):
        try:
            return protect(self.path(provider).read_bytes(), True).decode("ascii")
        except (OSError, UnicodeError):
            raise ValueError("请在电脑端为该厂商配置 API Key。") from None

    def save(self, provider, key):
        path = self.path(provider)
        if (
            not isinstance(key, str)
            or not (0 < len(key.strip()) <= 1024)
            or not all(33 <= ord(c) <= 126 for c in key.strip())
        ):
            raise ValueError("请只粘贴 API Key，不要添加空格、Bearer 前缀或换行。")
        raw = protect(key.strip().encode("ascii"))
        tmp = path.with_suffix("." + uuid.uuid4().hex)
        try:
            self.directory.mkdir(exist_ok=True)
            tmp.write_bytes(raw)
            tmp.replace(path)
        except OSError:
            raise ValueError("无法保存密钥，请检查数据目录写入权限。") from None
        finally:
            tmp.unlink(missing_ok=True)


def payload_for(opts, messages):
    provider = opts["provider"]
    model = opts["model"]
    body = dict(
        model=model,
        messages=messages,
        stream=True,
        max_tokens=opts["output"],
    )
    if provider != "kimi":
        body.update(temperature=opts["temperature"], top_p=opts["top_p"])
    if provider in ("deepseek", "glm") or (
        provider == "kimi" and model.startswith("kimi-k2.5")
    ):
        body["thinking"] = {"type": "disabled"}
    if provider == "qwen" and model.startswith(("qwen-plus", "qwen-flash", "qwen3")):
        body["enable_thinking"] = False
    if provider == "siliconflow" and model in PROVIDERS[provider]["models"]:
        body["enable_thinking"] = False
    if provider in ("openai", "qwen", "deepseek"):
        body["stream_options"] = {"include_usage": True}
    return body


async def online(opts, messages):
    provider = PROVIDERS[opts["provider"]]
    key = opts["_key"]
    body = payload_for(opts, messages)
    errors = {
        400: "请求参数不受支持，请检查模型 ID 与生成参数",
        401: "API Key 无效或已过期",
        402: "账户余额不足",
        403: "没有访问权限，请检查密钥地域和模型授权",
        404: "找不到此模型，请检查模型 ID",
        422: "模型不支持当前参数",
        429: "已达到请求频率或额度上限",
    }
    usage = {}
    reason = None
    done = False
    try:
        async with httpx.AsyncClient(timeout=180, trust_env=False) as client:
            async with client.stream(
                "POST",
                provider["base"] + "/chat/completions",
                headers={"Authorization": "Bearer " + key},
                json=body,
            ) as res:
                if not res.is_success:
                    raise ValueError(
                        f"{provider['name']} · HTTP {res.status_code} · "
                        + errors.get(res.status_code, "服务暂时不可用")
                    )
                async for line in res.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        done = True
                        break
                    if not data:
                        continue
                    obj = json.loads(data)
                    if obj.get("error"):
                        raise ValueError("在线模型返回错误，请检查模型权限和用量。")
                    usage = obj.get("usage") or usage
                    if not obj.get("choices"):
                        continue
                    choice = obj["choices"][0]
                    reason = choice.get("finish_reason") or reason
                    content = (choice.get("delta") or {}).get("content")
                    if content and isinstance(content, str):
                        yield {"message": {"content": content}}
    except httpx.HTTPError:
        raise ValueError(
            f"无法连接 {provider['name']} 或请求超时，请检查网络。"
        ) from None
    except (TypeError, AttributeError, KeyError, json.JSONDecodeError):
        raise ValueError("在线接口数据格式异常。") from None
    if not done and not reason:
        raise ValueError("在线回复中断，请重试。")
    if reason in ("content_filter", "error"):
        raise ValueError("厂商中止了本次回复。")
    yield dict(
        done=True,
        done_reason=reason,
        prompt_eval_count=usage.get("prompt_tokens"),
        eval_count=usage.get("completion_tokens"),
    )
