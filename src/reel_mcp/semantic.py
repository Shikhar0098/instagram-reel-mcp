"""Notebook-only VLM supervisor. Runs after the media worker exits."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import jsonschema

from .vision_protocol import MODELS, PAYLOAD, inspect_response, materialize

BUDGET = {"Quick": 12, "Balanced": 24, "Detailed": 48}
# Exact review instants, not indices into an arbitrary user's report.
REVIEW = (0.766667, 2.233333, 10.766667, 27.8, 31.5, 37.6, 39.9, 41.733333, 80.533333, 85.333333)
DEFAULTS = {
    "model": "qwen4",
    "mode": "Quick",
    "budget": 0,
    "edge": 512,
    "tokens": 512,
    "device": "cuda",
    "quantization": "none",
    "context": False,
    "pairs": False,
    "timeout": 600,
    "cache": "session",
    "benchmark": False,
    "compare": False,
}
PINS = [
    "transformers==4.57.6",
    "accelerate==1.12.0",
    "tokenizers==0.22.2",
    "safetensors==0.8.0",
    "huggingface-hub==0.36.2",
    "num2words==0.5.14",
    "docopt==0.6.2",
    "jsonschema==4.25.1",
    "pillow==12.1.1",
]


def configure(values):
    if set(values) - DEFAULTS.keys():
        raise ValueError("Unknown semantic option")
    cfg = {**DEFAULTS, **values}
    for key, lo, hi in (("budget", 0, 48), ("edge", 256, 768), ("tokens", 64, 1024), ("timeout", 60, 1800)):
        if type(cfg[key]) is not int or not lo <= cfg[key] <= hi:
            raise ValueError("Invalid " + key)
    for key, allowed in (
        ("model", MODELS),
        ("mode", BUDGET),
        ("quantization", ("none", "nf4")),
        ("device", ("cpu", "cuda")),
        ("cache", ("session", "drive")),
    ):
        if cfg[key] not in allowed:
            raise ValueError("Invalid " + key)
    if any(type(cfg[k]) is not bool for k in ("pairs", "context", "benchmark", "compare")):
        raise ValueError("Invalid flag")
    if cfg["device"] == "cpu" and cfg["model"] != "smol500":
        raise ValueError("Only explicit SmolVLM CPU runs are permitted")
    if cfg["quantization"] == "nf4" and (cfg["device"] != "cuda" or cfg["model"] != "qwen4"):
        raise ValueError("NF4 requires Qwen and CUDA")
    cfg["max_images"] = cfg["budget"] or BUDGET[cfg["mode"]]
    if cfg["compare"] and not cfg["benchmark"]:
        raise ValueError("Format experiment requires fixed benchmark")
    if cfg["benchmark"]:
        cfg["max_images"] = len(REVIEW)
    return cfg


def select(v, cfg):
    frames = v["frames"]
    if not frames:
        return {}
    by_id = {f["id"]: f for f in frames}
    if cfg["benchmark"]:
        lookup = {round(f["time_s"], 6): f["id"] for f in frames}
        if any(t not in lookup for t in REVIEW):
            raise ValueError("Reference times missing. Use the original Balanced visual export.")
        return {lookup[t]: "fixed review instant" for t in REVIEW}
    cap = cfg["max_images"]
    text = {
        o["frame_id"]
        for o in v["ocr"]["observations"]
        if any(w["confidence"] >= 70 and len(w["text"]) >= 3 for w in o["words"])
    }
    selected = {}

    def add(f, reason):
        if len(selected) < cap:
            selected.setdefault(f["id"], reason)

    add(frames[0], "opening")
    add(frames[-1], "closing")
    # Reserve at most one quarter of the budget for event pairs.
    if cfg["pairs"]:
        for e in sorted(v["events"], key=lambda e: e["kind"] != "animation"):
            pair = [e["evidence"].get(k) for k in ("before", "after")]
            if all(pair) and len(selected) + 2 <= 2 + cap // 4 and len(selected) + 2 <= cap:
                for fid in pair:
                    add(by_id[fid], e["id"] + " pair")
    while len(selected) < min(cap, len(frames)):
        represented = {by_id[i]["shot_id"] for i in selected}

        def rank(f, represented=represented):
            gap = min(abs(f["time_s"] - by_id[i]["time_s"]) for i in selected)
            return (
                f["similar_to"] not in selected,
                f["shot_id"] is not None and f["shot_id"] not in represented,
                gap
                * (
                    1 + 0.35 * (f["id"] in text) + 0.25 * bool(f["event_ids"]) + 0.003 * f["quality"]["score"]
                ),
            )

        f = max((f for f in frames if f["id"] not in selected), key=rank)
        if f["similar_to"] in selected and not f["event_ids"] and f["shot_id"] in represented:
            break
        reason = "time diversity"
        if f["id"] in text:
            reason += " + OCR"
        if f["event_ids"]:
            reason += " + visual change"
        add(f, reason)
    return {f["id"]: selected[f["id"]] for f in frames if f["id"] in selected}


def jobs_for(report, selected, cfg, root):
    v = report["visual_evidence"]
    frames = [f for f in v["frames"] if f["id"] in selected]
    groups = []
    for f in frames:
        if groups and cfg["pairs"] and len(groups[-1]) == 1:
            prior = groups[-1][0]
            related = (prior["shot_id"] and prior["shot_id"] == f["shot_id"]) or set(
                prior["event_ids"]
            ).intersection(f["event_ids"])
            if related and f["time_s"] - prior["time_s"] <= 2:
                groups[-1].append(f)
                continue
        groups.append([f])
    ocr = {o["id"]: o for o in v["ocr"]["observations"]}
    speech = {s["id"]: s for s in v["speech"]}
    segments = (report["audio"].get("transcript") or {}).get("segments", [])
    jobs, assisted = [], []
    for group in groups:
        files = []
        for f in group:
            file = root / f["path"]
            if file.resolve().parent != root.resolve() or file.suffix != ".jpg" or not file.is_file():
                raise ValueError("Invalid image path")
            files.append(str(file.resolve()))
        job = {"ids": [f["id"] for f in group], "files": files, "kind": "visual"}
        jobs.append(job)
        if cfg["context"]:
            context = []
            for f in group:
                row = {
                    "shot": f["shot_id"],
                    "events": [e["type"] for e in v["events"] if e["id"] in f["event_ids"]],
                }
                o = ocr.get(f["ocr_id"])
                if o and o["frame_id"] == f["id"] and o["text"]:
                    row["ocr"] = o["text"][:240]
                for ref in f["transcript_ids"]:
                    s = speech[ref]
                    t = segments[s["segment_index"]]
                    if t["start_s"] <= f["time_s"] < t["end_s"]:
                        row.setdefault("speech", []).append(t["text"][:240])
                context.append(row)
            if any("speech" in row or "ocr" in row for row in context):
                assisted.append(dict(job, kind="assisted", context=context))
    experiments = []
    if cfg["compare"]:
        # Reuse two consecutive frames bracketing a single real change. Keep
        # all format experiments out of primary coverage and observations.
        pair = next(
            (
                e["evidence"]
                for e in v["events"]
                if e["kind"] == "animation" and "before" in e["evidence"] and "after" in e["evidence"]
            ),
            None,
        )
        if pair:
            ids = [pair["before"], pair["after"]]
            lookup = {f["id"]: f for f in v["frames"]}
            files = [root / lookup[i]["path"] for i in ids]
            for file in files:
                if file.resolve().parent != root.resolve() or file.suffix != ".jpg" or not file.is_file():
                    raise ValueError("Invalid experiment image")

            def experiment(label, refs):
                return {
                    "kind": label,
                    "ids": refs,
                    "files": [str(files[ids.index(i)].resolve()) for i in refs],
                    "times": [lookup[i]["time_s"] for i in refs],
                }

            experiments.extend(experiment("single", [i]) for i in ids)
            experiments.extend([experiment("pair", ids), experiment("sheet", ids)])
            if cfg["model"] == "qwen4":
                experiments.append(experiment("video", ids))
    return jobs + assisted + experiments


def coverage(v, selected, observations):
    done = {i for o in observations if o["kind"] == "visual" for i in o["frame_ids"]}
    frames = [f for f in v["frames"] if f["id"] in done]
    ids = {f["shot_id"] for f in frames if f["shot_id"]}
    total = v["detected_shots"]
    return {
        "available_frames": len(v["frames"]),
        "selected_frames": list(selected),
        "omitted_frames": [f["id"] for f in v["frames"] if f["id"] not in selected],
        "pending_or_failed": [i for i in selected if i not in done],
        "analyzed_frames": len(done),
        "represented_shots": sorted(ids),
        "total_shots": total,
        "semantic_shot_pct": round(100 * len(ids) / total, 2) if total else 0,
        "extracted_shot_pct": v["coverage_pct"],
        "selection_reasons": selected,
        "represented_intervals": [
            {k: s[k] for k in ("id", "start_s", "end_s")} for s in v["shots"] if s["id"] in ids
        ],
    }


def observation(v, job, data, number):
    frames = {f["id"]: f for f in v["frames"]}
    group = [frames[i] for i in job["ids"]]
    sources = ["image"]
    if job["kind"] == "assisted":
        sources.extend(k for k in ("ocr", "speech") if any(k in c for c in job["context"]))
        sources.append("shot_metadata")
    read = [o["text"] for o in v["ocr"]["observations"] if o["frame_id"] in job["ids"] and o["text"]]
    mismatch = bool(
        read
        and data["visible_text"]
        and any(
            not any(
                re.search(r"(?<!\w)" + re.escape(t.strip()) + r"(?!\w)", line, re.IGNORECASE) for line in read
            )
            for t in data["visible_text"]
        )
    )
    return dict(
        id=f"v{number:04}",
        frame_ids=job["ids"],
        kind=job["kind"],
        shot_ids=list(dict.fromkeys(f["shot_id"] for f in group if f["shot_id"])),
        start_s=group[0]["time_s"],
        end_s=group[-1]["time_s"],
        evidence_sources=sources,
        ocr_ids=[f["ocr_id"] for f in group if f["ocr_id"]],
        transcript_ids=sorted({i for f in group for i in f["transcript_ids"]}) if "speech" in sources else [],
        possible_text_disagreement=mismatch,
        **data,
    )


def validate(result, v):
    fields = {
        "id": {"type": "string"},
        "frame_ids": {"type": "array", "minItems": 1, "maxItems": 2, "uniqueItems": True},
        "start_s": {"type": "number"},
        "end_s": {"type": "number"},
        "kind": {"enum": ["visual", "assisted"]},
        "shot_ids": {"type": "array"},
        "evidence_sources": {"type": "array"},
        "ocr_ids": {"type": "array"},
        "transcript_ids": {"type": "array"},
        "possible_text_disagreement": {"type": "boolean"},
        **PAYLOAD["properties"],
        "description": {"anyOf": [PAYLOAD["properties"]["description"], {"type": "null"}]},
        "recovery_status": {"enum": ["direct", "normalized", "recovered", "incomplete"]},
    }
    schema = {
        "type": "object",
        "required": [
            "schema_version",
            "status",
            "model",
            "configuration",
            "coverage",
            "observations",
            "warnings",
            "timings_s",
        ],
        "properties": {
            "schema_version": {"const": "1.0"},
            "status": {"enum": ["complete", "partial", "unavailable"]},
            "observations": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": list(fields),
                    "properties": fields,
                },
            },
        },
    }
    schema["properties"].update(
        {
            "model": {
                "type": "object",
                "required": ["id", "revision", "backend", "device", "quantization", "compute"],
            },
            "configuration": {"type": "object", "required": ["mode", "max_images", "model"]},
            "coverage": {
                "type": "object",
                "required": ["selection_reasons", "analyzed_frames", "semantic_shot_pct"],
            },
            "warnings": {"type": "array", "items": {"type": "string"}},
            "timings_s": {"type": "object", "additionalProperties": {"type": "number", "minimum": 0}},
        }
    )
    jsonschema.validate(result, schema)
    cfg = result["configuration"]
    model = result["model"]
    if (model["id"], model["revision"]) != MODELS[cfg["model"]][:2]:
        raise ValueError("Invalid model")
    if result["status"] == "complete" and (
        not result["observations"] or result["coverage"]["pending_or_failed"]
    ):
        raise ValueError("Missing observations")
    if [o["start_s"] for o in result["observations"]] != sorted(o["start_s"] for o in result["observations"]):
        raise ValueError("Out of order")
    frames = {f["id"]: f for f in v["frames"]}
    selected = result["coverage"]["selection_reasons"]
    for item in result.get("experiments", []):
        jsonschema.validate(item["answer"], PAYLOAD)
        if not set(item["frame_ids"]) <= frames.keys() or item["times"] != [
            frames[i]["time_s"] for i in item["frame_ids"]
        ]:
            raise ValueError("Invalid experiment references")
    if len(selected) > cfg["max_images"] or not set(selected) <= frames.keys():
        raise ValueError("Invalid selection")
    seen = set()
    for o in result["observations"]:
        if (o["description"] is None) != (o["recovery_status"] == "incomplete"):
            raise ValueError("Inconsistent observation status")
        if o["description"] is None and (
            result["status"] == "complete" or not any(o[k] for k in PAYLOAD["properties"])
        ):
            raise ValueError("Invalid incomplete observation")
        ids = o["frame_ids"]
        if not set(ids) <= selected.keys() or o["id"] in seen:
            raise ValueError("Invalid reference")
        seen.add(o["id"])
        group = [frames[i] for i in ids]
        if (
            o["start_s"] != group[0]["time_s"]
            or o["end_s"] != group[-1]["time_s"]
            or not 0 <= o["start_s"] <= o["end_s"] < v["duration_s"]
            or o["shot_ids"] != list(dict.fromkeys(f["shot_id"] for f in group if f["shot_id"]))
            or o["ocr_ids"] != [f["ocr_id"] for f in group if f["ocr_id"]]
            or not set(o["transcript_ids"]) <= {i for f in group for i in f["transcript_ids"]}
        ):
            raise ValueError("Invalid evidence alignment")
    if coverage(v, selected, result["observations"]) != result["coverage"]:
        raise ValueError("Inconsistent coverage")


def gpu_stats():
    try:
        raw = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.free,memory.used", "--format=csv,noheader,nounits"],
            text=True,
            timeout=4,
            stderr=subprocess.DEVNULL,
        )
        name, free, used = raw.splitlines()[0].split(",")
        return {"name": name, "free_mib": int(free), "used_mib": int(used)}
    except (OSError, IndexError, ValueError, subprocess.SubprocessError):
        return None


def dependencies(kernel, cache, nf4, deadline):
    """Overlay only. Use Colab's own Torch, torchvision and CUDA stack."""
    target = cache / ("transformers-4576-nf4" if nf4 else "transformers-4576")
    packages = PINS + (["bitsandbytes==0.48.2"] if nf4 else [])
    marker = target / ".pins"
    if marker.exists() and marker.read_text() == str(packages):
        return target
    if shutil.disk_usage(cache).free < 750_000_000:
        raise RuntimeError("Insufficient space for optional dependencies")
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        path = Path(tmp) / "lib"
        subprocess.run(
            [
                kernel,
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "--no-cache-dir",
                "--no-deps",
                "--quiet",
                "--target",
                str(path),
                *packages,
            ],
            check=True,
            timeout=remaining(deadline),
        )
        (path / ".pins").write_text(str(packages))
        if target.exists():
            raise RuntimeError("Incompatible vision overlay. Restart the session.")
        path.rename(target)
    return target


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError
    return seconds


def weights_ready(folder, expected):
    files = list(folder.glob("*.safetensors"))
    return (
        sum(p.stat().st_size for p in files) == expected
        and all(
            (folder / name).is_file()
            for name in ("config.json", "tokenizer.json", "preprocessor_config.json", "chat_template.json")
        )
        and (len(files) == 1 or (folder / "model.safetensors.index.json").is_file())
    )


def fetch(cache, model, deadline, result):
    name, rev, size = MODELS[model]
    folder = cache / rev
    hit = weights_ready(folder, size) and (folder / ".complete").is_file()
    result.update(cache_hit=hit, weight_bytes=size)
    print(f"{name} · {'cache hit' if hit else 'downloading'} · {size / 1e9:.2f} GB", flush=True)
    if not hit:
        previous = sum(f.stat().st_size for f in folder.glob("*.safetensors"))
        if shutil.disk_usage(cache).free < size + 750_000_000:
            raise RuntimeError("Insufficient disk space for selected model")
        folder.mkdir(exist_ok=True, parents=True)
        code = """import sys
from huggingface_hub import snapshot_download
snapshot_download(sys.argv[1],revision=sys.argv[2],local_dir=sys.argv[3],token=False,
    allow_patterns=['*.safetensors','*.json','merges.txt'],max_workers=2)"""
        env = dict(
            os.environ,
            HF_HUB_DISABLE_XET="1",
            HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
            HF_HUB_DISABLE_TELEMETRY="1",
            HF_HUB_DOWNLOAD_TIMEOUT="60",
        )
        with subprocess.Popen(
            [sys.executable, "-c", code, name, rev, str(folder)], env=env, stderr=subprocess.DEVNULL
        ) as child:
            try:
                while child.poll() is None:
                    try:
                        child.wait(timeout=min(10, remaining(deadline)))
                    except subprocess.TimeoutExpired:
                        saved = sum(
                            f.stat().st_size
                            for f in folder.rglob("*")
                            if f.is_file() and f.name.endswith((".safetensors", ".incomplete"))
                        )
                        print(f"Weight cache · {saved / 1e9:.2f} GB of {size / 1e9:.2f} GB", flush=True)
                if child.returncode:
                    raise RuntimeError("Hub download failed. Check network and free space.")
            finally:
                if child.poll() is None:
                    child.kill()
        if not weights_ready(folder, size):
            raise RuntimeError("Model download incomplete")
        (folder / ".complete").touch()
    result["new_weight_bytes"] = 0 if hit else max(0, size - previous)
    return folder


def worker_env(overlay, temp):
    # Do not forward credentials, cloud notebook variables, PYTHONPATH or Hub configuration.
    env = {
        k: os.environ[k]
        for k in ("PATH", "LD_LIBRARY_PATH", "CUDA_VISIBLE_DEVICES", "LANG", "CUDA_HOME")
        if k in os.environ
    }
    env.update(
        PYTHONPATH=str(overlay),
        HOME=str(temp),
        TMPDIR=str(temp),
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        TOKENIZERS_PARALLELISM="false",
    )
    return env


def supervise(command, env, deadline, callback):
    # File-backed progress allows timeouts even when a native kernel never returns.
    with tempfile.TemporaryFile(mode="w+b") as log:
        proc = subprocess.Popen(
            command, env=env, stdout=log, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL
        )
        read = 0
        try:
            while True:
                exited = proc.poll() is not None
                chunk = os.pread(log.fileno(), 2**20, read)
                for line in chunk.splitlines(keepends=True):
                    if not line.endswith(b"\n"):
                        break
                    read += len(line)
                    try:
                        msg = json.loads(line)
                    except ValueError:
                        continue
                    callback(msg)
                if exited and len(chunk) < 2**20:
                    if proc.returncode:
                        raise RuntimeError(f"Vision process exited {proc.returncode}")
                    return
                time.sleep(min(0.2, remaining(deadline)))
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()


def consume(result, records, jobs, v, event):
    kind = event["event"]
    stats = result["resources"]
    for k in ("peak_rss_mib", "peak_reserved_mib", "peak_allocated_mib"):
        if k in event:
            stats[k] = max(stats.get(k, 0), event[k])
    if kind in ("before_init", "initialized"):
        stats[kind] = event
        if kind == "initialized":
            result["timings_s"]["initialization"] = event["initialization_s"]
            print("Model initialized · running synthetic image check", flush=True)
    elif kind == "stopped":
        result["warnings"].append(event["reason"])
    elif kind in ("generation", "failure"):
        i = event["job"]
        if not 0 <= i <= len(jobs):
            raise ValueError("Unexpected job ID")
        job = jobs[i - 1] if i else {"ids": [], "kind": "probe"}
        records.append(dict(event, frame_ids=job["ids"], kind=job["kind"]))
        if kind == "failure":
            result["warnings"].append(f"Group {i} · " + event["reason"])
            return
        times = result["timings_s"]
        for key in ("generation_s", "preprocessing_s", "validation_s"):
            target = "verification" if not i else key[:-2]
            times[target] = round(times.get(target, 0) + event[key], 4)
        info = inspect_response(event.get("syntax_prefix", "") + event["raw"], event.get("truncated", False))
        current = records[-1]
        current["validation"] = info
        fields = info["fields"]
        previous = next(
            (
                r["validation"]["fields"]
                for r in reversed(records[:-1])
                if r["job"] == i and "validation" in r
            ),
            {},
        )
        if previous:
            # An empty optional slot contains no evidence. Fill it, but never replace a reading.
            previous = {k: v for k, v in previous.items() if v}
            added = [key for key in fields if key not in previous]
            info["conflicting_fields"] = [
                k for k in fields if k in previous and fields[k] and fields[k] != previous[k]
            ]
            info["operations"].append(
                {"action": "keep original and fill gaps", "added": added, "retained": list(previous)}
            )
            fields = {**fields, **previous}
            if "description" in previous and all(e["reason"] == "required" for e in info["errors"]):
                info["valid"] = True

        current["nonempty_fields"] = sum(bool(v) for v in fields.values())
        current["valid"] = info["valid"]
        data = materialize(fields, allow_partial=job["kind"] in ("visual", "assisted"))
        if not data or not data["description"]:
            state = "incomplete" if data else "unavailable"
        elif event["attempt"] or info["ignored_fields"] or not info["valid"]:
            state = "recovered"
        else:
            state = "normalized" if info["normalized"] else "direct"
        current["recovery_status"] = state
        if not info["valid"]:
            result["warnings"].append(
                f"Group {i}, attempt {event['attempt'] + 1} · incomplete or invalid response, see semantic_raw.json"
            )
        if not i and not info["valid"]:
            data = None
        if data and previous:
            result["observations"] = [o for o in result["observations"] if o["id"] != f"v{i:04}"]
            if job["kind"] not in ("visual", "assisted", "probe"):
                result["experiments"] = [
                    o
                    for o in result.get("experiments", [])
                    if (o["kind"], o["frame_ids"]) != (job["kind"], job["ids"])
                ]
        if not i:
            result["verification"] = {
                "generation_completed": bool(event["raw"].strip()),
                "schema_valid": data is not None,
                "answer": data,
                "correctness": "unreviewed",
            }
        elif data and job["kind"] not in ("visual", "assisted"):
            result.setdefault("experiments", []).append(
                {"kind": job["kind"], "frame_ids": job["ids"], "times": job["times"], "answer": data}
            )
        elif data:
            result["observations"].append(dict(observation(v, job, data, i), recovery_status=state))

    elif kind == "progress":
        label = (
            "Synthetic generation and schema check"
            if not event["job"]
            else f"Group {event['job']}/{len(jobs)}"
        )
        print(label, "passed" if event["accepted"] else "unavailable", flush=True)


def run(report, root, cfg, kernel, session, drive=None):
    started = time.monotonic()
    deadline = started + cfg["timeout"]
    v = report["visual_evidence"]
    selected = {}
    name, rev, _size = MODELS[cfg["model"]]
    cuda = cfg["device"] == "cuda"
    result = {
        "schema_version": "1.0",
        "status": "unavailable",
        "configuration": cfg,
        "model": {
            "id": name,
            "revision": rev,
            "backend": "transformers 4.57.6",
            "device": cfg["device"],
            "quantization": cfg["quantization"],
            "compute": "float16" if cuda else "float32",
        },
        "warnings": [],
        "observations": [],
        "verification": None,
        "resources": {},
        "timings_s": {},
    }
    times = result["timings_s"]
    stats = result["resources"]
    jobs = []
    records = []
    phase = "preflight"
    try:
        selected = select(v, cfg)
        jobs = jobs_for(report, selected, cfg, root)
        print(
            f"{name} · selected {len(selected)} of {len(v['frames'])} frames · {len(jobs)} groups", flush=True
        )
        if not jobs:
            raise RuntimeError("No available frames")
        if cuda:
            stats["before_worker"] = gpu_stats()
            if not stats["before_worker"]:
                raise RuntimeError("No NVIDIA GPU detected. No CPU inference started.")
            print("GPU", stats["before_worker"], flush=True)
        cache = drive if cfg["cache"] == "drive" else session
        if not cache:
            raise RuntimeError("Drive storage was not authorized")
        cache.mkdir(parents=True, exist_ok=True)
        session.mkdir(parents=True, exist_ok=True)
        phase = "dependency setup"
        print("Checking optional dependencies", flush=True)
        start = time.monotonic()
        overlay = dependencies(kernel, session, cfg["quantization"] == "nf4", deadline)
        times["dependency_setup"] = round(time.monotonic() - start, 3)
        phase = "download"
        start = time.monotonic()
        weights = fetch(cache, cfg["model"], deadline, result["model"])
        times["download"] = round(time.monotonic() - start, 3)
        phase = "vision worker"
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / "plan.json"
            plan.write_text(json.dumps({"config": cfg, "weights": str(weights), "jobs": jobs}))

            def receive(event):
                consume(result, records, jobs, v, event)
                if event["event"] == "progress":
                    print(
                        f"Elapsed {time.monotonic() - started:.1f}s · peak allocated GPU MiB {stats.get('peak_allocated_mib', 'n/a')}",
                        flush=True,
                    )

            print("Initializing offline model", flush=True)
            supervise(
                [kernel, str(Path(__file__).with_name("vision_worker.py")), str(plan)],
                worker_env(overlay, tmp),
                deadline,
                receive,
            )
    except ValueError as exc:
        result["warnings"].append(str(exc) if phase == "preflight" else phase + " error")
    except (TimeoutError, subprocess.TimeoutExpired):
        result["warnings"].append(phase + " timeout")
    except (OSError, RuntimeError, subprocess.SubprocessError, KeyError, TypeError) as exc:
        result["warnings"].append(
            phase + " · " + (str(exc) if type(exc) is RuntimeError else type(exc).__name__)
        )
    finally:
        if cuda:
            stats["after_worker_exit"] = gpu_stats()
    observations = result["observations"]
    observations.sort(key=lambda o: (o["start_s"], o["id"]))
    result["coverage"] = coverage(v, selected, observations)
    latest = {r["job"]: r for r in records if r["job"]}
    incomplete = [o["id"] for o in observations if o["recovery_status"] == "incomplete"]
    if incomplete:
        result["warnings"].append("Missing description, partial evidence only · " + ", ".join(incomplete))
    if observations and not incomplete and all(r.get("validation", {}).get("valid") for r in latest.values()):
        result["status"] = (
            "complete" if len(observations) + len(result.get("experiments", [])) == len(jobs) else "partial"
        )
    elif observations:
        result["status"] = "partial"
    first = [r for r in records if r["kind"] == "visual" and r.get("attempt") == 0]
    result["first_pass"] = {
        "attempted_groups": len(first),
        "valid_groups": sum(bool(r.get("validation", {}).get("valid")) for r in first),
        "length_stops": sum(bool(r.get("truncated")) for r in first),
        "raw_json_groups": sum(bool(r.get("validation", {}).get("raw_json_valid")) for r in first),
        "schema_valid_groups": sum(bool(r.get("validation", {}).get("schema_valid")) for r in first),
        "normalized_groups": sum(bool(r.get("validation", {}).get("normalized")) for r in first),
        "normalized_valid_groups": sum(bool(r.get("validation", {}).get("normalized_valid")) for r in first),
        "nonempty_fields_by_group": [r.get("nonempty_fields", 0) for r in first],
    }
    result["final_groups"] = {
        status: sum(o["kind"] == "visual" and o["recovery_status"] == status for o in observations)
        for status in ("direct", "normalized", "recovered", "incomplete")
    }
    times["total_before_render"] = round(time.monotonic() - started, 3)
    validate(result, v)
    return result, records


def render(result):
    cov = result["coverage"]
    lines = [
        "## Semantic visual analysis",
        f"{result['model']['id']} · {result['status']}",
        (
            f"{cov['analyzed_frames']}/{cov['available_frames']} frames analyzed · "
            f"{cov['semantic_shot_pct']}% semantic shot coverage · {cov['extracted_shot_pct']}% extracted"
        ),
        "Fallible model observations. Check original frames. Context can conflict with the image.",
    ]
    if result.get("first_pass"):
        first = result["first_pass"]
        lines.append(
            f"First pass · {first['valid_groups']}/{first['attempted_groups']} valid groups · {first['normalized_groups']} normalized · {first['length_stops']} length stops"
        )
        lines.append(
            f"JSON parsed {first['raw_json_groups']} · strict schema {first['schema_valid_groups']} · valid after normalization {first['normalized_valid_groups']}"
        )
        lines.append("Final visual groups · " + json.dumps(result["final_groups"]))
    lines.extend(result["warnings"])
    for o in result["observations"]:
        lines.append(
            f"### {o['id']} · {o['kind']} · {o['start_s']:.3f}–{o['end_s']:.3f}s · "
            + ", ".join(o["frame_ids"])
        )
        lines.append("Observation · " + o["recovery_status"])
        lines.append("Sources · " + ", ".join(o["evidence_sources"]))
        # Quoted JSON strings in an indented code block keep generated Markdown inert.
        for k in PAYLOAD["properties"]:
            if o[k]:
                lines.append("    " + k + " = " + json.dumps(o[k], ensure_ascii=False))
        if o["possible_text_disagreement"]:
            lines.append("Compare visible text against the separate raw OCR observations.")
    lines.append("Stage seconds · " + json.dumps(result["timings_s"]))
    return "\n\n".join(lines)


def export(root, result, raw):
    start = time.monotonic()
    report = json.loads((root / "report.json").read_text())
    validate(result, report["visual_evidence"])
    text = render(result)
    result["timings_s"]["rendering"] = round(time.monotonic() - start, 5)
    report["semantic_evidence"] = result
    for name, obj in (
        ("semantic_raw.json", raw),
        ("semantic_evidence.json", result),
        ("report.json", report),
    ):
        tmp = root / ("." + name)
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
        tmp.replace(root / name)
    (root / "semantic_report.md").write_text(text, encoding="utf-8")
    with (root / "report.md").open("a", encoding="utf-8") as output:
        output.write("\n\n" + text + "\n")
    print(result["status"], result["coverage"]["analyzed_frames"], "semantic frames", flush=True)
    for warning in result["warnings"]:
        print(warning, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("kernel")
    parser.add_argument("options")
    parser.add_argument("--drive", type=Path)
    args = parser.parse_args()
    report = json.loads((args.root / "report.json").read_text())
    cfg = configure(json.loads(args.options))
    result, raw = run(
        report, args.root, cfg, args.kernel, Path.home() / ".cache" / "reel-vision-v1", args.drive
    )
    export(args.root, result, raw)


if __name__ == "__main__":
    main()
