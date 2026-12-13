# Working efficiently with Gemini through GemBridge

Gemini (web and desktop app) asks for confirmation before it runs any tool
that is not marked read-only. Its "Always allow" setting does not persist
for custom MCP connectors (a known Gemini bug), so every write, shell, or job
call costs a click. Read-only tools (`files_read*`, `files_search*`,
`files_list`, `files_glob`, `files_outline`, `workspace_spec`, `job_status`,
`job_list`) run without a prompt.

This guide lists the habits that keep prompts and roundtrips low. Keep
`TASK_GATEWAY_MCP_READONLY_HINTS_ALL` off (see
[`PROVIDER-POLICY.md`](PROVIDER-POLICY.md)): it hides the prompts by
labelling write and shell tools read-only, which removes your chance to stop
a bad call.

## Where an agent finds these rules

An agent connected over `/mcp` sees three things without being told where to
look:

1. The server `instructions` sent at `initialize`. They tell it to orient with
   `workspace_spec(include=[..., 'memory'])`.
2. `workspace_spec(include=['memory'])` returns **human-pinned** memory rules:
   `global` ones always, and `project:<name>` ones when the call passes
   `project="<name>"`.
3. Anything it reads from the workspace, such as this file or a repo's
   `CLAUDE.md` / `AGENTS.md`.

Agents cannot pin rules themselves. Pin them from `/ui` → **Memory**, or with
`POST /_local/api/memory` (`"pinned": true`). Keep each pinned summary short:
the memory digest in `workspace_spec` has a budget of about 550 tokens.

Use the layers like this:

| Layer | Put here |
| :--- | :--- |
| Pinned `global` memory | Batch-first habits that apply to every repo, plus a pointer to this file |
| Pinned `project:<name>` memory | Facts one repo needs every session: worktree convention, test commands, non-obvious file paths |
| Repo `CLAUDE.md` / `AGENTS.md` | Truths every agent needs (Claude Code, Cursor, Gemini), such as test gotchas and architecture rules |

## Batch-first habits

- **Orient in one call:** `workspace_spec(include=["git", "memory"], project="<name>")`.
- **Read in batches:** use `files_search_batch` (up to 8 queries) and
  `files_read_batch` instead of a sequence of single reads. On large files use
  `files_outline` or `files_read(symbol="...")`.
- **One patch per change:** group every file of a change into a single
  `files_patch` call. Prefer `files_patch` to `files_write` for existing files.
- **Edit and verify together:**
  `files_patch(..., verify="npm test", rollback_on_fail=true)` edits, tests,
  and rolls back on failure in one prompt.
- **Chain checks in one shell call:** `npm run build && npm test && npm run lint`
  in a single `shell_exec` (add `compact=true` for long output), not one call
  each.
- **Long jobs go async:** anything over ~15 s, such as Playwright E2E runs, goes
  through `job_submit(..., wait_sec=25)` and `job_status(wait_sec=15)`. Polling
  `job_status` is read-only, so it does not prompt. Never use `sleep`.
- **Pass text through stdin:** for multi-line arguments, use the `stdin`
  parameter, such as `gh pr create --body-file -` with the body in `stdin`. This
  avoids shell-escaping failures and retries.
- **Fresh chat per task:** start a new chat after each self-contained task so
  context stays small.

## Fewer prompts for read-only sessions

For exploring or reviewing, connect with a read-only pairing code
(`gembridge pair --read-only`) or the `/mcp/ro` URL. Every tool in that session
is read-only, so Gemini never asks.
