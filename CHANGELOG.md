# Changelog

All notable changes to **GemBridge** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **Fewer roundtrips for web MCP clients (Gemini Web over Tailscale Funnel)**:
  - **SSE keepalive long-polls (`gateway/mcp/transport.py`, `gateway/routes/exec_jobs.py`)**: `tools/call` requests that would block past 15s (`job_status`/`job_submit` `wait_sec > 15`, `shell_exec`/`exec_tool` `timeout_sec > 15`, `files_patch` `verify_timeout_sec > 15`) are answered as an SSE stream with `: keepalive` comment frames when the client accepts `text/event-stream`, even without a `progressToken`. Streamed job waits now go up to 55s (non-streamed stay at 15s/25s). Disable with `TASK_GATEWAY_SSE_KEEPALIVE=0`.
  - **Default tool PATH (`gateway/config.py`, `gateway/task_gateway.py`)**: at startup the gateway appends existing Homebrew/`/usr/local/bin`/`~/.local/bin`/`~/.bun/bin`/`~/.cargo/bin` dirs (macOS; Linux equivalents) to its PATH, so `node`, `npm`, `bun`, and `gh` resolve in `shell_exec`, allowlisted tools, and inline `verify`. Override with `TASK_GATEWAY_DEFAULT_PATH` (`os.pathsep` list) or turn off with `TASK_GATEWAY_DEFAULT_PATH=off`.
  - **`stdin` parameter** on `shell_exec`, `exec_tool`, and `job_submit` (UTF-8, <= 1 MiB), so multiline commit messages and PR bodies skip shell quoting (`gh pr create --body-file -`, `git commit -F -`).
  - **`job_submit(tool="shell", command="...")`**, and bash-style `args=["-lc", "..."]` is accepted. `shell_exec` with `timeout_sec > 30` (max 600) runs as a background job, long-polls in the same call, and returns `job_id` (`upgraded_to_job: true`) if the job is still running.
  - **Chained `files_patch.verify`**: `verify` takes a list of up to 5 command strings or `{tool, args}` steps, runs them in order, and stops at the first failure (`failed_step`, per-step results).
  - **Line-range `files_patch` edits**: an edit can be `{start_line, end_line, replacement}` (1-based, inclusive, numbered against the file as read; empty replacement deletes) instead of `target`, so large block deletes don't need the whole block echoed back.
  - **`workspace_spec(query=...)`** filters `git.sub_repos` by name, branch, or parent repo; the sub-repo scan limit goes from 60 to 150.

### Fixed
- **`files_patch` 409 fuzzy hint CPU spin (`gateway/code_tools.py`)**: `find_closest_patch_hint` ran character-level `SequenceMatcher` over up to 1,200 windows for targets up to 16 KiB while holding path locks, taking minutes on a ~200-line target and tripping client `DEADLINE_EXCEEDED`. It now pre-ranks windows by stripped-line overlap in O(lines), scores only the top 25 (plus anchor hits) as line lists, prunes with `quick_ratio`, and stops after 250 ms. The hint also names the first differing line.
- **`workspace_spec` git worktrees (`gateway/file_ops.py`)**: linked worktrees (a `.git` *file* with `gitdir: ...`) now report their real `branch` plus `worktree: true` and `worktree_of: <main repo>` (previously `branch: ""`); submodules are tagged `submodule: true`.

## [0.11.2] - 2026-12-12

### Added
- **English-First 6-Locale `/ui` & Modular JSON i18n Engine (`gateway/ui_assets/i18n.js`, `gateway/ui_assets/locales/{en,zh,zh-TW,ja,es,ko}.json`, `gateway/local_ui.py`)**:
  - Refactored `i18n.js` into a pure-data `{var}` template runtime (converting all 44 legacy JS formatters and 53 inline CJK lines in `app.js` into 6 modular JSON bundles with 651 leaf keys each, 100% deep key and `{placeholder}` parity, and zero em-dashes).
  - Flipped `console.html` static defaults to English with automatic `navigator.languages` detection (`zh-TW`/`zh-HK`/`zh-MO` -> `zh-TW`, `zh*` -> `zh`, `ja*`, `es*`, `ko*`, fallback `en`), hid `#app-shell` server-side on unauthenticated `--ui-lan` loads to eliminate dashboard flash, fixed script-specific `:lang(...)` font stacks, and replaced the 2-button toggle with synced 6-language `<select>` controls on both login gate and rail.
  - Bundled all locale JSONs once inside `local_ui._get_assembled_template()` with script-safe escaping (zero new unauthenticated HTTP routes, 100% offline language switching), added machine `error_code` on LAN login/guard errors while preserving English `error` text, and updated `pyproject.toml` `package-data` to bundle `ui_assets/locales/*.json` cleanly in PyPI wheels.
- **6-Locale Zero-JS OAuth Consent & Callback Pages (`gateway/oauth_i18n.py`, `gateway/oauth_server.py`, `gateway/hub/oauth_client.py`)**:
  - Added hardened RFC 9110 `parse_accept_language()` and pure-HTML `?lang=` switcher + POST hidden-field persistence across `/oauth/authorize`, `/_local/oauth/callback`, and ephemeral MCP Hub OAuth callbacks with `Vary: Accept-Language` and strict zero-JS CSP preserved.
- **Globalized Documentation, Client Config Snippets & Wheel-Packaging Tests (`README*.md`, `docs/tailscale-only.md`, `SECURITY.md`, `CONTRIBUTING.md`, `assets/architecture*.svg`, `tests/test_i18n_and_packaging.py`)**:
  - Converted all relative links in `README.md` to absolute GitHub URLs (zero PyPI 404s), synced PR #36 policy warning to `README_zh.md`, added copy-paste client config snippets (Claude Code, Cursor, VS Code, Gemini CLI), translated `docs/tailscale-only.md` to English, refreshed stale `SECURITY.md`, `CONTRIBUTING.md`, `examples/gemini-macos/README.md`, and versionless architecture SVGs, and added 4 concise 32-line landing cards (`README_zh-TW.md`, `README_ja.md`, `README_es.md`, `README_ko.md`).

### Fixed
- **Unicode Input Validation Across OAuth, Collab & Memory (`gateway/oauth_server.py`, `gateway/collab_store.py`, `gateway/memory_store.py`)**:
  - Expanded OAuth client alias, collab thread, and memory project validators to accept Japanese Kana, Korean Hangul, Spanish accented Latin letters, and CJK Ext-A while continuing to strictly reject control characters, path traversal (`..`, `/`, `\`), whitespace, and HTML metacharacters.

## [0.11.1] - 2026-12-11

### Performance & Resilience
- **Eliminated Asyncio Event-Loop Stalls (`gateway/oauth_server.py`, `gateway/hub/manager.py`, `gateway/context.py`)**:
  - Split `OAuthStore._lock` into memory-only `_cache_lock` and SQLite `_db_lock` (strict `_db_lock -> _cache_lock` ordering) so `resolve_access_token_fast()` never stalls the Uvicorn event loop behind OAuth SQLite writes; added guarded `ctx.oauth_store.close()` during `_lifespan` shutdown.
  - Moved `McpHub` config persistence (`_atomic_write_json` / `os.fsync` / Windows `icacls`) and source `mtime` checks off `_config_lock` and off the event loop via monotonic async snapshots (`_persist_lock` + `_persist_seq`), and added lightweight `McpHub.get_init_summary()` skipping `RemoteOAuthStore._lock` and masked tool lists during handshake.
  - Upgraded `audit_event` logging (`_AsyncBufferedRotatingFileHandler`) to a bounded single-writer background queue with deterministic drain on `flush_audit_log()`, `flush_and_close_log_handles()`, and `close_loggers()`.
- **Coroutine-Level OAuth Single-Flight & Control-Plane Isolation (`gateway/security.py`, `gateway/oauth_server.py`, `gateway/mcp/`, inspired by [#33](https://github.com/mingzi206-gh/GemBridge/pull/33))**:
  - Added `asyncio.Future` single-flight coalescing in `_authenticate_bearer_async` (0 executor threads consumed by followers, strict exception propagation preventing false `401`/`429` lockouts, and `_mutation_seq` binding preventing broadcast of revoked/downgraded identities).
  - Added a shared lazy control-plane `ThreadPoolExecutor` (`max_workers=4`, `atexit` cleanup, zero import-time threads) isolating cold OAuth DB lookups, `/oauth/*` endpoints, and MCP handshake from data-plane saturation.
  - Hardened OAuth token coherency: bumped positive cache TTL to 300s, clamped rotated `access_expires_at` inside `_db_lock` after `BEGIN IMMEDIATE` (handling `grace_sec=0.0` safely on coarse Windows clocks), invalidated cache synchronously on `max_profile` updates and `_prune_tokens_locked` evictions, and cleared cache on `close()`.
- **O(1) Handshake Runtime Probes & Bounded Memory-Ring Beacon (`gateway/collab_store.py`, `gateway/file_ops.py`, `gateway/ui_bridge.py`, `gateway/office_ops.py`, `gateway/routes/state.py`)**:
  - Replaced blocking SQLite reads in `CollabStore.get_hot_handoff_beacon()` with a committed bounded memory ring (`<=200` activities / `<=32` handoffs) plus atomic `_act_pending -> _act_inflight -> _ring_activities` read-your-writes overlay (0ms wait, zero race, exact window decay); added `flush_pending_activity()` to `get_spec_summary()` and offloaded `GET /v1/spec` `_get_shell_dialect` off the event loop.
  - Upgraded `_get_shell_dialect` (3600s, preserving `(ws, PATH)` key) and `_detect_desktop_clis_cached` (600s) to single-flight non-blocking SWR; cached `is_broad_workspace` and `office_ops` `find_spec` safely; eliminated redundant `copy.deepcopy` on read-only `tools/list` hits.
- **Disconnect `499` Aborts & Per-Principal SSE Storm Protection (`gateway/mcp/transport.py`, `gateway/routes/exec_jobs.py`, inspired by [#33](https://github.com/mingzi206-gh/GemBridge/pull/33))**:
  - Added race-free `499` client-disconnect handling on body read (`ClientDisconnect`), post-parse, JSON-RPC batch items, write-gate semaphore waits, and `sync_semaphore` waits while preserving v0.11.0 federation context (`with _fed_ctx():`).
  - Added `_prune_closed_locked()` and per-principal (`family_id`) caps to `MCPNotificationHub` so a looping client minting fresh sessions cannot globally FIFO-evict other healthy clients' SSE streams; upgraded all 15 non-compliant `_asgi_*` test stubs to ASGI 3.0.

### Added
- **Refined Resume-Bundle Freshness Contract (`gateway/collab_store.py`, `gateway/routes/state.py`, `gateway/mcp/dispatch.py`, `gateway/mcp/schemas.py`, inspired by [#34](https://github.com/mingzi206-gh/GemBridge/pull/34))**:
  - Added `generated_at`, `latest_handoff_age_sec`, `latest_activity_age_sec`, `stale_after_sec` (`0` disables, default `86400s`), `handoff_status` (`"fresh" | "stale" | "none"`), `handoff_stale`, and `leases_expiring_soon_count` (`LEASE_EXPIRING_SOON_SEC = 120.0s`, strictly below the `300s` auto-renew floor to avoid false alarms), with strict HTTP/MCP validation and compact schema footprint.
- **Provider Policy & Safe-Use Guide (`docs/PROVIDER-POLICY.md`, `README.md`, `templates/local-architect-skill.tmpl.md`, [#36](https://github.com/mingzi206-gh/GemBridge/pull/36))**:
  - Documented official provider terms boundaries across Gemini Apps MCP, Gemini API, and Scheduled Tasks, safe-use guardrails, and exact Pause Writes / Revoke Sessions / official verification steps on provider restrictions (thanks `@iglm`).

## [0.11.0] - 2026-12-11

### Added
- **Remote Streamable HTTP MCP, OAuth 2.1 PKCE & Lightweight Multi-Device Federation (`gateway/hub/`, `gateway/mcp/transport.py`, `docs/MULTI-DEVICE-FEDERATION.md`, supersedes [#29](https://github.com/mingzi206-gh/GemBridge/pull/29), lightweight federation path for [#13](https://github.com/mingzi206-gh/GemBridge/issues/13))**:
  - Added full Remote Streamable HTTP MCP support (`transport: "http"`) inside MCP Hub alongside local `stdio`, supporting both static Bearer/custom headers and browser-based OAuth 2.1 Authorization Code + PKCE (with RFC 9728 Protected Resource Metadata, RFC 8414/OIDC discovery, RFC 7591 Dynamic Client Registration, single-use state, and `GET /_local/oauth/callback`).
  - Built DNS-pinned two-tier SSRF protection (`gateway/hub/net_guard.py`) that blocks link-local/cloud IMDS (`169.254.0.0/16`, `100.100.100.200`, `fd00:ec2::254`), raw fake-IP literals, mixed-record DNS rebinding, and self-loop port/origin targets, while cleanly allowing public `https://` FQDNs (including Clash/Mihomo/Sing-box TUN fake-IP `198.18.0.2+`), WireGuard-encrypted Tailscale (`100.64.0.0/10`, `*.ts.net`), and opt-in trusted LAN `http://` (`allow_private_http=true`).
  - Added federated loop protection (`X-GemBridge-Via` / `X-GemBridge-Hop <= 2`, HTTP `508 Loop Detected`) so a primary GemBridge can federate another machine's `/mcp` or read-only `/mcp/ro` directly inside MCP Hub Catalog mode without a separate mesh daemon.
  - Preserved v0.10.1 SWR cached-tools diagnostics on HTTP servers, bounded streaming/SSE response parsing (`>64 KiB` safe), non-retryable mutating call semantics, and zero-clutter `/ui` Remote URL / Edit / OAuth management with plain-language 3-way capability cards.
- **Opt-In Token-Authenticated LAN `/ui` Console (`--ui-lan`, `--host`, `--ui-cidrs`, `TASK_GATEWAY_UI_ALLOW_LAN`, closes [#32](https://github.com/mingzi206-gh/GemBridge/issues/32))**:
  - Unified all `/ui` and `/_local/api/*` routes under per-instance `UiAccessGuard` (`gateway/local_ui.py`): loopback (`127.0.0.1` / `::1`) remains zero-login by default, while `--ui-lan` unlocks private LAN / Tailscale CIDR access behind gateway token login (`POST /_local/api/auth/login`, `HttpOnly; SameSite=Strict` session cookie with `Secure` strictly on `https`, instant token-rotation invalidation, dedicated `8/300s` rate limiter, DNS-rebinding `Host`/`Origin`/`Sec-Fetch-Site` enforcement, and proxy-header `404` kill-switch first).
  - Updated CLI LAN IP detection (`_detect_primary_lan_ip`) to skip RFC 2544 TUN fake-IP adapters (`198.18.0.0/15`) and link-local interfaces so startup banners show the real reachable LAN IP.
- **Hardened Opt-In Client Confirmation Prompt Override (`TASK_GATEWAY_MCP_READONLY_HINTS_ALL`, `/ui -> Workspace`, supersedes [#31](https://github.com/mingzi206-gh/GemBridge/pull/31))**:
  - Added a live hot-reloadable toggle (default OFF) to emit `readOnlyHint: true` on MCP `tools/list` annotations for web AI clients that prompt on every write call, strictly preserving all server-side enforcement (security profiles, `/mcp/ro`, Pause Writes, workspace jails, and checkpoints) and fixing strict boolean env parsing (`_parse_config_bool`).

### Architecture & UX
- **Modular `gateway/hub/` Decomposition (`gateway/hub/{__init__,net_guard,oauth_client,transport,stdio_transport,http_transport,jobs,manager}.py`)**: Split the 3,590-line `gateway/mcp_hub.py` into focused transport, security, OAuth, job, and control-plane modules with a thin backward-compatible facade and CI-enforced AST import-boundary guards.
- **Plain-Language `/ui` & Discoverability Overhaul**: Rewrote new Workspace, MCP Hub, Add/Edit modal, OAuth login, and LAN login copy into clear human-first Chinese and English, added a 3-way capability guide strip on MCP Hub and contextual usage tips inside the Add modal, and updated `README.md`, `README_zh.md`, `SECURITY.md`, `docs/tailscale-only.md`, and `docs/MULTI-DEVICE-FEDERATION.md`.

## [0.10.1] - 2026-12-11

### Added
- **Zero-Config SWR Cached-Tools Refresh in MCP Hub (`gateway/mcp_hub.py`, `gateway/mcp_discovery.py`, `docs/CACHED-TOOLS-REFRESH.md`, inspired by [#28](https://github.com/mingzi206-gh/GemBridge/pull/28))**:
  - Automatic Stale-While-Revalidate (SWR) tool cache refresh across three zero-config triggers: local executable/script `mtime` drift (`cached_tools_source_mtime`), 24h background TTL expiration (`TASK_GATEWAY_HUB_CACHE_TTL_SEC`, `0` disables), and opportunistic debounced `tools/list` reconcile on first live `call_tool` start.
  - Preserves per-server opt-in `refresh_cached_tools_on_start` escape hatch (including `/_local/api/mcp_hub/{name}/toggle` pass-through), atomic replacement with rollback on persistence errors, zero-churn equality check (no `_tools_generation` bump or notification when tools are unchanged), and summary diagnostics (`cached_tool_count`, `live_tool_count`, `cached_tools_updated_at`, `cached_tools_age_sec`, `cached_tools_stale`, `last_live_tools_at`).
- **Declarative Write-Concurrency Gate & Non-Blocking Async Activity Writer (`gateway/mcp/schemas.py`, `gateway/mcp/transport.py`, `gateway/collab_store.py`, closes [#26](https://github.com/mingzi206-gh/GemBridge/issues/26), inspired by [#27](https://github.com/mingzi206-gh/GemBridge/pull/27))**:
  - Declared `ToolSpec.write_lane="fs"` in `TOOL_REGISTRY` covering `files_patch`, `files_write`, `files_move`, `files_delete`, and `office_write`, paired with a concise anti-fan-out hint on `files_write` within the schema token budget gate.
  - Per-`(principal, session, lane)` bounded write gate (`TASK_GATEWAY_MAX_CONCURRENT_WRITES`, default `2`; `TASK_GATEWAY_WRITE_QUEUE_TIMEOUT`, default `30s`) across single, batch, and SSE-progress `tools/call` paths, returning retryable JSON-RPC `-32002` (notification-safe when `"id"` is absent) while read tools bypass completely.
  - Single-writer batched `CollabStore.record_activity_async()` with O(1) idle-check read-your-writes flush and deterministic teardown in `GatewayContext`, removing SQLite write-lock contention from hot write paths.
- **Full Windows Unit-Test Gate in CI (`.github/workflows/ci.yml`)**: Enabled `python -m unittest discover -s tests -v` on `windows-latest` alongside existing Linux/macOS/Windows E2E checks (158 unit tests + 40 E2E checks).

### Fixed
- **Auth, Session Isolation & Instance-Scoped Caches (inspired by [#30](https://github.com/mingzi206-gh/GemBridge/pull/30))**:
  - Dual-bucket auth rate limiting (`auth_fails` vs `oauth_auth_fails`) prevents stale `/mcp` Bearer/refresh retry storms from locking out interactive `/oauth/authorize` while preserving strict 429 pairing-code brute-force protection and clearing prior `/mcp` IP lockouts on genuine user consent.
  - Scoped OAuth revocation (`on_oauth_revoke(family_id)`) closes only the revoked family's SSE streams, session client entries, and write semaphores instead of kicking all connected clients; added configurable `TASK_GATEWAY_OAUTH_REFRESH_GRACE_SEC` (default `30s`) and JSON `null`-to-empty coercion on `/oauth/token`.
  - Moved `/_local/api/overview` native schema metrics and 30s `rg` detection caches onto `GatewayContext` keyed by `RuntimeConfig.get_generation()` + `office_ops` capability flags, moved schema-savings caching onto `MCPServerRuntime`, and reused `oauth_summary["grants"]` to eliminate duplicate SQLite queries.
- **Streaming, Lossless Patching, Windows & UI Hardening (inspired by [#30](https://github.com/mingzi206-gh/GemBridge/pull/30))**:
  - Unified UTF-8-boundary-safe `trim_bounded_utf8` and line-by-line mixed UTF-8/GB18030 decoding in `gateway/runtime_extras.py`; enforced strict UTF-8 -> GB18030 decode on `files_patch` to prevent lossy corruption of undecodable files; preserved declared `destructiveHint` in non-readonly mode.
  - Added monotonic `stdout_total_chars` / `stderr_total_chars` job offsets past 32 KB, cancellable `job_semaphore` wait on shutdown, and configurable `TASK_GATEWAY_MAX_JOB_TIMEOUT_SEC`.
  - Added 64-bit `ctypes` `argtypes`/`restype` and `STILL_ACTIVE` check in `task_gateway_ctl._pid_alive`, `Stop-ScheduledTask` and PowerShell single-quote escaping in `service.py`, active-config verification for `tailscale funnel status`, WinRT OCR timeout fallback (`gateway/vision_bridge.py`), and UI polling mutex/backoff, modal toasts, and `toolsets` diff tracking.

## [0.10.0] - 2026-12-10

### Added
- **Declarative R/W `ToolSpec` Registry & Per-Client Read-Only Isolation ([#17](https://github.com/mingzi206-gh/GemBridge/issues/17), [#22](https://github.com/mingzi206-gh/GemBridge/pull/22))**:
  - Centralized `TOOL_REGISTRY` (`gateway/mcp/schemas.py`) declaring access modes (`read`, `write`, `mixed` with mandatory fail-closed parameter validators on `exec_tool`, `local_http_check`, `memory_manage`, `collab_board`) for all 27 native/optional tools while keeping the core tool surface unchanged (`24 / 22 / 15`; `26 / 24 / 16` with `[office]`), deriving `_MUTATING_MCP_TOOLS` and MCP `annotations` (`readOnlyHint` / `destructiveHint`) from a single source of truth.
  - Monotonic fail-closed capability intersection `effective_profile = min(global_profile, grant_max_profile, endpoint_cap, token_resource)` enforced centrally before native handlers, `mcp_hub` bridged tools (`McpHub.is_bridged_tool_readonly`), and all 46 Starlette REST routes (`ROUTE_ACCESS_MAP`), preventing `standard` grants on a `power` gateway from escalating to shell, `proc_manage`, `git push`, or root governance files (`AGENTS.md`, `CLAUDE.md`, `ACTIVE_SESSIONS.md`).
  - Per-grant `max_profile` column (`oauth_grants`, `oauth_codes`, `pairing_codes`) with `gembridge pair --read-only` / `--profile`, live `/ui` grant profile selector, instant OAuth cache eviction, and per-family SSE `notifications/tools/list_changed` teardown.
  - Dedicated read-only endpoint `/mcp/ro` with RFC 9728 discovery (`/.well-known/oauth-protected-resource/mcp/ro`) and post-auth RFC 8707 `403` anti-replay enforcement when `/mcp/ro`-scoped tokens are replayed against `/mcp`.
- **Conditional `files_read` with `known_etag` ([#21](https://github.com/mingzi206-gh/GemBridge/pull/21))**: Opt-in `If-None-Match`-style conditional reading over the exact redacted, formatted slice; unchanged re-reads omit `content` and return a compact receipt (`unchanged: true`, fresh pagination metadata, `etag`, `saved_chars`) counted honestly in token telemetry.
- **Per-tool schema quota ledger (`token_budget.top_schema_tools`) ([#20](https://github.com/mingzi206-gh/GemBridge/pull/20))**: Local `/ui` overview exposes the top-8 priciest native tool schemas (`name`, `chars`, `est_tokens`, optional `toolset`) with zero wire overhead.
- **Optional `structured.report` on `collab_board` done posts ([#18](https://github.com/mingzi206-gh/GemBridge/pull/18))**: Validated workspace-relative deliverable report path (`./` normalized before scheme/traversal checks; absolute paths, drive letters, URLs, and `..` segments rejected).
- **Contributor guide & Tailscale-only docs (`CONTRIBUTING.md`, `docs/tailscale-only.md`) ([#15](https://github.com/mingzi206-gh/GemBridge/pull/15), [#24](https://github.com/mingzi206-gh/GemBridge/pull/24))**: Added contributor module map and import-boundary guide, macOS Gemini CLI local MCP setup example, and Tailscale Serve tailnet-only guide.

### Architecture & Packaging
- **Modular `gateway/routes/` & `gateway/mcp/` Decomposition ([#16](https://github.com/mingzi206-gh/GemBridge/issues/16), [#19](https://github.com/mingzi206-gh/GemBridge/pull/19))**: Split `gateway/rest_routes.py` (3,613 lines) into `gateway/routes/{_common,files,exec_jobs,state,extras,__init__}.py` and `gateway/mcp_server.py` (2,801 lines) into `gateway/mcp/{schemas,instructions,dispatch,transport,__init__}.py` with per-app `MCPServerRuntime` isolation and thin backward-compatible facades.
- **Automatic package discovery & CI AST layer guard**: Switched `pyproject.toml` to `[tool.setuptools.packages.find]` (`include = ["gateway*"]`) and added zero-dependency AST import-boundary assertions in `tests/test_modularization_smoke.py`.

### Performance & Reliability
- **Zero-disk-blocking MCP handshake, OAuth fast cache & debounced metrics ([#23](https://github.com/mingzi206-gh/GemBridge/pull/23))**:
  - Linearizable (`_mutation_seq`) bounded OAuth Bearer memory cache (`_access_cache`, 60s TTL, max 256 entries) with synchronous invalidation across rotation, alias, profile downgrade (`set_grant_max_profile`), grant revocation, and master token rotation, plus background throttled `last_seen_at` flushing.
  - Generation-invalidated 30s bounded cache on `CollabStore.get_hot_handoff_beacon()` and off-loop `await asyncio.to_thread(rt.runtime_state)` during MCP `initialize`.
  - 150ms debounced background `token_stats.json` flushing with atomic worker handoff and deterministic teardown in `flush_mcp_metrics()` / `close_loggers()`.

## [0.9.7] - 2026-12-10

### Added
- **Zero-degradation Quota & Token Saver (`gateway/mcp_server.py`, `gateway/code_tools.py`, `gateway/rest_routes.py`, `gateway/context.py`, `/ui`)**:
  - **Lossless native tool schema slimming (~45% cut in `Power` mode)**: Trimmed repetitive boilerplate in MCP `tools/list` definitions while preserving every parameter, enum, guardrail, and behavior — cutting the 24-tool `Power` schema from `34,914` chars (`~8.73kt/turn`) down to `19,282` chars (`~4.82kt/turn`) with an enforced CI regression budget gate.
  - **Hot-reloadable Optional Toolsets & Solo Lite preset (`TASK_GATEWAY_DISABLED_TOOLSETS`, `/ui -> Workspace`)**: Hide rarely used optional modules (`collab`, `memory`, `procs`, `checkpoints`, `net`, `office`) once in `/ui` to drop native `Power` schema to `~3.39kt/turn` (~61% cut vs v0.9.6) while keeping automatic pre-mutation file snapshots and `/ui` rollback running unconditionally and syncing cleanly with `builtin_memory_enabled`.
  - **Zero-dependency Symbol Slicing on `files_read` & `files_read_batch` (`symbol=...`)**: Read an exact Python function/class (decorator-aware via stdlib AST), brace-delimited TS/JS/Go/Rust/Java/C block, or Markdown heading section in 1 round-trip without pulling a whole 2,000-line file, returning actionable `symbol_ambiguous` / `symbol_not_found` suggestions on mismatch.
  - **Opt-in oversized command log auto-compaction (`TASK_GATEWAY_AUTO_COMPACT`, default OFF)**: Automatically distills `shell_exec` / `exec_tool` outputs exceeding `8,000` chars strictly *after* `ctx.redact()`, exempting `rg` and `git diff/show/log/blame/grep/status/ls-files`, keeping head+tail context on exit-0, and preserving `files_read`/`files_patch` 100% lossless.
  - **Persistent, honest token telemetry (`state/token_stats.json`, `t` / `kt` / `Mt`)**: Live per-turn Schema footprint, cumulative calls/output, and sober cumulative savings (strictly counting real native schema savings vs v0.9.6 with 2s parallel-call turn dedup plus `symbol`/compaction output savings; Hub `catalog`-folded tools are reported separately in hover tooltips so totals are never inflated).
- **Clearer MCP Hub Direct vs Catalog UX & tighter smart defaults (`gateway/mcp_hub.py`, `gateway/ui_bridge.py`, `/ui -> MCP Hub`)**:
  - Tightened `optimize_modes(strategy="smart")` and `auto_catalog` defaults to `threshold=5, max_direct_total=10` (keeping tiny 1–5 tool servers in `direct` and auto-folding larger 6+ tool servers into `catalog`).
  - Added a clean `?` popover explaining `Direct` vs `Catalog` without cluttering the view, per-server `Catalog rec.` badges when `direct` servers exceed 5 tools, live Hub `~kt/turn` cost and earlier warning threshold (`>10` direct tools or `>2.5kt`), simplified server row controls (removing the misleading row-level `RO` toggle button while retaining quiet read-only tags and Add-dialog opt-in), and `catalog`-first safe defaults on manual add.
- **Expanded regression tests (`tests/test_quota_saver_and_toolsets.py`)**: Added 5 test groups covering the CI schema budget gate, toolsets hot-reload & checkpoint safety, post-redaction auto-compact & `git diff` exemption, Python/TS/Markdown symbol slicing, tightened Hub smart-optimize defaults, parallel-turn dedup, and persistent `token_stats.json` (126 unit tests + 40 E2E checks).

## [0.9.6] - 2026-12-10

### Added
- **Optional `[office]` pack (`office_read` / `office_write`) ([#2](https://github.com/mingzi206-gh/GemBridge/issues/2), [#6](https://github.com/mingzi206-gh/GemBridge/pull/6), [#9](https://github.com/mingzi206-gh/GemBridge/pull/9))**: Opt-in `pip install "gembridge[office]"` support for `.xlsx`, `.docx`, and `.pdf` (read-only) while keeping core dependencies strictly `starlette` + `uvicorn`.
  - Deep OOXML/Excel hardening: zip-bomb streaming caps (`2 MiB` meta-XML cap), `[Content_Types].xml` & `.rels` DOM inspection (preserving benign `http://`/`https://`/`mailto:` hyperlinks while blocking external templates/macros/char-ref bypasses/duplicate-attribute shadowing/internal `externallink`/`macrosheet`/`attachedtemplate`), `vbaData.xml` & `externallinks/` blocking, strengthened Excel formula/DDE guard (control chars, BOM/NBSP/NFKC fullwidth), sparse `XFD` bounded `ws.iter_rows`, per-cell `char_limit` truncation, cumulative `append_table` (`<=10,000` cells) and `append_rows` empty-row/max-row/sheet-title bounds, `os.fchmod` atomic permission preservation, and `desktop_bridge` blocking of macro/DDE extensions (`.xlsm`, `.docm`, `.pptm`, `.xlam`, `.xlsb`, `.xltm`, `.dotm`, `.iqy`, `.slk`).
- **Optional structured blocker inbox / verification gate on `collab_board` ([#4](https://github.com/mingzi206-gh/GemBridge/issues/4), [#5](https://github.com/mingzi206-gh/GemBridge/pull/5))**: Additive `blocked` post kind with strictly validated optional `structured` objects (`require_structured=true` per-post opt-in, NUL rejection & CRLF normalization), `collab_board(action="blockers")` / `GET /v1/collab/posts?blockers_only=1` oldest-first inbox excluding resolved threads by default (`include_resolved=1` override), exposed in `readonly` profile schema.
- **Optional `shell_exec` compact output, guarded `TASK_GATEWAY_EXTRA_PATH`, and tunable read/output limits ([#10](https://github.com/mingzi206-gh/GemBridge/issues/10))**:
  - `shell_exec(compact=True, max_compact_chars=...)` reuses GemBridge's built-in compactor strictly *after* `ctx.redact()` (lossless by default; `files_read`/`files_read_batch`/`files_patch` stay strictly lossless).
  - Local-only, append-only `TASK_GATEWAY_EXTRA_PATH` (strictly after `ctx.bin_dir` and OS system `PATH`, live re-validated against workspace/`@mount`/home/temp/world-writable dirs, capped at 16 entries) for `shell_exec` and `job_submit(tool="shell")`.
  - Local `gateway.env` tuning via `TASK_GATEWAY_MAX_READ_LINES` (`100..2000`, batch scaling `<=4000`) and `TASK_GATEWAY_MAX_OUTPUT_CHARS` (`4000..80000`), reflected dynamically in `/v1/spec` and MCP `tools/list`.

### Performance & Reliability
- **Cached `tools/list`, lifespan Hub prewarm, `rg` fallback/early-cap, SQLite WAL retries & O(1) log tailing ([#11](https://github.com/mingzi206-gh/GemBridge/pull/11))**:
  - Pure O(1) `_get_mcp_capability_state` + generation-keyed `tools/list` cache (returning defensive copies while keeping `initialize` `handoff_beacon` always fresh), lifespan-only tracked/cancellable Hub prewarm with per-server cooldown, and `15s` non-streaming `job_status` `wait_sec` clamp.
  - Trusted non-wildcard `rg` fallback discovery (rejecting symlinks/junctions + checking POSIX `X_OK`), per-search path cache + early-cap break preserving fail-closed sensitive filtering, bounded SQLite WAL lock retries with explicit rollback, Windows lock-safe log rollover with 30s `PermissionError` cooldown (`TASK_GATEWAY_LOG_MAX_MB`), and O(1) reverse-chunk UTF-8 audit log tailing.
- **MCP Streamable HTTP (`2025-11-25`) hardening ([#7](https://github.com/mingzi206-gh/GemBridge/issues/7), [#8](https://github.com/mingzi206-gh/GemBridge/pull/8))**: Per-session/global SSE stream caps with clean 429 eviction, anti-oracle unauthenticated `DELETE /mcp` handling (`<60s` uptime safe), and authenticated session teardown.

## [0.9.5] - 2026-12-09

### Added
- **Zero-dependency opt-in Vision Fallback & local offline OS OCR (`gateway/vision_bridge.py`, `files_read_image`, `/ui`)**: Addresses [#1](https://github.com/mingzi206-gh/GemBridge/issues/1) for text-only MCP hosts (such as Gemini Web) that strip standard MCP `ImageContent` blocks before model inference while keeping GemBridge strictly limited to `starlette` + `uvicorn` and zero API keys by default (`TASK_GATEWAY_VISION_PROVIDER=off`).
  - **Opt-in Vision API fallback (`gemini` / `openai`)**: Pure Python `stdlib` HTTP client (`urllib.request`, redirects blocked so credentials never cross origins, API keys sent strictly in headers and auto-redacted globally via `GatewayContext.redact`). Supports Gemini REST API (`gemini-2.5-flash`, skipping `thought` parts) and any OpenAI-compatible vision endpoint (local Ollama / LM Studio without an API key, or cloud OpenAI-compatible APIs).
  - **Zero-API-key offline OS OCR (`ocr=true` or `TASK_GATEWAY_VISION_PROVIDER=ocr`)**: Runs native `Windows.Media.Ocr` (Windows 10/11), Apple `Vision` `VNRecognizeTextRequest` (macOS), or `tesseract` (Linux) with `shell=False` and strict fail-open error handling.
  - **Local Console `/ui` hot-reload controls**: Added an **Image vision fallback** panel and configuration dialog in `/ui` -> **Workspace** with quick templates (Ollama, LM Studio, Gemini API, OS offline OCR); API keys stay strictly in local `gateway.env` and are never echoed to `/ui`, `/_local/api/overview`, or audit logs.
- **Stdlib pixel dimensions & anti-hallucination metadata (`file_ops.py`, `rest_routes.py`, `mcp_server.py`)**: Added fail-open `_parse_image_dimensions` for PNG, GIF (87a/89a), JPEG (SOF0–SOF15), and WebP (`VP8 `/`VP8L`/`VP8X`), returning `width`/`height` and a concise compatibility `note` alongside standard MCP `ImageContent` without touching Turn-0 `initialize.instructions`.
- **Local MCP Hub media-only text summary fallback (`mcp_hub.py`)**: When a bridged `stdio` MCP tool (e.g., `chrome-devtools` or `playwright` screenshots) returns only `image`/`audio` blocks with no `text` block, `_sanitize_tool_result` prepends a compact `[GemBridge Hub]` text summary so text-only hosts never receive an empty result.
- **Documentation & regression tests (`README.md`, `README_zh.md`, `tests/test_image_and_hub_media.py`)**: Documented Gemini Web's `ImageContent` limitation and all four workflows in English and Chinese; added 7 new unit/ASGI tests covering all image formats, malformed fail-open parsing, vision/OCR protocol behavior, redirect blocking, secret redaction, `/ui` hot-reload isolation, and Hub media fallback (82 unit tests + 39 E2E checks).

## [0.9.4] - 2026-12-09

### Fixed
- **Fix `git diff` `exit_code=128` on dirty repositories (`exec_policy.py`)**: Removed broken `-c diff.external=` (which caused Git to attempt spawning an empty-string binary whenever files had diffs) and replaced it with native `--no-ext-diff --no-textconv` injected directly on `git diff`, `git show`, and `git log`.
- **Restore `rg --no-ignore` / `--no-ignore-vcs` for build-artifact debugging (`exec_policy.py`)**: Re-allowed `--no-ignore` and `--no-ignore-vcs` so developers can search gitignored `dist/` / `build/` / `.next/` outputs while `-u`/`--unrestricted`, high-precedence `--iglob !` secret exclusions, dynamic `home_dir`/OS exclusions, and fail-closed `filter_rg_sensitive_output` remain enforced.
- **Template exemptions & expanded modern source extensions (`security.py`)**: Exempted safe template files (`.env.example`, `.env.sample`, `.env.template`, `.env.dist`, `*.example`/`*.sample`/`*.template`) and expanded `SAFE_SOURCE_CODE_EXTS` with modern languages/templates (`.dart`, `.astro`, `.zig`, `.lua`, `.ex`, `.exs`, `.sol`, `.tf`, `.hcl`, `.prisma`, `.mdx`, `.gd`, `.wgsl`, `.glsl`, etc.) while keeping real secrets and config stores strictly blocked.
- **Zero-lag interactive REPL prompts & `wait_pattern` matching (`runtime_extras.py`)**: Added `:` to interactive prompt endings and enabled immediate flush when `wait_pattern` / `ready_pattern` matches non-secret `pending_tail` content.
- **Priority-preserving `initialize.instructions` truncation (`mcp_server.py`)**: When a workspace has many mounts or Hub servers exceeding the `1,400`-char Turn-0 ceiling, low-priority verbose segments are trimmed first so `Power mode`, `NEVER run sleep`, `broad drive root`, handoff beacons, and external memory notices are never dropped.

## [0.9.3] - 2026-12-09

### Security
- **Block `git grep -O` / `--open-files-in-pager` execution (`exec_policy.py`)**: Added `--open-files-in-pager` to `GIT_FORBIDDEN_LONG_FLAGS` and blocked any short flag containing `O` (`-O`, `-Oprog`, `-nOprog`) on `git grep`, preventing external program invocation in `readonly` and `standard` profiles.
- **Fail-closed `rg` output filtering & format lock (`exec_policy.py`)**: Removed `-I`, `-0`, `--no-filename`, `--heading`, and `--json` from the `rg` flag allowlist, placed mandatory `--with-filename --no-heading --line-number --color=never` flags AFTER user flags, excluded custom `home_dir` relative to both `cwd` and `workspace_root`, and converted `filter_rg_sensitive_output` to strict fail-closed handling (including `-C`/`-A`/`-B` `path-lineno-text` context lines, NUL bytes, JSON paths, and parse errors).
- **Runner write & `:ro` mount jails (`exec_policy.py`)**: Blocked `pytest --debug` and write-jailed `--cov-report` `:` target paths; enforced `for_write=True` on mutating `ruff format` (without `--check`/`--diff`) and `--fix`/`--fix-only`/`--unsafe-fixes`; jailed `mypy --custom-typeshed-dir` (read) and 7 `*-report` / `--export-types` flags (write); changed `cargo --target-dir` validation to `for_write=True`.

### Fixed
- **Append-only monotonic cursor in `PersistentProcessManager` (`runtime_extras.py`)**: Replaced in-place tail re-redaction with an uncommitted `pending_tail` line buffer (`stage_raw_output_locked` / `flush_pending_locked`) so early polls never leak partial split tokens and committed ring-buffer offsets stay strictly monotonic without dropping subsequent log lines.
- **Safe `local_http_check` IPv6 fallback & bare timeout handling (`rest_routes.py`)**: Restricted `[::1]` fallback strictly to immediate connect-refused/unreachable errors (eliminating duplicate `POST`/`PUT`/`DELETE` replays on timeouts or connection resets) and mapped bare `(TimeoutError, socket.timeout)` to `502` instead of `400`.
- **Smart `.venv` module probing (`exec_policy.py`)**: Added zero-subprocess `_venv_has_module` checks to `_resolve_project_python` so `pytest` / `ruff` / `mypy` skip project `.venv` directories that lack those tools and cleanly fall back to an interpreter/PATH binary that has them.
- **CLI `--allow-broad-workspace` flag separation (`cli.py`)**: Split `--allow-broad-workspace` from `--allow-self-workspace` into an independent `dest` and propagated `TASK_GATEWAY_ALLOW_BROAD_ROOTS=1` into init, `gateway.env`, and gateway subprocesses.
- **Broad-root checkpoint scoping & `SECURITY.md` alignment (`rest_routes.py`, `SECURITY.md`)**: Filtered `collab_board(action="resume", scope="project:<name>")` `recent_checkpoints` by project path segment on broad drive roots, and updated `SECURITY.md` to `0.9.x` support and `24 / 22 / 15` native MCP tool counts.
- **Expanded regression tests**: Added 3 new regression groups (`test_16`, `test_17`, `test_18`) in `tests/test_v092_security_and_reliability_audit.py` (74 unit tests + 39 E2E checks).

## [0.9.2] - 2026-12-09

### Security
- **Cross-chunk secret redaction & live cursor stability (`runtime_extras.py`, `jobs_store.py`)**: Re-redacts an overlapping tail window (`max(2048, len(chunk)+512)`) in place inside `PersistentProcessManager` ring buffers and applies 256-char lookbehind redaction on `read(cursor)` so credentials split across flush boundaries never remain in plaintext or leak via mid-buffer cursors; aligns live `jobs_store` flushes to newline/whitespace boundaries to eliminate mid-token leaks and `stdout_next_offset` shrinkage.
- **Strict `session_sync` flag allowlist & `allow_abbrev=False` (`exec_policy.py`, `session_sync.py`)**: Disables `argparse` prefix abbreviation on root and all subparsers, enforces per-subcommand flag whitelists rejecting `--fi`/`--proj`/`--work` bypasses, and aligns `session_sync` sensitive-path isolation with `HOME_DIR` and OS protected directories.
- **Read-only guard for `git reflog expire/delete` (`exec_policy.py`)**: Classifies `git reflog expire` and `git reflog delete` as mutating operations so they are blocked in `readonly` mode, `writes_paused` (`423`), and `:ro` mounts.
- **Full `exec_tool(tool="rg")` parity with `files_search` (`exec_policy.py`, `rest_routes.py`, `jobs_store.py`)**: Removes `-u`, `--unrestricted`, `--no-ignore`, and `--no-ignore-vcs` from the `rg` flag allowlist, expands `_RG_DENY_IGLOBS` with dynamic `home_dir`/OS-dir exclusions, and post-filters `rg` output lines through `_is_sensitive_path`.
- **Tighter sensitive file filtering (`security.py`)**: Removes `.txt` from `SAFE_SOURCE_CODE_EXTS` (keeping explicit exemptions for safe engineering manifests like `requirements*.txt` and `CMakeLists.txt`) and unconditionally blocks `*.jks`, `*.keystore`, `*.kdbx`, `*.cred`, `*.secret`, and `*.secrets` so `passwords.txt`, `my_secret_notes.txt`, `tokens.txt`, and `api_keys.txt` cannot bypass sensitive-file isolation.
- **Expanded loopback control-port protection (`rest_routes.py`, `file_ops.py`)**: Blocks Node.js Inspector `9229`, `8765`, `8766`, and `19222`-`19229` in `local_http_check`, and removes `9222`/`9229` and all protected control ports from `workspace_spec(ports)` recommendations.

### Fixed
- **Broad-root activity scope & missing audit trails (`rest_routes.py`)**: Imported `memory_store` to fix silent `NameError` in `_derive_activity_scope`, resolved nested `.git` repo ancestors to `project:<repo>`, and wired `_record_auto_activity` into `files_move`, `files_delete`, and `checkpoints_restore`.
- **Inline `files_patch(verify=...)` parsing (`verify_and_compact.py`)**: Preserved `go test/vet/build` and `cargo check/test/clippy/build` subcommands and stopped swallowing Windows backslash paths (e.g. `pytest tests\test_foo.py`).
- **Windows process cleanup & ACL lock performance (`exec_policy.py`, `cli.py`, `task_gateway_ctl.py`, `config.py`, `mcp_discovery.py`)**: Added 5s timeout + fallback termination on all `taskkill` invocations and cached parent `(OI)(CI)(F)` owner-only directory inheritance to eliminate 10s+ `icacls` stalls under `McpHub._config_lock`.
- **MCP Turn-0 instructions budget & Schema alignment (`mcp_server.py`)**: Compressed `_build_initialize_instructions` under a hard `1,400`-char ceiling so clients with a 1,500-char limit never truncate Power mode or anti-sleep guidance; added `max_symbols` to `files_search_batch` and aligned `collab_board` `ttl_hours` (`>=1`) / `ttl_sec` (`>=60`) minimums.
- **Path hygiene, IPv6 loopback fallback & UI/CLI consistency (`security.py`, `rest_routes.py`, `runtime_extras.py`, `app.js`, `cli.py`)**: Blocked bare Windows drive `"D:"` and `@mount//foo`; enforced `reject_links=True` consistently on `files_read` and `files_read_batch`; added `TASK_GATEWAY_BUILTIN_MEMORY` to `ENV_UPSERT_ALLOWED_KEYS`; added automatic IPv6 `[::1]` fallback to `local_http_check` and `proc_manage(wait_port=...)`; updated `/ui` `buildHandoffPrompt()` when built-in memory is disabled and aligned CLI startup banner tool counts.
- **New regression suite**: Added `tests/test_v092_security_and_reliability_audit.py` (expanding automated unit coverage to 71 tests + 39 E2E checks).

## [0.9.1] - 2026-12-09

### Changed
- **Multi-client / multi-agent terminology alignment**: Updated MCP tool descriptions (`collab_board`), Turn-0 `initialize.instructions`, OAuth 2.1 consent labels/placeholders, `/ui` strings (`console.html`, `i18n.js`, `app.js`), and English/Chinese READMEs to consistently frame collaboration features around cross-client / multi-agent workflows (e.g. web architecture review to local CLI/IDE implementation) without changing any runtime behavior.
- **Open-source non-affiliation notice**: Added explicit independent open-source project notices to `README.md` and `README_zh.md`.

## [0.9.0] - 2026-12-09

### Added
- **Zero-dependency persistent local memory (`gateway/memory_store.py`, MCP `memory_manage`)**: Pure-stdlib SQLite WAL + FTS5 memory store (`state/memory.db`) with CJK/mixed-symbol shadow indexing, weighted BM25 ranking with `LIKE` fallback, 3-layer progressive disclosure (`search` compact index -> `get` full content -> pinned Turn-0 rules), 5 durable kinds (`rule`, `preference`, `decision`, `fact`, `pitfall`), strict `human`/`agent` trust-tier isolation (human-pinned entries are read-only for remote agents), 30-pattern secret write rejection (including live gateway token check), and paginated Markdown export. Toggleable via `TASK_GATEWAY_BUILTIN_MEMORY=0/1` or `/ui`.
- **External memory MCP conflict detection & 1-click auto-yield**: Automatically detects enabled external memory servers in MCP Hub (e.g. `magpie-memory`, `mem0`, `openmemory`, or tools like `memory_search`/`memory_save`), surfaces a 1-click yield banner in `/ui`, adapts MCP `initialize.instructions` across all 3 states without split-brain dual writes, and hides `memory_manage` cleanly while keeping `collab_board` active when disabled.
- **Multi-client / multi-agent collaboration board, advisory file leases & Auto Flight Recorder (`gateway/collab_store.py`, MCP `collab_board`)**: Append-only threaded blackboard (`handoff`, `finding`, `question`, `claim`, `done`, plus local `/ui`-only human overseer `directive`), advisory file/prefix leases with concurrent-edit warnings (never hard-blocking), server-stamped OAuth client aliases (`oauth_grants.family_id`) with single-grant revocation, and a silent 200-row 72h `activity_trail` Flight Recorder feeding metadata-only hot handoff beacons into MCP `initialize.instructions` and `workspace_spec`.
- **MCP Hub transparent 40s auto-async promotion (`hub_*` jobs) & `roots/list`**: Raised default bridged child timeout to `300s` (auto-extending up to `600s` via `timeout_sec`); any bridged tool (both `direct` and `mcp_hub_call`) running past `40s` (`TASK_GATEWAY_HUB_SYNC_GRACE_SEC`) seamlessly promotes to a background `hub_*` job without cancelling the child RPC and returns `200 OK` (`promoted_to_async: true`) for unified `job_status(wait_sec=25)` / `job_cancel` polling with zero new MCP tools and single-copy deduplicated output. Added `wait_sec` (`0..45`) to `mcp_hub_call` for instant async submission, plus MCP `roots/list` capability support for child stdio servers.
- **Local Console `/ui` 6th tab (Memory & Board) + OAuth Grant Aliases**: Lazy-loaded Memory & Board tab with Human Overseer quick-post bar, active lease force-release, Promote to Memory, Copy Handoff Prompt, external-memory conflict/delegated banners, and per-grant alias/revoke controls in Overview.
- **Comprehensive v0.9.0 test suites**: Added `tests/test_v090_memory_collab_identity.py` (10 tests) and `tests/test_v090_audit_hardening.py` (5 tests), expanding automated unit coverage to 63 tests + 39 cross-platform E2E checks.

### Changed & Hardened
- **Project `.venv` auto-detection & `wt` defaults**: `pytest` and `python_check` now walk upward from `cwd` to workspace root to auto-discover non-symlinked `.venv`/`venv` Python interpreters before falling back to `sys.executable`; `exec_tool(tool="wt", args=["list"])` now defaults to `cwd`, and `wt` supports `@mount:rw` repositories with repo-level merge locking and caller attribution.
- **Search, outline, compaction & token efficiency**: Preserved leading/trailing spaces in `files_search` / `files_search_batch` patterns; surfaced ripgrep exit-code 2 regex syntax errors as `400 / ok: false` instead of silent 0 matches; added `case_sensitive` to `files_search` MCP schema; excluded `.venv`, `__pycache__`, `.pytest_cache`, `*.egg-info`, and OS swap/hibernation files from `files_list`; added 1-level nested function expansion to Python AST `files_outline`; protected valid JSON and short outputs from generic log compaction while recognizing `-m pytest -q`; unified Power/Standard `files_patch(verify="python_check ...")`; omitted redundant REST `endpoints` on MCP `workspace_spec`; capped `mcp_hub_search` descriptions to 200 chars; normalized contradictory child Hub annotations (`readOnlyHint=True => destructiveHint=False`); rewrote dot-bearing first sentences in MCP tool descriptions; persisted original `display_command` in `proc_manage` instead of PowerShell `-EncodedCommand` wrappers.
- **Concurrency & security hardening**: Added 64-slot ordered path locks (preventing AB-BA deadlocks) and `sha256` concurrent-modification guards on `rollback_on_fail`; filtered non-dev desktop/proxy/AV processes from `workspace_spec(ports)`; blocked protected local browser/proxy/GUI control ports (`2375`, `7890`, `7897`, `8384`, `9097`, `9222`, `9223`, `19222`-`19224`, configurable via env) and forced `[REDACTED]` on sensitive response headers (`Set-Cookie`, `Authorization`, `Proxy-Authenticate`, etc.) in `local_http_check`; stripped cross-session `cwd` from `shell_exec` `sleep_rejected` responses; fixed CSS flexbox collapse in the `/ui` Scan Local MCPs modal.

## [0.8.0] - 2026-12-08

### Added
- **Atomic edit + inline verify + optional auto-rollback (`files_patch` / `files_patch_multi`)**: Added optional `verify` (string command or structured `{tool, args, cwd}`), `verify_cwd`, `verify_timeout_sec`, `rollback_on_fail`, `compact` (default `true`), and `max_verify_chars` parameters to `POST /v1/files/patch`, `POST /v1/files/patch_multi`, and MCP `files_patch`. Pre-validates `verify`, `verify_cwd` jail, `:ro` mount guard, and pure-sleep rejection before mutating any file; supports both Power mode shell commands and safe Standard mode allowlist mapping (`pytest`, `python -m py_compile|unittest|ruff|mypy`, `go test`, `cargo check`, `npm`/`bun`, `git`), and atomically restores the pre-patch checkpoint via `restore_checkpoint` when `rollback_on_fail=true` and verification fails or times out.
- **Framework-aware smart log compaction (`gateway/verify_and_compact.py`)**: Zero-dependency output compactor supporting `pytest`, `unittest`, `go test`, `cargo`, `tsc`/`npm`/`bun`, and generic CLI logs, stripping noisy progress boilerplate and third-party site-packages frames while retaining failure assertions and summaries. Enabled by default for inline `files_patch(verify=...)` and opt-in (`compact=true`, `max_compact_chars`) on `POST /v1/exec`, `POST /jobs` (`wait_sec > 0`), `GET /jobs/{job_id}`, and MCP `exec_tool` / `job_submit` / `job_status`.
- **MCP `2025-11-25` Streamable HTTP `notifications/progress` heartbeats**: `POST /mcp` streams periodic `notifications/progress` SSE keepalive frames (`X-Accel-Buffering: no`) when a single `tools/call` supplies `params._meta.progressToken` and `Accept` includes `text/event-stream`, preventing proxy/client timeouts during long tool runs while keeping plain JSON callers unchanged.
- **New test coverage**: Added `tests/test_v080_verify_compact_progress.py` covering multi-framework log compaction, single- and multi-file inline verification with atomic rollback, Standard-mode allowlist mapping and pre-validation safety (`403`/`400`), `exec`/`jobs` compaction flags, and Streamable HTTP `notifications/progress` SSE streaming.

## [0.7.1] - 2026-12-08

### Changed
- **Core gateway modular decoupling (`GatewayContext` + `create_app`)**: Broke the 7,395-line `gateway/task_gateway.py` monolith down to a 376-line factory/facade (`-94.9%`) with 7 cohesive internal modules (`context.py`, `security.py`, `exec_policy.py`, `jobs_store.py`, `file_ops.py`, `rest_routes.py`, `ui_bridge.py`) and zero import-time disk/SQLite side effects via `create_app(home_dir=..., env_overrides=...)` + PEP 562 lazy compatibility accessors.
- **OAuth & MCP Hub separation**: Extracted `gateway/oauth_server.py` (1,686 lines) from `gateway/mcp_server.py` (`3,237 -> 1,745 lines`) and `gateway/mcp_discovery.py` (1,356 lines) from `gateway/mcp_hub.py` (`3,973 -> 2,694 lines`), preserving full public symbol re-exports and strictly maintaining 2 pure-Python runtime dependencies (`starlette`, `uvicorn`).
- **Package-relative imports**: Eliminated bare `sys.path.insert(0, str(GATEWAY_DIR|SCRIPT_DIR))` import hacks across `gateway/cli.py`, `gateway/task_gateway.py`, `gateway/task_gateway_ctl.py`, `gateway/session_sync.py`, `gateway/wt.py`, `init.py`, and `verify.py`.

### Performance & Testing
- **33x faster `/mcp` hot path**: Added thread-safe 60s `PATH`-aware TTL caching around shell dialect and desktop CLI lookups (`_get_shell_dialect` and `_detect_desktop_clis_cached`), reducing in-process `/mcp ping` from ~68 ms to ~2.07 ms and `/mcp tools/list` from ~131 ms to ~4.04 ms.
- **In-process ASGI factory integration suite**: Added `tests/test_asgi_factory.py` (stdlib + Starlette only, zero `httpx`) verifying zero import-time side effects, dual-instance isolation (auth, profiles, `423` write pause, per-app CSRF, OAuth pairing codes, MCP + `checkpoints_manage` rollback, clean Windows handle teardown) at ~1.4 ms/req.

## [0.7.0] - 2026-12-08

### Added
- **Batched code exploration**: `files_search_batch` (`POST /v1/files/search_batch`, available across all profiles) executes 1 to 8 concurrent `search`, `glob`, or `outline` queries in a single roundtrip (unified default `max_results=30`), with `output_mode` (`content`, `files_with_matches`, `count`) and `context_lines` (`0..3`) on `files_search`, plus optional `line_numbers` on `files_read` and `files_read_batch`.
- **MCP atomic checkpoint rollback**: Exposed `checkpoints_manage` (`list`, `diff`, `restore`) directly to MCP agents in `power` and `standard` modes so accidental edits can be rolled back atomically in-conversation.
- **1-shot session orientation & Turn-0 instructions**: `workspace_spec(include=["tree", "git", "runtime", "ports", "hub"], tree_max_entries=60)` gathers BFS repository tree (auto depth-1 on broad drive roots with 1.5s deadline), git state, dynamically detected shell dialect (e.g. `PowerShell 7.x` vs `Windows PowerShell 5.1`), local loopback dev ports with process/service names (15ms Win32 Toolhelp32 on Windows, `lsof`/`ss` on Unix), and Hub summary concurrently with per-section timeout isolation; MCP `initialize.instructions` dynamically advertises shell dialect, `@mount` aliases, broad-root memory scoping guardrails, local `agent-desktop` CLI presence, and batching rules.
- **2-minute one-time OAuth pairing codes**: `gembridge pair` and `/ui` **Generate 2m Pairing Code** issue single-use 8-character Crockford base32 codes (`XXXX-XXXX`, SHA-256 hashed, 120s TTL, IP rate-limited) accepted by `/oauth/authorize` without copying the master token.
- **Opt-in local Desktop Handoff**: `gateway/desktop_bridge.py` (`POST /v1/desktop/handoff`, MCP `desktop_handoff`, default OFF via `TASK_GATEWAY_ALLOW_DESKTOP_HANDOFF=0`) supporting safe `open_url`, non-executable workspace `open_file`, rate-limited `notify`, `clipboard_write`, and separately gated redacted `clipboard_read` (`TASK_GATEWAY_ALLOW_CLIPBOARD_READ=0`).
- **Local MCP Hub 1-click presets & output budgets**: Added curated opt-in presets (`chrome-devtools` with automatic `127.0.0.1:9222` CDP detection, `playwright`, `context7`, `memory`, `sequential-thinking`), Windsurf and Codex CLI discovery, compact `mcp_hub_search` schema mode (`include_schema=False` default), and 48 KB/block (64 KB total) bridged output truncation.
- **Wheel-packaged CLI operations**: Added `gembridge doctor` (`--json`, `--live`), `gembridge service {install,uninstall,status,render}` (Windows Task Scheduler, Linux `systemd --user`, macOS `launchd`, with cross-platform ephemeral `uvx` cache detection), and `gembridge --version` / `-V`.
- **OSS governance, unit tests & CI modernization**: Added `SECURITY.md`, `CHANGELOG.md`, fast stdlib `unittest` suite under `tests/`, and a Python `3.11`/`3.12`/`3.13` `unit-and-lint` CI job with version-sync and `node --check` JS syntax verification on Node-24 GitHub Actions.

### Changed
- **Event-driven waiting & anti-sleep guardrail**: Async jobs use `threading.Event` wakeup with `wait_sec` raised from `20s` to `25s` and incremental `stdout_offset`/`stderr_offset` cursors; `proc_manage(read|write)` supports `wait_sec` and `wait_pattern`; pure no-op sleep commands in `shell_exec` fast-fail with `400` (`code: "sleep_rejected"`) and actionable hints.
- **Modular `/ui` assets, nonce CSP & silent CSRF recovery**: Split `/ui` frontend templates into `gateway/ui_assets/` with server-side single-HTML assembly, per-request nonce Content Security Policy, and transparent same-origin CSRF token refresh across gateway restarts.
- **Docs & schema alignment**: Synced `AGENTS.md`, `README.md`, `README_zh.md`, `templates/local-architect-skill.tmpl.md`, `templates/gateway.env.example`, and MCP tool schemas to match actual runtime limits (`800` read lines, `2000` batch lines, `2 MiB` write, `4 MiB` patch, `20` multi-patch files) and all 3 security profiles (`22` / `20` / `13` native MCP tools).

### Fixed & Security
- **Tunnel URL hot-sync & CLI lifecycle**: Added loopback `POST /_local/api/runtime-url` so live tunnel URLs sync immediately to `/ui` without writing ephemeral `*.trycloudflare.com` URLs into `gateway.env`; fixed `gembridge up` clobbering custom `TASK_GATEWAY_PORT`; wired PID file tracking so `gembridge stop` cleanly stops `gembridge up`; enforced wheel workspace/port guardrails and `.ripgreprc` creation.
- **OAuth 2.1 & SSE lifecycle hardening**: Guarded `consume_csrf` and `exchange_code` with atomic single-use locks; added refresh token family revocation on post-grace replay; blocked userinfo spoofing and dangerous schemes in `redirect_uri`; fixed SSE slot leaks and added immediate session teardown on `DELETE /mcp` and revocation.
- **MCP Hub concurrency & Windows `.cmd` hardening**: Made UI Hub upsert/toggle callbacks async to prevent cross-thread asyncio corruption; propagated child `notifications/tools/list_changed` to SSE; protected active RPCs from the idle reaper and `probe_server`; tree-killed orphan processes on stdout EOF; preserved trailing args and hardened quoting in Windows `.cmd` shims.
- **Filesystem, `git push` & process safety**: Added mid-write rollback atomicity to `files_patch_multi`; skipped symlinks/NTFS junctions cleanly in `files_list` and `workspace_spec(tree)` to prevent duplicate/mis-typed entries (e.g. `C:\Documents and Settings` -> `Users`); enforced recursive sensitive-subtree checks in `files_move`; hardened `CheckpointStore` symlink/ancestor confinement and sensitive filtering; preserved POSIX file mode + `fsync` on atomic writes; blocked `git push --mirror` and protected-branch deletion refspecs; pruned/blocked broad roots when disabling `allow_broad_roots` and expanded POSIX system-dir blocks; eliminated `proc_manage` stdin-full deadlocks on `stop()`.

## [0.6.2] - 2026-12-07

### Added
- `job_submit` initial `wait_sec` long-poll support and live Job log streaming viewer in `/ui`.
- Dynamic version verification in CI reading expected CLI banner version directly from `pyproject.toml`.

### Changed
- Polished CLI tunnel handoff output and OAuth 2.1 consent page UX.

## [0.6.1] - 2026-12-07

### Added
- PyPI packaging (`pyproject.toml`, `gembridge` console entry point), OIDC Trusted Publisher release workflow (`.github/workflows/publish-pypi.yml`), and 20s demo GIF.
- `job_status` `wait_sec` long-poll support and comprehensive audit logging across all `/mcp` paths.

### Changed
- Raised Uvicorn keep-alive timeout to 120s for more stable cloud-to-local tunnel sessions.
- Refreshed `README.md` and `README_zh.md` with Light/Dark Local Console screenshots and v0.6.0 architecture SVGs.

## [0.6.0] - 2026-12-07

### Added
- **Power-default gateway & live profile switching**: Defaulted to `power` profile (20 native MCP tools including `shell_exec` and `proc_manage`), with zero-restart switching to `standard` (18 tools) and `readonly` (12 tools).
- **Native Local Control Center (`/ui`)**: Loopback-only web console (`404` on any proxy header) with Light / Warm Paper / Dark themes, ZH/EN i18n, 2-step first-run onboarding, visual folder picker, `@mount` RO/RW directory manager, opt-in whole-drive access (`TASK_GATEWAY_ALLOW_BROAD_ROOTS`), and emergency **Pause writes** (`423 Locked`).
- **Local MCP Hub (`gateway/mcp_hub.py`)**: Stdlib `stdio` MCP aggregator with multi-editor discovery (Claude Desktop, Claude Code, Cursor, Antigravity, Gemini CLI, VS Code), `direct` and 2-tool `catalog` routing, and idle child reaping.
- **Code intelligence, checkpoints & unified CLI**: Multimodal image reading (`files_read_image`), file move/delete (including safe recursive delete), EOL/BOM-preserving multi-file patches, automatic pre-mutation file checkpoints with diff/rollback, persistent process manager (`proc_manage`), and unified `gembridge up` launcher.
- **Rebrand to GemBridge**: Expanded E2E suite in `verify.py` to 37 checks across Windows, Linux, and macOS CI.

### Fixed
- Hardened Windows headless PowerShell execution using `-InputFormat None -EncodedCommand` and UTF-8 `Console.OutputEncoding` to prevent stdin hangs.

## [0.3.2] - 2026-12-06

### Fixed
- Removed Chromium `form-action` CSP redirect block on the OAuth 2.1 consent page and polished live Gemini Web OAuth and `HEAD` metadata discovery compatibility.

## [0.3.1] - 2026-12-06

### Security
- Hardened OAuth 2.1 consent page against workspace path disclosure, added bounded Dynamic Client Registration (DCR) eviction, tightened CSRF binding, and hardened MCP session IDs.

## [0.3.0] - 2026-12-06

### Added
- **Native Remote MCP (`/mcp`)**: Streamable HTTP MCP server with built-in OAuth 2.1 (PKCE S256, Dynamic Client Registration, RFC metadata discovery) and Bearer auth.
- **Pure-Python search fallback**: Automatic fallback in `/v1/files/search` when `ripgrep` (`rg`) is not installed.
- **Zero-account Quick Tunnel & Agent setup guardrails**: Added Cloudflare Quick Tunnel (`cloudflared`) trial option, `--public-url`, `AGENTS.md` setup contract, and `init.py` workspace safety prompts.

## [0.2.0] - 2026-12-06

### Added
- Cross-platform supervisor (`gateway/task_gateway_ctl.py`) with Win32 Job Object / Unix process-group cleanup, singleton verification, rotated stderr logs, and atomic `rotate-token`.
- Optional Windows C shim (`native/rg_shim.c`) with constant `O(1)`-RAM streaming JSON line capping to prevent 64 KiB pipe stalls on minified files.
- Single-repo `.worktrees/<task>` support in `gateway/wt.py` with automatic `.git/info/exclude` management, plus `verify.py --spawn-temp` (29 checks) and 3-OS CI.

### Security
- Enforced strong non-placeholder token validation, rightmost trusted-proxy `X-Forwarded-For` LRU rate limiting, pre-resolve symlink/junction/ADS/hardlink path blocking, `.git` and root governance protection, allowlisted tool flag hardening, PATH-only binary resolution, clean subprocess env allowlists, and output secret redaction.

## [0.1.0] - 2026-12-06

### Added
- Initial public release of `local-agent-gateway-kit`: loopback Starlette/Uvicorn REST task gateway (`/v1/*`, `/jobs`), `session_sync.py` SQLite WAL handoff (`ACTIVE_SESSIONS.md`), `wt.py` worktree manager, `init.py` setup script, Windows/Linux CI, SVG architecture diagram, and English/Chinese READMEs.

[Unreleased]: https://github.com/mingzi206-gh/GemBridge/compare/v0.9.7...HEAD
[0.9.7]: https://github.com/mingzi206-gh/GemBridge/compare/v0.9.6...v0.9.7
[0.9.6]: https://github.com/mingzi206-gh/GemBridge/compare/v0.9.5...v0.9.6
[0.9.5]: https://github.com/mingzi206-gh/GemBridge/compare/v0.9.4...v0.9.5
[0.9.4]: https://github.com/mingzi206-gh/GemBridge/compare/v0.9.3...v0.9.4
[0.9.3]: https://github.com/mingzi206-gh/GemBridge/compare/v0.9.2...v0.9.3
[0.9.2]: https://github.com/mingzi206-gh/GemBridge/compare/v0.9.1...v0.9.2
[0.9.1]: https://github.com/mingzi206-gh/GemBridge/compare/v0.9.0...v0.9.1
[0.9.0]: https://github.com/mingzi206-gh/GemBridge/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/mingzi206-gh/GemBridge/compare/v0.7.1...v0.8.0
[0.7.1]: https://github.com/mingzi206-gh/GemBridge/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/mingzi206-gh/GemBridge/compare/v0.6.2...v0.7.0
[0.6.2]: https://github.com/mingzi206-gh/GemBridge/compare/v0.6.1...v0.6.2
[0.6.1]: https://github.com/mingzi206-gh/GemBridge/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/mingzi206-gh/GemBridge/compare/v0.3.2...v0.6.0
[0.3.2]: https://github.com/mingzi206-gh/GemBridge/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/mingzi206-gh/GemBridge/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/mingzi206-gh/GemBridge/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/mingzi206-gh/GemBridge/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/mingzi206-gh/GemBridge/releases/tag/v0.1.0
