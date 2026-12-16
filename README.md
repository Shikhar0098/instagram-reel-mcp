---
title: Reel Breakdown
emoji: 🎬
colorFrom: pink
colorTo: purple
sdk: docker
app_port: 7860
suggested_hardware: cpu-basic
license: mit
---

# Instagram Reel MCP

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Shikhar0098/instagram-reel-mcp/blob/d6215440a531965b001109b01c18b16335a3476e/notebooks/reel_analyzer.ipynb)

## Complete analysis in one Colab session

For the consolidated check, select a free T4, run setup, helpers and controls, then run the last
**Run Full Validation** cell once. Download **validation.zip**. For ordinary use stop at the
Analyze controls. The optional vision stage starts off. Session caching includes private media.
See [cache controls, the 19-section report and validation guide](docs/complete-analysis.md).

## Analyze on demand in a private notebook

The [notebook](notebooks/reel_analyzer.ipynb) uses the Python engine from pinned commit
`8e45f55`. Downloads require internet access. No API keys, Docker, tunnels or server setup are needed.

1. **Colab** — Open the badge and select a free CPU runtime or an available free NVIDIA GPU.
   **Kaggle** — Download the linked notebook from GitHub and import it in a private Notebook.
   Enable Internet in session settings (account verification may be required). Keep inputs and outputs private.
2. Run the setup, helpers and controls once. Setup uses the runtime's Python 3.11+ and FFmpeg, installing missing
   FFmpeg tools via apt on supported runtimes. The isolated engine environment is reused within the session.
3. Paste a permitted public Reel URL or select a video. If anonymous retrieval fails, clear
   the URL and upload a permitted copy. For large files use the Colab Files panel or Kaggle
   Add Input and paste the runtime path. The optional example cell works without widget interaction.
4. Choose **base** and **Auto**, then click **Analyze**. CUDA requires compatible NVIDIA
   libraries. GPU inference failures trigger a CPU INT8 retry. For memory pressure use **tiny**
   and **CPU**. Check Audio for any transcription error. Repeat without rerunning setup.
5. In Colab, click **report.json**, **report.md** or **analysis.zip** under the results.
   Alternatively, download files from `reel-reports/<run-id>/` via the runtime file browser.
   The ZIP includes JPEGs and a full timestamped text transcript when speech is detected.
   Colab can optionally save reports and cache models under `MyDrive/ReelAnalyzer`.
   Kaggle uses session storage in `/kaggle/working` by default.

### Visual evidence in the notebook

Open **Visual evidence** to choose Quick (24 frames), Balanced (60, default) or Detailed
(120). Leave **Max** at zero for the preset, or enter 1–120. Quality ranking and extra
event frames start on. OCR starts off. Enable **Read on-screen text** for English,
Hindi or both. On Colab the first OCR run attempts to install missing Tesseract packages.
If unavailable, the rest of the report still works. Processing is local to the runtime.

The ZIP includes chronological contact sheets, individual JPEGs, `visual_evidence.json`
and `ocr.json`. See the [schema, examples, benchmarks and free Colab checklist](docs/visual-evidence.md).
The browser and MCP keep their existing frame budgets.

### Optional semantic visual analysis

In the notebook, expand **Semantic visual analysis**. It starts off. For the first free T4
trial use Qwen3-VL 4B, CUDA FP16, Native, Quick, Max 2, 512 tokens and 768 px. Allow about 10 GB of free
disk for this model. Check the synthetic answer and source frames before relying on
descriptions. CPU tests showed incorrect numbers even in valid JSON. Both tested resolutions produced ten final observations on the benchmark Reel.
NF4 remains experimental. The [model review and Colab procedure](docs/semantic-analysis.md)
cover budgets, caching, output files, failure recovery and the fixed ten-frame comparison.

### Check GPU inference on free Colab

1. Open the badge in a new session. Under **Runtime → Change runtime type**, choose a
   free T4 if offered. Rerun setup, helpers and controls after changing hardware.
2. With **Auto** and **tiny**, analyze a short clip containing speech. Setup lists a
   candidate GPU and compute type. The worker checks the selected model with five seconds
   of synthetic audio, VAD off, and consumes the lazy decoder output before printing
   **CUDA inference passed**. A video without audio skips the check.
3. Check `audio.device`, `audio.compute_type` and `audio.transcript.available` in JSON.
   If the worker reports a CUDA error it retries on CPU INT8. Compare with an explicit
   CPU run. Keep the output message if reporting a failure.
4. Compare models on the same staged file, using the same spoken language, prompt and
   controls. Choose **large-v3-turbo** for transcription only. For translation, select
   another multilingual model. Allow extra time for first downloads.

Setup searches the kernel and isolated Python package directories for installed NVIDIA
libraries, including cuBLAS 12 and cuDNN 9. It prepends their directories to the
worker’s existing library path before importing CTranslate2. It never replaces system
CUDA. Each analysis reloads its model in a disposable process while reusing cached
weights. `timings_s` in JSON and Markdown covers the final attempt. Model download
includes the cache check. Report generation measures rendering and frame writes.
The displayed total also includes startup, retries, ZIP packaging and optional Drive copying.

### Hindi and multilingual transcription

- Try **small** for a first quality comparison with **base**. Try **medium** if memory and
  runtime allow, or **large-v3** on a capable free GPU. Larger models take longer.
- Choose Hindi for Hindi speech or Gujarati for Gujarati speech. For mixed languages,
  compare Auto with the dominant spoken language. Other languages appear by Whisper
  code and support varies by model. A short initial prompt with names or vocabulary
  in the intended script can help. Language and prompt choices cannot guarantee
  correct script, wording or names. Check important passages against the audio.
- **Transcribe** keeps the original Whisper segments in JSON and a timestamped copy in
  `transcript.txt`. **Transcribe + translate to English** runs another pass over the audio,
  adds a separate JSON translation and includes `translation.txt` in the ZIP.
  Translation can introduce additional errors.
- Keep VAD on initially. Raise the threshold to reject more background noise or lower
  it for quiet speech. Beam size trades speed for search breadth. Decoding uses zero
  temperature and independent windows. The optional repetition guard penalizes repeated
  tokens and blocks repeated four-token sequences. This can suppress genuine repetitions.
- Review warnings in Markdown and `segments[].flags` in JSON. Checks cover timing against
  the shorter of video, extracted audio and the analysis cap, overlapping intervals,
  repetition, unexpected or mixed scripts and decoder confidence. These are heuristics.
  Raw text and timestamps are retained even for flagged segments. No gaps are filled.
  Listen to the original before relying on names, amounts or translations.
- Progress messages show the current stage and total elapsed time on completion.
  File uploads are single-use. Select the file again to compare models. URL and path
  inputs remain editable between runs. Rerun the controls cell after updating the notebook.

The notebook accepts MP4, MOV, M4V, WebM and MKV uploads up to 200 MiB.
The engine analyzes up to 300 seconds of footage. Each inference attempt has a 15-minute limit.
Temporary input copies and downloads are removed after analysis. Staged originals, saved
reports, model caches and notebook outputs remain. Clear sensitive outputs and widget state
before sharing. Free session duration, accelerator availability and Instagram access vary.

Compatible MCP clients can inspect keyframes, estimated transitions, pacing, camera motion
and speech. See the [private MCP setup and ChatGPT eligibility review](docs/private-mcp.md).
A ChatGPT Plus connection has not been verified.

The repo has two parts:

| Part | What it is | Runs on |
|---|---|---|
| **Reel analyser** (this folder) | A Python [MCP](https://modelcontextprotocol.io) server on the official MCP SDK v2, served over **Streamable HTTP**. It does the real work: downloading the reel, ffmpeg, shot and transition detection, and Whisper. | Local, Docker, or Vercel (container) |
| **[Reel Breakdown](reel-breakdown/)** | An MCP App built with [mcp-use](https://docs.mcp-use.com) v2 that renders the analysis as an interactive card in ChatGPT and Claude. It calls the analyser. | [Manufact Cloud](https://manufact.com) |

![Reel Breakdown edit timeline: shots shaded by motion, cuts, a whip/wipe and in-shot title changes](docs/reel-breakdown-timeline.png)

*The Reel Breakdown card for a fast-cut edit: 11 shots, a whip/wipe past a pillar, and title and overlay
moments marked as in-shot changes. You can click a shot to see its frames and details.*

## The analyser

| Tool | What it returns |
|---|---|
| `inspect_reel(url)` | Creator, caption, posted date, view/like/comment counts, duration, resolution, aspect ratio, fps, codecs, file size, and a poster frame |
| `analyse_reel(url)` | Key frames (images), a timestamped transcript, and measured edit signals: shots, cut times, transitions (hard cut, dissolve, fade, flash, whip/wipe), in-shot changes (titles, overlays, effects, split-screen panels), pacing, motion level, and camera pans/tilts. It also returns a guide that tells the model how to explain the visuals, editing, animation and transitions |

Both tools also accept `video_file` (an uploaded video) as a fallback when Instagram won't serve the reel.

## Public reels only

| Access method | What it gives | When it is used |
|---|---|---|
| **Anonymous public fetch** (yt-dlp, no login) | The video file and public metadata | Default. Gets only what Instagram serves to a logged-out browser. It never sends cookies, passwords or session tokens, so **private reels are refused** with `not_public` |
| **Official Meta oEmbed** (Graph API) | Metadata only (author, title, thumbnail). It also confirms that a post is public | When `REEL_META_ACCESS_TOKEN` is set |
| **User-supplied file** | Anything you upload yourself | When you pass `video_file` |

The server never logs in and never bypasses Instagram's login wall, age gates or other access controls.
When Instagram refuses an anonymous request, the tool says so and tells the model to ask for an upload.

> **Terms of use.** Meta's official APIs don't provide video files for other accounts' reels, so the
> anonymous public fetch is the only way to get the video from a link. Meta's terms restrict automated
> collection, and reels are often copyrighted. Use this for your own content or for content you have the
> right to analyse. Set `REEL_PUBLIC_FETCH=0` to allow only uploads and official metadata.

## Quick start

Requirements: Python 3.10 or newer, and `ffmpeg` (macOS: `brew install ffmpeg`; Debian/Ubuntu: `apt install ffmpeg`).

```bash
python3 -m venv .venv && source .venv/bin/activate
uv sync --locked --extra transcribe     # omit the extra to skip speech-to-text
python -m reel_mcp doctor          # checks ffmpeg, yt-dlp and transcription
python -m reel_mcp warmup          # optional: download the speech model now (~140 MB for "base")
python -m reel_mcp serve
```

The MCP endpoint is **`http://127.0.0.1:8000/mcp`** (`reel-mcp serve` works too once the package is installed).
To check it with the MCP Inspector, run `npx @modelcontextprotocol/inspector`, choose *Streamable HTTP*,
and paste the URL.

## Connect a client

### Claude Code

```bash
claude mcp add --transport http instagram-reels http://127.0.0.1:8000/mcp
```

If you set `REEL_AUTH_TOKEN`, add `--header "Authorization: Bearer <token>"`.

### Claude Desktop (server on the same machine)

Bridge to the local HTTP server with `mcp-remote` in `claude_desktop_config.json`, then restart Claude Desktop:

```json
{
  "mcpServers": {
    "instagram-reels": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "http://127.0.0.1:8000/mcp"]
    }
  }
}
```

If you set a token, append `"--header", "Authorization: Bearer <token>"` to `args`.

### Hosted MCP clients

Use a private, authenticated connection. The Python tool server uses Streamable HTTP at `/mcp`.
The Docker image also exposes the React MCP app at `/app/mcp`. Set `REEL_JOBS=1` for asynchronous analysis with private evidence retrieval. The Python endpoint
supports optional OAuth introspection with an external provider. See the
[security, configuration and validation guide](docs/private-mcp.md) before enabling it.
Keep the Space private. A hidden URL alone provides insufficient access control.

## Fallback: upload the video yourself

If a reel is blocked (rate limit, login wall, or a private account you have access to), use your own copy:

- **Browser:** open `<MCP URL>/upload`, e.g. `http://127.0.0.1:8000/mcp/upload`, choose the file, and press *Upload*.
- **curl:** `curl -T reel.mp4 http://127.0.0.1:8000/mcp/upload/` (add `-H "Authorization: Bearer <token>"` if needed).
- **Folder:** copy the file into `data/inbox/`.

Each upload returns a name like `0123456789abcdef0123456789abcdef.mp4`. Tell the assistant to run `analyse_reel` with
`video_file="0123456789abcdef0123456789abcdef.mp4"`. Accepted types are mp4, mov, m4v, webm and mkv. Uploads are checked
with ffprobe and deleted after `REEL_UPLOAD_TTL_S` (24 h by default).

## Tool reference

`inspect_reel(url?, video_file?)` downloads the reel into a cache (reused for an hour, so a follow-up
`analyse_reel` is instant) and returns metadata, technical details and one poster frame.

`analyse_reel(url?, video_file?, max_frames=12, frame_width=512, transcribe=true, include_frames=true)`:

- **Frames:** one per shot. Spare frames go to long shots and to shots with in-shot changes, so movement and animation inside a shot are visible. Each frame is labelled with its time and shot.
- **Edit signals:** measured at up to 30 fps on downscaled frames.
  - *hard_cut*: a one-frame jump.
  - *dissolve*: a blend between two different shots.
  - *fade_to/from_black*, *fade_white*.
  - *flash_white* and *dip_to_black*: one to three frames.
  - *motion_cut*: a cut inside a burst of motion (whip pan, swipe, zoom-blur).
  - *whip_or_wipe*: a fast move, or a foreground object passing the lens, that ends on an unrelated picture with no visible cut.
  - *In-shot changes*: part of the picture switches in one step while the framing stays the same. This covers title or text animation, graphic and light-leak overlays, colour or flash effects, split-screen and picture-in-picture panels, and jump cuts. They are reported with a timestamp and the share of the frame that changed, but they don't start a new shot.
  - Per shot: motion level (static, low, medium, high) and camera pans/tilts from phase correlation.
  - Pace: average and median shot length, transitions per 10 s, and whether the cutting speeds up or slows down.
- **Audio:** loudness, silence, and a local [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
  transcript with timestamps. Music-only reels report "no clear speech".

Errors come back as tool errors with a stable code and a next step: `not_public`, `not_found`,
`invalid_url`, `too_long`, `too_large`, `public_fetch_disabled`, `file_not_found`, `bad_file`,
`missing_input` and `network_error`.

**Accuracy.** Cut detection was frame-exact on synthetic clips and on real Instagram footage spliced with
known cuts. Dissolve timing was within about 0.2 s. It was also checked frame by frame against a real
fast-cut edit with titles, effects, a pillar wipe and a collage sequence. All 10 transitions were placed
correctly, and the title, effect, collage and light-leak moments were flagged as in-shot changes (panel
switches close together are merged into one event). Two single-take reels produced no false events.
Camera moves, transition types and in-shot changes are still heuristics, so the model is told to check
them against the frames. Mask transitions and match cuts may be reported as hard cuts.

## Configuration

Settings come from environment variables or a `.env` file in the working directory.
See [.env.example](.env.example) for the full list.

| Variable | Default | Purpose |
|---|---|---|
| `REEL_HOST` / `REEL_PORT` | `127.0.0.1` / `8000` | Bind address |
| `REEL_MCP_PATH` | `/mcp` | Routing path only |
| `REEL_AUTH_TOKEN` | unset | Require `Authorization: Bearer …` on every request except `/healthz` and the upload page |
| `REEL_ALLOWED_HOSTS` | unset | Extra `Host` headers to accept (tunnel or domain). Wildcards are rejected in hosted mode |
| `REEL_PUBLIC_FETCH` | `1` | Anonymous public download on or off |
| `REEL_META_ACCESS_TOKEN` | unset | `<app-id>\|<client-token>` for official oEmbed metadata |
| `REEL_DATA_DIR` | `data` | Cache, uploads (`inbox/`) |
| `REEL_MAX_DURATION_S` / `REEL_MAX_VIDEO_MB` / `REEL_MAX_UPLOAD_MB` | `300` / `150` / `200` | Limits |
| `REEL_WHISPER_MODEL` | `base` | `tiny`, `base`, `small`, `medium` or `large-v3` |

## Private Docker Space

See [private Space setup](docs/private-space.md) for the required secret, startup, browser
workflow and limitations. The default image runs both services under a single external port.
The legacy Vercel recipe is separate and has not been validated for this configuration.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `not_public` for a reel you can open while logged out | Instagram is rate-limiting your IP. Wait, try from another network, run `pip install -U yt-dlp`, or upload the file |
| `421 Invalid Host header` | Add the hostname to `REEL_ALLOWED_HOSTS` |
| `401 unauthorized` | Send `Authorization: Bearer <REEL_AUTH_TOKEN>` |
| Transcript says "Transcription disabled" | `pip install 'reel-mcp[transcribe]'` |
| First `analyse_reel` is slow | The speech model is downloading; run `python -m reel_mcp warmup` once |

## Development

```bash
uv sync --locked --extra dev --extra transcribe
source .venv/bin/activate
python -m pytest                                  # unit + end-to-end over Streamable HTTP
REEL_TEST_TRANSCRIBE=1 python -m pytest           # also run real speech-to-text (macOS `say` or FFmpeg Flite)
REEL_LIVE_URL=https://www.instagram.com/reel/<code>/ python -m pytest   # also hit Instagram
```

```
src/reel_mcp/
  server.py        MCP tools, upload route, bearer auth, Streamable HTTP app
  sources.py       picks the access method: user file → official oEmbed → public fetch
  providers/       instagram_public.py (yt-dlp, anonymous), meta_oembed.py, user_file.py
  analysis.py      inspect/analyse reports, frame selection, markdown rendering
  editing.py       cut/transition/motion/pacing detection (numpy)
  media.py         ffmpeg/ffprobe wrappers
  transcribe.py    faster-whisper
  urls.py errors.py config.py cli.py
tests/             pytest: synthetic clips with known edits, providers, end-to-end over HTTP
reel-breakdown/    mcp-use MCP App (TypeScript): analyse-reel tool + React view; see its README
```

## License

[MIT](LICENSE)
