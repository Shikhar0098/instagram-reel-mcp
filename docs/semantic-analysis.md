# Phase 2C.1 · Grounded frame observations

[Open the pinned notebook](https://colab.research.google.com/github/Shikhar0098/instagram-reel-mcp/blob/b17506d6f9dc6011e5d82cee591aae341d5e58c1/notebooks/reel_analyzer.ipynb) in a private session. Engine revision `7744311c880f86a669f7d380043c30ffa5e9871c`. Vision is **off by default**. The leading trial candidate is Qwen3-VL 4B because of its CPU results, Apache license and plausible FP16 footprint. T4 success and speed remain open questions.

## Free Colab validation

1. Choose **Runtime → Change runtime type → T4 GPU** on the free tier. If unavailable, defer GPU testing. Run all cells. Keep both Drive options off. Use only a permitted public [benchmark Reel](https://www.instagram.com/reel/Dg44iYvNrJS/) or a permitted unmodified upload. Clear the URL before uploading. No key, inbound connection or hosted inference service is needed.
2. First run with semantics disabled. Select Auto, Large-v3 Turbo, transcription only, Balanced visual frames, Max 0, quality and event frames enabled and Hindi + English OCR. Verify the existing ZIP, transcript, CUDA check, 50 shots and 60 frames on the original 88 s source. Source changes can change results. The earlier user-measured T4 baseline was 8.819 s transcription, 25.001 s OCR and 91.2 s total with download.
3. Expand **Semantic visual analysis**. Enable it, choose Qwen3-VL 4B, CUDA FP16, Native, Quick, Max 2, 512 edge, 256 tokens, Session and 1200 seconds for a cold download. Leave pairs, context and experiments off. Re-select an upload for every run. Click **Analyze**. Check free disk first, preferably 12 GB beyond technical outputs. Expect a single selected model download. Check the GPU name, memory samples, initialization and synthetic response. The white image has a red square left of a blue circle above REEL 42. Score content separately from successful generation and JSON parsing.
4. Save analysis.zip privately. Check all three semantic files and the two main reports. Confirm the worker exited and compare GPU free memory before and after. Repeat with **Fixed Reel benchmark** on. This replaces the primary budget with exactly ten timestamps, fails visibly if they are missing and should hit the cache. Record every attempt including failures. For a quality comparison repeat at 384 output tokens to test truncation. Use identical settings and timestamps across candidates. SmolVLM2 500M may fail at the probe. Keep that result.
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

The worker tries one smaller retry per invalid result or OOM, up to 384 pixels and 160 tokens with only opening JSON syntax prefilled. Invalid probes stop the run. No automatic CPU substitution. The supervisor reaps timeouts, records partial work where available and exports warnings. An outer notebook watchdog covers the process group. Interrupting vision may lose in-flight records. Inspect warnings, restart the session for a broken overlay, shorten generation or lower resolution for memory pressure, increase time for downloads or disable vision. A new session clears temporary caches. A runtime disconnected before export cannot guarantee persistence.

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

Identical first prompts, single-image inputs, 512 edge and 256 output tokens. Qwen used independent padded sequences in one CPU batch, taking 402.53 s plus 69.53 s for nine compact retries, preprocessing 0.42 s. Its 47.21 s per image is amortized throughput. A separate single f002 took 158.34 + 26.97 s. The notebook runs sequentially. Smol ran serially, averaging 41.25 s including retries, preprocessing 0.54 s. The diagnostic continued after a failed probe. Its retry used the short prompt without the later syntax prefix. A supervised rerun with prefix also failed the probe and stopped before real frames. Comparisons are directional. Loading uses mapped weights and timing excludes imports outside initialization. Shared CPU load varied. No cold end-to-end Colab timing or GPU memory measurement is available.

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

125 tests passed including the previous 89, real FFmpeg and notebook archive checks. The separate ipywidgets 8 notebook run passed 14 tests. Error paths including GPU failures use mocks. Browser analysis, MCP discovery and invocation and unauthorized requests were checked on the existing loopback container. No fresh Docker build was attempted with about 219 MiB free. No production dependency, authentication or hosting changes. Private notebook testing only. Storytelling, recreation and cross-modal synthesis remain out of scope.
