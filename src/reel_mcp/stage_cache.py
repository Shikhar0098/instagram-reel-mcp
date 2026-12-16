"""Single-user stage store. Only JSON and opaque, checksummed data files."""

import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    ).hexdigest()


def checksum(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def clear(root):
    for p in Path(root).glob("*"):
        if re.fullmatch(r"[a-f0-9]{64}|\.pending-[\w-]+", p.name) and p.is_dir() and not p.is_symlink():
            shutil.rmtree(p)


class Cache:
    def __init__(self, root, source="", limit=1024**3):
        self.root = Path(root)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.source = source
        self.limit = limit
        self.log = []
        self.keys = {}
        self.prune()

    def prune(self, reserve=0):
        total = reserve
        for p in sorted(self.root.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
            if not p.is_dir() or p.is_symlink():
                continue
            if p.name.startswith(".pending-"):
                if time.time() - p.stat().st_mtime > 3600:
                    shutil.rmtree(p, ignore_errors=True)
            elif re.fullmatch("[a-f0-9]{64}", p.name):
                total += sum(x.stat().st_size for x in p.iterdir())
                if total > self.limit:
                    shutil.rmtree(p, ignore_errors=True)

    def read(self, name, settings, folder=None, ttl=None):
        key = digest(["reel-stages-v1", name, self.source, settings])
        self.keys[name] = key
        entry = self.root / key
        row = {"stage": name, "key": key, "status": "miss", "started": time.monotonic()}
        self.log.append(row)
        try:
            if not entry.is_dir() or entry.is_symlink():
                return None
            if checksum(entry / "data") != (entry / "sha").read_text():
                raise ValueError
            record = json.loads((entry / "data").read_text())
            if record["key"] != key or (ttl and time.time() - record["created"] > ttl):
                raise ValueError
            for filename, h in record["files"].items():
                if not re.fullmatch(r"[a-zA-Z0-9_-]+\.(jpg|wav|mp4|npz)", filename) or not folder:
                    raise ValueError
                if (entry / filename).is_symlink() or checksum(entry / filename) != h:
                    raise ValueError
            for filename in record["files"]:
                shutil.copyfile(entry / filename, folder / filename)
            os.utime(entry, None)
            data = record["value"]
            row["status"] = "hit"
            return data
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            row["reason"] = "corrupt or expired"
            return None
        finally:
            row["lookup_s"] = round(time.monotonic() - row["started"], 4)
            print("Cache", name, row["status"], flush=True)
            if row["status"] == "miss" and os.environ.get("REEL_VERIFY_HITS") == "1":
                raise RuntimeError("Expected a cached result for " + name)

    def save(self, name, value, files=()):
        key = self.keys[name]
        row = next(r for r in reversed(self.log) if r["stage"] == name)
        try:
            size = sum(p.stat().st_size for p in files)
            if size > self.limit or shutil.disk_usage(self.root).free < size + 32 * 1024**2:
                row["reason"] = "space limit"
                return
            with tempfile.TemporaryDirectory(prefix=".pending-", dir=self.root) as temp:
                folder = Path(temp)
                hashes = {}
                for path in files:
                    shutil.copyfile(path, folder / path.name)
                    hashes[path.name] = checksum(folder / path.name)
                record = {"key": key, "value": value, "files": hashes, "created": time.time()}
                (folder / "data").write_text(json.dumps(record, ensure_ascii=False, allow_nan=False))
                (folder / "sha").write_text(checksum(folder / "data"))
                dest = self.root / key
                if dest.exists():
                    shutil.rmtree(dest)
                size = sum(p.stat().st_size for p in folder.iterdir())
                if size <= self.limit:
                    self.prune(size)
                    folder.rename(dest)
                    row["stored"] = True
        except (OSError, ValueError, TypeError):
            row["reason"] = "write skipped"
        finally:
            row["stage_s"] = round(time.monotonic() - row["started"], 4)

    def manifest(self):
        return {
            "version": "1.0",
            "source_sha256": self.source,
            "stages": [{k: v for k, v in r.items() if k != "started"} for r in self.log],
        }


def retrieve(cache, url, name, settings, root, *, ttl=86400):
    from .providers.base import ReelMedia
    from .sources import resolve_media
    from .urls import parse_reel_url

    if name:
        media = resolve_media("", name, settings)
        cache.source = checksum(media.video_path)
        if cache.read("source", ["upload", media.video_path.suffix]) is None:
            cache.save("source", {"sha256": cache.source})
        return media
    ref = parse_reel_url(url)
    dest = root / "source.mp4"
    row = cache.read("source", ["public-v1", ref.shortcode], root, ttl=ttl)
    if row:
        media = ReelMedia(dest, "instagram_public", row["metadata"], row["notes"])
        cache.source = row["sha256"]
    else:
        media = resolve_media(ref.url, "", settings)
        media.metadata.pop("thumbnail_url", None)
        media.metadata["url"] = ref.url
        shutil.copyfile(media.video_path, dest)
        cache.source = checksum(dest)
        cache.save(
            "source", {"metadata": media.metadata, "notes": media.notes, "sha256": cache.source}, [dest]
        )
    return media
