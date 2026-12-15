# Private Reel Breakdown on CPU Basic

This configuration serves one person on a single replica. Everyone with the app token shares the same
inbox and cache. Keep the Space private, even with authentication enabled. The app needs no paid API.
Free hardware can sleep and its disk can be reset. Confirm the free tier before creating a Space.

## Setup after approval

1. In Hugging Face Spaces select **Private**, **Docker**, **Blank**, and **CPU Basic** (2 vCPU, 16 GB).
   Leave paid hardware, persistent storage and automatic upgrades off. README metadata selects Docker
   and port 7860. The hardware suggestion does not enforce billing or visibility.
2. In Space Settings add **REEL_AUTH_TOKEN** as a **Secret**. Use a password manager to generate at
   least 32 random URL-safe characters. Never place it in a URL, a Git file or a public variable.
   Keep `REEL_HOSTED=1` and `REEL_WITH_UI=1`. The service refuses to start without a valid token.
3. Copy the approved Git tree, including the root Dockerfile, uv.lock and frontend package-lock.json,
   to the private Space. Exclude local data, logs, media, environments and secrets. The first startup
   fetches the public Faster Whisper Base weights into `/home/app/models`. Allow outbound HTTPS to
   Hugging Face and its model CDN. Startup fails if the cache cannot be populated within 300 seconds.
   Subsequent jobs use the local cache with CPU INT8 inference. A disk reset requires another download.
4. Check `GET /healthz` for an OK response. Open the Space's own HTTPS origin while signed into Hugging
   Face, enter the application token, and provide a public Instagram URL or your own video. Select
   **Analyse**. The page keeps the token in the password input only. **Upload only** returns an opaque
   filename for an MCP client. The public shell contains no media or results.
5. Confirm requests without the application credential receive 401 for both MCP endpoints and uploads.
   Test an upload and check the transcript and images. If the provider rejects anonymous Instagram
   requests, use a permitted upload. Review image advisories before enabling any external access.

## Routing and secrets

Python is the only externally bound service. It authenticates requests to `/mcp` (inspect and analyse)
and `/app/mcp` (React breakdown tool, URL only). The latter forwards JSON-RPC POST requests to Node
on loopback port 3092. Node calls the Python endpoint with a server-side bearer credential.
The container sets `REEL_ANALYZER_URL` and `REEL_ANALYZER_TOKEN` internally. Do not expose the Node port.
For a separate development adapter, use HTTPS outside loopback and secure inbound access separately.

Send `Authorization: Bearer <application-token>` or `X-Reel-Token: <application-token>`. The second
option leaves Authorization available for the private hosting gateway. Hugging Face access and the
app token are separate. The browser uses X-Reel-Token. ChatGPT compatibility depends on workspace
permissions and supported authentication. This image implements no OAuth flow. Test browser access
before relying on an MCP integration. Disable request header and path logging in any upstream proxy.

| Variable | Image default | Purpose |
|---|---|---|
| REEL_ALLOWED_HOSTS | HF_SPACE_HOST or legacy SPACE_HOST when available | Comma-separated hostnames without scheme. Set the exact Space hostname if necessary. Wildcards are rejected. |
| REEL_VIEW_DOMAIN | First Space host as HTTPS origin | Set to the dedicated view origin if using another host. |
| REEL_MCP_PATH | /mcp | Keep default for the root browser page. Custom paths serve the form at the endpoint plus /upload. |
| REEL_PUBLIC_FETCH | 1 | Set 0 for upload-only video access. Leave optional REEL_META_ACCESS_TOKEN unset unless official metadata is required. |
| REEL_WHISPER_MODEL / REEL_WHISPER_DEVICE / REEL_WHISPER_COMPUTE_TYPE | base / cpu / int8 | Local transcription settings. |
| REEL_DEADLINE_S | 210 | Queue and analysis share a deadline. Upload has a separate deadline. Keep below the Node timeout of 240 seconds. |
| REEL_MAX_CONCURRENT_JOBS | 1 | Keep one worker for CPU Basic. |
| REEL_REQUESTS_PER_MINUTE | 60 | Rolling process-wide budget including failed authentication and internal requests, except health checks. Resets on restart. |
| REEL_MAX_VIDEO_MB / REEL_MAX_UPLOAD_MB / REEL_MAX_DURATION_S | 150 / 200 / 300 | Download limit, upload limit and analysis seconds. Provider limits can be lower. |
| REEL_DATA_DIR | /home/app/media | Private ephemeral inbox, cache and job scratch. |
| REEL_UPLOAD_TTL_S / REEL_CACHE_TTL_S | 86400 / 3600 | Inbox and cache expiration. Cleanup runs at startup and at most 60 seconds apart while awake. |

The application restricts input to canonical Instagram URLs. FFmpeg inputs are limited to local protocols
and selected formats. yt-dlp still follows provider-managed media links. Use network egress controls for
stronger isolation. The process-wide quota protects compute but a noisy caller can exhaust it. Rotate the
app secret in Settings and restart if shared by mistake. Sleep pauses cleanup until the Space wakes.

## Cloud verification

Run `uv sync --locked --extra dev --extra transcribe` and `uv run --locked --extra dev --extra transcribe python -m pytest`.
For optional tests set `REEL_TEST_TRANSCRIBE=1` and `REEL_LIVE_URL` to an accessible public Reel.
Build with `docker build -t reel-private .`. Managed networks with an additional trusted CA may supply
a complete PEM bundle via BuildKit `--secret id=ca,src=/etc/ssl/certs/ca-certificates.crt`.
With the application secret injected into the cloud shell, run
`docker run --rm -p 127.0.0.1:7860:7860 -e REEL_AUTH_TOKEN reel-private`.
The non-root UID 1000 needs write access to the model and media directories. Do not mount an empty
root-owned directory over the cache. No client-side installation is needed.
