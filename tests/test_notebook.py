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
    ui.update(upload=ReadOnly(), analyze=lambda *a: calls.append(a) or "saved", show=shown.append)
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
    def fail(*args):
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
