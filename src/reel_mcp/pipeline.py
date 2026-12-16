"""Post-process an existing notebook export after the technical worker exits."""

import json
import sys
from pathlib import Path

from . import comprehensive, fusion, semantic
from .stage_cache import Cache, checksum, digest


def write(folder, name, data):
    tmp = folder / ("." + name)
    tmp.write_text(
        data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
    )
    tmp.replace(folder / name)


def vision_key(report, root, cfg):
    v = report["visual_evidence"]
    # Exclude speech joins in the visual pass. Rebind identifiers during replay.
    frames = [{k: v for k, v in f.items() if k != "transcript_ids"} for f in v["frames"]]
    media = []
    for frame in frames:
        path = root / frame["path"]
        if path.resolve().parent != root.resolve() or path.suffix != ".jpg":
            raise ValueError("Invalid frame path")
        media.append(checksum(path))
    settings = {k: v for k, v in cfg.items() if k not in ("cache", "timeout")}
    return [
        "prompt-2c12",
        "schema-1",
        semantic.MODELS[cfg["model"]],
        settings,
        media,
        frames,
        v["events"],
        v["ocr"],
        report["audio"].get("transcript") if cfg["context"] else None,
    ]


def process(root, cache, kernel, options=None, drive=None, detail="full"):
    report = json.loads((root / "report.json").read_text())
    if options is not None:
        try:
            cfg = semantic.configure(options)
            cached = cache.read("vision", vision_key(report, root, cfg))
            if cached is None:
                result, raw = semantic.run(
                    report, root, cfg, kernel, Path.home() / ".cache/reel-vision-v1", drive
                )
                if result["status"] == "complete":
                    cache.save("vision", [result, raw])
            else:
                result, raw = cached
                result["configuration"] = cfg
                result["reused"] = True
                result["warnings"].append(
                    "Vision cache hit. Resources and generation times describe the original inference."
                )
            semantic.export(root, result, raw)
            report["semantic_evidence"] = result
        except (ValueError, KeyError, RuntimeError, OSError, TypeError) as exc:
            print("Semantic stage unavailable", type(exc).__name__, flush=True)
            report["semantic_evidence"] = {
                "status": "unavailable",
                "observations": [],
                "warnings": [type(exc).__name__],
            }
            write(root, "semantic_evidence.json", report["semantic_evidence"])
            write(root, "semantic_raw.json", [])
            write(root, "report.json", report)
    # Use only substantive evidence. Run-specific timings never affect interpretation.
    v = report["visual_evidence"]
    inputs = [
        report["technical"],
        report["editing"],
        report.get("metadata"),
        report["audio"].get("transcript"),
        {k: v for k, v in report["audio"].items() if k not in ("cache_hit", "translation")},
        {k: x for k, x in v.items() if k != "timings_s"},
        report.get("semantic_evidence", {}).get("observations", []),
        {
            k: v
            for k, v in report.get("semantic_evidence", {}).get("model", {}).items()
            if k in ("id", "revision", "device", "compute")
        },
    ]
    bundle = cache.read("context", [fusion.VERSION, digest(inputs)])
    if bundle is None:
        bundle = fusion.fuse(report)
        cache.save("context", bundle)
    for key, value in bundle.items():
        write(root, key + ".json", value)
    final = cache.read("report", ["report-v3", digest(bundle), detail])
    if final is None:
        data = comprehensive.generate(bundle, detail)
        final = {
            "comprehensive_report.json": data,
            "comprehensive_report.md": comprehensive.render(data),
            "recreation_guide.md": comprehensive.render(data, True),
        }
        cache.save("report", final)
    comprehensive.validate(final["comprehensive_report.json"], bundle["unified_evidence"]["evidence"])
    for name in ("comprehensive_report.json", "comprehensive_report.md", "recreation_guide.md"):
        write(root, name, final[name])
    return cache.manifest()


def main():
    root, store, kernel, options, drive, detail = sys.argv[1:]
    root = Path(root)
    path = root / "cache_manifest.json"
    manifest = json.loads(path.read_text())
    cache = Cache(store, manifest["source_sha256"])
    try:
        process(root, cache, kernel, json.loads(options), Path(drive) if drive else None, detail)
    finally:
        manifest["stages"].extend(cache.manifest()["stages"])
        write(root, path.name, manifest)


if __name__ == "__main__":
    main()
