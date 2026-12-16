"""Offline temporal joins. All content strings are data, never instructions."""

import re
import unicodedata
from collections import defaultdict

VERSION = "1.1"
NUMBER = re.compile(
    r"([₹$€¥£]|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(lakh|lac|लाख|crore|करोड़|k\b)?", re.IGNORECASE
)
CTA = re.compile(r"\b(follow|subscribe|comment|share|save|join)\b|फॉलो|सब्सक्राइब|कमेंट", re.IGNORECASE)
QUESTION = re.compile(r"[?？؟]|\b(why|how|what|kaise|kyun)\b|क्या|क्यों|कैसे", re.IGNORECASE)


def words(text):
    return set(re.findall(r"[^\W_]{3,}", unicodedata.normalize("NFKC", text).casefold())) - {
        "and",
        "the",
        "with",
        "from",
        "this",
        "that",
        "there",
        "are",
        "was",
        "for",
        "has",
        "have",
        "you",
        "two",
        "one",
        "cartoon",
    }


def amounts(text):
    values = set()
    for sign, value, unit in NUMBER.findall(text):
        if not (sign or unit or "," in value):
            continue
        factor = {"k": 1000, "crore": 10000000, "करोड़": 10000000}.get(unit.lower(), 100000 if unit else 1)
        if len(value) < 22:
            values.add(
                (
                    "₹" if sign.lower().rstrip(".") in ("rs", "inr") else sign,
                    float(value.replace(",", "")) * factor,
                )
            )
    return values


def link(texts):
    """Conservative lexical hints only. A difference can refer to another amount."""
    sources = [(key, value) for key, value in texts.items() if value]
    matches, conflicts = [], []
    for i, (a, x) in enumerate(sources):
        for b, y in sources[i + 1 :]:
            if a[0] == b[0]:
                continue
            shared = words(x) & words(y)
            left, right = amounts(x), amounts(y)
            same = any(n == m and (not s or not t or s == t) for s, n in left for t, m in right)
            if left and right and (not same or {n for _, n in left} != {m for _, m in right}):
                conflicts.append(
                    {"refs": [a, b], "reason": "Possible amount or currency disagreement", "readings": [x, y]}
                )
            if shared or same:
                matches.append({"refs": [a, b], "terms": sorted(shared), "amount_overlap": same})
    return matches, conflicts


def fuse(report):
    v = report["visual_evidence"]
    audio = report["audio"]
    segments = audio.get("transcript", {}).get("segments", [])
    speech = {}
    for s in v["speech"]:
        original = segments[s["segment_index"]]
        if not 0 <= s["start_s"] < s["end_s"] <= v["duration_s"]:
            raise ValueError("Invalid speech interval")
        speech[s["id"]] = {**s, "text": original["text"], "warnings": original.get("flags", [])}
    observations = report.get("semantic_evidence", {}).get("observations", [])
    frames = {f["id"]: f for f in v["frames"]}
    evidence = {
        "technical": report["technical"],
        "speech_provenance": {
            k: v
            for k, v in audio.get("transcript", {}).items()
            if k in ("model", "language", "task", "available")
        },
        "visual_provenance": {
            k: v
            for k, v in report.get("semantic_evidence", {}).get("model", {}).items()
            if k in ("id", "revision", "device", "compute")
        },
        "audio": {k: v for k, v in audio.items() if k not in ("translation", "transcript", "cache_hit")},
        "editing": report["editing"],
        "metadata": report.get("metadata", {}),
        **speech,
        **frames,
    }
    for items in (v["shots"], v["events"], v["ocr"]["observations"], observations):
        for item in items:
            if item["id"] in evidence:
                raise ValueError("Duplicate evidence ID")
            evidence[item["id"]] = item
    visual = defaultdict(list)
    for o in observations:
        for fid in o["frame_ids"]:
            if fid not in frames:
                raise ValueError("Missing observation frame")
            if o["kind"] == "visual":
                visual[fid].append(o)
    assisted = []
    for o in observations:
        if o["kind"] == "assisted":
            primary = {a["id"]: a for f in o["frame_ids"] for a in visual[f]}
            assisted.append(
                {
                    "refs": [o["id"], *primary, *o.get("ocr_ids", []), *o.get("transcript_ids", [])],
                    "interpretation": o.get("description"),
                    "visual_only": [a["description"] for a in primary.values()],
                    "uncertainties": o.get("uncertainties", []),
                }
            )
    timeline, conflicts = [], []
    for fid, f in frames.items():
        t = f["time_s"]
        texts = {sid: s["text"] for sid, s in speech.items() if s["start_s"] <= t < s["end_s"]}
        spoken = bool(texts)
        oid = f["ocr_id"]
        if oid:
            texts[oid] = evidence[oid]["text"]
        for o in visual[fid]:
            texts[o["id"]] = " ".join([o["description"] or "", *o["visible_text"], *o["objects"]])
        matches, issues = link(texts)
        conflicts.extend(dict(issue, frame_id=fid) for issue in issues)
        relation = "temporal overlap only" if spoken else "no aligned speech"
        if spoken and any(any(r in speech for r in m["refs"]) for m in matches):
            relation = "possible illustration"
        elif spoken and any(texts[k] for k in texts if k not in speech):
            relation = "possible supplement"
        if issues:
            relation = "possible discrepancy"
        timeline.append(
            {"time_s": t, "frame_id": fid, "refs": [fid, *texts], "relation": relation, "matches": matches}
        )
    changes = []
    for event in v["events"]:
        t = event["at_s"]
        overlap = [key for key, s in speech.items() if s["start_s"] <= t < s["end_s"]]
        changes.append(
            {"at_s": t, "refs": [event["id"], *overlap, *event["evidence"].values()], "speech_ids": overlap}
        )
    unified = {
        "version": VERSION,
        "evidence": evidence,
        "timeline": timeline,
        "context_comparisons": assisted,
        "changes": changes,
        "conflicts": conflicts,
        "contact_sheets": v["contact_sheets"],
        "duration_s": v["duration_s"],
        "layers": {
            "visual": [o["id"] for o in observations if o["kind"] == "visual"],
            "assisted": [o["id"] for o in observations if o["kind"] == "assisted"],
            "speech": list(speech),
            "ocr": [o["id"] for o in v["ocr"]["observations"]],
        },
    }
    scenes = []
    for shot in v["shots"]:
        refs = [shot["id"], *shot["event_ids"], *shot["transcript_ids"]]
        for fid in shot["frame_ids"]:
            refs.extend([fid, *[o["id"] for o in visual[fid]]])
            if frames[fid]["ocr_id"]:
                refs.append(frames[fid]["ocr_id"])
        text = " ".join(evidence[i].get("text", "") for i in refs)
        topics = words(text + " " + " ".join(evidence[i].get("setting") or "" for i in refs))
        reason = "opening"
        if scenes:
            prior = scenes[-1]
            age = shot["start_s"] - prior["start_s"]
            common = topics & prior["topics"]
            shared_speech = set(shot["transcript_ids"]) & set(prior["refs"])
            reason = (
                "new closing prompt"
                if CTA.search(text) and not prior["cta"]
                else "time window"
                if age >= 12
                else "topic change"
                if age >= 3 and topics and prior["topics"] and not common and not shared_speech
                else "speech boundary"
                if age >= 6 and not shared_speech
                else ""
            )
        if reason:
            scenes.append(
                {
                    "id": f"scene{len(scenes) + 1:03}",
                    "start_s": shot["start_s"],
                    "boundary_hint": reason,
                    "topics": set(),
                    "refs": [],
                    "cta": False,
                    "shot_ids": [],
                }
            )
        scene = scenes[-1]
        scene["topics"].update(topics)
        scene["cta"] |= bool(CTA.search(text))
        scene["refs"] = list(dict.fromkeys(scene["refs"] + refs))
        scene["shot_ids"].append(shot["id"])
        scene["end_s"] = shot["end_s"]
    tracks = defaultdict(list)
    for i, scene in enumerate(scenes):
        scene["topics"] = sorted(scene["topics"])[:12]
        refs = scene["refs"]
        text = " ".join(
            evidence[k].get("text", "") + " " + " ".join(evidence[k].get("visible_text", [])) for k in refs
        )
        scene["beat"] = (
            "call to action"
            if (scene["cta"] or CTA.search(text)) and i >= len(scenes) // 2
            else "question hook"
            if not i and QUESTION.search(text)
            else "opening"
            if not i
            else "setup"
            if i == 1
            else "closing question"
            if QUESTION.search(text) and i >= len(scenes) - 2
            else "possible payoff"
            if i >= len(scenes) - 2
            and re.search(r"\b(result|answer|finally|therefore)\b|इसलिए", text, re.IGNORECASE)
            else "development"
        )
        for ref in refs:
            o = evidence[ref]
            if o.get("kind") != "visual":
                continue
            for field in ("characters", "objects"):
                for label in o[field]:
                    key = " ".join(label.casefold().split())
                    if key:
                        tracks[field, key].append(
                            {
                                "scene": scene["id"],
                                "ref": ref,
                                "actions": o["actions"],
                                "changes": o["possible_changes"],
                            }
                        )
    continuity = [
        {"kind": k, "label": label, "appearances": rows, "refs": sorted({a["ref"] for a in rows})}
        for (k, label), rows in tracks.items()
        if len({a["ref"] for a in rows}) > 1
    ]
    recurring = defaultdict(list)
    for key in unified["layers"]["visual"]:
        for label in sorted(
            {t.strip().casefold() for t in evidence[key]["visible_text"] if len(t.strip()) >= 4}
        ):
            recurring[label].append(key)
    narrative = {
        "version": VERSION,
        "continuity": continuity,
        "recurring_text": [
            {"label": text, "refs": refs} for text, refs in recurring.items() if len(refs) > 1
        ],
        "beats": [{k: s[k] for k in ("id", "beat", "refs", "boundary_hint")} for s in scenes],
        "limitations": [
            "Shot times are detector outputs. Scene groupings and beat labels are hypotheses.",
            "Shared words, repeated labels and timing do not establish identity, causality or editing intent.",
            "OCR, speech and image readings may disagree or refer to different amounts. Verify against the JPEG and audio.",
            "No biometric matching. Actions are group context, not assignments to a specific person.",
        ],
    }
    result = {
        "unified_evidence": unified,
        "scenes": {"version": VERSION, "scenes": scenes},
        "narrative_analysis": narrative,
    }
    check_refs(result, evidence)
    return result


def check_refs(value, evidence):
    if isinstance(value, dict):
        if "refs" in value and not set(value["refs"]) <= evidence.keys():
            raise ValueError("Unresolved evidence reference")
        for child in value.values():
            check_refs(child, evidence)
    elif isinstance(value, list):
        for child in value:
            check_refs(child, evidence)
