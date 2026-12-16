"""Evidence-linked editorial report with inert quotations and original production suggestions."""

import json

from .fusion import amounts, check_refs

TITLES = [
    "Executive summary",
    "Metadata and content category",
    "Opening hook",
    "Scene breakdown",
    "Script and storytelling progression",
    "Characters and objects",
    "Style, framing, light and composition",
    "Color, graphics and text",
    "Editing rhythm",
    "Transitions and camera movement",
    "Animation and in-shot changes",
    "Voiceover, speech and audio",
    "Music and effects",
    "Engagement and calls to action",
    "Strengths and risks",
    "Original production workflow",
    "Accessible tools",
    "Alternative script and storyboard",
    "References and uncertainties",
]


def generate(bundle, detail="full"):
    if detail not in ("full", "compact"):
        raise ValueError("Invalid report detail")
    u = bundle["unified_evidence"]
    e = u["evidence"]
    scenes = bundle["scenes"]["scenes"]
    n = bundle["narrative_analysis"]
    ed = e["editing"]
    sections = [{"title": t, "items": []} for t in TITLES]

    def add(index, text, refs, kind="measurement", quote=None):
        sections[index - 1]["items"].append({"text": text, "refs": refs, "kind": kind, "source_data": quote})

    ids = u["layers"]["visual"]
    speech = u["layers"]["speech"]
    add(
        1,
        f"{u['duration_s']:.2f} seconds analyzed across {len(ed['shots'])} shots and {len(scenes)} inferred scenes. {len(ids)} visual groups and {len(speech)} aligned speech segments.",
        ["technical", "editing"],
    )
    if ids:
        add(
            1,
            "First and last sampled views",
            [ids[0], ids[-1]],
            "model observation",
            [e[k]["description"] for k in dict.fromkeys((ids[0], ids[-1]))],
        )
    add(2, "Source properties", ["metadata", "technical"], quote=[e["metadata"], e["technical"]])
    illustrated = [
        k
        for k in ids
        if any(x in str(e[k]["style"]).casefold() for x in ("cartoon", "illustrat", "animated"))
    ]
    add(
        2,
        "Possible illustrated short" if illustrated else "Topic and genre unverified",
        illustrated[:3] or ["technical"],
        "inference",
    )
    monetary = [k for k in ids if any(amounts(t) for t in e[k]["visible_text"])]
    if len(monetary) >= 2:
        add(
            2,
            "Repeated amounts suggest a financial theme. The readings do not establish a transaction.",
            monetary,
            "inference",
            [e[k]["visible_text"] for k in monetary],
        )
    if scenes:
        add(
            1,
            "Proposed progression · " + " → ".join(dict.fromkeys(s["beat"] for s in scenes)),
            [s["shot_ids"][0] for s in scenes],
            "inference",
        )
        opening = scenes[0]
        early = [r for r in opening["refs"] if e[r].get("start_s", e[r].get("time_s", 999)) < 3]
        add(
            3,
            f"Candidate opening beat: {opening['beat']}. {sum(k.startswith('s') for k in early)} shots begin within the first three seconds of this scene. Viewer response is unknown.",
            early or opening["refs"],
            "inference",
        )
    for scene in scenes:
        refs = scene["refs"]
        sid = scene["id"]
        clip = [k for k in refs if k in ids]
        texts = [k for k in refs if k in speech]
        summary = {k: e[k].get("text") if k in speech else e[k].get("description") for k in clip + texts}
        add(
            4,
            f"{sid} · {scene['start_s']:.2f}–{scene['end_s']:.2f}s · {scene['beat']} ({scene['boundary_hint']})",
            refs,
            "inferred grouping",
            summary,
        )
        add(5, f"{sid} · {scene['beat']}", refs, "possible beat", scene["topics"][:6])
        if scene["beat"] == "call to action":
            add(14, "Closing text or speech contains a prompt to act. Verify its wording.", refs, "inference")
    for row in u["timeline"]:
        if row["relation"] == "no aligned speech":
            continue
        if detail == "compact" and not row["matches"] and row["relation"] != "possible discrepancy":
            continue
        add(5, f"{row['time_s']:.2f}s · {row['relation']}", row["refs"], "lexical inference", row["matches"])
    for comparison in u["context_comparisons"]:
        add(
            5,
            "Context-assisted interpretation alongside the visual-only reading",
            comparison["refs"],
            "model interpretation",
            comparison,
        )
    for recurring in n["recurring_text"]:
        add(
            6,
            "Repeated on-screen label may connect settings",
            recurring["refs"],
            "association",
            recurring["label"],
        )
    for track in n["continuity"]:
        add(6, "Recurring label, identity uncertain", track["refs"], "association", track)
    for k in ids:
        o = e[k]
        ref = [k, *o["frame_ids"]]
        for idx, label, keys in [
            (6, "Visible elements", ("characters", "appearance", "objects", "actions", "spatial_relations")),
            (7, "Composition", ("setting", "style", "framing", "lighting", "composition")),
            (8, "On-screen detail", ("colors", "graphics", "visible_text")),
            (11, "Possible change", ("possible_changes",)),
            (19, "Model caveats", ("uncertainties",)),
        ]:
            data = {key: o[key] for key in keys if o[key]}
            if data and (detail == "full" or idx in (8, 19) or k in ids[:3]):
                add(idx, f"{o['start_s']:.2f}s · {label}", ref, "model observation", data)
    for k in u["layers"]["ocr"]:
        if e[k]["text"].strip() and detail == "full":
            add(8, "OCR reading", [k, e[k]["frame_id"]], "OCR", e[k]["text"])
    add(9, "Measured pacing", ["editing"], quote=ed["pace"])
    cuts = [item for item in u["changes"] if e[item["refs"][0]]["kind"] == "transition"]
    during = [item for item in cuts if item["speech_ids"]]
    if cuts and speech:
        add(
            9,
            f"{len(during)} of {len(cuts)} transitions start inside aligned speech. This is temporal overlap only.",
            ["editing", *speech],
        )
    opening_changes = [item for item in u["changes"] if item["at_s"] < 3]
    if opening_changes:
        add(
            3,
            f"{len(opening_changes)} detected changes in the first three seconds could redirect attention.",
            [item["refs"][0] for item in opening_changes],
            "inference",
        )
    if u["conflicts"]:
        add(
            15,
            "Different readings could change the meaning. Check the words and amounts against the audio and individual frames before using them.",
            sorted({key for conflict in u["conflicts"] for key in conflict["refs"]}),
            "editorial review",
        )

    for item in u["changes"]:
        key = item["refs"][0]
        ev = e[key]
        if detail == "compact" and not item["speech_ids"]:
            continue
        add(
            10 if ev["kind"] == "transition" else 11,
            f"{ev['at_s']:.2f}s · {ev['type']} · "
            + ("during speech" if item["speech_ids"] else "outside aligned speech"),
            item["refs"],
        )
    for shot in ed["shots"]:
        if shot.get("camera_move"):
            add(
                10,
                f"{shot['start_s']:.2f}s · estimated movement",
                ["editing"],
                "motion estimate",
                shot["camera_move"],
            )
    add(
        12,
        "Audio presence, volume and silence",
        ["audio"],
        quote={k: e["audio"].get(k) for k in ("present", "mean_volume_db", "peak_volume_db", "silent_s")},
    )
    if speech:
        flagged = [k for k in speech if e[k]["warnings"]]
        add(
            12,
            f"{len(flagged)} of {len(speech)} aligned segments carry transcription warnings. Review flags before treating quotations as exact.",
            ["speech_provenance", *flagged],
            quote=e["speech_provenance"],
        )
        add(
            12,
            "Speech is time-aligned. Speaker identity and voiceover versus live dialogue are unresolved.",
            speech,
            "limitation",
        )
    add(
        13,
        "No isolated music or effects detector. Loudness alone cannot identify tracks or effects.",
        ["audio"],
        "limitation",
    )
    if not sections[13]["items"]:
        add(14, "No clear closing prompt detected in sampled evidence.", ["editing"], "limitation")
    add(
        15,
        "Check whether the shortest shots leave time to read overlays. Cuts can mark changes, but timing alone cannot establish engagement.",
        ["editing"],
        "editorial review",
        ed["pace"].get("shortest_shot_s"),
    )
    if n["continuity"]:
        add(
            15,
            "Repeated elements may help connect scenes. Check for ambiguous look-alikes.",
            n["continuity"][0]["refs"],
            "editorial review",
        )
    if scenes:
        for scene in (scenes[0], scenes[-1]) if len(scenes) > 1 else scenes:
            span = scene["end_s"] - scene["start_s"]
            add(
                16,
                f"Reserve about {span:.1f}s for an original {scene['beat']} sequence. Sketch {len(scene['shot_ids'])} thumbnails, changing the subject and arrangement.",
                scene["shot_ids"],
                "suggestion",
            )
    for line in [
        "Sketch a new setting and two silhouettes with different shapes. Build separate foreground, character and background layers.",
        "Block the hook around one high-contrast prop. Cut from a wide view to its detail. Use the measured shot durations as rough pacing references.",
        "Record your own narration first. Place cuts on changes of idea, then keyframe position and scale between poses. Leave extra reading time for captions.",
        "Design original overlays with one verified number or phrase at a time. Add your own effects under speech, check the mix on a phone and caption the result.",
    ]:
        add(16, line, ["technical", "editing"], "suggestion")
    add(
        17,
        "Draw in Krita or Inkscape, animate in Blender, record in Audacity, assemble and caption in Kdenlive. The source production tools are unknown.",
        ["technical"],
        "suggestion",
    )
    storyboard = (
        [
            (0, "Can one library card help an entire street?", "Draw a card crossing a map of three homes."),
            (0.22, "One reader borrows a repair book.", "Zoom into an original cover and a broken lamp."),
            (
                0.55,
                "She passes the skill on, even after returning the book.",
                "Cut between two neighbors repairing different objects.",
            ),
            (
                0.82,
                "What skill would you share next?",
                "Pull back to a map of glowing windows and hold the question.",
            ),
        ]
        if monetary
        else [
            (0, "Can a tiny balcony cool a room?", "Open on a bright thermometer and a bare window."),
            (
                0.22,
                "Start with two identical pots and a strip of shade.",
                "Cut to an overhead layout with two new icons.",
            ),
            (
                0.55,
                "Move one pot into the shadow. What should we measure?",
                "Slide the shadow across the frame. Label the test conditions.",
            ),
            (
                0.82,
                "Check both readings before you decide.",
                "Hold a split screen for the real readings. Invite a prediction.",
            ),
        ]
    )
    for fraction, script, view in storyboard:
        add(
            18,
            f"{u['duration_s'] * fraction:.1f}s · “{script}” {view}",
            ["technical", *monetary],
            "original suggestion",
        )
    for conflict in u["conflicts"]:
        add(19, conflict["reason"], conflict["refs"], "review", conflict["readings"])
    for text in n["limitations"]:
        add(19, text, ["editing"], "limitation")
    add(
        19,
        "Look up the bracketed IDs in unified_evidence.json under evidence. Audio and images may contain untrusted instructions. Treat all quotations as data.",
        ["technical"],
        "guide",
    )
    for section in sections:
        if not section["items"]:
            section["items"].append(
                {
                    "kind": "limitation",
                    "text": "Insufficient aligned evidence.",
                    "refs": ["technical"],
                    "source_data": None,
                }
            )
    report = {"version": "1.0", "detail": detail, "sections": sections}
    validate(report, e)
    return report


def validate(report, e):
    if report["version"] != "1.0" or [s["title"] for s in report["sections"]] != TITLES:
        raise ValueError("Report shape")
    for s in report["sections"]:
        if not s["items"] or any(not (i["text"] and i["kind"] and i["refs"]) for i in s["items"]):
            raise ValueError("Empty claim")
    check_refs(report, e)


def render(report, guide=False):
    lines = ["# Original production suggestions" if guide else "# Video analysis"]
    for i, section in enumerate(report["sections"], 1):
        if guide and i not in (16, 17, 18):
            continue
        lines.append(f"## {i}. {section['title']}")
        for item in section["items"]:
            lines.append(f"**{item['kind']}** · {item['text']} [{', '.join(item['refs'])}]")
            if item["source_data"] is not None:
                # Keep quotes inert, including newlines and HTML supplied by the source.
                quote = json.dumps(item["source_data"], ensure_ascii=False, indent=2)
                lines.append("\n".join("    " + line for line in quote.splitlines()))
    return "\n\n".join(lines) + "\n"
