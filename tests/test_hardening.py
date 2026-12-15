"""Private Space defaults, job isolation and HTTP boundary checks."""
import asyncio
import os
import secrets
import time
from dataclasses import replace

import httpx
import pytest

from reel_mcp.config import Settings
from reel_mcp.errors import ReelError
from reel_mcp.providers.user_file import new_upload_path, resolve_user_file
from reel_mcp.server import create_app
from reel_mcp.urls import parse_reel_url
from reel_mcp.worker import execute
from test_server import running


@pytest.mark.parametrize("options", [{"host": "0.0.0.0"}, {"hosted": True}, {"with_ui": True}])
def test_fail_closed(options, tmp_path):
    s = Settings(data_dir=tmp_path, **options)
    assert s.max_concurrent_jobs == 1
    for token in (None, "short"):
        with pytest.raises(ValueError, match="REEL_AUTH_TOKEN"):
            create_app(replace(s, auth_token=token))
    with pytest.raises(ValueError, match="explicit"):
        create_app(replace(s, auth_token=secrets.token_hex(32), allowed_hosts=["*"]))


def test_single_user_boundary(tmp_path):
    s = Settings(data_dir=tmp_path, hosted=True, auth_token=secrets.token_hex(32), requests_per_minute=3)
    with running(s) as base:
        with httpx.Client(base_url=base) as client:
            assert client.post("/app/mcp").status_code == 401
            assert client.post("/mcp/upload", content=b"x").status_code == 401
            assert client.post("/mcp").status_code == 401
            assert client.post("/mcp", headers={"X-Forwarded-For": "192.0.2.1"}).status_code == 429
            assert client.get("/healthz").status_code == 200
            assert not list(s.inbox_dir.iterdir())


def test_private_names_and_cleanup(tmp_path):
    s = Settings(data_dir=tmp_path, upload_ttl_s=1, cache_ttl_s=1, max_upload_mb=1)
    path = new_upload_path("private-name.mp4", s)
    assert "private-name" not in path.name
    path.touch()
    with pytest.raises(ReelError) as exc:
        resolve_user_file("missing.mp4", s)
    assert path.name not in exc.value.to_text()
    with running(s) as base:
        assert httpx.put(base + "/mcp/upload/name.mp4", content=b"a" * 1048577).status_code == 413
        assert not list(s.inbox_dir.glob("*.part"))
        cached = s.cache_dir / "old"
        cached.mkdir()
        for item in (cached, path):
            os.utime(item, (1, 1))
        for _ in range(40):
            if not cached.exists() and not path.exists():
                break
            time.sleep(.05)
        assert not cached.exists() and not path.exists()


def test_deadline_includes_queue_and_releases_slot(tmp_path):
    async def check():
        s = Settings(data_dir=tmp_path, deadline_s=.02)
        jobs = asyncio.Semaphore(1)
        for gate in (asyncio.Semaphore(0), jobs):
            with pytest.raises(ReelError) as exc:
                await execute(s, gate, None, None)
            assert exc.value.code == "processing_timeout"
        assert not jobs.locked()
        assert not list((tmp_path / "jobs").glob("*"))
    asyncio.run(check())


@pytest.mark.parametrize("fragment", ["abc\\xyz", "abc\tdef", "a" * 2049])
def test_url_controls(fragment):
    with pytest.raises(ReelError):
        parse_reel_url("https://instagram.com/reel/abcdef/?v=" + fragment)


def test_upload_rejects_non_video_container(tmp_path):
    with running(Settings(data_dir=tmp_path)) as base:
        r = httpx.put(base + "/mcp/upload/fake.mp4", content=b"#EXTM3U\n#EXT-X-ENDLIST\n")
        assert r.status_code == 400


def test_private_gateway_header(tmp_path):
    token = secrets.token_hex(32)
    with running(Settings(data_dir=tmp_path, auth_token=token, hosted=True)) as base:
        headers = {"X-Reel-Token": token}
        assert httpx.post(base + "/mcp/upload", headers=headers).status_code == 400
        headers["X-Reel-Token"] = "incorrect"
        assert httpx.post(base + "/mcp/upload", headers=headers).status_code == 401


@pytest.mark.parametrize("name", ["HF_SPACE_HOST", "SPACE_HOST"])
def test_space_host_list_and_auth(name, monkeypatch, tmp_path):
    from reel_mcp.config import load_settings

    monkeypatch.chdir(tmp_path)
    for key in ("REEL_ALLOWED_HOSTS", "HF_SPACE_HOST", "SPACE_HOST", "REEL_AUTH_TOKEN", "REEL_HOSTED"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv(name, "owner-reel.hf.space, reel.example.org")
    settings = load_settings()
    assert settings.allowed_hosts == ["owner-reel.hf.space", "reel.example.org"]
    assert settings.hosted
    with pytest.raises(ValueError, match="REEL_AUTH_TOKEN"):
        create_app(settings)
    monkeypatch.setenv("REEL_ALLOWED_HOSTS", "private.example.org")
    assert load_settings().allowed_hosts == ["private.example.org"]
