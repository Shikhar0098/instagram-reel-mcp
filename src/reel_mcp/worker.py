"""An expendable worker lets the server stop CPU inference and its media subprocesses."""
import asyncio
import base64
import json
import os
import signal
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path

from . import analysis
from .config import Settings
from .errors import ReelError
from .sources import resolve_media


async def execute(settings, jobs, url, video_file, **options):
    async def run():
        async with jobs:
            scratch = settings.data_dir.resolve() / "jobs"
            scratch.mkdir(mode=0o700, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=scratch) as tmp:
                config = asdict(settings)
                config.update(auth_token=None, data_dir=str(settings.data_dir))
                payload = json.dumps([config, url, video_file, options]).encode()
                env = dict({k:v for k,v in os.environ.items() if not k.startswith("REEL_OAUTH_")}, TMPDIR=tmp)
                for key in ("REEL_AUTH_TOKEN", "REEL_ANALYZER_TOKEN", "REEL_META_ACCESS_TOKEN"):
                    env.pop(key, None)
                proc = await asyncio.create_subprocess_exec(
                    sys.executable, "-m", "reel_mcp.worker", stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                    start_new_session=True, env=env)
                try:
                    raw, _ = await proc.communicate(payload)
                finally:
                    if proc.returncode is None:
                        try:
                            if os.name == "posix":
                                os.killpg(proc.pid, signal.SIGKILL)
                            else:
                                proc.kill()
                        except ProcessLookupError:
                            pass
                        await proc.wait()
                if proc.returncode:
                    raise ReelError("processing_failed", "Analysis worker exited unexpectedly.")
                result = json.loads(raw)
                if "error" in result:
                    error = ReelError(result["error"], result["message"], result.get("hint"))
                    error.details = result.get("details", {})
                    raise error
                frames = [analysis.Frame(t, shot, base64.b64decode(data)) for t, shot, data in result["frames"]]
                return result["report"], frames

    try:
        return await asyncio.wait_for(run(), settings.deadline_s)
    except asyncio.TimeoutError:
        raise ReelError("processing_timeout", "Analysis deadline exceeded.") from None


def main():
    config, url, video_file, options = json.load(sys.stdin)
    config["data_dir"] = Path(config["data_dir"])
    settings = Settings(**config)
    try:
        media = resolve_media(url, video_file, settings)
        if options:
            report, frames = analysis.analyse(media, settings, **options)
        else:
            report, frames = analysis.inspect(media)
        json.dump({"report": report, "frames": [
            (f.time_s, f.shot, base64.b64encode(f.jpeg).decode()) for f in frames]}, sys.stdout)
    except ReelError as err:
        json.dump(err.to_dict(), sys.stdout)


if __name__ == "__main__":
    main()
