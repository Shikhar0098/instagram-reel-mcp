"""Loopback-only production smoke test with an operator-supplied permitted speech clip."""

import asyncio
import os
import sys
import time
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

BASE = "http://127.0.0.1:17860"


async def check():
    async with httpx.AsyncClient(base_url=BASE, timeout=240, trust_env=False) as http:
        for path in ("/healthz", "/readyz"):
            assert (await http.get(path)).status_code == 200
        for path in ("/mcp", "/app/mcp", "/mcp/upload"):
            assert (await http.post(path)).status_code == 401
        print("Liveness, readiness and authentication passed", flush=True)
        http.headers["Authorization"] = "Bearer " + os.environ["REEL_AUTH_TOKEN"]
        for path in ("/mcp", "/app/mcp"):
            async with (
                streamable_http_client(BASE + path, http_client=http) as (read, write),
                ClientSession(read, write) as c,
            ):
                await c.initialize()
                tools = {t.name for t in (await c.list_tools()).tools}
                print(path, sorted(tools), flush=True)
                if path == "/app/mcp":
                    assert "analyse-reel" in tools
                    continue
                assert "analyze_video" in tools
                res = await http.post(
                    "/mcp/upload",
                    headers={"X-Filename": "clip.mp4"},
                    content=Path(sys.argv[1]).read_bytes(),
                )
                result = await c.call_tool(
                    "analyse_reel",
                    {"video_file": res.json()["video_file"], "transcribe": True},
                )
                assert (
                    not result.is_error
                    and result.structured_content["audio"]["transcript"]["speech_detected"]
                )
                print("Authenticated speech analysis passed", flush=True)
                if len(sys.argv) > 2:

                    async def call(tool, **args):
                        r = await c.call_tool(tool, args)
                        assert not r.is_error, tool
                        return r.structured_content

                    j = await call("analyze_video", url=sys.argv[2])
                    jid = j["job_id"]
                    until = time.monotonic() + 300
                    while j["status"] in ("queued", "running") and time.monotonic() < until:
                        await asyncio.sleep(3)
                        j = await call("get_analysis_status", job_id=jid)
                        print(j["status"], j["stage"], j["error"], flush=True)
                    assert j["status"] == "completed"
                    assert (await call("get_analysis_summary", job_id=jid))["items"]
                    assert (await call("analyze_video", url=sys.argv[2]))["cache"] == "result_hit"
                    print("Job, summary and replay passed", j["cache"])


if __name__ == "__main__":
    asyncio.run(check())
