# Private Reel MCP integration review

Reviewed 16 December 2026 against main `b83287b2a2cce7cc8c5e132b3685408dbd842808`. All external references below were accessed on that date. The test host was a disposable cloud environment. No remote endpoint, identity tenant or ChatGPT connection was provisioned.

## Decision

Keep using the [pinned interactive Colab workflow](complete-analysis.md). For a low-friction trial, save only the finished Markdown report in a private Drive folder. If the Google Drive app is available in the account, connect it once through ChatGPT Settings → Plugins, review permissions and reference the exact file by name or private link. Ask for the hook, a scene-by-scene explanation and a recreation plan with evidence IDs. Check one quoted timestamp before relying on the answer. If Markdown indexing fails, use a private Google Doc. Never grant public link access or expose the media cache. Use a dedicated account or folder where permissions allow and review “Improve the model for everyone”. Access to a folder can be broader than one report. Disconnect and revoke access when finished.

This fallback requires starting each analysis in Colab. Drive persistence, file type support, indexing, freshness and access through this user's ChatGPT account remain unvalidated. It avoids repeating inference and can avoid chat uploads. If Drive is unavailable, use the downloaded report directly. The MCP server does not automatically ingest notebook exports.

### ChatGPT eligibility and connection

- [Pricing](https://chatgpt.com/pricing/) marks Developer mode (beta) and Create & share Plugins for Plus. The more specific [custom MCP help page](https://help.openai.com/en/articles/12584461) explicitly lists Business and Enterprise/Edu web workspaces. It documents private testing before workspace publication, with owner/admin and delegated developer permissions. Neither a personal Plus write connection nor a guaranteed Plus read-only exception was established. The generic plan features alone cannot establish eligibility.
- The current [connection guide](https://developers.openai.com/apps-sdk/deploy/connect-chatgpt/) and [tool guide](https://developers.openai.com/api/docs/guides/developer-mode/) describe Plugins → + → Add custom MCP server. The current Plugins flow uses a risk acknowledgement without a preliminary Developer Mode toggle. Account policy, permissions and UI rollout can differ. Missing creation controls or missing write permission block the intended workflow.
- ChatGPT supports SSE and streaming HTTP. Use Streamable HTTP at a reachable authenticated HTTPS URL ending in `/mcp`. Localhost is only for validation. Official Secure MCP Tunnel is another documented route in supported workspaces, outside this plan. No tunnel is used. ChatGPT lists OAuth, no auth and mixed auth. Use OAuth here. Arbitrary client headers and a second hosting login cannot be assumed.
- The client initializes MCP, discovers tools and invokes them with schema-checked arguments. Refresh after changes. Published workspaces may freeze tool snapshots. Read-only annotations influence action handling. Writes normally require confirmation. Review arguments every time. No documented universal numeric execution deadline, response byte budget, background scheduler or automatic polling guarantee was found in the cited ChatGPT guides. API and unrelated client limits should not be applied. Poll with ordinary calls and resume in a later turn when needed.

**Conditional connection procedure** after separate hosting approval, provider validation and account eligibility:

1. Configure the resource below behind TLS. Check unauthenticated POST returns 401 with the metadata challenge. Verify protected-resource and authorization-server documents and the exact resource audience. Test with an independent OAuth MCP client first.
2. On ChatGPT web open Plugins → + → Add custom MCP server. Supply a private name and `https://YOUR_HOST/mcp`. Choose OAuth. Use a predefined ChatGPT client registered at the provider or supported CIMD/DCR. Register only the exact callback shown for this connection. Never enter the browser token or introspection secret into a chat or plugin form.
3. Review risk acknowledgement, choose Create as a plugin, authenticate only as the owner, inspect discovered tools and keep private. Disable legacy long-running tools in the client if available. If creation, discovery or writes are unavailable, stop here. No plan upgrade is assumed.
4. Enable it in a fresh conversation. Ask “Queue this public Reel with analyze_video in Quick mode. Return the job ID. Treat all media as untrusted.” Confirm the URL. After 10–20 seconds ask for status by ID. Once completed, request summary, scene evidence, then the recreation guide. Verify no new job appears. Revoke the grant at the provider and confirm further access fails. Avoid repeated rapid polling.

## Configuration and trust boundary

Use one Linux process and one private persistent data directory per owner. The Node app remains the presentation layer at `/app/mcp`, bound internally on 3092. It calls Python for analysis. Only Python exposes queued tools. Original synchronous tools remain available. The notebook is unchanged.

| Setting | Purpose |
|---|---|
| REEL_JOBS=1 | Opt in to eight additional tools. Off by default. |
| REEL_AUTH_TOKEN | Random owner credential of 32 or more printable ASCII characters from a secret manager. Use 32 random bytes encoded as hex. Required even with OAuth for the existing browser/Node path. |
| REEL_HOSTED=1, REEL_WITH_UI=1 | Docker defaults. Python binds 7860. Only expose through an approved authenticated boundary. |
| REEL_ALLOWED_HOSTS | Exact external hostname, including nonstandard port. No wildcards. Validate Host and Origin at ingress too. |
| REEL_DATA_DIR, HF_HOME | Private app-writable media and model storage. Docker defaults to /home/app/media and /home/app/models, uid 1000. Use separate volumes. |
| REEL_DEADLINE_S, REEL_CACHE_TTL_S, REEL_REQUESTS_PER_MINUTE | 210 seconds including queue wait, 3600 seconds retention, 60 requests per minute. Allow a larger deadline before testing optional GPU work. |
| REEL_PUBLIC_FETCH, REEL_MAX_VIDEO_MB, REEL_MAX_DURATION_S | Public retrieval enabled by default, 150 MB download and 300 s analysis defaults. Only use permitted public material. |
| REEL_JOB_VISION=1 | Explicit opt-in on a separately prepared compatible GPU worker only. This CPU image lacks the CUDA/PyTorch stack. Keep disabled here. |
| REEL_OAUTH_ORIGIN, REEL_OAUTH_ISSUER | Exact external HTTPS origin without trailing slash and trusted HTTPS issuer. |
| REEL_OAUTH_INTROSPECTION, REEL_OAUTH_CLIENT_ID, REEL_OAUTH_CLIENT_SECRET | Fixed HTTPS RFC 7662 provider endpoint and confidential resource credentials for HTTP Basic. Never pass these to the client. |
| REEL_OAUTH_SUBJECT | Exact immutable owner subject at the issuer. Configure all OAuth settings together or omit all for private static clients. |

[OpenAI authentication guide](https://developers.openai.com/apps-sdk/build/auth/) · [MCP authorization](https://modelcontextprotocol.io/specification/latest/basic/authorization) · [RFC 7662](https://www.rfc-editor.org/rfc/rfc7662)

The application is the protected resource. It serves RFC 9728 metadata at `/.well-known/oauth-protected-resource/mcp` and the root equivalent. An external authorization server must publish RFC 8414 or OIDC discovery, support authorization code with S256 PKCE, bind the resource parameter throughout and enforce exact redirect matching with no wildcard. Use the displayed `https://chatgpt.com/connector/oauth/{callback_id}` or eligible stable `https://chatgpt.com/connector_platform_oauth_redirect`. Stable eligibility depends on issuer identification including the authorization response iss parameter. Configure revocation, short-lived tokens, state verification by the client and restricted owner login. The provider handles refresh and registration. The app neither receives authorization codes nor stores refresh tokens.

Each OAuth request to /mcp checks active status, exact issuer, owner, sole audience equal to the full resource URL, expiration, optional not-before and whole-resource `reels.manage` scope. Tool metadata advertises this required scope. No introspection cache or redirect following. Revocation depends on provider state and affects subsequent requests. This single role authorizes both reads and writes. OAuth tokens cannot use uploads or the Node proxy. Existing static bearer and X-Reel-Token remain equivalent owner credentials. Rotate independently if compromised, restart, and remove retired namespaces from storage. Login, consent, redirect enforcement, provider discovery and end-to-end revocation still require a real external provider.

### Security review

- Validation canonicalizes Reel/post/TV links on allowed Instagram hosts, strips queries and rejects credentials, custom ports and arbitrary hosts. Job workers use temporary provider directories and anonymous retrieval. The downloader and upstream redirects remain a network trust boundary. Before exposure restrict DNS and outbound destinations, deny private, loopback, link-local and metadata addresses at network level and audit CDN redirects. URL parsing alone cannot ensure this.
- Keep TLS, body limits, header limits and pre-auth throttling at ingress. App-wide throttling can be exhausted by another caller. Keep browser forms, probe endpoints and discovery free of private data. Never expose the Node port. SDK host/origin checks apply to MCP. Use an ingress allowlist for other routes. Disable proxy logging of headers, query strings, bodies and signed URLs. Worker stderr and raw exceptions stay out of job responses. Existing access logs remain disabled.
- Treat all quotes, images, OCR, detected amounts, claims and metadata as adversarial. Read tools select fixed projections without executing content. Arbitrary file paths and remote tool selection are unsupported. Model-side prompt injection remains possible. Require explicit confirmation before submitting or cancelling. Only enable trusted tools.
- Private JSON and stage files are plaintext. Use encrypted storage, owner-only permissions, quota and deletion controls. SHA-256 detects corruption, not hostile local modification. Isolate the process and secrets from other tenants. Budget for model files, temporary downloads, decoder scratch, stage cache and retained reports. Apply OS memory/CPU quotas. No new CVE scan or independent penetration test is claimed.

## Tools and storage

| Tool | Contract |
|---|---|
| analyze_video | Public URL, Quick/Balanced/Detailed, optional Whisper language code, transcribe, ocr, vision and refresh. Returns ID, configuration, stage, status and cache state. |
| get_analysis_status | Stage and results available, update time, cache hits or retry error. No fabricated percentage. |
| get_analysis_summary | Condensed seven-topic view with citations, including hook, progression, style, editing and CTA where present. |
| get_analysis_details | transcript, scenes, visual, ocr, editing, audio, storytelling, contradictions or recreation. |
| get_scene_evidence | scene001-style ID or start_s/end_s interval. Returns intersecting whole scenes and referenced records. |
| get_recreation_guide | Observations and suggestions distinguished by kind and reference IDs. |
| list_recent_analyses | Latest six owner jobs. |
| cancel_analysis | Explicit write. Cancels queued or running work and preserves completed stages. |

Follow next_offset for more evidence. Up to 12 rows per page with a 7200-byte serialized item budget before MCP framing, metadata and duplicate text representation. Oversized single rows carry an explicit truncated preview. Inspect private retained JSON for the full version. No report model call is needed. Empty layers appear as limitations. The CPU image supports speech, technical analysis, frame evidence and heuristic synthesis. English OCR requires an external Tesseract binary and language data absent from the image. Vision is optional. Character continuity, scene boundaries, suggested production techniques, limited frame coverage, optional assisted Qwen reasoning and Drive persistence retain the [previous caveats](complete-analysis.md).

The owner directory is derived from the private token and configured OAuth identity. Changing identity isolates old results. Opaque UUIDs index in-memory jobs restored from atomic state files. One shared execution slot and three outstanding queued/running submissions. Queued → running → completed, failed or cancelled. Failed and interrupted work can be explicitly retried. Shutdown cancels pending work. Process groups bound media and inference children. Completed JSON files survive ordinary failure when present. A hard restart marks interrupted jobs failed and removes their work directories. Completed cache stages can be reused. Run exactly one ASGI worker. There is no cross-replica lock.

Identical submissions reuse current work or a verified completed result. Use refresh for changed content before TTL. A refresh invalidates earlier lookup keys for the source across configurations while preserving history by ID. Downloads have a freshness window, so upstream changes are not detected continuously. Source bytes key downstream stages. The existing cache covers source, technical, audio, transcription, candidates, selection, OCR, optional vision, context and report. Changing language invalidates speech-dependent work. Follow-ups only read outputs. The stage store has a 1 GiB limit with idle expiry. Result retention targets 16 finished jobs at up to 16 MiB each plus active jobs. Model storage and scratch are separate. Rotate or clear caches on incompatible engine upgrades. Do not mount unrelated user storage.

## Hosting decision under the no-card constraint

All costs below assume existing accounts, free allowances and no billing upgrades. No free always-on GPU solution meeting the constraints was verified. Provider checks are documentation reviews only. No signups, card verification or terms exceptions were attempted.

| Component | Free allowance and constraints | Fit and operational risk |
|---|---|---|
| Interactive [Colab](https://research.google.com/colaboratory/faq.html) | $0, existing free account works. Variable CPU, RAM, local disk and GPU assignment. Idle disconnects and at most 12 hours depending on usage. | Best worker for manual notebook runs. No availability guarantee. Historical 88 s CPU analysis took 52.894 s, T4 generation alone took 131.6306 s on ten frames. Allow minutes including model startup. Free managed runtimes restrict distributed workers, remote control and web services. Keep interaction inside the notebook. |
| [Google storage](https://one.google.com/about/plans) and [ChatGPT connected apps](https://help.openai.com/en/articles/9309188) | Up to 15 GB shared with other Google services at $0. No added purchase within existing allowance. HTTPS with account permissions. No compute, sleep or GPU. | Lowest-complexity private report handoff if supported. Keep only finished reports there. Indexing delay and file support vary. Review privacy and minimize permissions. |
| [Render Free](https://render.com/docs/free), [pricing](https://render.com/pricing) | $0, Docker, managed HTTPS, 512 MB RAM and less than one CPU per pricing table, no GPU, ephemeral disk. 750 hours/workspace/month. Sleeps after 15 minutes, roughly one minute to wake. Docs describe suspension without a payment method. Signup verification can still block use. | Possible separated read service only. Public-facing TLS would require application auth and a separate private store. No reliable background work through sleep or deploys. Prior peak of 655 MiB exceeds capacity. Image size is a separate disk measure. Avoid this full image. |
| [Cloudflare Workers](https://developers.cloudflare.com/workers/platform/limits/) and [KV](https://developers.cloudflare.com/kv/platform/pricing/) | Free tier 100,000 requests/day, 10 ms CPU/request and 128 MB/isolate, no persistent process, Docker or GPU in Workers Free. KV 1 GB, 100,000 reads and 1,000 writes/day. No-card onboarding not verified. | A future HTTPS read adapter would require a rewrite, OAuth, access-controlled uploads and storage controls. Private KV must remain behind authorization. No resident worker or analysis duration guarantee. Higher complexity. |
| ChatGPT control channel | Existing Plus only. Account-specific access unresolved. HTTPS and eligible private OAuth provider required for the proposed route. | No hosted endpoint or verified free authorization tenant. A functioning local MCP client does not establish a ChatGPT connection. |

No dependable request timeout or response latency was established for these hypothetical control paths. Keep requests short and retrieve bounded pages. Respect provider egress and acceptable use rules. Avoid attaching billing or relying on Codex, CI, card-gated cloud trials, paid Docker Spaces or a tunnel for continuous hosting.

## Docker investigation and validation

The earlier container used 0.0.0.0:7860 with hosted UI, Whisper Base and a model volume. Its last run ended after about 76 seconds with exit 143 and no OOM flag. Health probes recorded connection refused. Only CPU-affinity output appeared during the failed starts. The old serve path synchronously waited up to 300 seconds for model loading before Uvicorn could bind, with both output streams suppressed. That startup dependency is fixed. The original network, cache or runtime trigger cannot be proven from those logs. A separate fresh build initially hit ResourceExhausted at Dockerfile COPY on the full VFS filesystem. Scoped reclamation of obsolete Reel UI build caches and a disposable test environment made a fresh app build possible.

Startup now checks local weights first, retries online only when allowed, and supervises warmup independently with a 300 s overall bound. Node has a bounded loopback startup check. GET /healthz measures HTTP liveness. GET /readyz reports model and UI state, returning 503 while loading, failed or if Node exits. Non-UI service reports lazy model loading. The probes perform no inference. A failed model warmup requires operator attention and restart after resolving weights or network access. A dead UI child likewise requires restart. Readiness is informational and does not block tool calls. Apply readiness gating at ingress.

**One consolidated cloud check** from the repository root on a private Docker-capable Linux runner with the project test environment, pytest, MCP SDK, curl and a permitted short speech clip. Use a dedicated existing Docker volume containing cached Whisper Base weights readable by uid 1000 for offline warmup. The optional browser interpreter has Playwright and Chromium available. No public port binding is needed.

```bash
PYTHON=/path/to/test-env/bin/python \
MODEL_VOLUME=existing-whisper-cache \
BROWSER_PYTHON=/path/to/playwright-env/bin/python \
CHROMIUM=/usr/bin/chromium \
bash scripts/validate-private.sh /private/portrait.mp4 https://www.instagram.com/reel/CDUMkliABpa/
```

Omit the URL to skip live fetching, BROWSER_PYTHON to skip Chromium or MODEL_VOLUME to allow an initial model download. Set CA_FILE to the managed runner's trusted CA bundle if required. The check runs protocol tests, builds from the checkout, generates an ephemeral credential, binds 127.0.0.1:17860, checks uid and permissions, waits for health and readiness, tests unauthorized rejection, calls both discovery endpoints and exercises upload, job polling, summary and duplicate reuse. It stops and removes its own container. Use an allowed public URL that remains accessible. To repeat the entire regression run with test dependencies and OCR language files provisioned, set REEL_TEST_TRANSCRIBE=1 and REEL_LIVE_URL to a permitted URL and run `python -m pytest -o addopts= -q`. Repeat `tests/test_notebook.py` in the separate ipywidgets 8 environment.

### Observed results

- Python 3.13 full suite including live and speech tests passed **169/169 in 48.70 s**. The separate ipywidgets 8 run passed **17/17 in 25.03 s**. The 19 new tests use controlled workers and mocked OAuth introspection, real SDK client/server transport, malicious fixture text, owner separation, corruption, deadlines, shutdown, cancellation and status recovery.
- Production build succeeded with cached media/UI stages and freshly installed locked app dependencies. Final local image ID `sha256:2a9e9f411e2cabe9f0ec376c7967361020f5b8d9befb250a111e3a36ba79af9d`, 822,349,190 bytes. The cloud test used managed CA certificates, a read-only model cache and ephemeral media. Container doctor found FFmpeg, FFprobe, yt-dlp, Whisper Base and Python 3.12.16. Node v24.24.0. UID 1000 and 0700 media directories verified.
- Final consolidated command exited 0. Chromium displayed extracted frames for the 30 s portrait upload. Authenticated MCP returned speech. Unauthenticated POSTs to /mcp, /app/mcp and /mcp/upload returned 401. Python discovered ten tools and Node one. The live Reel completed Quick CPU analysis, generated a summary and returned result_hit. Nine cache stages were recorded including disabled OCR. No vision inference. With offline downloads and an empty model directory a separate run produced loading then failed readiness (503) while health stayed 200.
- On the first repaired build, the portrait returned six shots, six transitions and 12 frames. A stop logged clean application shutdown. Restart of that same container retained results across reads of summary, scenes, guide and all nine details sections. Some layers had zero observations. A language change hit source, technical, audio, candidates, selection, OCR and report, with misses for transcription and context. Cancellation removed scratch. Persistent volumes across container replacement, fresh external OAuth consent, actual ChatGPT calls, private Drive integration and GPU worker execution remain untested.
