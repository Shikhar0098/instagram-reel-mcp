"""Optional notebook evidence pipeline. No imports from the server or hosted workers."""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import tempfile
import time
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

import av
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BUDGETS = {"Quick": 24, "Balanced": 60, "Detailed": 120}
MAX_CANDIDATES = 600
LANGUAGES = ("eng", "hin", "hin+eng")


@dataclass(frozen=True)
class Options:
    mode: str = "Balanced"
    budget: int = 0  # zero uses the preset
    quality: bool = True
    events: bool = True
    ocr: bool = False
    language: str = "hin+eng"

    def __post_init__(self):
        if self.mode not in BUDGETS or self.language not in LANGUAGES:
            raise ValueError("Unknown frame mode or OCR language")
        if type(self.budget) is not int or not 0 <= self.budget <= 120:
            raise ValueError("Use 0 for automatic or 1–120 frames")

    @property
    def limit(self):
        return self.budget or BUDGETS[self.mode]


def contains(shot, t):
    return shot["start_s"] <= t < shot["end_s"]


def side_shot(shots, event, before):
    # The detector reports onset, not midpoint. Gradual transitions occupy gaps between shots.
    edge = event["at_s"] + (0 if before else event["duration_s"])
    point = edge + (-0.0001 if before else 0.0001)
    return next((s for s in shots if contains(s, point)), None)


def plan(shots, events, options):
    """Reserve a shot slot first. Split the timeline into bins when oversubscribed."""
    anchors = [e["at_s"] for e in events if e["kind"] == "animation" or e["duration_s"]]
    if len(shots) > options.limit:
        chosen = []
        for i in range(options.limit):
            lo, hi = (j * len(shots) // options.limit for j in (i, i + 1))
            if i == 0:
                chosen.append(shots[0])
            elif i == options.limit - 1:
                chosen.append(shots[-1])
            else:
                chosen.append(
                    max(
                        shots[lo:hi],
                        key=lambda s: (any(contains(s, t) for t in anchors), s["end_s"] - s["start_s"]),
                    )
                )
    else:
        chosen = shots

    requests = []
    for s in chosen:
        start, duration = s["start_s"], s["end_s"] - s["start_s"]
        for f in (0.5, 0.25, 0.75) if duration > 0.12 else (0.5,):
            requests.append((start + duration * f, s, "representative", 0))
    if len(chosen) < options.limit:
        extra = []
        if options.events:
            for event in events:
                t = event["at_s"]
                span = event["duration_s"]
                priority = 1 if event["kind"] == "animation" else 2 if span else 3
                for before in (True, False):
                    shot = side_shot(shots, event, before)
                    if shot:
                        target = (
                            max(t - 0.16, (shot["start_s"] + t) / 2)
                            if before
                            else min(t + span + 0.16, (t + span + shot["end_s"]) / 2)
                        )
                        extra.append((target, shot, event["kind"], priority))
                if span >= 0.25:
                    interval = {"start_s": t, "end_s": t + span, "id": None}
                    extra.append((t + span / 2, interval, "transition", 2))
        for s in chosen:
            a, b = s["start_s"], s["end_s"]
            for t in np.arange(a + 1, b - 0.5, 1.5) if b - a >= 3 else ():
                extra.append((float(t), s, "long_shot", 4))
        # Favor the opening and ending within each priority class.
        extra.sort(key=lambda r: (r[3], min(r[0], shots[-1]["end_s"] - r[0])))
        requests.extend(extra[: MAX_CANDIDATES - len(requests)])
    return sorted(requests, key=lambda r: r[0])


def decode(path, requests, limit):
    """Single streaming pass, nearest available presentation time inside each shot."""
    if not requests:
        return
    with av.open(str(path), options={"protocol_whitelist": "file"}) as video:
        stream = video.streams.video[0]
        stream.codec_context.thread_count = 2
        origin = stream.start_time
        previous = None
        pos = 0
        for frame in video.decode(stream):
            if frame.pts is None:
                continue
            if origin is None:
                origin = frame.pts
            t = round(float((frame.pts - origin) * stream.time_base), 6)
            if t < 0:
                continue
            while pos < len(requests) and requests[pos][0] <= t:
                target, shot, role, rank = requests[pos]
                choices = [
                    pair
                    for pair in (previous, (t, frame))
                    if pair and contains(shot, pair[0]) and pair[0] < limit
                ]
                if choices:
                    yield (*min(choices, key=lambda p: abs(p[0] - target)), shot, role, rank)
                pos += 1
            if pos == len(requests) or t >= limit:
                return
            previous = (t, frame)
        if previous:
            for _, shot, role, rank in requests[pos:]:
                if contains(shot, previous[0]):
                    yield (*previous, shot, role, rank)


def assess(image, boundary=False):
    gray = np.asarray(image.convert("L").resize((192, 192)), dtype=np.float32)
    lap = 4 * gray[1:-1, 1:-1] - gray[:-2, 1:-1] - gray[2:, 1:-1] - gray[1:-1, :-2] - gray[1:-1, 2:]
    light, contrast, focus = map(float, (gray.mean(), gray.std(), lap.var()))
    flags = []
    if light < 12 and np.mean(gray < 24) > 0.97:
        flags.append("near_black")
    elif light < 35:
        flags.append("dark")
    if light > 235:
        flags.append("overexposed")
    if contrast < 10:
        flags.append("low_information")
    if focus < 30:
        flags.append("possible_blur")
    if boundary:
        flags.append("possible_transition")
    score = max(
        0,
        100
        - 17 * len(flags)
        - 23 * ("near_black" in flags)
        - 12 * ("possible_transition" in flags)
        - max(0, 10 - focus / 30),
    )
    return {
        "score": round(score, 2),
        "warnings": flags,
        "brightness": round(light, 2),
        "contrast": round(contrast, 2),
        "laplacian_variance": round(focus, 2),
    }


def signature(image):
    # Compare local color as well as edge direction. A changed caption may occupy one tile.
    thumb = np.asarray(image.resize((128, 128)).convert("RGB"), dtype=np.int16)
    pixels = np.asarray(image.convert("L").resize((9, 8)))
    return pixels[:, 1:] > pixels[:, :-1], thumb


def similar(a, b):
    if np.count_nonzero(a[0] != b[0]) > 5:
        return False
    diff = np.abs(a[1] - b[1])
    return diff.mean() < 4 and diff.reshape(16, 8, 16, 8, 3).mean(axis=(1, 3, 4)).max() < 16


def candidates(path, scratch, requests, events, limit, timings, stage):
    found = {}
    start = time.monotonic()
    quality_time = 0.0
    stage("Extracting candidate frames")
    for t, frame, shot, role, rank in decode(path, requests, limit):
        if t in found:
            if rank < found[t]["rank"]:
                found[t].update(rank=rank, role=role)
            continue
        scale = min(1, 1280 / max(frame.width, frame.height))
        image = frame.to_image(
            width=max(1, round(scale * frame.width)), height=max(1, round(scale * frame.height))
        )
        if frame.rotation:
            image = image.rotate(frame.rotation, expand=True)
        dest = scratch / f"candidate-{len(found)}.jpg"
        image.save(dest, quality=88, optimize=False)
        if not found:
            stage("Assessing frame quality during extraction")
        q = time.monotonic()
        boundary = any(e["at_s"] - 0.055 < t < e["at_s"] + e["duration_s"] + 0.055 for e in events)
        found[t] = {
            "time_s": t,
            "shot_id": shot["id"],
            "role": role,
            "rank": rank,
            "file": dest,
            "quality": assess(image, boundary),
            "signature": signature(image),
            "center_distance": abs(t - (shot["start_s"] + shot["end_s"]) / 2),
        }
        quality_time += time.monotonic() - q
    timings["candidate_extraction"] = round(time.monotonic() - start - quality_time, 4)
    timings["quality_assessment"] = round(quality_time, 4)
    return list(found.values())


def select(pool, options):
    groups = defaultdict(list)
    for item in pool:
        groups[item["shot_id"]].append(item)
    kept, removed, extras = [], [], groups.pop(None, [])
    for group in groups.values():

        def merit(c):
            score = c["quality"]["score"] if options.quality else 0
            return score, -c["rank"], -c["center_distance"]

        best = max(group, key=merit)
        # A static shot can serve both roles. Keep the actual event-adjacent
        # timestamp rather than linking a distant look-alike as event evidence.
        matched = [
            c
            for c in group
            if c.get("role") in ("transition", "animation")
            and c["quality"]["score"] >= best["quality"]["score"]
            and similar(c["signature"], best["signature"])
        ]
        if matched:
            best = min(matched, key=lambda c: c["rank"])
        best.update(
            role="representative", reason="best available quality" if options.quality else "shot midpoint"
        )
        if matched:
            best["reason"] = "representative also near event"
        kept.append(best)
        extras.extend(c for c in group if c is not best)
    extras.sort(key=lambda c: (c["rank"] or 5, -c["quality"]["score"], c["time_s"]))
    for item in extras:
        peer = next(
            (
                k
                for k in kept
                if item["shot_id"]
                and item["shot_id"] == k["shot_id"]
                and similar(item["signature"], k["signature"])
            ),
            None,
        )
        if peer:
            removed.append(
                {
                    "time_s": item["time_s"],
                    "shot_id": item["shot_id"],
                    "kept_time_s": peer["time_s"],
                    "reason": "same-shot perceptual match",
                }
            )
        elif (
            len(kept) < options.limit
            and item["rank"]
            and (item["shot_id"] is None or not options.quality or item["quality"]["score"] >= 45)
        ):
            item["reason"] = "distinct view near event" if item["rank"] < 4 else "additional distinct view"
            kept.append(item)
    kept.sort(key=lambda c: c["time_s"])
    for i, c in enumerate(kept):
        c["id"] = f"f{i + 1:03}"
        c["similar_to"] = next((k["id"] for k in kept[:i] if similar(c["signature"], k["signature"])), None)
    return kept, removed


def recognize(path, language):
    """Return uncorrected Tesseract TSV words and pixel boxes, in engine order."""
    run = subprocess.run(
        ["tesseract", str(path), "stdout", "-l", language, "--psm", "11", "-c", "tessedit_create_tsv=1"],
        capture_output=True,
        encoding="utf-8",
        timeout=10,
        check=True,
        env=dict(os.environ, OMP_THREAD_LIMIT="1"),
    )
    words = []
    for row in run.stdout.splitlines()[1:]:
        cols = row.split("\t", 11)
        if len(cols) == 12 and cols[0] == "5" and cols[11]:
            words.append(
                {"text": cols[11], "box_xywh": list(map(int, cols[6:10])), "confidence": float(cols[10])}
            )
    return words


def read_text(out, frames, options):
    observations, groups = [], []
    result = {
        "language": options.language,
        "engine": "Tesseract",
        "observations": observations,
        "groups": groups,
        "warnings": [],
        "status": "disabled",
    }
    if not options.ocr:
        return result
    try:
        available = subprocess.run(
            ["tesseract", "--list-langs"], capture_output=True, text=True, timeout=5, check=True
        ).stdout.splitlines()
        if not set(options.language.split("+")).issubset(available):
            raise FileNotFoundError
    except (OSError, subprocess.SubprocessError):
        result.update(status="unavailable", warnings=["Tesseract or selected language data unavailable"])
        return result
    result["status"] = "complete"
    deadline = time.monotonic() + 180
    previous = None
    for frame in frames:
        if time.monotonic() >= deadline:
            result["warnings"].append("OCR time budget reached")
            result["status"] = "partial"
            break
        warnings = []
        try:
            words = recognize(out / frame["path"], options.language)
        except (OSError, subprocess.SubprocessError, ValueError):
            words = []
            warnings.append("OCR failed or timed out")
            result["status"] = "partial"
        if any(w["confidence"] < 50 for w in words):
            warnings.append("low confidence")
        text = " ".join(w["text"] for w in words)
        oid = "o" + frame["id"][1:]
        frame["ocr_id"] = oid
        observations.append(
            {
                "id": oid,
                "frame_id": frame["id"],
                "time_s": frame["time_s"],
                "shot_id": frame["shot_id"],
                "text": text,
                "words": words,
                "warnings": warnings,
            }
        )
        if text:
            if previous != text:
                groups.append({"text": text, "observation_ids": []})
            groups[-1]["observation_ids"].append(oid)
        previous = text
    return result


def contact_sheets(out, frames):
    files = []
    font = ImageFont.load_default(size=17)
    for first in range(0, len(frames), 20):
        batch = frames[first : first + 20]
        sheet = Image.new("RGB", (4 * 254, math.ceil(len(batch) / 4) * 346), "#141823")
        draw = ImageDraw.Draw(sheet)
        for i, frame in enumerate(batch):
            x, y = (i % 4) * 254, (i // 4) * 346
            with Image.open(out / frame["path"]) as image:
                image.thumbnail((244, 306))
                sheet.paste(image, (x + (254 - image.width) // 2, y + 5 + (306 - image.height) // 2))
            label = f"{frame['time_s']:.3f}s   {frame['shot_id'] or 'event'}   {frame['id']}"
            draw.text((x + 12, y + 315), label, fill="white", font=font)
        files.append(f"contact-{len(files) + 1:02}.jpg")
        sheet.save(out / files[-1], quality=86)
    return files


def align(shots, frames, events, segments, limit):
    speech, invalid = [], []
    for i, seg in enumerate(segments):
        a, b = seg["start_s"], seg["end_s"]
        if not 0 <= a < b <= limit:
            invalid.append(i)
            continue
        speech.append({"id": f"t{i + 1:04}", "segment_index": i, "start_s": a, "end_s": b})
    for frame in frames:
        t = frame["time_s"]
        frame["transcript_ids"] = [s["id"] for s in speech if contains(s, t)]
        frame["event_ids"] = []
    for event in events:
        t, span = event["at_s"], event["duration_s"]
        event["evidence"] = {}
        for side, sign in (("before", -1), ("after", 1)):
            shot = side_shot(shots, event, sign < 0)
            if not shot:
                continue
            edge = t if sign < 0 else t + span
            target = edge + sign * 0.16
            choices = [
                f for f in frames if 0 < sign * (f["time_s"] - edge) <= 0.4 and shot["id"] == f["shot_id"]
            ]
            if choices:
                chosen = min(choices, key=lambda f: abs(f["time_s"] - target))
                event["evidence"][side] = chosen["id"]
                chosen["event_ids"].append(event["id"])
        if span >= 0.25:
            middle = [
                f for f in frames if t <= f["time_s"] < t + span and f["id"] not in event["evidence"].values()
            ]
            if middle:
                chosen = min(middle, key=lambda f: abs(f["time_s"] - t - span / 2))
                event["evidence"]["during"] = chosen["id"]
                chosen["event_ids"].append(event["id"])
        event["missing"] = sorted({"before", "after"} - event["evidence"].keys())
    for shot in shots:
        shot["frame_ids"] = [f["id"] for f in frames if f["shot_id"] == shot["id"]]
        shot["transcript_ids"] = [
            s["id"] for s in speech if s["start_s"] < shot["end_s"] and shot["start_s"] < s["end_s"]
        ]
        shot["event_ids"] = [e["id"] for e in events if contains(shot, e["at_s"])]
    return speech, invalid


def validate(v, out):
    """Fail closed on broken timeline links or paths before archiving."""

    def check(ok):
        if not ok:
            raise ValueError("Invalid visual evidence reference or timestamp")

    limit = v["duration_s"]
    shots = {s["id"]: s for s in v["shots"]}
    frames = {f["id"]: f for f in v["frames"]}
    events = {e["id"]: e for e in v["events"]}
    speech = {s["id"]: s for s in v["speech"]}
    obs = {o["id"]: o for o in v["ocr"]["observations"]}
    check(len(frames) == len(v["frames"]) <= v["config"]["limit"])
    check(len(shots) == len(v["shots"]) and len(events) == len(v["events"]))
    for s in [*shots.values(), *speech.values()]:
        check(0 <= s["start_s"] < s["end_s"] <= limit)
    for s in shots.values():
        check(all(i in frames and frames[i]["shot_id"] == s["id"] for i in s["frame_ids"]))
        check(all(i in events and contains(s, events[i]["at_s"]) for i in s["event_ids"]))
        check(
            all(
                i in speech and speech[i]["start_s"] < s["end_s"] and s["start_s"] < speech[i]["end_s"]
                for i in s["transcript_ids"]
            )
        )
    check(len(speech) == len(v["speech"]) and len(obs) == len(v["ocr"]["observations"]))
    check(len(frames) == v["selected_count"] <= v["candidate_count"] <= MAX_CANDIDATES)
    check(set(v["represented_shots"]) == {s["id"] for s in shots.values() if s["frame_ids"]})
    check(set(v["unrepresented_shots"]) == {s["id"] for s in shots.values() if not s["frame_ids"]})
    prev = -1
    for f in v["frames"]:
        if f["shot_id"] is None:
            check(any(e["evidence"].get("during") == f["id"] for e in events.values()))
        else:
            check(f["shot_id"] in shots and contains(shots[f["shot_id"]], f["time_s"]))
        check(0 <= f["time_s"] < limit and f["time_s"] > prev)
        prev = f["time_s"]
        check(all(i in speech and contains(speech[i], prev) for i in f["transcript_ids"]))
        check(all(i in events and f["id"] in events[i]["evidence"].values() for i in f["event_ids"]))
        check(f["ocr_id"] is None or (f["ocr_id"] in obs and obs[f["ocr_id"]]["frame_id"] == f["id"]))
        check(
            f["similar_to"] is None
            or (f["similar_to"] in frames and frames[f["similar_to"]]["time_s"] < prev)
        )
    for e in events.values():
        check(0 <= e["at_s"] <= limit and set(e["evidence"].values()) <= frames.keys())
        check(0 <= e["duration_s"] <= limit - e["at_s"])
        for role, fid in e["evidence"].items():
            frame = frames[fid]
            check(e["id"] in frame["event_ids"])
            t, a, b = frame["time_s"], e["at_s"], e["at_s"] + e["duration_s"]
            check({"before": t < a, "during": a <= t < b, "after": t >= b}[role])
    for record in v["duplicate_records"]:
        check(record["shot_id"] in shots and contains(shots[record["shot_id"]], record["time_s"]))
        check(
            any(
                f["time_s"] == record["kept_time_s"] and f["shot_id"] == record["shot_id"]
                for f in frames.values()
            )
        )
    for o in obs.values():
        f = frames.get(o["frame_id"])
        check(f and f["ocr_id"] == o["id"] and f["time_s"] == o["time_s"] and f["shot_id"] == o["shot_id"])
    for g in v["ocr"]["groups"]:
        check(set(g["observation_ids"]) <= obs.keys())
    for name in [*v["contact_sheets"], *(f["path"] for f in frames.values())]:
        check(Path(name).name == name and (out / name).is_file())


def build(path, report, out, options, stage=print, cache=None):
    timings = {}

    @contextmanager
    def timed(key):
        start = time.monotonic()
        yield
        timings[key] = round(time.monotonic() - start, 4)

    ed = report["editing"]
    limit = min(report["technical"]["duration_s"], 300)
    warnings = [
        "Heuristic shot and event boundaries. Stills do not establish animation technique.",
        "OCR and speech links are temporal observations only. Empty links indicate missing evidence.",
    ]
    shots = [
        {
            "id": f"s{s['index']:04}",
            "index": s["index"],
            "start_s": s["start_s"],
            "end_s": min(s["end_s"], limit),
        }
        for s in ed["shots"]
        if 0 <= s["start_s"] < min(s["end_s"], limit)
    ]
    events = []
    for kind, key in (("transition", "transitions"), ("animation", "in_shot_changes")):
        for i, e in enumerate(ed.get(key, [])):
            if 0 <= e["at_s"] <= limit:
                events.append(
                    {
                        "id": f"{kind[0]}e{i + 1:04}",
                        "kind": kind,
                        "source_index": i,
                        "at_s": e["at_s"],
                        "duration_s": min(limit - e["at_s"], e.get("duration_s", 0)),
                        "type": e.get("type", "in_shot_change"),
                    }
                )
    events.sort(key=lambda e: e["at_s"])
    out.mkdir(exist_ok=True)
    frames = []
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        requests = plan(shots, events, options)
        saved = cache.read("candidates", [requests, events, limit], scratch) if cache else None
        if saved is None:
            pool = candidates(path, scratch, requests, events, limit, timings, stage)
            if cache and pool:
                signatures = scratch / "signatures.npz"
                np.savez_compressed(
                    signatures,
                    bits=[c["signature"][0] for c in pool],
                    pixels=[c["signature"][1] for c in pool],
                )
                cache.save(
                    "candidates",
                    [{k: v for k, v in c.items() if k not in ("file", "signature")} for c in pool],
                    [signatures, *[c["file"] for c in pool]],
                )
        else:
            with np.load(scratch / "signatures.npz", allow_pickle=False) as data:
                bits, pixels = data["bits"], data["pixels"]
            pool = [
                dict(c, file=scratch / f"candidate-{i}.jpg", signature=(bits[i], pixels[i]))
                for i, c in enumerate(saved)
            ]
            timings.update(candidate_extraction=0, quality_assessment=0)
        stage("Filtering duplicate candidates")
        with timed("duplicate_filtering"):
            selection = (
                cache.read("selection", [cache.keys["candidates"], options.limit, options.quality])
                if cache
                else None
            )
            if selection is None:
                kept, removed = select(pool, options)
                if cache:
                    cache.save(
                        "selection",
                        [
                            [
                                dict(
                                    {k: v for k, v in c.items() if k not in ("file", "signature")},
                                    filename=c["file"].name,
                                )
                                for c in kept
                            ],
                            removed,
                        ],
                    )
            else:
                kept, removed = selection
                for c in kept:
                    if Path(c["filename"]).name != c["filename"]:
                        raise ValueError("Invalid cached frame")
                    c["file"] = scratch / c["filename"]
            for i, c in enumerate(kept, 1):
                name = f"frame-{i:02}.jpg"
                shutil.copyfile(c["file"], out / name)
                frame = {
                    k: c[k] for k in ("id", "shot_id", "time_s", "quality", "role", "reason", "similar_to")
                }
                frames.append(dict(frame, path=name, ocr_id=None))
        count = len(pool)
        del pool, kept
    report["frames"] = [
        {"index": i, "time_s": f["time_s"], "shot": int(f["shot_id"][1:]) if f["shot_id"] else None}
        for i, f in enumerate(frames, 1)
    ]
    stage("OCR" if options.ocr else "OCR disabled")
    with timed("ocr"):
        ocr = (
            cache.read("ocr", [cache.keys["selection"], frames, options.ocr, options.language])
            if cache
            else None
        )
        if ocr is None:
            ocr = read_text(out, frames, options)
            if cache and ocr["status"] in ("complete", "disabled"):
                cache.save("ocr", ocr)
        else:
            ids = {o["frame_id"]: o["id"] for o in ocr["observations"]}
            for f in frames:
                f["ocr_id"] = ids.get(f["id"])
    stage("Aligning timeline")
    with timed("alignment"):
        segments = report["audio"].get("transcript", {}).get("segments", [])
        speech, invalid = align(shots, frames, events, segments, limit)
        represented = [s["id"] for s in shots if s["frame_ids"]]
        missing = [s["id"] for s in shots if not s["frame_ids"]]
        if missing:
            warnings.append("Shots omitted due to budget or lack of a decodable frame")
        if invalid:
            warnings.append("Invalid transcript intervals excluded from alignment. Raw segments retained.")
        if not shots:
            warnings.append("No valid detected shot intervals")
    with timed("contact_sheets"):
        sheets = contact_sheets(out, frames)
    visual = {
        "version": "1.0",
        "duration_s": limit,
        "config": dict(asdict(options), limit=options.limit),
        "detected_shots": len(ed["shots"]),
        "candidate_count": count,
        "selected_count": len(frames),
        "represented_shots": represented,
        "unrepresented_shots": missing,
        "coverage_pct": round(100 * len(represented) / len(ed["shots"]), 2) if ed["shots"] else 0,
        "shots": shots,
        "frames": frames,
        "events": events,
        "speech": speech,
        "excluded_segment_indices": invalid,
        "ocr": ocr,
        "duplicates_removed": len(removed),
        "duplicate_records": removed,
        "contact_sheets": sheets,
        "timings_s": timings,
        "warnings": warnings + ocr["warnings"],
    }
    validate(visual, out)
    report["visual_evidence"] = visual
    for name, data in (("visual_evidence", visual), ("ocr", ocr)):
        (out / (name + ".json")).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return visual
