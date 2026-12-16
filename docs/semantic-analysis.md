# Phase 2C.1 · Grounded frame observations

[Open the pinned notebook](https://colab.research.google.com/github/Shikhar0098/instagram-reel-mcp/blob/d6215440a531965b001109b01c18b16335a3476e/notebooks/reel_analyzer.ipynb) in a private session. Engine revision `8e45f5580331ce0c919c7fb6c592dc7f09143b00`. Vision is **off by default**.

## Final Phase 2C.1 recommendation

Enable Qwen3-VL 4B on a free Colab T4 with native FP16, a **768 px maximum image edge** and **512 output tokens**. Both limits remain adjustable. The notebook, programmatic helper and engine share these defaults. Worker isolation, cleanup and bounded recovery are unchanged.

The user ran Phase 2C.1.2 on the same fixed ten frames from Reel Dg44iYvNrJS. Both runs used 512 tokens. These are actual Colab measurements supplied by the user. Generation time excludes model initialization and other pipeline stages.

| Maximum edge | Valid first pass | Final observations | Generation | Peak allocated VRAM | Truncated |
|---|---:|---:|---:|---:|---:|
| 512 px | 9/10 | 10/10 | 144.4785 s | 8577 MiB | 0 |
| 768 px | 8/10 | 10/10 | 131.6306 s | 8598 MiB | 0 |

At 768 px the user confirmed successful GPU cleanup, no incomplete observations, correct ₹5,00,000 readings on f003 and f034 and improved DJ sign recognition (“HALL RENT - PATEL”). These details and the modest 21 MiB increase in allocated memory support the recommendation. The 512 px run had one more valid first pass. Two runs on one Reel cannot establish a consistent speed or accuracy advantage. Allocated VRAM excludes some device overhead. Always compare financial details with the original images.

The model can still return an incompatible type for characters or its array elements. The schema expects an array of strings. A single string can be wrapped safely. Other invalid shapes trigger field diagnostics and bounded recovery while independent valid fields survive. A complete observation can still omit character details or contain incorrect claims. Inspect semantic_raw.json for validation errors and retry history.

## Phase 2C.1.2 · Description recovery

The supplied native FP16 T4 log contained 22 generations, covering the synthetic probe and ten individual images with one retry each. Replaying the same decoded text and syntax prefixes against the earlier Balanced export reproduced 8/10 final observations at 72bf801. The updated supervisor retained all 22 generated strings and recovered 10/10 descriptions plus the probe. No additional generation was performed. The supplied run measured 216.1627 seconds for frame generation including retries and 8625 MiB peak allocated. Neither number measures the revised prompt.

| Saved visual first passes | Count |
|---|---:|
| Parseable JSON | 9/10 |
| Strict schema valid | 0/10 |
| Type normalization performed | 1/10 |
| Valid after normalization | 0/10 |
| Length stops | 1/10 |
| Final recovered observations | 10/10 |
| Final incomplete observations | 0/10 |

All eleven first attempts started with setting. The previous prompt listed setting first among scalar properties and specified description separately. Only the retry supplied an opening key. Ten of those eleven attempts ended before the cap. This pattern suggests prompt following rather than output length as the main issue. Causation and first-pass gains require a fresh T4 trial. Full generations now prefill `{"description":"` including on the probe. The model supplies every character of the value and all closing syntax. A retry with a retained description requests only missing fields.

- Review semantic_raw.json using syntax_prefix + raw. raw is the unchanged decoded continuation. validation.raw_json_valid describes the assembled JSON with unique keys. schema_valid checks the unmodified payload. normalized_valid checks the allowed fields after normalization and filtering. normalized counts type conversions even on rejected responses. Cutoff recovery, unknown key filtering and merges are separate operations. The previous counter required an accepted response, hiding a singleton conversion on f002.
- Unknown model properties are recorded in ignored_fields and the original response. They cannot enter the exported observation. Supervisor-owned references remain protected. Complete original values take precedence. The f003 retry used ¥ and emitted required_description. The original ₹5,00,000 survived. For truncated f023, the retry supplied a description and storefront text while amounts and currency were ignored. The ledger retained RANGOLI DECOR ₹5,00,000. Structural success does not verify model claims such as QUITTAL.
- Each observation has recovery_status of direct, normalized, recovered or incomplete. A missing description with usable evidence yields a null description and partial report. Empty responses do not create observations. final_groups counts primary observations only. Check coverage.pending_or_failed for groups without evidence. The probe must still yield a usable description.

## Phase 2C.1.1 · Historical output reliability results

### Actual T4 evidence and replay

The user confirmed native FP16 on a free Tesla T4, successful ten-frame processing, session caching and GPU cleanup. The previous 256-token ten-frame trial had zero first-pass successes. The two-frame generation totals were 32.704 s at 256 and 34.334 s at 512, about 5% longer. Initialization was about 50 s per run. These measurements predate the updated prompt and validator.

The supplied 512-token Colab log contains a 143-token probe (15.6155 s), f001 (257 tokens, 15.1942 s), its short retry (40 tokens, 2.218 s) and f060 (296 tokens, 16.9218 s). Peak allocated memory was 8575 MiB (8.37 GiB). Replaying the original parser at 215591f yielded exactly one schema violation for f001. The value at `$.appearance` was the string `"Darkened, stylized"` while the schema requires an array. The exact response is in tests/fixtures/qwen_f001_257.json. The new validator wraps it as one item and retains all other fields. First-pass validity on those saved responses changes from 1/2 to 2/2. Nonempty fields are 11 and 12, compared with just one in the discarded f001 fallback. The sum of original first-pass frame generation times is 32.116 s. This is arithmetic on existing logs, not a new speed measurement. The probe still misread REEL 42 as REL42. The last frame shortened the hall sign and suggested a game interface without establishing that claim.

A second offline replay covered the same ten CPU first passes described below. Nine hit the 256 token cap with unfinished JSON. Using that cap as a retrospective length signal, the parser retained 10, 11, 10, 11, 14, 10, 13, 11, 9 and 10 nonempty fields respectively in chronological order (10.9 mean). Only one complete first pass passed validation. The f034 ledger originally contained ₹5,00,000 before its retry changed the amount. The new merge retains the original. The f003 response still invents 5,000,000. Recovery cannot establish visual accuracy.

An independent CPU Tesseract English sparse-text check on nine reviewed JPEGs at 288×512 and 432×768 returned @5,00,000 and 25,00,000 respectively for the ledger. Neither preserved the rupee symbol. The smaller image retained more of the f008 sign in this trial. This was a diagnostic on resized inputs only. Existing full-resolution OCR remains independent. No new CUDA or 768-pixel Qwen inference was available here.

### Previous behavior

- Default 512 tokens, maximum 1024. The supplied rich answers exceed 256 and fit 512. Raising the limit further has no measured benefit yet. The earlier baseline used 512 px. Larger images add vision tokens and potentially improve small text.
- Raw generations record token_limit, termination_reason (eos, length or other), truncated, validation errors and operations, plus nonempty_fields. EOS takes precedence at the exact limit. A length stop signals a generation cutoff. A complete JSON object at that boundary can still pass. first_pass in semantic_evidence.json counts primary groups only. Nonempty fields measure presence, never correctness.
- Single strings in array fields remain whole. Null arrays become empty and one-element string lists can populate a scalar. No numeric conversions or inferred values. Errors record field, expected and received types and reason. A length-cut object can contribute only fully decoded top-level members. One targeted retry requests remaining fields. Original validated members win. Invalid outputs and both attempts remain in semantic_raw.json. An unresolved partial result carries warnings. Unknown references and duplicate keys remain rejected. OCR discrepancies flag possible conflicts without reconciling values.
- Each analysis uses a fresh CUDA process. Cached weights avoid another download, while library import, processor setup and model load still recur. Check resources.initialized.processor_s and weights_s against timings_s.initialization. The latter also covers runtime setup after torch import. A prior probe cannot verify a newly initialized worker or catch a new device failure. Run a fresh probe each time. No persistent model allocations or verification bypass.
- A new kernel or rerun of the controls cell resets the checkbox. Old controls may remain visible after reconnecting. The previous button is retired on cell rerun. Verify ENABLED and the printed kernel settings. The exact original reconnect sequence could not be reproduced here. The final commented trial in the notebook runs independently of widget state.

## Free Colab validation

1. Choose **Runtime → Change runtime type → T4 GPU** on the free tier. If unavailable, defer GPU testing. Run setup, helpers and controls. Keep both Drive options off. Use only a permitted public [benchmark Reel](https://www.instagram.com/reel/Dg44iYvNrJS/) or a permitted unmodified upload. Clear the URL before uploading. No key, inbound connection or hosted inference service is needed.
2. First run with semantics disabled. Select Auto, Large-v3 Turbo, transcription only, Balanced visual frames, Max 0, quality and event frames enabled and Hindi + English OCR. Verify the existing ZIP, transcript, CUDA check, 50 shots and 60 frames on the original 88 s source. Source changes can change results. The earlier user-measured T4 baseline was 8.819 s transcription, 25.001 s OCR and 91.2 s total with download.
3. Expand **Semantic visual analysis**. Enable it, choose Qwen3-VL 4B, CUDA FP16, Native, Quick, Max 2, 768 edge, 512 tokens, Session and 1200 seconds for a cold download. Leave pairs, context and experiments off. Re-select an upload for every run. Click **Analyze**. Check free disk first, preferably 12 GB beyond technical outputs. Expect a single selected model download. Check the GPU name, memory samples, initialization and synthetic response. The white image has a red square left of a blue circle above REEL 42. Score content separately from successful generation and JSON parsing.
4. Save analysis.zip privately. Check all three semantic files and the two main reports. Confirm the worker exited and compare GPU free memory before and after. Repeat with **Fixed Reel benchmark** on. This replaces the primary budget with exactly ten timestamps, fails visibly if they are missing and should hit the cache. Record every attempt including failures. Keep 512 tokens for the fixed benchmark. Use identical settings and timestamps across candidates. SmolVLM2 500M may fail at the probe. Keep that result.
5. Optionally enable **Extra format comparison** with the fixed benchmark. It uses up to two extra JPEGs from one animation event, individually, as a pair, side by side and via Qwen's native video processor using sparse timestamped frames. Compare the same details and changes by hand. Two sparse samples give limited motion evidence. No event means no extra jobs. Native video is experimental and unverified. For separate trials toggle related pairs or context alone. To try NF4 change only Weights on CUDA Qwen, confirm actual 4-bit load and generation, and compare against Native. No T4 quantization has been validated.
6. Turn off fixed benchmark and experiments. Set Max 0. Run Quick then Balanced in the same session. Compare summed warm generation with 120 s for 12 images and 300 s for 24. Check peak reserved and total device usage against roughly 12 GiB. Record setup, download, initialization, probe, preprocessing, generation, validation, rendering, ZIP and wall time separately. Save console timings along with the ZIP. These are targets only. Check original technical files again with semantics off.

## Candidate assessment

Links pin the publisher cards and their corresponding config and weight manifests. Counts are safetensors parameter totals including the visual network, rounded in billions. Sizes are decimal GB for the published native safetensors, excluding tokenizers. All six repositories were public and ungated at review. Memory ranges are planning estimates for one modest image, short generation and FP16 execution, including overhead. They are not measurements or fit guarantees.

| Pinned publisher / model | B | License | GB | Context ceiling | Estimated GiB and T4 outlook |
|---|---:|---|---:|---|---|
| [Qwen/Qwen2.5-VL-3B-Instruct](https://huggingface.co/Qwen/Qwen2.5-VL-3B-Instruct/tree/66285546d2b821cf421d4f5eb2576359d3770cd3) | 3.755 | Qwen Research | 7.509 | 32K card | 8–11, possible, research restrictions |
| [Qwen/Qwen3-VL-4B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct/tree/ebb281ec70b05090aa6165b016eac8ec08e71b17) | 4.438 | Apache-2.0 | 8.876 | 262144 | 10–13, test with cap |
| [Qwen/Qwen2.5-VL-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-VL-7B-Instruct/tree/cc594898137f460bfe9f0759e9844b3ce807cfb5) | 8.292 | Apache-2.0 | 16.584 | 32K card | 17–21, exclude native |
| [Qwen/Qwen3-VL-8B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct/tree/0c351dd01ed87e9c1b53cbc748cba10e6187ff3b) | 8.767 | Apache-2.0 | 17.534 | 262144 | 19–23, exclude native |
| [HuggingFaceTB/SmolVLM2-2.2B-Instruct](https://huggingface.co/HuggingFaceTB/SmolVLM2-2.2B-Instruct/tree/be92141c8d0ceb98596a923c308ac2bbb4a7c466) | 2.247 | Apache-2.0 | 8.987 | 8192 | 6–9, possible, large FP32 download |
| [HuggingFaceTB/SmolVLM2-500M-Video-Instruct](https://huggingface.co/HuggingFaceTB/SmolVLM2-500M-Video-Instruct/tree/4cde9d208e19519c36917aa170fffc7e381aa0ad) | 0.507 | Apache-2.0 | 2.030 | 8192 | 2–4, small CPU test option |

The [3B research license](https://huggingface.co/Qwen/Qwen2.5-VL-3B-Instruct/blob/66285546d2b821cf421d4f5eb2576359d3770cd3/LICENSE) limits use to research or evaluation absent additional rights. Apache-2.0 permits use and modification subject to license, notice and redistribution terms. Media rights remain separate. Qwen2.5's config exposes 128000 positions despite the more conservative card guidance. All families accept images, multiple images and video through their respective Transformers processors. Use **4096 total tokens** as the practical ceiling here. All can be prompted for JSON. None gets a structural guarantee from greedy decoding. Only the two CPU-evaluated choices appear in the UI.

All six have PyTorch CPU paths in principle. FP32 weight RAM alone ranges from roughly 2 to 35 GB. Larger CPU jobs can take minutes per image. T4 lacks native BF16 acceleration. FP16 casting with SDPA is the proposed CUDA path for each family, subject to numerical and kernel testing. Qwen3 4B native tensors occupy about 8.27 GiB. At 36 layers, eight KV heads, 128 dimensions and two FP16 caches, 4096 tokens can add 576 MiB. Vision patches, temporary activations, allocator fragmentation, CUDA context and other processes also count. A 288 × 512 Qwen image contributes roughly 144 merged visual tokens. Pairs and larger images increase work.

Use Transformers' built-in architectures, PyTorch and torchvision. This avoids another server, separate model conversion or a second CUDA stack. [BitsAndBytes](https://huggingface.co/docs/bitsandbytes/main/en/installation) supports NF4 on T4-class compute capability in principle. Linear-layer NF4 or INT8 are possible experiments across families, subject to compatible modules and builds. Only Qwen4 NF4 is wired here, with FP16 compute and visual/head exclusions. It still downloads full weights. Do not extrapolate fit from four bits per parameter. Smol500 also publishes quantized ONNX components, which would need a separate multimodal pipeline. No second backend is installed.

The opt-in session overlay pins Transformers 4.57.6, Accelerate 1.12.0, tokenizers 0.22.2, safetensors 0.8.0, huggingface-hub 0.36.2, Pillow 12.1.1, jsonschema 4.25.1, num2words 0.5.14 and docopt 0.6.2. NF4 alone adds bitsandbytes 0.48.2. It relies on the kernel's matching torch/torchvision, NumPy, packaging and standard Colab dependencies. No system CUDA replacements. The download subprocess uses the technical environment's Hub client. A Colab image with incompatible packages may fail. The disabled workflow installs none of the overlay.

## Execution and evidence contract

The technical worker completes Whisper, releases the model and builds the visual manifest, OCR and alignment. Its exit releases the CUDA context before the optional supervisor starts. Only existing JPEGs are read. The supervisor uses an anonymous pinned snapshot, checks disk space and safetensor byte totals, then launches a separate offline inference process. The cache marker checks completeness, not cryptographic integrity. Use trusted personal storage. Session cache is under ~/.cache/reel-vision-v1. Choosing Drive explicitly requests mounting and stores weights under MyDrive/ReelAnalyzer/vision-models. The existing report-save checkbox separately controls media reports and Whisper caching. New weight bytes measure newly materialized files, excluding transport overhead.

GPU preflight uses nvidia-smi. The worker requires free memory headroom and limits the PyTorch allocator to the lesser of 12 GiB or free memory minus 1 GiB. Other allocations can exceed this. Check resources.before_worker, before_init, initialized, peak_allocated_mib, peak_reserved_mib and after_worker_exit. Raw generations include RSS, memory samples, input/output tokens, content and processor dimensions and stage seconds. Thumbnails preserve aspect ratio without enlargement. Smol pads to 512 square. Processors can round dimensions to patch boundaries.

The worker tries one targeted retry per invalid result at the configured limits. OOM retries shrink to at most 384 pixels and 160 tokens. Invalid probes stop the run. No automatic CPU substitution. The supervisor reaps timeouts, records partial work where available and exports warnings. An outer notebook watchdog covers the process group. Interrupting vision may lose in-flight records. Inspect warnings, restart the session for a broken overlay, shorten generation or lower resolution for memory pressure, increase time for downloads or disable vision. A new session clears temporary caches. A runtime disconnected before export cannot guarantee persistence.

- Presets cap primary images at 12, 24 or 48, override 1–48. Opening and closing, optional event pairs, new shots, temporal gaps, OCR, change evidence and image quality guide selection. Visual diversity is a proxy for character and setting diversity. Near duplicates are deprioritized. Related frames must share a shot or event and be within two seconds for normal pairing.
- Version 1.0 lives in semantic_evidence.json and report.json under semantic_evidence. Status is complete, partial or unavailable. Model, revision, backend, compute, configuration, timings_s, resources, verification, warnings and coverage describe the run. A supervisor launch failure may only produce a minimal unavailable envelope. Coverage records selected, omitted and failed IDs, reasons, represented shot intervals and separate extracted and semantic percentages. Only accepted primary observations count. Representing a shot does not describe every instant in it.
- Observations have stable job IDs, frame and shot references, exact times, kind and evidence_sources. Visual jobs never see narration or OCR. Assisted jobs run separately with overlapping speech and OCR where available, plus shot/event metadata. Sources indicate inputs, not proof of every claim. Experiments stay separate. Text disagreement checks compare explicit visible_text against OCR and miss differences inside prose. Neither source overwrites the other.
- Strict JSON Schema rejects unknown fields, duplicate keys and missing descriptions. The supervisor attaches and validates IDs and timestamps. Unreported strings become null and arrays become empty. Fields cover scene, setting, characters, appearance, objects, actions, spatial relationships, style, composition, framing, light, colors, graphics, text, possible changes, interpretations and uncertainties. Sparse answers often omit most details. No confidence scores. The model can still invent claims, infer attributes or ignore instructions. Review before sharing.
- semantic_raw.json keeps decoded attempts and syntax_prefix separately, including rejected responses. semantic_report.md is also appended to report.md. Generated text is untrusted. Prompts forbid identification, sensitive guesses and embedded commands. No tools, credential forwarding to the inference worker or remote model code. Offline library settings are not an OS security sandbox. Never follow generated links or instructions.

## Measured CPU diagnostics

Cloud AMD EPYC, four CPU quota, Python 3.13, torch 2.9.1+cpu, torchvision 0.24.1+cpu. No CUDA hardware. A permitted staged Balanced export supplied 60 JPEGs across 50 shots. The ten review instants below were checked visually. All descriptions are provisional. No independent human adjudication or general accuracy claims.

| CPU run | Weight download | Init | Peak worker RSS | Generation on 10 including retries | Generated tokens | Valid first → final |
|---|---:|---:|---:|---:|---:|---:|
| Qwen3 4B BF16 diagnostic only | 321.27 s | 3.50 s | 9935.6 MiB | 472.06 s | 2870 | 1 → 10 |
| Smol500 FP32 diagnostic only | 109.56 s | 2.79 s | 2325.9 MiB | 412.45 s | 2058 | 0 → 1 |

Identical first prompts, single-image inputs, 512 edge and 256 output tokens. Qwen used independent padded sequences in one CPU batch, taking 402.53 s plus 69.53 s for nine compact retries, preprocessing 0.42 s. Its 47.21 s per image is amortized throughput. A separate single f002 took 158.34 + 26.97 s. The notebook runs sequentially. Smol ran serially, averaging 41.25 s including retries, preprocessing 0.54 s. The diagnostic continued after a failed probe. Its retry used the short prompt without the later syntax prefix. A supervised rerun with prefix also failed the probe and stopped before real frames. Comparisons are directional. Loading uses mapped weights and timing excludes imports outside initialization. Shared CPU load varied. This CPU comparison did not measure Colab or GPU performance.

On the synthetic fixture Qwen generated 143 tokens in 92.33 s, correctly placed the shapes and misread REEL 42 as REL42. Smol identified both shapes in prose in 4.85 s. Its retry read REEL 42 but used the wrong structure and geometry. The following reference is based on the pixels, with Smol examples including rejected raw text.

| Frame / seconds | Visible reference | Qwen result | Smol result |
|---|---|---|---|
| f002 / 0.766667 | Gridded hall façade, two green circles, striped curb | All three, appropriately uncertain about sign | Invented Theatrical Banquet Hall |
| f003 / 2.233333 | ₹5,00,000 above gray bundle marked 500, red band | Read 500, missed amount | Called it a red gift box |
| f008 / 10.766667 | Two figures around desk, clock above, stairs right | Both figures, desk and stairs correct, sitting unclear | Called it a bank lobby despite hall sign |
| f023 / 27.8 | One figure, SWAD CATERERS left, RANGOLI DECOR right | Read first, RANGOUI on second | Invented cafe name |
| f028 / 31.5 | One chef hat, green apron, cash bundle | Clothing correct, invented red door | Clothing correct on retry |
| f033 / 37.6 | Two figures, DJ console between speakers, floor cable | Speakers and cable, omitted second figure | Unsupported suit and changing action |
| f034 / 39.9 | KHATA, RANGOLI DECOR ₹5,00,000, PAID, green tick | Read PAID, invented 25,000,000 | Read KHATA, wrong amount, invented software on retry |
| f037 / 41.733333 | Street figure under orange striped awning, another upstairs | Two positions, omitted sign | Read RANGOLI DECOR |
| f057 / 80.533333 | Four figures, curved arrows, two questions including LOSS KISKA HUA? | Four figures and arrows, missed wording | Circle recognized, unjustified 3D claim |
| f060 / 85.333333 | Two cars, hall, FOLLOW KARTE JAO | Cars and overlay correct, partial hall sign | Overlay in prose, accepted retry misplaced car and missed overlay |

Example excerpt from a schema-validated replay of the real Qwen batch. The description is unchanged.

```json
{
  "id": "v0003", "kind": "visual", "frame_ids": ["f008"], "shot_ids": ["s0008"],
  "start_s": 10.766667, "end_s": 10.766667, "evidence_sources": ["image"],
  "description": "A cartoon character stands in front of a reception desk with a clock and sign above it, while another character sits behind the desk, and a staircase is visible to the right.",
  "setting": null, "uncertainties": []
}
```

All ten Qwen descriptions represent **20%** of shots despite 100% extraction. Nine required compact retries. JSON success says little about accuracy or completeness. Both models rarely acknowledged uncertainty.

A separate adjacent f033/f034 pair and the original first 20-frame contact sheet were diagnostic inputs. Qwen took 184.03 + 37.81 s for both independent sequences together. Its retry distinguished DJ and PAID but inferred gender and posture, and called the sheet ten panels. Smol took 51.08 s for the pair and 92.96 s for the sheet including retries, missed one scene, miscounted panels and failed JSON on both. Prefer singles for detail. Review changes with a related pair. These exploratory inputs differ from the notebook's matched two-frame format test.

## Regression boundary

138 tests passed including the previous 137, real FFmpeg and notebook archive checks. The separate ipywidgets 8 notebook run passed 16 tests. Error paths including GPU failures use mocks. Browser analysis, MCP discovery and invocation and unauthorized requests were checked on the existing loopback container. No fresh Docker build was attempted with about 219 MiB free. No production dependency, authentication or hosting changes. Private notebook testing only. For the subsequent integrated workflow see [complete analysis](complete-analysis.md).
