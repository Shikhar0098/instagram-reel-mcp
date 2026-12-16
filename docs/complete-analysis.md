# Complete notebook analysis and reproducible validation

[Open the pinned notebook](https://colab.research.google.com/github/Shikhar0098/instagram-reel-mcp/blob/d6215440a531965b001109b01c18b16335a3476e/notebooks/reel_analyzer.ipynb). The engine is pinned to `8e45f5580331ce0c919c7fb6c592dc7f09143b00`. Use a private, free runtime with Internet access. No inference service, API credentials, tunnel or Drive mount is required.

## One validation session

1. Select **Runtime → Change runtime type → T4 GPU** before setup. If no free T4 is available, defer the GPU comparison. Allow room for model downloads, temporary files and the cache. Keep at least 15 GB of runtime disk free when starting cold.
2. Run **Prepare the runtime**, **Load analysis and export helpers** and **Analyze a video** to create the controls. For validation leave the widgets alone. The final cell uses explicit settings.
3. Run the last **Run Full Validation** cell once. It contains `validation_zip = run_full_validation()`. Download **validation.zip** from the output. The printed folder also contains the ZIP in the Files panel. When sharing results, review them for private content first.

The public benchmark is [Dg44iYvNrJS](https://www.instagram.com/reel/Dg44iYvNrJS/). If it is unavailable, a permitted, unchanged staged copy works with `run_full_validation(path="/content/reel.mp4")`. Different edits or encodes can lack the fixed review timestamps. An arbitrary permitted clip can use `settings=vision_trial(benchmark=False)` for a two-image check. Never bypass access restrictions.

The first run uses Turbo, Balanced extraction, quality and event sampling, Hindi and English OCR, ten fixed visual instants and native Qwen3-VL-4B FP16 at 768 px and 512 tokens. The default workflow performs the following:

- Analyze the source and build the full contextual report. Technical processing exits before the isolated vision supervisor starts. The first successful vision stage is cached. On a cold run check the probe, ten final observations, allocated and reserved peaks and before/after device samples. Memory change above 256 MiB prompts review. Other runtime allocations can affect this heuristic. Check the actual Whisper device for CPU fallback.
- Run the same analysis with cache misses prohibited. This prevents a second expensive inference if something failed. A corrupted cache will recompute in a normal run. A warm initial run cannot establish fresh GPU performance. Historical timings remain attached to cached evidence and are excluded from new generation measurements.
- Regenerate a compact report from the first report.json. It reads contextual data and the report cache only. It does not need source access or models. A previously generated compact report can itself hit the cache.
- Check ZIP CRCs, report structure and completeness. Review failures and partial results per row. The runner continues after recoverable errors. A ZIP with diagnostics may still contain failed rows. A live runtime interruption can leave completed cache entries and intermediate benchmark_results.json. Restart from the same cell if the runtime storage survives.

For normal use, stop before the final validation cell. Select a URL or upload, configure the optional vision controls and click **Analyze**. Full validation is independent of the widgets. A CPU-only smoke run can use `run_full_validation(path="/content/test.mp4", model="base", settings=None)`. Additional configurations are explicitly opt-in via `extra=[dict(vision_trial(), context=True)]`. This can use more GPU time.

## Evidence and interpretation

The pipeline keeps the original technical report, transcript, optional translation, OCR readings, visual manifest, JPEGs, contact sheets, vision diagnostics and raw generations. Additional versioned files include:

| File | What to inspect |
|---|---|
| unified_evidence.json | Indexed measurements, speech warnings, visual and assisted layers, frame timeline, speech overlaps at changes, possible currency conflicts and source references |
| scenes.json | Inferred groups of measured shots, boundary reasons, timing, topics, beats and references |
| narrative_analysis.json | Tentative recurring labels, appearances, action context, recurring text, beat sequence and limitations |
| comprehensive_report.json and .md | 19 sections, typed statements, source data and reference IDs |
| recreation_guide.md | Suggested production workflow, free tools and an original storyboard exercise |
| cache_manifest.json | Source fingerprint, hashed keys, stage hit or miss and lookup or write timings |
| benchmark_results.json and benchmark_comparison.md | Combined run settings, devices, stage results, coverage, wall time and GPU samples where available |

The combined ZIP stores the original evidence once in analysis/, the second manifest in cached/, and compact results under report-only/. Optional trials include their semantic files. Original videos, extracted WAVs, credentials, model weights and nested ZIPs are excluded.

Scene breaks use speech overlap, shifts in visible or spoken words, possible closing prompts and time limits at shot boundaries. A detected cut can occur inside a single inferred scene. Speech intervals are half-open. Amounts and text are compared across simultaneous sources. Different numbers may refer to different subjects. An apparent shared term can be coincidental. Repeated character or object labels suggest possible continuity, without face recognition. Labels changing across viewpoints can break links. Actions belong to the sampled view and cannot prove a particular person's actions. Heuristics for questions, CTA and payoff have limited vocabulary and can miss multilingual phrasing. An unsupported payoff remains unassigned.

The default synthesis is deterministic. It avoids a second speculative narration pass. The optional Qwen assisted setting passes selected images, shot information and overlapping text to the same verified worker. Its interpretations remain separate from visual-only evidence and appear alongside it for review. Reliability of those interpretations on T4 remains unmeasured. No music identification, sound separation, audience metrics, inferred personal identity or claims of original production software. Production suggestions use measured timing and reusable original examples, with a different exercise for repeated financial imagery. These are starting points for original work.

## Cache, privacy and recovery

The single-user store is under .reel-stage-cache-v1 in the runtime working directory. URL lookup uses the validated canonical shortcode with a 24-hour lifetime and checksummed underlying media. Query strings and signed thumbnail URLs are excluded. Uploads are fingerprinted on each submission. Only the upload fingerprint is needed to reuse downstream work. Session storage also includes sensitive audio, text and candidate images. A cached copy is no indication that the original source is still public. Clear it when permission changes.

Each downstream key includes a stage version, source SHA-256 and relevant input settings or evidence hashes. Technical processing, WAV extraction, model snapshot and speech decoding, frame candidates, frame selection, OCR, vision, fusion and reporting have separate entries. Vision uses pinned weights, prompt/schema versions and frame checksums. Speech is excluded from visual-only keys. OCR can affect selection. Failed vision, partial OCR and failed transcription do not become successful cache hits. Alignment, contact sheets and packaging are regenerated on a normal cached run. The model snapshot may still need a local lookup. Model caches and completed report folders are separate.

The stage store is limited to 1 GiB by default. It uses temporary directories, same-directory rename, JSON and per-file checksums. Older entries are evicted and writes can be skipped under disk pressure. Only use storage you control. Checksums detect corruption but do not authenticate a malicious cache. Drive synchronization semantics and performance can differ. The separate **Keep private analysis cache** checkbox requests Drive consent and can persist media and intermediate reports. It is off by default. The existing model and final report controls remain independent. To clear session entries use `clear_analysis_cache()`. For an already authorized Drive cache pass `Path("/content/drive/MyDrive/ReelAnalyzer")` to that function. Clear downloaded exports and model directories separately if desired. Raw speech, OCR, metadata and generated content are untrusted. Do not put personal secrets into prompts, filenames or media.

The technical subprocess has a 900-second attempt deadline with stage watchdogs. The default vision deadline is 1200 seconds in validation. An outer process-group watchdog bounds post-processing. The runner budgets 3600 seconds by default and checks the deadline between trials. Setup and final archive I/O can add time. Different model configurations use separate workers. Retaining CUDA state across configuration changes could overlap the next Whisper run, compromise failure isolation or incorrectly reuse an earlier probe. Reuse only occurs inside one healthy worker for its own jobs. Cache hits replay results without loading Qwen. This workflow does not keep a background service running.

## Validation record

- Cloud Python 3.13 regression suite passed 150 tests in 44.00 seconds, including the prior 138. The separate ipywidgets 8 notebook run passed 17 tests in 23.42 seconds. Simulated conditions include GPU failure, cache-only reuse and recoverable configuration errors.
- Actual CPU runs on staged clips used Whisper Base INT8 with weights already available and vision disabled. The 88-second Reel with Balanced extraction and Hindi + English OCR took 52.894 seconds initially, 2.655 seconds cached and 1.518 seconds for compact rendering. The 30-second portrait test with four frames and English OCR took 7.477, 1.886 and 1.284 seconds. Both combined archives passed CRC verification. All nine active stages hit on repeat. These development measurements exclude public retrieval and GPU inference.
- All 60 newly extracted Reel images matched the earlier JPEGs byte for byte. Replaying 22 saved 512 px T4 outputs through the current recovery code with fresh CPU speech and OCR yielded ten observations, eight inferred scenes and two potential disagreements. In four passes the recorded worker substitute ran once. Changing transcript provenance reused visual-only answers and invalidated context and reporting. Changing detail subsequently invalidated reporting only.
- Historical user-measured 768 px T4 evidence from Phase 2C.1 had ten final observations, 131.6306 seconds of generation and 8598 MiB peak allocated. No fresh CUDA measurement here. Verify actual T4 memory release, optional assisted synthesis and Drive persistence separately from CPU or replay results.
- Source-based loopback smoke checks passed Chromium upload, browser output, MCP discovery and analysis and three unauthorized-request checks. The earlier Docker container did not become healthy on two attempts. A fresh image was not built due to limited free disk. This work does not authorize deployment.
