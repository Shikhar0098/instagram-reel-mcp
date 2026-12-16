# /// script
# requires-python = ">=3.12"
# dependencies = ["mcp==2.3.0", "uvicorn==0.57.0", "httpx==0.28.1"]
# ///
"""Short, private Linux amd64 connectivity check. Default mode never starts polling."""

import argparse
import asyncio
import getpass
import hashlib
import io
import logging
import os
import re
import secrets
import signal
import socket
import sys
import tempfile
import time
import urllib.request
import warnings
import zipfile
from contextlib import nullcontext
from pathlib import Path

import httpx
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from starlette.responses import Response

ARCHIVE = "tunnel-client-v0.0.23-linux-amd64.zip"
URL = "https://github.com/openai/tunnel-client/releases/download/v0.0.23/" + ARCHIVE
SHA = "efec9415c4a565f569d93cb535782428bf53d0ec9566afbb80a352e8525c192f"
POLL = re.compile(
    r"^commands_poll_last_successful_timestamp_seconds(?:\{[^}]*\})?\s+([0-9.eE+-]+)", re.MULTILINE
)


def install(folder, archive):
    if archive:
        raw = archive.read_bytes()
    else:
        with urllib.request.urlopen(URL, timeout=45) as response:
            raw = response.read(200_000_000)
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError("Release checksum mismatch")
    exe = folder / "tunnel-client"
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        exe.write_bytes(z.read("tunnel-client"))
    exe.chmod(0o700)
    return str(exe)


def build_app(token):
    mcp = MCPServer("reel-connectivity-only")

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
    async def connectivity_check() -> dict[str, str]:
        """Return a fresh receipt for this connection. No media access."""
        receipt = secrets.token_hex(12)
        print("Tool invocation receipt:", receipt, flush=True)
        return {"status": "ok", "receipt": receipt}

    app = mcp.streamable_http_app(streamable_http_path="/mcp", stateless_http=True, host="127.0.0.1")

    async def secured(scope, receive, send):
        if scope["type"] == "http":
            values = [v for k, v in scope["headers"] if k == b"x-reel-token"]
            if len(values) != 1 or not secrets.compare_digest(values[0], token.encode()):
                return await Response(status_code=401)(scope, receive, send)
        await app(scope, receive, send)

    return secured


async def verify_local(url, token):
    async with httpx.AsyncClient(trust_env=False) as http:
        if (await http.post(url)).status_code != 401:
            raise RuntimeError
        http.headers["X-Reel-Token"] = token
        async with (
            streamable_http_client(url, http_client=http) as (read, write),
            ClientSession(read, write) as client,
        ):
            await client.initialize()
            if [x.name for x in (await client.list_tools()).tools] != ["connectivity_check"]:
                raise RuntimeError
            result = await client.call_tool("connectivity_check", {})
            if result.is_error or result.structured_content["status"] != "ok":
                raise RuntimeError
    print("Local only: 401, discovery and invocation passed. Disregard the local receipt.", flush=True)


async def monitor(proc, path):
    start = time.time()
    first = 0
    active = False
    last_ok = time.monotonic()
    async with httpx.AsyncClient(trust_env=False, timeout=2) as http:
        while proc.returncode is None:
            if path.exists() and path.stat().st_size:
                addr = path.read_text().strip().rstrip("/")
                if not re.fullmatch(r"http://127\.0\.0\.1:\d+", addr):
                    raise ValueError
                try:
                    checks = [await http.get(addr + p) for p in ("/healthz", "/readyz", "/metrics")]
                    if all(r.status_code == 200 for r in checks):
                        stamps = [float(x) for x in POLL.findall(checks[-1].text)]
                        current = max(stamps, default=0)
                        if start - 5 <= current <= time.time() + 5:
                            if first and current > first and not active:
                                print("Healthy, ready, polling advanced. Connect ChatGPT now.", flush=True)
                                active = True
                            if not first:
                                print("First successful poll. Waiting for another.", flush=True)
                                first = current
                            if time.time() - current < 90:
                                last_ok = time.monotonic()
                except httpx.HTTPError:
                    pass
            if time.monotonic() - last_ok > 100 or (not active and time.time() - start > 150):
                raise RuntimeError("No recent polling")
            await asyncio.sleep(2)
    raise RuntimeError("Client stopped")


async def run_client(exe, folder, url, token, live):
    key, tid = secrets.token_hex(32), "tunnel_" + secrets.token_hex(16)
    if live:
        if not sys.stdin.isatty():
            raise RuntimeError
        tid = input("Existing reel-analyzer tunnel ID: ").strip()
        if not re.fullmatch(r"tunnel_(?:[a-z0-9]{4}_)?[a-z0-9]{32}", tid):
            raise ValueError
        warnings.simplefilter("error", getpass.GetPassWarning)
        key = getpass.getpass("Restricted Read + Use key (hidden): ").strip()
        if not key:
            raise ValueError
    health = folder / "health.url"
    env = {
        "HOME": str(folder),
        "PATH": "/usr/bin:/bin",
        "CONTROL_PLANE_API_KEY": key,
        "CONTROL_PLANE_TUNNEL_ID": tid,
        "MCP_SERVER_URL": url,
        "SMOKE_TOKEN": token,
        "MCP_EXTRA_HEADERS": "X-Reel-Token: env:SMOKE_TOKEN",
        "MCP_DISCOVERY_EXTRA_HEADERS": "X-Reel-Token: env:SMOKE_TOKEN",
        "MCP_OAUTH_DISCOVERY": "disabled",
        "CONTROL_PLANE_POLL_CHANNELS": "main",
        "HEALTH_LISTEN_ADDR": "127.0.0.1:0",
        "HEALTH_URL_FILE": str(health),
        "ADMIN_UI_ENABLED": "false",
    }
    for cmd in ["doctor", "run"] if live else ["doctor"]:
        proc = await asyncio.create_subprocess_exec(
            exe,
            cmd,
            cwd=folder,
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            if cmd == "doctor":
                if await asyncio.wait_for(proc.wait(), 20):
                    raise RuntimeError("Doctor failed")
                print("Doctor passed. Credentials and billing remain unverified.", flush=True)
            else:
                try:
                    await asyncio.wait_for(monitor(proc, health), 600)
                except TimeoutError:
                    print("Ten-minute test window ended.")
        finally:
            if proc.returncode is None:
                proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), 5)
                except TimeoutError:
                    proc.kill()
                    await proc.wait()


async def main(args):
    logging.disable(logging.CRITICAL)
    os.umask(0o077)
    token = secrets.token_hex(32)
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        folder = Path(tmp)
        exe = install(folder, args.archive)
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/mcp"
        config = uvicorn.Config(build_app(token), access_log=False, proxy_headers=False, log_level="critical")
        server = uvicorn.Server(config)
        # Keep Ctrl+C under the supervisor so the client is stopped before the socket closes.
        server.capture_signals = nullcontext
        task = asyncio.create_task(server.serve(sockets=[sock]))
        current = asyncio.current_task()
        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, current.cancel)
        try:
            async with asyncio.timeout(25):
                while not server.started:
                    if task.done():
                        raise RuntimeError
                    await asyncio.sleep(0.05)
                await verify_local(url, token)
            await run_client(exe, folder, url, token, args.live)
        finally:
            server.should_exit = True
            await task


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, help="Already downloaded official Linux amd64 archive")
    parser.add_argument(
        "--live", action="store_true", help="Only after explicit authorization and cost clearance"
    )
    try:
        asyncio.run(main(parser.parse_args()))
    except (KeyboardInterrupt, asyncio.CancelledError):
        print("Stopped")
    except Exception as error:  # noqa: BLE001 - never expose child configuration or credentials
        sys.exit("Check failed (" + type(error).__name__ + "). No live connectivity established.")
