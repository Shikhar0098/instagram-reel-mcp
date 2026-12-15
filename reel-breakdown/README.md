# Reel Breakdown (MCP App)

An [mcp-use](https://docs.mcp-use.com) v2 MCP App. Its `analyse-reel` tool takes a public Instagram Reel
link and renders an interactive breakdown card in ChatGPT and Claude. The card shows:

- creator and stats
- a frame filmstrip
- a clickable edit timeline: shots shaded by motion, transitions (cuts, dissolves, fades, whip/wipes) and
  in-shot changes (titles, overlays, split-screen panels)
- the transcript
- an "Explain this edit" follow-up button

The analysis itself is done by the Python reel analyser in the parent folder. This app calls it over
JSON-RPC (see [backend.ts](backend.ts)), so this server stays a light Node app.

## Run locally

```bash
npm ci
echo 'REEL_ANALYZER_URL=https://<analyser-host>/mcp' > .env
npm run dev          # MCP endpoint at http://localhost:3000/mcp, Inspector at /mcp/inspector
```

Use `REEL_ANALYZER_URL` for the server-side endpoint and `REEL_ANALYZER_TOKEN` for its bearer
credential. Use HTTPS except on loopback. Never expose a standalone development server with
a backend credential. For hosted use, run the [private container](../docs/private-space.md).
It starts the Node server on loopback and authenticates callers before forwarding requests.
