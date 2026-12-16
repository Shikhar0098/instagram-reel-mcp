# Phase 3.1 · Private connectivity dry run

Reviewed 16 December 2026 on main `e847a0a5a3c1a0f167bf8c17899e40413aee7b70`. This standalone development check never imports the analyzer. It exposes only a read-only, zero-input tool that generates a fresh random receipt on each invocation. The receipt is safe to compare. No media, model API, tunnel creation or tunnel management is involved.

## Eligibility and cost gate

The [OpenAI guide](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) requires a tunnel ID, a runtime key, an accessible MCP server and separate workspace access. The runtime and the app creator need Tunnels Read + Use in the associated Platform organization. Creating or editing the tunnel needs Manage. Do not expand the runtime key's permissions. The user's Plus account shows the Tunnel option and has an associated workspace. This is evidence of setup eligibility. It does not prove a successful poll, plugin creation or invocation.

I found no explicit tunnel-specific fee, required minimum credit balance or promise of zero-credit access in the guide, [API pricing](https://openai.com/api/pricing/), [developer pricing](https://developers.openai.com/api/docs/pricing/) or [official client](https://github.com/openai/tunnel-client/tree/v0.0.23). A ChatGPT subscription alone does not establish Platform billing eligibility. The client contacts Platform for metadata, polling and response delivery. The absence of a model API call cannot guarantee those operations are free. Before any live command, obtain explicit confirmation from OpenAI for this organization that these operations require no payment method, billing activation, credits or upgrade and approve the test. If unresolved, stop after dry run. Do not enable billing or buy credits. The ChatGPT invocation uses the existing ChatGPT workspace, outside this script.

## One procedure in a cloud browser

1. Use a personal **GitHub Codespace** created from this repository's `phase3-1-tunnel-smoke` branch on a two-core Linux x86-64 machine. Check your personal included minutes and storage first. Use only an account with no payment method and available free quota, or an enforced zero-spend cutoff. [GitHub billing](https://docs.github.com/en/billing/concepts/product-billing/github-codespaces) lists 120 core-hours and 15 GB-month for personal Free accounts. Ten active minutes on two cores use approximately 0.33 core-hours plus setup. Storage persists while stopped. [Terms](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features) permit project development/testing and restrict production hosting. Keep it attended and temporary. No Colab, permanent hosting, public ports or idle workarounds. Codespaces itself was not tested here.
2. Use a trusted, unshared codespace with no unrelated credentials. Disable **Remote: Auto Forward Ports** in the browser editor's settings before running. Do not forward any ports or open preview links. Verify Ports stays empty. Avoid terminal recording or debug traces. The client needs outbound HTTPS to api.openai.com for live operation. Never enter secrets into chat, source files, shell command arguments or plugin fields.
3. From the repository root, run the dry check in the browser terminal. If uv is missing, bootstrap it in a disposable cloud-only environment using the first line.

```bash
command -v uv >/dev/null || { python3 -m venv /tmp/reel-uv && source /tmp/reel-uv/bin/activate && python -m pip install uv; }
uv run --no-project --python 3.13 scripts/tunnel_smoke.py
```

The check downloads Python dependencies and the [official Linux amd64 archive](https://github.com/openai/tunnel-client/releases/tag/v0.0.23), verifies its pinned SHA-256, and extracts only tunnel-client into a temporary private directory. It tests 401 rejection, MCP initialization, discovery, invocation and real `doctor` using generated dummy credentials. This mode never starts the polling daemon. Ignore the first receipt. A doctor pass establishes local configuration and reachability only. No need to supply a real key for this step.

4. **Only after cost clearance and explicit approval**, confirm no other runtime is polling this tunnel. Confirm the only permitted callers are the intended personal workspace and organization. Keep the following terminal open for up to ten minutes.

```bash
uv run --no-project --python 3.13 scripts/tunnel_smoke.py --live
```

Copy the full existing **tunnel ID** for reel-analyzer from Platform tunnel settings. At the second prompt paste the restricted runtime key into the hidden terminal input. If hidden input is unavailable, the script fails closed. No saved secret or global OPENAI_API_KEY is needed. The child receives CONTROL_PLANE_API_KEY and CONTROL_PLANE_TUNNEL_ID in a minimal environment. Other processes with the same OS identity may read process environments, so use a clean isolated workspace. Credentials stay out of CLI arguments and diagnostic output.

5. Wait for **Healthy, ready, polling advanced**. The supervisor checks loopback /healthz and /readyz for 200 and requires two increasing recent values of commands_poll_last_successful_timestamp_seconds on /metrics. A ready response alone is insufficient. The admin UI is off. No Cloudflare process is launched. Stop if polling fails, check workspace association, correct project, Tunnels Read + Use, outbound access, client version and billing eligibility. Never post raw logs or credentials. If the provider requires an upgrade or payment, stop.
6. In ChatGPT web, select the associated personal workspace → Plugins → Add → Add custom MCP server → **Tunnel**. Choose **reel-analyzer** or enter its complete ID. Name it **Reel Connectivity Check**. Choose **No authentication** only for this harmless smoke test in the restricted workspace. Review the risk notice, acknowledge it and choose **Create as a plugin**. Keep private. Verify discovery lists exactly `connectivity_check`. If the UI requires OAuth, shows unrelated tools or cannot restrict use, stop. Never paste the Platform key into ChatGPT.
7. Enable the plugin in a new conversation. Ask “Call Reel Connectivity Check’s connectivity_check once with no arguments. Return the exact status and receipt from the tool. If no tool ran, say so.” Require a visible tool execution, status ok, and a **new** matching 24-hex-digit terminal receipt printed at that moment. The earlier local receipt, successful polling and discovery alone do not establish ChatGPT invocation.
8. Press Ctrl+C after the comparison. Remove the test plugin, stop and delete the disposable Codespace including storage. Keep the existing Platform tunnel. Revoke the key if compromised. Record only pass/fail and non-sensitive error categories.

## Authentication and follow-on decision

[Client configuration](https://github.com/openai/tunnel-client/blob/v0.0.23/docs/configuration.md) supports static MCP headers supplied by environment reference and disabled OAuth discovery. A per-run random X-Reel-Token protects the loopback MCP server including probes. The client supplies it upstream. Platform authenticates the runtime independently. ChatGPT's No authentication choice adds no per-user identity. Anyone authorized to use that tunnel can use the smoke tool.

Do not point this test client at the real analyzer. Only after a matching ChatGPT receipt, plan a separate private test of the merged server with REEL_HOSTED=1, REEL_JOBS=1, a strong REEL_AUTH_TOKEN and its existing [OAuth resource checks](private-mcp.md). Require ChatGPT OAuth for owner-specific access. Restore automatic OAuth discovery and remove both static MCP header injections so authentication cannot fall back to owner credentials. Verify tunneled discovery URL rewriting, issuer, actual resource audience, callback, revocation and rejection of other subjects before enabling writes. Fail closed on mismatch. The existing static header is technically compatible with a trusted client, but confers the same owner authority on every tunnel caller. Never map the Platform key to REEL_AUTH_TOKEN.

## Validation record

In the development cloud, the isolated script dependency environment passed local rejection, single-tool discovery, invocation and official doctor. A separate test harness used the official client with generated dummy credentials and a simulated loopback control plane returning empty polls. Health, readiness and an advancing poll metric passed in that simulation. All 169 existing tests collected. The 19 lightweight Phase 3 tests passed. No full media regression rerun, real credentials, live Platform connection, ChatGPT invocation or analyzer integration.
