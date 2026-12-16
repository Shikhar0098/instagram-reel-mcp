"""One event loop, one private principal, one analysis slot shared with the browser."""

import asyncio
import hashlib
import json
import os
import shutil
import signal
import sys
import time
import uuid
from contextlib import suppress
from dataclasses import asdict

from .stage_cache import checksum, digest
from .urls import parse_reel_url

ACTIVE = {"queued", "running"}
FILES = (
    "report",
    "unified_evidence",
    "scenes",
    "narrative_analysis",
    "comprehensive_report",
    "semantic_raw",
    "cache_manifest",
)
STAGES = {"retrieval", "technical", "speech", "frames"}
MAX_BYTES = 16 * 1024**2


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False))
    tmp.replace(path)


def public(job):
    return {k: v for k, v in job.items() if k not in ("key", "hashes", "source")}


class Jobs:
    def __init__(self, settings, slot, owner):
        self.settings, self.slot = settings, slot
        self.root = settings.data_dir.resolve() / "analyses" / hashlib.sha256(owner.encode()).hexdigest()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.store = self.root / "cache"
        self.jobs = {}
        self.tasks = {}
        for path in self.root.glob("*/state.json"):
            try:
                job = json.loads(path.read_text())
                jid = path.parent.name
                if uuid.UUID(jid).hex != jid or job["job_id"] != jid:
                    continue
                if job["status"] in ACTIVE:
                    shutil.rmtree(path.parent / "work", ignore_errors=True)
                    job.update(status="failed", error="interrupted_retry")
                    save(path, job)
                self.jobs[jid] = job
            except (OSError, ValueError, KeyError, TypeError):
                continue
        self.expire()

    def expire(self):
        cutoff = time.time() - self.settings.cache_ttl_s
        finished = sorted(
            (j for j in self.jobs.values() if j["status"] not in ACTIVE),
            key=lambda j: j["updated"],
            reverse=True,
        )
        for index, j in enumerate(finished):
            if index >= 16 or j["updated"] < cutoff:
                jid = j["job_id"]
                self.jobs.pop(jid)
                shutil.rmtree(self.root / jid, ignore_errors=True)
        if not self.tasks and self.store.exists():
            for entry in self.store.iterdir():
                if entry.is_dir() and entry.stat().st_mtime < cutoff:
                    shutil.rmtree(entry, ignore_errors=True)

    def update(self, j, **data):
        j.update(updated=time.time(), **data)
        save(self.root / j["job_id"] / "state.json", j)

    def get(self, jid):
        self.expire()
        if jid not in self.jobs:
            raise ValueError("Unknown or expired analysis")
        return self.jobs[jid]

    def submit(self, url, config):
        self.expire()
        url = parse_reel_url(url).url
        if not self.settings.public_fetch:
            raise ValueError("Public retrieval disabled")
        if config["language"]:
            from faster_whisper.tokenizer import _LANGUAGE_CODES

            if config["language"] not in _LANGUAGE_CODES:
                raise ValueError("Unsupported Whisper language")
        if config["vision"] and os.getenv("REEL_JOB_VISION") != "1":
            raise ValueError("Vision worker disabled")
        key = digest(
            [
                url,
                {k: v for k, v in config.items() if k != "refresh"},
                self.settings.whisper_model,
                self.settings.whisper_device,
                self.settings.whisper_compute_type,
                self.settings.max_duration_s,
                self.settings.max_video_mb,
            ]
        )
        for j in sorted(self.jobs.values(), key=lambda j: j["updated"], reverse=True):
            if j["key"] != key:
                continue
            if j["status"] in ACTIVE:
                return dict(public(j), cache="in_flight")
            if j["status"] == "completed" and not config["refresh"]:
                try:
                    self.load(j["job_id"])
                    return dict(public(j), cache="result_hit")
                except ValueError:
                    pass
            break
        if len(self.tasks) >= 3:
            raise ValueError("Queue full. Retry later.")
        source = digest(url)
        if config["refresh"]:
            # Historical evidence remains readable by ID, never reused as current.
            for old in self.jobs.values():
                if old.get("source") == source:
                    old["key"] = None
                    save(self.root / old["job_id"] / "state.json", old)
        jid = uuid.uuid4().hex
        (self.root / jid).mkdir(mode=0o700)
        j = {
            "job_id": jid,
            "key": key,
            "source": source,
            "status": "queued",
            "stage": "waiting",
            "configuration": config,
            "cache": "pending",
            "results": [],
            "hashes": {},
            "error": None,
        }
        self.update(j)
        self.jobs[jid] = j
        task = asyncio.create_task(self.run(j, url))
        self.tasks[jid] = task
        task.add_done_callback(lambda _: self.tasks.pop(jid, None))
        return public(j)

    async def cancel(self, jid):
        j = self.get(jid)
        task = self.tasks.get(jid)
        if task and not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            if j["status"] in ACTIVE:
                self.update(j, status="cancelled")
        return public(j)

    async def close(self):
        for jid in list(self.tasks):
            await self.cancel(jid)

    async def child(self, j, work, module, args=(), payload=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("REEL_")}
        env["TMPDIR"] = str(work)
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            module,
            *args,
            env=env,
            start_new_session=True,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            proc.stdin.write(json.dumps(payload).encode())
            proc.stdin.close()
            async for line in proc.stdout:
                name = line.decode(errors="ignore").strip()
                if name.startswith("stage:") and name[6:] in STAGES:
                    self.update(j, stage=name[6:])
            if await proc.wait():
                raise RuntimeError
        finally:
            with suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            await proc.wait()

    async def process(self, j, url, work):
        cfg = asdict(self.settings)
        cfg.update(auth_token=None, meta_access_token=None, data_dir=None)
        config = j["configuration"]
        await self.child(
            j,
            work,
            "reel_mcp.job_worker",
            payload=[str(work), str(self.store), cfg, url, config],
        )
        self.update(j, stage="vision_and_report" if config["vision"] else "report")
        opts = {"mode": config["mode"]} if config["vision"] else None
        await self.child(
            j,
            work,
            "reel_mcp.pipeline",
            [str(work), str(self.store), sys.executable, json.dumps(opts), "", "full"],
        )

    async def run(self, j, url):
        work = self.root / j["job_id"] / "work"
        status, error = "completed", None

        async def execute():
            async with self.slot:
                work.mkdir(mode=0o700)
                self.update(j, status="running", stage="starting")
                await self.process(j, url, work)

        try:
            await asyncio.wait_for(execute(), self.settings.deadline_s)
        except asyncio.CancelledError:
            status = "cancelled"
        except asyncio.TimeoutError:
            status, error = "failed", "deadline_retry"
        except Exception:  # noqa: BLE001 - do not surface worker details to clients
            status, error = "failed", "worker_failed_retry"
        finally:
            hashes = {}
            try:
                remaining = MAX_BYTES
                for name in FILES:
                    path = work / (name + ".json")
                    if not path.is_file() or path.is_symlink():
                        continue
                    remaining -= path.stat().st_size
                    if remaining < 0:
                        raise ValueError
                    value = json.loads(path.read_bytes())
                    if name == "cache_manifest":
                        j["cache"] = {r["stage"]: r["status"] for r in value["stages"]}
                    hashes[name] = checksum(path)
                    path.replace(work.parent / path.name)
                if status == "completed" and not set(FILES[:5]) <= hashes.keys():
                    status, error = "failed", "missing_output_retry"
            except (OSError, ValueError, KeyError, TypeError):
                status, error = "failed", "invalid_output_retry"
            finally:
                shutil.rmtree(work, ignore_errors=True)
            self.update(j, status=status, error=error, results=list(hashes), hashes=hashes)

    def load(self, jid):
        j = self.get(jid)
        if not j["results"]:
            raise ValueError("Results unavailable. Check status.")
        data = {}
        try:
            for name in FILES:
                if name not in j["hashes"]:
                    continue
                path = self.root / jid / (name + ".json")
                raw = path.read_bytes()
                if hashlib.sha256(raw).hexdigest() != j["hashes"][name]:
                    raise ValueError
                if name != "semantic_raw":
                    data[name] = json.loads(raw)
        except (OSError, ValueError):
            self.update(j, status="failed", error="corrupt_retry", results=[], hashes={})
            raise ValueError("Corrupt result. Submit again.") from None
        return data
