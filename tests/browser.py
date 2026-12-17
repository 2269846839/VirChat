"""Run the desktop/mobile flows on an isolated temporary database."""

from pathlib import Path
import os
import sys
import tempfile
import asyncio
import uvicorn

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))


async def main(db):
    os.environ.update(VIRCHAT_LAN="0", VIRCHAT_PORT="18983", VIRCHAT_DATA=db)
    import server

    runner = uvicorn.Server(
        uvicorn.Config(server.app, host="127.0.0.1", port=18983, access_log=False)
    )
    task = asyncio.create_task(runner.serve())
    try:
        for _ in range(60):
            if runner.started:
                break
            await asyncio.sleep(0.1)
        else:
            raise RuntimeError("Test server unavailable")
        scripts = ["tests/ui.mjs"]
        if "--ollama" in sys.argv:
            scripts.append("tests/ollama.mjs")
        for script in scripts:
            proc = await asyncio.create_subprocess_exec("node", script, cwd=root)
            if await proc.wait():
                raise RuntimeError(script)
    finally:
        runner.should_exit = True
        await task
        server.DB.close()


with tempfile.TemporaryDirectory() as db:
    asyncio.run(main(db))
