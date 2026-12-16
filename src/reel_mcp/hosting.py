"""Single-instance controls for the private Space."""
import asyncio
import os
import time
import sys
from collections import deque
from contextlib import suppress
from pathlib import Path

import httpx
from starlette.responses import JSONResponse, Response

from .providers.base import purge_older_than


def validate(settings):
    hosted = settings.hosted or settings.with_ui or settings.host not in {"127.0.0.1", "::1", "localhost"}
    if hosted:
        if not settings.auth_token or len(settings.auth_token.strip()) < 32 or not settings.auth_token.isascii() or any(
                not 33 <= ord(c) <= 126 for c in settings.auth_token):
            raise ValueError("Set REEL_AUTH_TOKEN to a random ASCII secret of at least 32 characters")
        if "*" in settings.allowed_hosts:
            raise ValueError("Hosted mode requires explicit allowed hosts")
    if min(settings.deadline_s, settings.requests_per_minute, settings.max_concurrent_jobs,
           settings.upload_ttl_s, settings.cache_ttl_s) <= 0:
        raise ValueError("Limits and retention periods must be positive")


async def proxy_view(request):
    # Only forward protocol headers to a fixed loopback target. Never forward cookies or credentials.
    headers = {k: v for k, v in request.headers.items()
               if k in {"accept", "content-type", "mcp-protocol-version", "mcp-session-id"}}
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 1024 * 1024:
            return JSONResponse({"error": "request_too_large"}, status_code=413)
        body.extend(chunk)
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=245) as client:
            res = await client.post("http://127.0.0.1:3092/mcp", headers=headers,
                                    content=bytes(body))
    except httpx.HTTPError:
        return JSONResponse({"error": "view_unavailable"}, status_code=503)
    return Response(res.content, res.status_code, headers={
        k: v for k, v in res.headers.items() if k in {"content-type", "mcp-session-id"}})


class Hosting:
    def __init__(self, app, settings, queue=None):
        self.queue = queue
        self.app = app
        self.settings = settings
        self.requests = deque()
        self.model = "pending" if settings.with_ui else "lazy"
        self.node = None

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.lifespan(scope, receive, send)
        if scope["type"] == "http" and scope["path"] == "/readyz" and scope["method"] == "GET":
            ui_ok = not self.settings.with_ui or (self.node is not None and self.node.returncode is None)
            ok = ui_ok and self.model in ("ready", "lazy")
            return await JSONResponse({"model": self.model, "ui_ok": ui_ok}, status_code=200 if ok else 503)(
                scope, receive, send)
        if scope["type"] == "http" and scope["path"] != "/healthz":
            now = time.monotonic()
            while self.requests and self.requests[0] <= now - 60:
                self.requests.popleft()
            if len(self.requests) >= self.settings.requests_per_minute:
                return await JSONResponse({"error": "rate_limited"}, status_code=429,
                                          headers={"Retry-After": "60"})(scope, receive, send)
            self.requests.append(now)
        await self.app(scope, receive, send)

    async def sweep(self):
        s = self.settings
        # Sweep scratch left by an interrupted container, including jobs with no client.
        while True:
            await asyncio.to_thread(purge_older_than, s.data_dir / "jobs", s.deadline_s + 60)
            await asyncio.to_thread(purge_older_than, s.inbox_dir, s.upload_ttl_s)
            await asyncio.to_thread(purge_older_than, s.cache_dir, s.cache_ttl_s)
            if self.queue:
                self.queue.expire()
            await asyncio.sleep(min(60, s.cache_ttl_s, s.upload_ttl_s))

    async def warm(self):
        proc = None
        self.model = "loading"
        try:
            # Check disk first, even if Hub metadata requests would stall.
            env = {k:v for k,v in os.environ.items() if not k.startswith("REEL_OAUTH")
                   and k not in ("REEL_AUTH_TOKEN", "REEL_META_ACCESS_TOKEN")}
            deadline = time.monotonic() + 300
            for offline in (True, False):
                if not offline and env.get("HF_HUB_OFFLINE") == "1":
                    break
                proc = await asyncio.create_subprocess_exec(
                    sys.executable, "-m", "reel_mcp", "warmup",
                    env=dict(env, HF_HUB_OFFLINE="1") if offline else env,
                    stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
                if await asyncio.wait_for(proc.wait(), deadline - time.monotonic()) == 0:
                    self.model = "ready"
                    os.environ["HF_HUB_OFFLINE"] = "1"
                    return
            self.model = "failed"
        except (OSError, asyncio.TimeoutError):
            self.model = "failed"
        finally:
            if proc and proc.returncode is None:
                with suppress(ProcessLookupError):
                    proc.kill()
                await proc.wait()

    async def lifespan(self, scope, receive, send):
        s = self.settings
        task = asyncio.create_task(self.sweep())
        node = warm = None
        try:
            if s.with_ui:
                env = {"PATH": os.environ["PATH"], "NODE_ENV": "production",
                       "REEL_ANALYZER_URL": f"http://127.0.0.1:{s.port}{s.mcp_path}",
                       "REEL_ANALYZER_TOKEN": s.auth_token}
                if os.getenv("REEL_VIEW_DOMAIN"):
                    env["REEL_VIEW_DOMAIN"] = os.environ["REEL_VIEW_DOMAIN"]
                elif os.getenv("HF_SPACE_HOST") or os.getenv("SPACE_HOST"):
                    hosts = os.getenv("HF_SPACE_HOST") or os.environ["SPACE_HOST"]
                    env["REEL_VIEW_DOMAIN"] = "https://" + hosts.split(",")[0].strip()
                node = await asyncio.create_subprocess_exec(
                    "node", "private.mjs", cwd=Path("ui"), env=env,
                    stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
                for _ in range(100):
                    if node.returncode is not None:
                        raise RuntimeError("View server failed to start")
                    try:
                        _, writer = await asyncio.open_connection("127.0.0.1", 3092)
                        writer.close()
                        break
                    except OSError:
                        await asyncio.sleep(.1)
                else:
                    raise RuntimeError("View startup timed out")
                self.node = node
                warm = asyncio.create_task(self.warm())
            await self.app(scope, receive, send)
        finally:
            if warm:
                warm.cancel()
                with suppress(asyncio.CancelledError):
                    await warm
            if self.queue:
                await self.queue.close()
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            if node and node.returncode is None:
                node.terminate()
                try:
                    await asyncio.wait_for(node.wait(), 5)
                except asyncio.TimeoutError:
                    node.kill()
                    await node.wait()
