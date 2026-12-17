"""Read editable hardware profiles; recommendations never overwrite manual settings."""

from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

PATH = Path(__file__).parent / "config" / "local-models.json"


class Parameters(BaseModel):
    ctx: int = Field(8192, ge=4096, le=32768)
    output: int = Field(1024, ge=64, le=4096)
    temperature: float = Field(0.8, ge=0, le=2)
    top_p: float = Field(0.9, ge=0.01, le=1)
    top_k: int = Field(40, ge=1, le=200)
    think: bool = False


class Sample(BaseModel):
    ctx: int
    gpu_percent: int
    tokens_per_second: float
    reply_tokens: int


class Recommended(Parameters):
    note: str = ""
    sample: Sample | None = None


class Hardware(BaseModel):
    name: str = Field(min_length=1)
    gpu: str = Field(min_length=1)
    vram_gb: int = Field(gt=0)
    ram_gb: int = Field(gt=0)
    models: dict[str, Recommended]


class Catalog(BaseModel):
    default: str
    profiles: dict[str, Hardware]


def catalog():
    try:
        data = Catalog.model_validate_json(PATH.read_text(encoding="utf-8-sig"))
        if data.default not in data.profiles:
            raise ValueError("default 必须对应已有的硬件配置")
        for hw in data.profiles.values():
            for model, rec in hw.models.items():
                if (
                    not set(Parameters.model_fields).issubset(rec.model_fields_set)
                    or rec.output > rec.ctx // 3
                ):
                    raise ValueError(f"{model} 缺少参数或回复上限过大")
        return dict(**data.model_dump(), error="")
    except ValidationError as exc:
        msg = "请检查字段 " + ".".join(map(str, exc.errors()[0]["loc"]))
    except (ValueError, OSError) as exc:
        msg = str(exc)[:120]
    return dict(
        default="",
        profiles={},
        error="无法读取 config/local-models.json，暂用手动参数。" + msg,
    )


def effective(preset, hardware):
    opts = preset.copy()
    if opts["provider"] != "local":
        opts["summary_model"] = opts.get("summary_model") or opts["model"]
        opts["model"] = opts["cloud_model"]
    elif opts["recommended"]:
        profile = catalog()["profiles"].get(hardware)
        match = profile and profile["models"].get(opts["model"])
        if match:
            opts.update({k: match[k] for k in Parameters.model_fields})
    return opts
