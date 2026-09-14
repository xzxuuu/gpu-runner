# Runpod setup for gpu-runner

This folder records the Runpod agent integration used by the adjacent
`gpu-runner` project. The integration is installed at the Codex user level, as
required by Runpod's official setup guide; no Runpod CLI, Flash SDK, API key, or
credential belongs in this folder.

Source instructions: <https://docs.runpod.io/agent-setup.md>

## Setup status (2026-09-14)

- Runpod skills: installed and verified in `~/.agents/skills/`.
- Runpod Codex marketplace: registered as `runpod` from the official GitHub
  repository.
- Runpod plugin: installed and enabled (`runpod@runpod` 1.2.0).
- Runpod MCP server: registered and enabled at `https://mcp.getrunpod.io/`.
- Runpod MCP authentication: connected and working.
- End-to-end Pod listing: verified successfully on 2026-09-14; the account
  returned an empty Pod list (`{"pods":[]}`).

## Reconnect if authentication expires

1. Open Codex's MCP controls, select **runpod**, and choose **Sign in with
   Runpod** (equivalently, run `codex mcp login runpod` in an interactive
   terminal).
2. Complete the browser-based OAuth sign-in and reload Codex if prompted.
3. Verify the connection by listing Pods. An empty list is a successful result.

If the installed plugin does not expose Runpod MCP tools after reload, register
the hosted server with:

```sh
codex mcp add runpod --transport http https://mcp.getrunpod.io/
```

Do not install `runpodctl` or the Flash SDK pre-emptively. The installed skills
will add those later, on demand, when a task actually needs them.

## GPU acceptance images

The `publish-runpod` GitHub Actions workflow builds two `linux/amd64` images in
GHCR using the commit SHA as the immutable tag:

- `ghcr.io/OWNER/puzzlegpu:SHA` is the normal CLI runtime image.
- `ghcr.io/OWNER/puzzlegpu:SHA-acceptance` runs the repository's complete physical
  CUDA acceptance suite, writes evidence below `/work/acceptance`, and then stays
  alive so its logs can be inspected before the cost-guarded Pod is deleted.

The acceptance image is defined by `Dockerfile.acceptance` and
`acceptance-entrypoint.sh`. Never scale to a real search until its `RESULT` file
and Pod logs say `PASS` for the exact runtime-image digest being promoted.

The budget acceptance build compiles CUDA architecture `86` only, matching the
Ampere RTX 3070/3090/A4000 test tier and keeping the remote builder within its
disk limit. Restore the portable architecture matrix before promoting an image
for heterogeneous production fleets.
