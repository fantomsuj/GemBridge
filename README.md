# GemBridge

[![PyPI](https://img.shields.io/pypi/v/gembridge)](https://pypi.org/project/gembridge/)
[![CI](https://github.com/mingzi206-gh/GemBridge/actions/workflows/ci.yml/badge.svg)](https://github.com/mingzi206-gh/GemBridge/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/mingzi206-gh/GemBridge)](https://github.com/mingzi206-gh/GemBridge/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://github.com/mingzi206-gh/GemBridge/blob/main/LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-3776ab.svg)](https://github.com/mingzi206-gh/GemBridge/blob/main/pyproject.toml)

**English** | [简体中文](https://github.com/mingzi206-gh/GemBridge/blob/main/README_zh.md) | [繁體中文](https://github.com/mingzi206-gh/GemBridge/blob/main/README_zh-TW.md) | [日本語](https://github.com/mingzi206-gh/GemBridge/blob/main/README_ja.md) | [Español](https://github.com/mingzi206-gh/GemBridge/blob/main/README_es.md) | [한국어](https://github.com/mingzi206-gh/GemBridge/blob/main/README_ko.md) | [Security Policy](https://github.com/mingzi206-gh/GemBridge/blob/main/SECURITY.md) | [Changelog](https://github.com/mingzi206-gh/GemBridge/blob/main/CHANGELOG.md)

GemBridge is a local MCP server (`/mcp`, OAuth 2.1 + Bearer) and async task gateway (`/v1/*`, `/jobs`) that lets cloud AI web clients like **Gemini Web**, **Claude Web**, and **Meta Muse** work directly on your local repositories over HTTPS.

Even when a cloud client has no native Windows/desktop app and runs inside an isolated cloud VM that cannot reach `localhost`, GemBridge bridges it straight to your local project files, test runners, and existing local `stdio` MCP servers with automatic pre-mutation snapshots and 1-click rollback.

It requires no custom domain, runs with two Python dependencies (`starlette`, `uvicorn`), and includes a local web control console (loopback-only by default, with opt-in token-authenticated LAN/Tailscale mode for headless Linux) for managing workspaces, permissions, checkpoints, one-time pairing codes, and both local `stdio` and remote Streamable HTTP MCP servers.

![GemBridge Demo: 6-language /ui, 2-min OAuth pairing code, live permission hot-switch, unified Local + Remote HTTP MCP Hub, and snapshot diff rollback](https://raw.githubusercontent.com/mingzi206-gh/GemBridge/main/assets/demo.gif)

## What it does

- **Native Remote MCP (`/mcp`)**: Streamable HTTP (`2025-11-25`, including `notifications/progress` SSE keepalive streaming when `progressToken` is supplied) with built-in OAuth 2.1 (PKCE S256, Dynamic Client Registration, 2-minute one-time pairing codes, refresh token family revocation) and Bearer auth.
- **Built for Cloud-Web Speed & Quota Efficiency**: Losslessly slimmed native MCP schemas (~45% smaller in Power mode, up to ~61% with the 1-click **Solo Lite** optional-toolset preset in `/ui` + persistent `t`/`kt`/`Mt` token telemetry), zero-dependency symbol slicing (`files_read(symbol="...")` / `files_read_batch`), atomic edit + inline verify + optional auto-rollback (`files_patch(..., verify="pytest ...", rollback_on_fail=true)` with `.venv` auto-detection and `sha256` concurrent-edit guard), framework-aware test/build/shell log compaction (`compact=true`, plus opt-in `> 8 KB` auto-compact strictly post-redaction while keeping `files_read`/`files_patch` 100% lossless), batched search/glob/outline (`files_search_batch`, up to 8 concurrent queries per turn), cached `tools/list`, 1-shot session orientation (`workspace_spec`), event-driven smart waits, and pure-sleep fast-fail guardrails.
- **Persistent Local Memory & Multi-Client Coordination**: Zero-dependency SQLite WAL + FTS5 shared memory (`memory_manage`, 3-layer progressive disclosure, human-pinned rules, automatic conflict detection & 1-click yield if you already run an external memory MCP like `magpie-memory` or `mem0`), plus a multi-client / multi-agent coordination board (`collab_board`, including an optional structured blocker inbox `action="blockers"` and verification gate), advisory file leases, OAuth client aliases, and a silent Auto Flight Recorder (`activity_trail`) for 1-turn handoffs across web clients, CLIs, and IDEs.
- **Local & Opt-In LAN Control Center (`/ui`)**: Loopback-only and zero-login by default (`http://127.0.0.1:8787/ui`, returns `404` on any proxied/tunnel request), plus an opt-in `--ui-lan` (`TASK_GATEWAY_UI_ALLOW_LAN=1`) mode for headless Linux/LAN/Tailscale with private CIDR allowlists, master-token `HttpOnly` session login, and DNS-rebinding defense. Auto-detects your browser language with 6 built-in locales (`English`, `简体中文`, `繁體中文`, `日本語`, `Español`, `한국어`) across `/ui` and OAuth consent pages. Manage folders, switch permission profiles live, configure per-client read-only grants, post overseer directives, inspect processes, and roll back file edits.
- **Unified MCP Hub (Local `stdio` + Remote Streamable HTTP & Multi-Device Federation)**: Imports local `stdio` MCP servers from Claude Desktop, Claude Code, Cursor, Antigravity, Gemini CLI, VS Code, Windsurf, and Codex CLI, and bridges remote Streamable HTTP MCP servers with DNS-pinned SSRF protection and built-in OAuth 2.1 PKCE (including mounting another machine's GemBridge `/mcp` or `/mcp/ro` over Tailscale/LAN; see [`docs/MULTI-DEVICE-FEDERATION.md`](https://github.com/mingzi206-gh/GemBridge/blob/main/docs/MULTI-DEVICE-FEDERATION.md)). Includes `direct`/`catalog` routing, zero-config SWR tool-cache refresh ([`docs/CACHED-TOOLS-REFRESH.md`](https://github.com/mingzi206-gh/GemBridge/blob/main/docs/CACHED-TOOLS-REFRESH.md)), and 40s auto-async promotion into background `hub_*` jobs.
- **Automatic Snapshots & Guardrails**: Saves pre-mutation file snapshots with diff/rollback, keeps `.env`, `.ssh`, private keys, OS core directories, protected local control ports (CDP/proxy/GUI), and `~/.local-agent-gateway` isolated, and redacts secrets and `Set-Cookie`/`Authorization` headers from tool output.

## Quickstart

Requires Python 3.11+ and an HTTPS endpoint when connecting cloud clients ([Tailscale Funnel](https://tailscale.com/) for a permanent `*.ts.net` URL, [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) for an instant no-account `*.trycloudflare.com` URL, or your own domain behind Nginx / Caddy / frp via `--public-url` (see [`docs/custom-reverse-proxy.md`](https://github.com/mingzi206-gh/GemBridge/blob/main/docs/custom-reverse-proxy.md)); for private tailnet-only access without public internet exposure, see [`docs/tailscale-only.md`](https://github.com/mingzi206-gh/GemBridge/blob/main/docs/tailscale-only.md)). `git` and `ripgrep` (`rg`) are optional; text search falls back to Python when `rg` is not installed.

### Run directly

```bash
# Run without installing (recommended for quick start)
uvx gembridge up --workspace /path/to/your/code

# Optional: include hardened .xlsx / .docx / .pdf support (office_read & office_write)
uvx "gembridge[office]" up --workspace /path/to/your/code

# Or install persistently via pip / uv tool (recommended for daily use & OS services)
pip install gembridge                 # core (2 deps: starlette + uvicorn)
pip install "gembridge[office]"       # optional: adds openpyxl, python-docx, pypdf
gembridge up                                            # opens loopback /ui setup on first run
gembridge up --workspace /path/to/your/code             # Power mode (default, 24 tools; 26 with [office])
gembridge up --workspace /path/to/your/code --standard  # Standard mode (22 allowlisted tools, no shell)
gembridge up --workspace /path/to/your/code --read-only # Read-only mode (15 read-only tools)
gembridge up --workspace /path/to/your/code --ui-lan    # Headless Linux / LAN /ui with token login
```

`gembridge up` initializes `~/.local-agent-gateway` on first launch, generates a 64-hex `TASK_GATEWAY_TOKEN` with owner-only ACLs, starts the local gateway plus HTTPS tunnel (`--tunnel auto` prefers Tailscale Funnel over `cloudflared`), hot-syncs the live tunnel URL to `/ui` (without polluting `gateway.env` with ephemeral `trycloudflare.com` URLs), and prints both your `/mcp` URL and `http://127.0.0.1:8787/ui`.

To run the latest commit directly from GitHub before a PyPI release, use `uvx --from git+https://github.com/mingzi206-gh/GemBridge.git gembridge up --workspace /path/to/your/code`.

### CLI command reference

Run `gembridge --version` (`-V`) to inspect the installed version, or use any of these subcommands:

| Command | Purpose |
| :--- | :--- |
| `gembridge up` | Initialize if needed, start the gateway and HTTPS tunnel (`--workspace`, `--port`, `--tunnel`, `--public-url`, `--standard`, `--read-only`, `--ui-lan`, `--host`, `--ui-cidrs`, `--open`) |
| `gembridge stop` | Stop a running GemBridge process tree cleanly |
| `gembridge restart` | Restart the managed GemBridge gateway |
| `gembridge status` | Check supervisor PID, local `/health` status, and recent stderr logs |
| `gembridge ui` | Open the loopback Local Control Center (`http://127.0.0.1:<port>/ui`) in your browser |
| `gembridge pair` | Generate a 2-minute single-use `XXXX-XXXX` OAuth pairing code (`--read-only`, `--profile`, `--json`) |
| `gembridge token` | Copy `TASK_GATEWAY_TOKEN` to the local clipboard without printing it |
| `gembridge rotate-token` | Atomically generate a fresh 64-hex `TASK_GATEWAY_TOKEN` with owner-only ACLs |
| `gembridge doctor` | Run built-in local health, ACL, workspace, tunnel, and DB checks (`--json`, `--live`) |
| `gembridge service` | Manage OS background services: `install`, `uninstall`, `status`, or `render` (Windows Task Scheduler, Linux `systemd --user`, macOS `launchd`; install requires `pip install` or `uv tool install`, not an ephemeral `uvx` cache) |

### Or ask your coding agent

Paste this repository URL into Antigravity, Claude Code, Codex, or Cursor and ask it to install and verify `GemBridge`. The included [`AGENTS.md`](https://github.com/mingzi206-gh/GemBridge/blob/main/AGENTS.md) contract requires the agent to ask which workspace folder and security profile you want before configuring anything.

## Connecting clients

For the **Gemini macOS app** with a **Local MCP** connector, follow the [local setup and read-only test](https://github.com/mingzi206-gh/GemBridge/blob/main/examples/gemini-macos/README.md). The app starts a small adapter that connects to GemBridge on the same Mac over loopback. For remote clients, use the HTTPS instructions below.

1. Copy the HTTPS `/mcp` URL (or `/mcp/ro` for read-only-clamped access) from the terminal output or from `http://127.0.0.1:8787/ui` (for example `https://<your-host>.ts.net/mcp`).
2. Add it as a Custom MCP server in **Gemini Web**, **Claude Web**, **Meta Muse** (gives Muse Web full local Windows/macOS/Linux workspace + local/remote MCP Hub access without a native desktop app), **Cursor**, **Claude Code**, **Antigravity**, or **VS Code**.
3. For **OAuth 2.1 web clients**, generate a **2-minute one-time pairing code** via `gembridge pair` (add `--read-only` or `--profile standard` to cap that client) or click **Generate 2m Pairing Code** in `/ui`, then paste that `XXXX-XXXX` code into the local authorization page (so your master `TASK_GATEWAY_TOKEN` never touches a browser form). Pasting the master token directly also remains supported.
4. For **Bearer clients**, pass `Authorization: Bearer <TASK_GATEWAY_TOKEN>` (use `gembridge token` to copy privately to clipboard).

<details>
<summary><strong>Copy-paste client config snippets (Claude Code, Cursor, VS Code, Gemini CLI)</strong></summary>

Replace `https://YOUR-GEMBRIDGE-HOST/mcp` with your tunnel or tailnet URL (use `/mcp/ro` for read-only-clamped access). Clients that support MCP OAuth 2.1 can omit `headers` and sign in with a 2-minute pairing code (`gembridge pair`).

**Claude Code** (`.mcp.json` — or run `claude mcp add --transport http gembridge https://YOUR-GEMBRIDGE-HOST/mcp`):

```json
{
  "mcpServers": {
    "gembridge": {
      "type": "http",
      "url": "https://YOUR-GEMBRIDGE-HOST/mcp",
      "headers": {
        "Authorization": "Bearer ${TASK_GATEWAY_TOKEN}"
      }
    }
  }
}
```

**Cursor** (`.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "gembridge": {
      "url": "https://YOUR-GEMBRIDGE-HOST/mcp",
      "headers": {
        "Authorization": "Bearer ${env:TASK_GATEWAY_TOKEN}"
      }
    }
  }
}
```

**VS Code / Copilot** (`.vscode/mcp.json` — uses OAuth 2.1 automatically, or add `headers` for Bearer auth):

```json
{
  "servers": {
    "gembridge": {
      "type": "http",
      "url": "https://YOUR-GEMBRIDGE-HOST/mcp"
    }
  }
}
```

**Gemini CLI** (`.gemini/settings.json` — uses `httpUrl` for Streamable HTTP):

```json
{
  "mcpServers": {
    "gembridge": {
      "httpUrl": "https://YOUR-GEMBRIDGE-HOST/mcp",
      "headers": {
        "Authorization": "Bearer $TASK_GATEWAY_TOKEN"
      }
    }
  }
}
```

</details>

> [!WARNING]
> **Provider policy & account safety**: Connecting Gemini (or any cloud client) to GemBridge does not change that provider's terms, usage limits, or abuse protections. Prefer supervised sessions and least privilege (`/mcp/ro` or a `--read-only` pairing code first), respect limit/`429` signals instead of routing around them, and never rotate accounts, projects, or API keys to combine allowances. If a provider restricts your account, pause writes, revoke sessions, disconnect, and use only the provider's official verification/appeal flow. See [`docs/PROVIDER-POLICY.md`](https://github.com/mingzi206-gh/GemBridge/blob/main/docs/PROVIDER-POLICY.md) before running scheduled, unattended, or multi-client workloads.

> [!IMPORTANT]
> **Gemini Web activation step (common pitfall)**: Seeing `Live schema N / N tools` in Gemini Developer Mode means OAuth and `/mcp` are already connected, **but Gemini Web does not automatically attach custom MCP connectors to existing chats or plain prompts**. Open a **new chat** and explicitly invoke **`@Gembridge`** (matching the connector name you configured) in the prompt box, or enable the connector in a Gem, e.g.:
> `@Gembridge call workspace_spec and files_list to inspect my local workspace`
> Check Developer Mode's **Event log** tab and `http://127.0.0.1:8787/ui` activity logs to confirm tool calls reach your machine. If reads work while writes fail, verify in `/ui` that your profile is **Power** or **Standard** (not **Read-Only**) and **Pause writes** is OFF. If a trusted single-user client prompts for confirmation on every non-readonly tool call, you can opt into **Reduce client confirmation prompts (`TASK_GATEWAY_MCP_READONLY_HINTS_ALL=1`)** under `/ui` -> **Workspace** (server-side capability gates remain strictly enforced). To cut prompts without that trade-off, see [`docs/GEMINI-WORKFLOW.md`](docs/GEMINI-WORKFLOW.md) for batch-first habits and how to pin rules an agent finds on its own.

**Plain-HTTP Gemini Scheduled Tasks (`local-architect` skill)**: Generating `~/.local-agent-gateway/generated/local-architect-skill.md` is a **source-checkout** workflow via `python init.py --workspace /path/to/your/code` (PyPI wheel `gembridge up` does not write `generated/local-architect-skill.md`; you can also copy [`templates/local-architect-skill.tmpl.md`](https://github.com/mingzi206-gh/GemBridge/blob/main/templates/local-architect-skill.tmpl.md) directly). Import it as a skill named `local-architect` and provide your token privately in chat (never inside the skill body).

## Permission profiles & scope

Switch profiles live in `/ui` or via `TASK_GATEWAY_SECURITY_PROFILE` in `gateway.env` without restarting:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/mingzi206-gh/GemBridge/main/assets/console-overview-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/mingzi206-gh/GemBridge/main/assets/console-overview-light.png">
  <img alt="GemBridge Local Control Center" src="https://raw.githubusercontent.com/mingzi206-gh/GemBridge/main/assets/console-overview-light.png">
</picture>

| Profile | Native MCP tools | Capabilities |
| :--- | :--- | :--- |
| `power` *(default)* | 24 | Full workspace edits, `files_search_batch`, `checkpoints_manage`, `memory_manage`, `collab_board`, `shell_exec`, persistent dev servers (`proc_manage`), guarded `git push` |
| `standard` | 22 | Workspace edits, `files_search_batch`, `checkpoints_manage`, `memory_manage`, `collab_board`, and 10 allowlisted runners (`git`, `rg`, `pytest`, `python_check`, `npm_test`, `bun_test`, `go_test`, `cargo_check`, `session_sync`, `wt`), no arbitrary shell |
| `readonly` | 15 | Listing, globbing, search, batch search, outlines, file/image reads, read-only `memory_manage`/`collab_board`, `workspace_spec`, and read-only `git` / loopback `GET` probes only |

- **Extra folders (`@mount`)**: Add additional directories visually in `/ui` or via `TASK_GATEWAY_EXTRA_ROOTS=docs:ro=/path/to/docs;libs:rw=/path/to/libs`, accessible as `@docs/...` and `@libs/...` with per-mount read-only or read-write controls.
- **Whole-drive access (opt-in, default OFF)**: Disabled by default to prevent accidental full-disk scans. Toggle `TASK_GATEWAY_ALLOW_BROAD_ROOTS` on in `/ui` if you want to mount local drives or select a drive root; the control directory, credential files, and OS core folders (`C:\Windows`, `Program Files`, `/proc`, `/sys`, `/dev`, `/etc`, `/usr`, `/System`, `/Library`) remain isolated.
- **Local Desktop Handoff (opt-in, default OFF)**: Disabled by default (`TASK_GATEWAY_ALLOW_DESKTOP_HANDOFF=0`). When explicitly enabled in `/ui` or `gateway.env`, exposes 1 additional tool (`desktop_handoff`, in `power`/`standard` only) for opening safe `http(s)` URLs, opening non-executable workspace files in the default viewer, rate-limited notifications, and clipboard writes. Redacted `clipboard_read` (16 KiB cap) requires a separate opt-in flag (`TASK_GATEWAY_ALLOW_CLIPBOARD_READ=1`).
- **Optional `[office]` pack (`office_read` / `office_write`)**: Install `gembridge[office]` to read/write `.xlsx` and `.docx` and read `.pdf` with streaming zip-bomb caps, OOXML `.rels` / `[Content_Types].xml` inspection (preserving benign `http`/`https`/`mailto` links), Excel formula/DDE guards, and binary checkpoints. Adds 2 tools in `power`/`standard` (1 read-only tool in `readonly`) while keeping core strictly 2 dependencies.
- **Local `gateway.env` power tuning**: Optionally configure local-only, append-only `TASK_GATEWAY_EXTRA_PATH` (appended strictly *after* `ctx.bin_dir` and OS system `PATH`, validated against workspace/`@mount`/control dir (`~/.local-agent-gateway`)/temp/world-writable directories) for user-space CLIs in `shell_exec` and `job_submit(tool="shell")`, `TASK_GATEWAY_DEFAULT_PATH` (default: existing Homebrew/`/usr/local/bin`/`~/.local/bin`/`~/.bun/bin`/`~/.cargo/bin` on macOS; `off` to disable), `TASK_GATEWAY_SSE_KEEPALIVE` (default on: long waits stream SSE keepalives and allow `wait_sec` up to 55), plus hard-clamped `TASK_GATEWAY_MAX_READ_LINES` (`100..2000`, default `800`) and `TASK_GATEWAY_MAX_OUTPUT_CHARS` (`4000..80000`, default `32000`).
- **Emergency pause**: Flip **Pause writes** in `/ui` to reject all remote mutations with `423 Locked` immediately.

## MCP Hub (Local `stdio` + Remote HTTP & Multi-Device Federation)

GemBridge aggregates both local `stdio` MCP servers and remote **Streamable HTTP MCP** servers behind the same `/mcp` endpoint:

- **Local `stdio` servers**: Click **Scan local MCPs** in `/ui` to discover servers from installed editors (including Windsurf and Codex CLI), or add curated **1-click presets** (`chrome-devtools` with automatic `127.0.0.1:9222` CDP detection, `playwright`, `context7`, `memory`, `sequential-thinking`).
- **Remote Streamable HTTP + OAuth 2.1 PKCE**: Click **+ Add manually** -> **Remote HTTP** in `/ui` to connect hosted MCP servers with custom headers or browser OAuth 2.1 PKCE sign-in, protected by DNS-pinned SSRF checks and secret redaction.
- **Multi-device federation**: Point **Remote HTTP** at another machine's GemBridge `/mcp` or `/mcp/ro` over Tailscale (`*.ts.net` / `100.64.0.0/10`) or trusted LAN in `Catalog` mode to work across machines with zero extra schema tokens and built-in `X-GemBridge-Via` loop protection. See [`docs/MULTI-DEVICE-FEDERATION.md`](https://github.com/mingzi206-gh/GemBridge/blob/main/docs/MULTI-DEVICE-FEDERATION.md).
- **Routing & cache freshness**: Keep small frequent servers in `Direct` mode and route large toolkits into `Catalog` mode (`mcp_hub_search` + `mcp_hub_call`) with 48 KB output caps and zero-config SWR cached-tool refresh ([`docs/CACHED-TOOLS-REFRESH.md`](https://github.com/mingzi206-gh/GemBridge/blob/main/docs/CACHED-TOOLS-REFRESH.md)).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/mingzi206-gh/GemBridge/main/assets/console-hub-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/mingzi206-gh/GemBridge/main/assets/console-hub-light.png">
  <img alt="GemBridge Local MCP Hub" src="https://raw.githubusercontent.com/mingzi206-gh/GemBridge/main/assets/console-hub-light.png">
</picture>

### Gemini Web multimodal image note & built-in vision fallback

`files_read_image` and bridged MCP Hub screenshot tools (such as `chrome-devtools` and `playwright`) return standard MCP `ImageContent` blocks, which work natively in Claude Web, Cursor, Claude Code, and Antigravity.

**Gemini Web (`gemini.google.com`) currently strips non-text `ImageContent` blocks from custom MCP tool results before passing them to the model.** GemBridge keeps standard `ImageContent` intact (so it works automatically once Google enables image forwarding) and gives you four practical options right now — all with zero extra Python dependencies:

1. **Built-in zero-dependency vision fallback (recommended for automated UI vision)**: Default **OFF** (`TASK_GATEWAY_VISION_PROVIDER=off`, zero outbound calls). Open `http://127.0.0.1:8787/ui` -> **Workspace** -> **Image vision fallback** -> **Configure...** (or set `TASK_GATEWAY_VISION_*` in `gateway.env`) to attach either a local **Ollama / LM Studio** vision model (`openai` compatible) or **Gemini REST API** (`gemini-2.5-flash`). Once enabled, `files_read_image` automatically appends a structured `vision_description` (and supports custom `question=...`) inside the text block so Gemini Web can inspect UI layouts, shapes, colors, and text directly; API keys stay strictly in local `gateway.env` and are redacted from all logs/outputs.
2. **Built-in zero-API-key offline OS OCR**: Pass `ocr=true` to `files_read_image` (or set vision backend to **Built-in OS offline OCR** in `/ui`) to extract visible text locally using `Windows.Media.Ocr` (Windows 10/11), Apple `Vision` (macOS), or `tesseract` (Linux) with no API key and no outbound network traffic.
3. **Interactive debugging (zero setup)**: Paste or drag local screenshots directly into the Gemini Web chat input (native multimodal attachment), while letting GemBridge handle repository search, edits, and tests.
4. **External vision MCP via Local MCP Hub**: Alternatively attach a standalone vision bridge such as [`mcp-vision-bridge`](https://github.com/KuaaMU/mcp-vision-bridge) in `/ui` -> **MCP Hub** -> **+ Add manually** -> **Paste JSON / JSONC** (`VISION_NO_SYNC: "1"`).

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/mingzi206-gh/GemBridge/main/assets/architecture-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/mingzi206-gh/GemBridge/main/assets/architecture.svg">
  <img alt="GemBridge Architecture" src="https://raw.githubusercontent.com/mingzi206-gh/GemBridge/main/assets/architecture.svg">
</picture>

| Path | Role |
| :--- | :--- |
| `gateway/task_gateway.py` & `gateway/routes/` | Loopback ASGI server (`127.0.0.1:8787`), modular REST `/v1/*` routes (`files`, `exec_jobs`, `state`, `extras`; `rest_routes.py` facade), `/jobs`, live `RuntimeConfig` |
| `gateway/mcp/` & `gateway/oauth_server.py` | Native MCP Streamable HTTP (`/mcp`: `schemas`, `instructions`, `dispatch`, `transport`; `mcp_server.py` facade), SSE notifications, OAuth 2.1 PKCE/DCR & 2-minute pairing codes |
| `gateway/hub/` & `gateway/mcp_hub.py` | Modular MCP Hub (`manager`, `stdio_transport`, `http_transport`, `oauth_client`, `net_guard`, `jobs`, SWR cache; `mcp_hub.py` facade), editor discovery, 1-click presets, `direct`/`catalog` routing, multi-device federation |
| `gateway/local_ui.py` & `ui_assets/` | Zero-build Local Control Center (`/ui`) with `UiAccessGuard` (loopback-only default + opt-in `--ui-lan` token login), strict proxy `404`, CSRF, and nonce CSP |
| `gateway/code_tools.py`, `office_ops.py`, `vision_bridge.py`, `runtime_extras.py` | EOL/BOM-preserving atomic file patching, optional hardened `[office]` ops, stdlib vision/OS OCR fallback, checkpoints, persistent process pool |
| `gateway/desktop_bridge.py` | Opt-in local desktop handoff (`open_url`, non-exec `open_file`, rate-limited `notify`, clipboard) |
| `gateway/cli.py`, `doctor.py`, `service.py`, `task_gateway_ctl.py` | Unified `gembridge` CLI, diagnostics, OS background services, and process-tree supervisor |
| `gateway/session_sync.py` & `wt.py` | SQLite WAL cross-agent session handoff (`ACTIVE_SESSIONS.md`) and Git worktree manager |
| `native/rg_shim.c` | Optional Windows C shim capping `rg --json` lines to prevent 64 KiB pipe stalls on minified files |

For the full submodule layout, CI-enforced import boundaries, and contributor workflow, see [`CONTRIBUTING.md`](https://github.com/mingzi206-gh/GemBridge/blob/main/CONTRIBUTING.md).

## Security model

See [`SECURITY.md`](https://github.com/mingzi206-gh/GemBridge/blob/main/SECURITY.md) for the full threat model, supported versions, and private vulnerability disclosure policy.

- **Trust boundary**: Treat `TASK_GATEWAY_TOKEN` as local developer shell access within your selected profile. Never commit `gateway.env` or paste the token into reusable prompt/skill files. Rotate immediately with `gembridge rotate-token` and click **Revoke Sessions** in `/ui` if exposed.
- **Guardrails, not a multi-tenant VM**: Path boundaries, sensitive-file exclusions, output redaction, and automatic checkpoints protect against accidental agent drift for your own trusted sessions. For untrusted repositories or untrusted token holders, run inside a container, VM, or dedicated low-privilege OS user.
- **Explicit opt-in for desktop & Hub extensions**: By default, GemBridge operates only on configured workspace paths and mounted folders. Local Desktop Handoff (`TASK_GATEWAY_ALLOW_DESKTOP_HANDOFF`), clipboard reads (`TASK_GATEWAY_ALLOW_CLIPBOARD_READ`), broad roots (`TASK_GATEWAY_ALLOW_BROAD_ROOTS`), and Local MCP Hub servers are all disabled until you explicitly enable or add them locally.
- **Private tailnet-only mode**: If you do not want a public internet endpoint, turn off Tailscale Funnel and expose GemBridge privately to your tailnet using `tailscale serve` with `--tunnel none` (plus optional `--ui-lan` for headless Linux). See [`docs/tailscale-only.md`](https://github.com/mingzi206-gh/GemBridge/blob/main/docs/tailscale-only.md).

## Verification

For PyPI installs, run built-in local diagnostics:

```bash
gembridge doctor
gembridge doctor --live
```

From a source checkout, run the fast unit suite and full isolated E2E security suite:

```bash
python -m unittest discover -s tests -v
python verify.py --spawn-temp
```

To probe a live public HTTPS endpoint:

```bash
python verify.py --public-url https://YOUR-PUBLIC-URL
```

## License

[MIT](https://github.com/mingzi206-gh/GemBridge/blob/main/LICENSE)

---

*GemBridge is an independent open-source project and is not affiliated with, sponsored by, or endorsed by Google, Anthropic, Meta, or any AI provider.*
