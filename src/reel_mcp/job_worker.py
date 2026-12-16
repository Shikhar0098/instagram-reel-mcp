"""Private disposable worker. Only fixed progress markers cross the stdout channel."""

import json
import sys
from pathlib import Path

from . import analysis, media, pipeline, transcribe, visual
from .config import Settings
from .stage_cache import Cache, retrieve


def stage(name):
    print("stage:" + name, flush=True)


def prepare(root, store, settings, url, config):
    settings.ensure_dirs()
    cache = Cache(store)
    stage("retrieval")
    item = retrieve(
        cache,
        url,
        "",
        settings,
        root,
        ttl=0 if config["refresh"] else settings.cache_ttl_s,
    )
    stage("technical")
    key = [item.source, item.metadata, settings.max_duration_s]
    report = cache.read("technical", key)
    if report is None:
        report, _ = analysis.analyse(
            item, settings, transcribe=False, include_frames=False
        )
        cache.save("technical", report)
    audio = report["audio"]
    if audio["present"] and config["transcribe"]:
        stage("speech")
        wav = root / "speech.wav"
        if cache.read("audio", [settings.max_duration_s, 16000], root) is None:
            media.extract_audio_wav(item.video_path, wav, settings.max_duration_s)
            cache.save("audio", True, [wav])
        language = config["language"]
        speech = cache.read(
            "transcription",
            [
                "mcp-v1",
                cache.keys["audio"],
                settings.whisper_model,
                settings.whisper_device,
                settings.whisper_compute_type,
                language,
            ],
        )
        if speech is None:
            speech = transcribe.transcribe(wav, settings, language)
            if speech["available"]:
                cache.save("transcription", speech)
            else:
                speech["note"] = "Speech recognition unavailable"
        audio["transcript"] = speech
    pipeline.write(root, "report.json", report)
    stage("frames")
    visual.build(
        item.video_path,
        report,
        root,
        visual.Options(mode=config["mode"], ocr=config["ocr"], language="eng"),
        stage=lambda _: None,
        cache=cache,
    )
    pipeline.write(root, "report.json", report)
    pipeline.write(root, "cache_manifest.json", cache.manifest())


if __name__ == "__main__":
    root, store, settings, url, config = json.load(sys.stdin)
    settings["data_dir"] = Path(root) / "scratch"
    prepare(Path(root), store, Settings(**settings), url, config)
