"""Run with ipywidgets 7 and 8. No downloads or notebook server required."""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def ui():
    pytest.importorskip("ipywidgets")
    notebook = Path(__file__).parents[1] / "notebooks/reel_analyzer.ipynb"
    cells = {c["id"]: "".join(c["source"]) for c in json.loads(notebook.read_text())["cells"]}
    scope = dict(subprocess=subprocess, Path=Path, gpu="", sys=sys, languages=[("Auto", None), ("Hindi", "hi")])
    exec(cells["work"], scope)
    scope["display"] = lambda *_: None
    exec(cells["ui"], scope)
    return scope


def test_readonly_upload_and_repeated_clicks(ui, capsys):
    class ReadOnly:
        @property
        def value(self):
            return {"x": {"metadata": {"name": "clip.mp4"}, "content": b"video"}}

        def close(self):
            raise RuntimeError("cleanup failure")

    calls, shown = [], []
    ui.update(upload=ReadOnly(), analyze=lambda *a, **kw: calls.append(a) or "saved", show=shown.append)
    ui["language"].value = "hi"
    ui["task"].value = True
    ui["prompt"].value = "नाम"
    ui["on_click"](None)
    assert calls[0][1] == {"name": "clip.mp4", "content": b"video"}
    assert calls[0][-3:] == ("hi", True, "नाम")
    for _ in range(2):
        ui["url"].value = "https://www.instagram.com/reel/Dg44iYvNrJS/"
        ui["on_click"](None)
        assert calls[-1][1] is None
        assert not ui["button"].disabled
    assert shown == ["saved"] * 3
    assert "Analysis failed" not in capsys.readouterr().out


def test_real_upload_widget_replacement(ui):
    import datetime
    for serial in range(2):
        old = ui["upload"]
        data = bytes([serial])
        if isinstance(old.value, dict):
            old.set_trait("value", {"x": {"metadata": {"name": "x.mp4"}, "content": data}})
        else:
            old.value = (dict(name="x.mp4", content=memoryview(data), size=1, type="video/mp4",
                              last_modified=datetime.datetime.now(datetime.timezone.utc)),)
        assert bytes(ui["take_upload"]()["content"]) == data
        assert ui["slot"].children == (ui["upload"],)
        assert old is not ui["upload"] and not ui["upload"].value


def test_failed_replacement_and_analysis(ui):
    def fail(*args, **kwargs):
        raise RuntimeError("unavailable")

    ui.update(new_upload=fail, analyze=fail)
    ui["on_click"](None)
    assert ui["upload"] is None
    assert not ui["button"].disabled


def test_colab_download_callbacks(ui, monkeypatch, tmp_path):
    downloads = []
    colab = SimpleNamespace(files=SimpleNamespace(download=downloads.append))
    monkeypatch.setitem(sys.modules, "google.colab", colab)
    paths = [tmp_path / name for name in ("report.json", "report.md", "analysis.zip")]
    controls = [ui["download_control"](file) for file in paths]
    for button in controls:
        button.click()
    assert downloads == list(map(str, paths))


def notebook_function(source, name):
    """Extract one pure helper without executing setup or installing packages."""
    import ast
    import os

    node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == name)
    scope = dict(Path=Path, os=os)
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<notebook>", "exec"), scope)
    return scope[name]


def test_cuda_library_discovery(tmp_path):
    notebook = Path(__file__).parents[1] / "notebooks/reel_analyzer.ipynb"
    setup = next(c for c in json.loads(notebook.read_text())["cells"] if c["id"] == "setup")
    discover = notebook_function("".join(setup["source"]), "library_env")
    base = tmp_path / "dist-packages"
    for package, filename in [("cublas", "libcublas.so.12"), ("cudnn", "libcudnn.so.9"),
                              ("other", "libcublas.so.13")]:
        lib = base / "nvidia" / package / "lib"
        lib.mkdir(parents=True)
        (lib / filename).touch()
    env = {"LD_LIBRARY_PATH": "/custom:/system"}
    patched = discover(env, [base, base])
    assert patched["LD_LIBRARY_PATH"].split(":") == [
        str(base / "nvidia/cublas/lib"), str(base / "nvidia/cudnn/lib"), "/custom", "/system"]
    assert discover(env, []) == env == {"LD_LIBRARY_PATH": "/custom:/system"}


def test_lazy_gpu_inference_errors_are_observed(ui):
    import numpy as np

    def decode(audio, **kwargs):
        assert len(audio) == 80000 and not kwargs["vad_filter"]

        def lazy():
            raise RuntimeError("libcublas.so.12 missing")
            yield

        return lazy(), None

    check = notebook_function(ui["engine"], "gpu_check")
    model = SimpleNamespace(model=SimpleNamespace(device="cuda"), transcribe=decode)
    with pytest.raises(RuntimeError, match="libcublas"):
        check(model, np)


@pytest.mark.parametrize("failure", ["crash", "library", "timeout"])
def test_gpu_retry(ui, tmp_path, monkeypatch, capsys, failure):
    import shutil
    import tempfile

    monkeypatch.chdir(tmp_path)
    attempts = []

    def attempt(root, url, name, model, mode, env):
        attempts.append(mode)
        if mode and failure == "crash":
            return subprocess.CompletedProcess([], -6, "", "")
        if mode and failure == "timeout":
            raise subprocess.TimeoutExpired([], 900)
        transcript = {"available": not mode, "note": "missing libcublas.so.12" if mode else "ok"}
        result = root / "result"
        result.mkdir()
        (result / "report.json").write_text(json.dumps({"audio": {"transcript": transcript}, "timings_s": {}}))
        return subprocess.CompletedProcess([], 0, "", "")

    ui.update(run_attempt=attempt, worker_env={}, gpu_name="T4", tempfile=tempfile, shutil=shutil)
    folder = ui["analyze"](url="mock", compute="float16")
    assert attempts == ["float16", ""]
    assert json.loads((folder / "report.json").read_text())["audio"]["transcript"]["available"]
    log = capsys.readouterr().out
    assert {"library": "libcublas", "crash": "exit -6", "timeout": "timed out"}[failure] in log


def test_raw_segments_and_duration_checks(ui):
    review = notebook_function(ui["engine"], "review_segments")
    segments = [dict(start_s=a, end_s=b, text=t, avg_logprob=-.2, no_speech_prob=.01,
                     compression_ratio=1.1) for a, b, t in
                [(0, 1, "hello"), (1, 88, "नमस्ते hello"), (88, 90, "aaaaaa"),
                 (-1, 0, "hello"), (2, 2, "hello"), (5, 3, "broken")]]
    original = [s.copy() for s in segments]
    review(segments, 88)
    for before, after in zip(original, segments):
        assert before.items() <= after.items()
    assert not segments[0]["flags"]
    assert segments[1]["flags"] == ["mixed writing systems"]
    assert "repetition" in segments[2]["flags"]
    for segment in segments[2:]:
        assert "invalid or out-of-range timestamp" in segment["flags"]


def test_turbo_translation_is_explicit(ui):
    assert "large-v3-turbo" in ui["model"].options
    with pytest.raises(ValueError, match="transcription-only"):
        ui["analyze"](model="large-v3-turbo", translate=True)


def test_unexpected_single_script_is_flagged_without_transliteration(ui):
    review = notebook_function(ui["engine"], "review_segments")
    original = "یہ ایک مثال ہے"
    segment = dict(start_s=0, end_s=1, text=original, avg_logprob=-.1,
                   no_speech_prob=.01, compression_ratio=1)
    review([segment], 2, "hi")
    assert segment["flags"] == ["unexpected script for hi"]
    assert segment["text"] == original
    review([segment], 2, "ur")
    assert not segment["flags"]


def test_consecutive_visual_archives(ui, clips, tmp_path, monkeypatch):
    import os
    import shutil
    import tempfile
    import zipfile

    pytest.importorskip("av")
    pytest.importorskip("PIL")
    monkeypatch.chdir(tmp_path)
    src = Path(__file__).resolve().parents[1] / "src"
    ui.update(python=sys.executable, worker_env=dict(os.environ, PYTHONPATH=str(src)),
              tempfile=tempfile, shutil=shutil)
    folders = []
    for mode, budget in [("Quick", 2), ("Balanced", 0)]:
        folder = ui["analyze"](path=str(clips["cuts"]), compute="", visual=dict(mode=mode, budget=budget))
        folders.append(folder)
        with zipfile.ZipFile(folder / "analysis.zip") as archive:
            assert archive.testzip() is None
            assert {"report.md", "transcript.txt", "contact-01.jpg"} <= set(archive.namelist())
            report = json.loads(archive.read("report.json"))
            manifest = json.loads(archive.read("visual_evidence.json"))
            assert manifest == report["visual_evidence"]
            assert manifest["ocr"] == json.loads(archive.read("ocr.json"))
            assert len(manifest["represented_shots"]) == (budget or 4)
            assert len(manifest["unrepresented_shots"]) == (2 if budget else 0)
            assert all(f["path"] in archive.namelist() for f in manifest["frames"])
            assert all(set(f) == {"index", "time_s", "shot"} for f in report["frames"])
            assert all(not n.endswith((".mp4", ".wav")) for n in archive.namelist())
    assert folders[0] != folders[1]


def test_semantic_zip_no_drive(ui, clips, tmp_path, monkeypatch):
    import os
    import shutil
    import tempfile
    import zipfile

    pytest.importorskip("av")
    pytest.importorskip("PIL")
    monkeypatch.chdir(tmp_path)
    src = Path(__file__).resolve().parents[1] / "src"
    monkeypatch.setenv("PYTHONPATH", str(src))
    ui.update(python=sys.executable, worker_env=dict(os.environ), tempfile=tempfile, shutil=shutil)
    assert ui["vision_options"]() is None
    ui["vision"].value = True
    settings = dict(ui["vision_options"](), cache="drive", model="smol500", device="cpu")
    for options in (settings, None):
        folder = ui["analyze"](path=str(clips["cuts"]), compute="", semantic=options)
        with zipfile.ZipFile(folder / "analysis.zip") as archive:
            assert archive.testzip() is None
            report = json.loads(archive.read("report.json"))
            assert "visual_evidence" in report
            assert ("semantic_evidence" in report) == bool(options)
            if options:
                assert json.loads(archive.read("semantic_raw.json")) == []
                evidence = json.loads(archive.read("semantic_evidence.json"))
                assert report["semantic_evidence"] == evidence
                assert evidence["status"] == "unavailable"
                assert b"not authorized" in archive.read("semantic_report.md")


def test_semantic_state_reset_and_snapshot(ui, capsys):
    assert "DISABLED" in ui["vision_status"].value
    captured=[]
    ui.update(analyze=lambda *a, **kw: captured.append(kw["semantic"]), show=lambda *_: None)
    ui["vision"].value=True
    assert ui["vl_tokens"].max==1024 and ui["vl_tokens"].value==512
    ui["vl_tokens"].value=768
    assert "ENABLED" in ui["vision_status"].value and "768" in ui["vision_status"].value
    ui["on_click"](None)
    old=ui["button"]
    notebook=Path(__file__).parents[1]/"notebooks/reel_analyzer.ipynb"
    cell=next(c for c in json.loads(notebook.read_text())["cells"] if c["id"]=="ui")
    exec("".join(cell["source"]),ui)
    assert old.disabled and ui["vision_options"]() is None
    old.click()
    assert len(captured)==1 and captured[0]["tokens"]==768
    assert ui["vision_trial"](1024,768)["tokens"]==1024
    ui["announce"]("base","","hi",False,None,None)
    assert "DISABLED" in capsys.readouterr().out


def test_t4_defaults_match_engine_and_remain_configurable(ui):
    from reel_mcp.semantic import configure

    assert ui["vision_options"]() is None
    ui["vision"].value = True
    for settings in ({}, ui["vision_options"](), ui["vision_trial"]()):
        cfg = configure(settings)
        assert (cfg["edge"], cfg["tokens"]) == (768, 512)
        assert (cfg["model"], cfg["device"], cfg["quantization"]) == ("qwen4", "cuda", "none")
    ui["vl_edge"].value = 512
    assert configure(ui["vision_options"]())["edge"] == 512


def test_consolidated_validation_archive(ui, clips, tmp_path, monkeypatch):
    import os
    import shutil
    import tempfile
    import zipfile
    pytest.importorskip("av")
    pytest.importorskip("PIL")
    monkeypatch.chdir(tmp_path)
    src = Path(__file__).resolve().parents[1] / "src"
    monkeypatch.setenv("PYTHONPATH", str(src))
    ui.update(python=sys.executable, worker_env=dict(os.environ), tempfile=tempfile, shutil=shutil)
    archive=ui["run_full_validation"](path=str(clips["cuts"]),settings=None,model="base",
        visual=dict(mode="Quick",budget=2),extra=[{"model":"invalid"}])
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        runs=json.loads(z.read("benchmark_results.json"))["runs"]
        assert [r["status"] for r in runs]==["passed","passed","passed","partial"]
        assert runs[2]["stages"]=={"context":"hit","report":"miss"}
        assert all(n.startswith("analysis/") for n in z.namelist() if n.endswith(".jpg"))
        assert not any(n.endswith((".mp4",".wav",".zip")) for n in z.namelist())
        assert "analysis/recreation_guide.md" in z.namelist()
