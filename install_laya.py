"""Download the optional Laya CPU runtime data. No remote Python code."""

import hashlib
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent / "models" / "laya"
BASE = "https://huggingface.co/onnx-community/laya-multilingual-ONNX/resolve/46b77bbf5642fec5f14e540570228a8cbe8ab81f/"
FILES = {
    "onnx/model.onnx": (
        3553251,
        "22461d988f675dd6c2b89ff8feb9ed7ffcf7e37854e5ed512f8b275178cf2f9f",
    ),
    "onnx/model.onnx_data": (
        1287635968,
        "f01238e183ace77661282e4eb2dd9b872c7044cb9678f904cf409e6cc1146d09",
    ),
    "tokenizer.json": (
        34363188,
        "609d8f4c067cd3950f88594c5a802616cea245823836ef5848ee4fc40aab5b6f",
    ),
}


def valid(path, size, digest):
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == digest


def install():
    ROOT.mkdir(parents=True, exist_ok=True)
    with httpx.Client(follow_redirects=True, timeout=120) as client:
        for name, (size, digest) in FILES.items():
            dest = ROOT / Path(name).name
            if valid(dest, size, digest):
                continue
            partial = dest.with_suffix(dest.suffix + ".part")
            start = partial.stat().st_size if partial.exists() else 0
            if start >= size:
                start = 0
            while start < size:
                end = min(start + 8388608, size) - 1
                for attempt in range(4):
                    try:
                        response = client.get(
                            BASE + name, headers={"Range": f"bytes={start}-{end}"}
                        )
                        response.raise_for_status()
                        if (
                            response.headers.get("content-range")
                            != f"bytes {start}-{end}/{size}"
                            or len(response.content) != end - start + 1
                        ):
                            raise ValueError("Unexpected download range")
                        break
                    except (httpx.HTTPError, ValueError):
                        if attempt == 3:
                            raise
                        time.sleep(2**attempt)
                with partial.open("ab" if start else "wb") as out:
                    out.write(response.content)
                start = end + 1
                print(f"{name} {start / size:.1%}", flush=True)
            if not valid(partial, size, digest):
                raise ValueError("Checksum mismatch: " + name)
            partial.replace(dest)
    print("Laya files verified.")


if __name__ == "__main__":
    install()
