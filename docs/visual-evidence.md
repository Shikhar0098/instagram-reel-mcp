# Notebook visual evidence v1.0

## Run on free Google Colab

1. [Open the pinned notebook](https://colab.research.google.com/github/Shikhar0098/instagram-reel-mcp/blob/d6215440a531965b001109b01c18b16335a3476e/notebooks/reel_analyzer.ipynb) in a private session. Choose CPU or a free T4 under **Runtime → Change runtime type**. Run setup, helpers and controls. Setup installs the engine at `8e45f55`, PyAV and Pillow into an isolated environment.
2. Use a permitted upload or public Reel. The benchmark uses [Dg44iYvNrJS](https://www.instagram.com/reel/Dg44iYvNrJS/). If Instagram blocks the session, clear the URL and stage your permitted file in the Files panel. Use its path for repeatable comparisons.
3. Choose Base, Hindi and Transcribe for the CPU comparison. Auto still verifies CUDA inference when audio is present. The model selection stays explicit. On T4 try Turbo and confirm **CUDA inference passed** and `audio.device` equals `cuda`. Listen to the original before trusting text.
4. Expand **Visual evidence**. Start with Balanced, Max 0, quality and extra event frames on. Turn on OCR and select Hindi + English. The optional setup invokes apt for missing Tesseract packages on Colab. Elsewhere the OCR executable and language packs must already be available. No separate OCR model server is involved.
5. Analyze and download the ZIP. Open the contact sheets, inspect the corresponding full JPEGs and compare the raw words and times with playback. Confirm coverage and the omitted shot list in the report. Check `visual_evidence.ocr.status`. Empty text is possible even after a successful pass.
6. Repeat Quick and Detailed without reinstalling. For an upload, reselect the file. Compare wall time, stage timings, archive size and the number of events with both sides. Clear saved output and private clips before sharing.

## Pipeline and budgets

The old notebook used the shared `analyse` default of 12 frame requests. It evenly subsampled shot indices and sought to midpoint times with FFmpeg, saving width-512 JPEGs. The old ZIP held those images alongside reports and transcripts. Browser and MCP continue using that implementation.

The notebook now calls the same engine with frame extraction disabled. Its FFmpeg analysis provides the technical report, shot intervals, transitions and in-shot changes. The existing Whisper worker preserves raw output and flags. It releases the model before the optional visual module runs. A single additional PyAV pass retains only adjacent decoded frames and selects presentation timestamps relative to stream start. It saves bounded JPEG candidates in the job scratch directory and retains small image signatures for ranking.

- Quick, Balanced and Detailed cap output at 24, 60 and 120 respectively. Custom zero selects the preset. Positive overrides up to 120 are accepted. Candidate requests are capped at 600. JPEGs have a maximum long edge of 1280 pixels, quality 88. No upscaling is required for selection.
- If oversubscribed, choose opening and ending shots first when possible, then spread selections across shot bins, favoring events and longer intervals. Try the midpoint and interior quartiles, or just the midpoint for very short shots. One slot per decodable chosen shot is reserved. A low-quality best frame can survive with warnings.
- Spare slots can show before and after states, an intermediate frame in a gradual transition, and distinct states in longer shots. Disabling extra events stops additional event sampling. Natural temporal associations remain. Quality off keeps diagnostics but removes quality-based rejection of extra frames. Static sequences need not fill the budget.
- Quality uses grayscale intensity, contrast, Laplacian variance and proximity to heuristic event boundaries. Scores range from 0 to 100. Warnings indicate possible problems, including intentional fades or blur. Candidate similarity requires a 64-bit difference hash within five bits and small global and local color differences. The local check helps retain changed overlays. Cross-shot recurrences can be linked but are never dropped just for matching. Small text differences can still escape detection.
- Event timestamps denote onset. Before and after evidence uses nearby frames from the adjacent interval within 400 ms of the relevant edge. The middle of a long transition can fall outside both shots. An equally good event-adjacent duplicate can stand in for the shot midpoint. Missing sides are explicit. Stills and heuristics cannot establish precise animation techniques or meaning.

## Schema and files

All times use seconds. Intervals are half-open. IDs are deterministic within an analysis and join the following collections. Frame ordinals may change when selection changes. All paths are relative to the report directory.

| Field under `report.json → visual_evidence` | Meaning |
|---|---|
| `version`, `duration_s`, `config` | Version 1.0, analyzed interval up to 300 seconds, requested options and effective limit |
| `detected_shots`, `candidate_count`, `selected_count` | Detected intervals, distinct decoded candidate times, exported images |
| `represented_shots`, `unrepresented_shots`, `coverage_pct` | IDs and percentage of all detected shots with evidence |
| `shots` | Shot ID, detector index, bounds and frame, speech and event references |
| `frames` | ID, actual time, shot ID (null within a transition gap), path, role, reason, quality, optional similar frame, OCR, speech and event references |
| `events` | Transition or animation ID, zero-based source index in the corresponding editing list, type, onset, duration, evidence frame IDs and missing sides |
| `speech`, `excluded_segment_indices` | IDs and zero-based links to original transcript segments. Invalid intervals remain in the raw transcript and are omitted from joins |
| `ocr` | Status, language, observations, groups and warnings. Word boxes use left, top, width and height in exported JPEG pixels. Confidence is the engine score, not calibrated probability |
| `duplicates_removed`, `duplicate_records` | Same-shot matches with removed and kept times and reason. Other candidates can lose by quality or budget |
| `timings_s`, `warnings`, `contact_sheets` | Visual stages, limitations and chronological sheets of up to 20 frames each |

A frame references speech only when its actual instant falls inside the segment. A shot links each segment with positive interval overlap. OCR applies only at its sampled instant. Adjacent identical OCR text is grouped by observation ID without interpolation. Empty arrays and null references convey missing evidence. The validator checks times, joins, group members, duplicate links and image paths before export.

The portable ZIP includes `visual_evidence.json` mirroring the section, `ocr.json` mirroring the OCR object, JPEGs, numbered contact sheets, Markdown, JSON, transcript and optional translation. Existing `frames` rows retain `index`, `time_s` and `shot`. Full images are never embedded in JSON. The worker records stage times in the report. ZIP packaging, archive bytes and end-to-end wall time are displayed after report serialization.

### Actual Balanced example

Selected fields from one observation, with the referenced first word. The frame falls inside one speech interval while its shot overlaps two. No semantic relationship is implied.

```json
{
  "shot": {"id":"s0005","start_s":4.5,"end_s":6.93,"transcript_ids":["t0001","t0002"]},
  "frame": {"id":"f005","shot_id":"s0005","time_s":5.7,"path":"frame-05.jpg","ocr_id":"o005","transcript_ids":["t0001"]},
  "speech": {"id":"t0001","segment_index":0,"start_s":0.0,"end_s":6.18},
  "ocr_word": {"text":"PATEL","box_xywh":[132,350,56,13],"confidence":95.016922}
}
```

## OCR choice and limitations

[Tesseract](https://github.com/tesseract-ocr/tesseract) and its [fast language data](https://github.com/tesseract-ocr/tessdata_fast) use Apache 2.0 licensing. The CPU CLI works outside the Python ABI, with roughly 4 MiB of English data and 1.1 MiB of Hindi data in this test. Sparse text mode returns uncorrected TSV tokens, boxes and confidence. The display joins tokens with spaces. Original word strings and order remain available. One thread per call, 10 seconds per frame and a 180-second scheduling budget bound OCR. A final call can take up to 10 additional seconds. Missing binaries or languages yield unavailable status. Timeouts or partial failure preserve other evidence.

[EasyOCR](https://github.com/JaidedAI/EasyOCR) also supports Devanagari and English under Apache 2.0. Its [dependencies](https://github.com/JaidedAI/EasyOCR/blob/master/requirements.txt) include Torch, torchvision, OpenCV, SciPy and scikit-image plus separate detector and recognizer weights. For this isolated CPU-compatible environment the smaller CLI dependency and verified fixture results favored Tesseract. EasyOCR was evaluated from published requirements only. No comparative recognition claim is made.

Clean known-text fixtures produced `HELLO WORLD`, `नमस्ते भारत` and both together. On the actual Reel the visible sign at 5.7 s yielded the words `PATEL BANQUET HALL`, but surrounding graphics produced false tokens and other labels were misread. Low-contrast, stylized, small or moving text can be missed entirely. There is no labeled real-video accuracy measurement.

## Measured comparison

The cloud runner downloaded the public 88-second Reel anonymously once. All runs then used that same staged 720×1280, 30 fps copy, warmed Base weights, Hindi speech selection, CPU INT8 and the original 300-second cap. There were 50 shots, 49 transitions and 8 in-shot changes. The new modes used bilingual OCR. The original 12-frame run had no OCR. These single runs include some shared CPU activity. They are not T4 predictions.

| Metric | Original | Quick | Balanced | Detailed |
|---|---:|---:|---:|---:|
| Distinct candidates | 12 | 72 | 267 | 267 |
| Selected | 12 | 24 | 60 | 120 |
| Represented shots | 12 | 24 | 50 | 50 |
| Omitted shots | 38 | 26 | 0 | 0 |
| Coverage | 24% | 48% | 100% | 100% |
| Near-black frames | 1 | 0 | 0 | 0 |
| Scores below 60 | 1 | 1 | 2 | 2 |
| Same-shot duplicate removals | — | 4 | 19 | 34 |
| OCR observations / nonempty | — | 24 / 22 | 60 / 53 | 120 / 110 |
| Transitions with both sides | — | 0 | 5 | 32 |
| In-shot changes with both sides | — | 0 | 3 | 8 |
| Visual seconds including OCR and sheets | 2.16 | 12.50 | 28.36 | 45.23 |
| Total seconds | 23.65 | 35.91 | 53.29 | 75.69 |
| Peak summed RSS MiB | 654 | 603 | 609 | 672 |
| ZIP MiB | 0.34 | 2.36 | 5.85 | 11.31 |

Quick reserves all slots for shot coverage. The 26 omitted shots are listed individually in the export. Balanced reaches the 90% target on this clip but leaves some event sides missing. Detailed provides substantially more event context. Even then, not every transition gets a pair. Time, duplicates, quality and the output cap all constrain evidence. No black-frame guarantee applies to other videos.

| Seconds | Original | Quick | Balanced | Detailed |
|---|---:|---:|---:|---:|
| Staged source resolution | <0.001 | 0.001 | <0.001 | <0.001 |
| Technical without keyframe extraction | 4.50 | 4.27 | 4.64 | 5.94 |
| Candidate decode and JPEG writes | 2.161 | 4.024 | 5.517 | 5.251 |
| Quality and signatures | — | 1.063 | 3.841 | 3.545 |
| Duplicate selection | — | 0.016 | 0.040 | 0.081 |
| OCR | — | 7.217 | 18.310 | 35.469 |
| Alignment | — | 0.002 | 0.003 | 0.003 |
| Contact sheets | — | 0.181 | 0.649 | 0.878 |
| Model cache check | 0.174 | 0.130 | 0.121 | 0.124 |
| Model initialization | 1.139 | 0.959 | 0.964 | 0.717 |
| Transcription | 14.96 | 17.29 | 18.50 | 22.78 |
| Report rendering | 0.006 | 0.001 | 0.001 | 0.001 |
| ZIP packaging | Uninstrumented | 0.009 | 0.018 | 0.040 |

Wall time includes interpreter startup, staging, validation, serialization and packaging. Source resolution excludes the initial network download. Baseline technical time subtracts the instrumented FFmpeg keyframe calls. Baseline black and quality checks were applied afterward to its smaller exported JPEGs without temporal penalties. The cutoff of 60 is a diagnostic, never an automatic shot deletion rule. Memory is sampled process-tree RSS every 50 ms and may double-count shared pages or miss short peaks.

### Regression scope

The Python 3.13 cloud suite passed 89 tests with live Instagram and transcription enabled. Tesseract 5.5 ran the three actual reference fixtures. Notebook regressions also passed with ipywidgets 8 after the full suite with version 7. A Jupyter kernel installed the pinned worker into a fresh virtual environment and exercised upload, transcription, translation, OCR and ZIP export. This used existing system FFmpeg, OCR data and cached speech weights. The automated fixtures need PyAV, Pillow, ipywidgets, multilingual Tesseract data and fonts for full coverage. Missing optional test dependencies can cause skips.

A loopback-only existing Docker release passed private browser upload and analysis, unauthorized 401 responses on the upload and MCP paths, both MCP discovery routes and Python MCP analysis. A fresh container launch exhausted the cloud disk. No new Docker image was validated. Prior T4 results apply to the earlier notebook. New GPU behavior is covered by simulated regressions only.
