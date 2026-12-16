"""Exercise real decoding and optional Tesseract with deterministic fixtures."""

import json
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("av")
pytest.importorskip("PIL")
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

from reel_mcp import visual as v


def shot(index, start, end):
    return {"id": f"s{index:04}", "index": index, "start_s": start, "end_s": end}


@pytest.mark.parametrize("mode,n", v.BUDGETS.items())
def test_bins_and_budget(mode, n):
    shots = [shot(i + 1, i, i + 1) for i in range(150)]
    plan = v.plan(shots, [], v.Options(mode))
    ids = [s["id"] for _, s, _, _ in plan]
    assert len(set(ids)) == n and ids[0] == "s0001" and ids[-1] == "s0150"
    assert len(plan) <= v.MAX_CANDIDATES


def test_limits_and_short_shot():
    for invalid in (-1, 121, 1.5):
        with pytest.raises(ValueError):
            v.Options(budget=invalid)
    assert v.plan([shot(1, 0, 0.04)], [], v.Options())[0][0] == 0.02
    plan = v.plan([shot(1, 0, 25)], [], v.Options())
    assert any(role == "long_shot" for _, _, role, _ in plan)


def test_black_blur_and_overlay():
    image = Image.new("RGB", (320, 320), "black")
    assert "near_black" in v.assess(image)["warnings"]
    for x in range(0, 320, 8):
        ImageDraw.Draw(image).rectangle((x, 0, x + 4, 320), fill="white")
    blur = image.filter(ImageFilter.GaussianBlur(12))
    assert "possible_blur" in v.assess(blur)["warnings"]
    assert v.assess(blur)["score"] < v.assess(image)["score"]
    assert v.similar(v.signature(image), v.signature(image.copy()))
    caption = image.copy()
    ImageDraw.Draw(caption).text((10, 15), "NEW TITLE", fill="red", font=ImageFont.load_default(size=28))
    assert not v.similar(v.signature(image), v.signature(caption))


def test_same_shot_duplicates_but_separate_occurrences():
    def row(index, t, color):
        im = Image.new("RGB", (96, 96), color)
        return {
            "shot_id": index,
            "rank": 0,
            "time_s": t,
            "quality": v.assess(im),
            "signature": v.signature(im),
            "center_distance": 0,
        }

    kept, removed = v.select(
        [row(1, 0.2, "black"), row(1, 0.4, "#808080"), row(1, 0.5, "#818181"), row(2, 2, "#808080")],
        v.Options(),
    )
    assert len(kept) == 2 and len(removed) == 1
    assert kept[0]["time_s"] == 0.4 and kept[1]["similar_to"] == kept[0]["id"]


def test_temporal_edges_and_missing_intervals():
    frames = [{"time_s": t, "id": str(i), "shot_id": "s0001"} for i, t in enumerate((0.1, 0.5, 0.9))]
    speech, excluded = v.align(
        [shot(1, 0, 1)],
        frames,
        [],
        [{"start_s": a, "end_s": b} for a, b in [(0, 0.5), (0.5, 0.8), (-1, 2)]],
        1,
    )
    assert excluded == [2] and len(speech) == 2
    assert [f["transcript_ids"] for f in frames] == [["t0001"], ["t0002"], []]


@pytest.mark.parametrize("source", ["cuts", "static", "popin", "dissolve"])
def test_real_decode_and_links(source, tmp_path, clips):
    shots = [shot(1, 0, 3)]
    transitions, changes = [], []
    duration = 3
    if source == "cuts":
        shots = [shot(1, 0, 1.5), shot(2, 1.5, 3)]
        transitions = [{"at_s": 1.5, "duration_s": 0, "type": "hard_cut"}]
    if source == "dissolve":
        shots = [shot(1, 0, 1.7), shot(2, 2.3, 4.4)]
        transitions = [{"at_s": 1.7, "duration_s": 0.6, "type": "dissolve"}]
        duration = 4.4
    if source == "popin":
        changes = [{"at_s": 1.5}]
    report = {
        "technical": {"duration_s": duration},
        "audio": {},
        "frames": [],
        "editing": {"shots": shots, "transitions": transitions, "in_shot_changes": changes},
    }
    visual = v.build(clips[source], report, tmp_path, v.Options(), lambda _: None)
    assert visual["coverage_pct"] == 100
    assert json.loads((tmp_path / "visual_evidence.json").read_text()) == visual
    assert visual["ocr"]["status"] == "disabled"
    assert {f["shot"] for f in report["frames"] if f["shot"]} == {s["index"] for s in shots}
    for frame in visual["frames"]:
        assert abs(frame["time_s"] * 30 - round(frame["time_s"] * 30)) < 0.001
    if source == "static":
        assert visual["duplicates_removed"] and visual["selected_count"] == 1
    else:
        event = visual["events"][0]
        assert not event["missing"]
        if source == "dissolve":
            assert "during" in event["evidence"]
    visual["frames"][0]["time_s"] = duration + 1
    with pytest.raises(ValueError):
        v.validate(visual, tmp_path)


def test_ocr_absent_and_disabled(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert v.read_text(tmp_path, [], v.Options(ocr=True))["status"] == "unavailable"
    assert v.read_text(tmp_path, [], v.Options())["status"] == "disabled"


@pytest.mark.parametrize(
    "language,lines",
    [("eng", ["HELLO WORLD"]), ("hin", ["नमस्ते भारत"]), ("hin+eng", ["नमस्ते भारत", "HELLO WORLD"])],
)
def test_actual_ocr(language, lines, tmp_path):
    if not v.shutil.which("tesseract"):
        pytest.skip("Tesseract unavailable")
    installed = subprocess.check_output(["tesseract", "--list-langs"], text=True).splitlines()
    if not set(language.split("+")).issubset(installed):
        pytest.skip("missing language data")
    image = Image.new("RGB", (680, 300), "white")
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(lines):
        hindi = line.startswith("न")
        font = Path("/usr/share/fonts/truetype") / (
            "noto/NotoSansDevanagari-Bold.ttf" if hindi else "dejavu/DejaVuSans.ttf"
        )
        if not font.exists() or (hindi and not features.check("raqm")):
            pytest.skip("fixture requires fonts and shaping")
        draw.text((25, 25 + 125 * i), line, font=ImageFont.truetype(str(font), 68), fill="black")
    image.save(tmp_path / "words.png")
    frames = [{"id": f"f{i}", "path": "words.png", "shot_id": "s0001", "time_s": i} for i in (1, 2)]
    result = v.read_text(tmp_path, frames, v.Options(ocr=True, language=language))
    assert len(result["groups"]) == 1 and len(result["observations"]) == 2
    obs = result["observations"][0]
    assert obs["text"] == " ".join(lines)
    assert all(0 <= w["confidence"] <= 100 and len(w["box_xywh"]) == 4 for w in obs["words"])
