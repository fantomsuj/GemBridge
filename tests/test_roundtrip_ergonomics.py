#!/usr/bin/env python3
"""Roundtrip-ergonomics upgrades for web MCP clients:
1. SSE keepalive streaming for long waits (no progressToken needed) + 55s job wait ceiling
2. TASK_GATEWAY_DEFAULT_PATH tool dirs
3. workspace_spec resolves linked worktrees (`.git` files) and filters sub_repos by query
4. job_submit(command=...) and bash-style ["-lc", cmd] args; shell_exec timeout_sec>30 upgrades to a job
5. stdin for shell_exec / exec_tool / job_submit
6. files_patch verify accepts a list of steps and stops at the first failure
7. 409 fuzzy hints stay fast on large targets; files_patch supports line-range edits
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from gateway import code_tools  # noqa: E402
from gateway import config as cfg  # noqa: E402
from gateway import exec_policy  # noqa: E402
from gateway.mcp.transport import _wants_sse_keepalive  # noqa: E402
from gateway.task_gateway import create_app  # noqa: E402
from tests.test_fork_upgrades import _asgi_call, _close_app  # noqa: E402


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True)


def _tool_payload(raw: bytes) -> dict[str, Any]:
    return json.loads(json.loads(raw)["result"]["content"][0]["text"])


def _call(name: str, arguments: dict[str, Any], req_id: int = 1) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "method": "tools/call", "params": {"name": name, "arguments": arguments}}


class TestRoundtripErgonomics(unittest.TestCase):
    def _make_app(self, root: Path, profile: str = "power") -> tuple[Any, Path, dict[str, str]]:
        ws = root / "ws"
        home = root / "home"
        ws.mkdir(exist_ok=True)
        home.mkdir(exist_ok=True)
        tok = secrets.token_hex(32)
        app = create_app(
            home_dir=home,
            env_overrides={
                "TASK_GATEWAY_TOKEN": tok,
                "TASK_GATEWAY_WORKSPACE_ROOT": str(ws),
                "TASK_GATEWAY_SECURITY_PROFILE": profile,
            },
        )
        return app, ws, {"Authorization": f"Bearer {tok}"}

    def test_01_workspace_spec_worktrees_and_query(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory(prefix="gb_wt_") as td:
                app, ws, hdr = self._make_app(Path(td).resolve(), profile="standard")
                try:
                    main = ws / "voice"
                    main.mkdir()
                    _git(main, "init", "-q", "-b", "main")
                    _git(main, "config", "user.email", "t@example.com")
                    _git(main, "config", "user.name", "T")
                    (main / "a.txt").write_text("a\n", encoding="utf-8")
                    _git(main, "add", ".")
                    _git(main, "commit", "-q", "-m", "init")
                    _git(main, "worktree", "add", "-q", "-b", "perf/db", str(ws / "pollen-db-perf"))

                    st, _, raw = await _asgi_call(app, "POST", "/mcp", headers=hdr, json_body=_call("workspace_spec", {"include": ["git"]}))
                    self.assertEqual(st, 200)
                    subs = {r["path"]: r for r in _tool_payload(raw)["git"]["sub_repos"]}
                    self.assertEqual(subs["voice"], {"path": "voice", "branch": "main"})
                    self.assertEqual(subs["pollen-db-perf"]["branch"], "perf/db")
                    self.assertTrue(subs["pollen-db-perf"]["worktree"])
                    self.assertEqual(subs["pollen-db-perf"]["worktree_of"], "voice")

                    st2, _, raw2 = await _asgi_call(
                        app, "POST", "/mcp", headers=hdr, json_body=_call("workspace_spec", {"include": ["git"], "query": "VOICE"})
                    )
                    self.assertEqual(st2, 200)
                    paths = sorted(r["path"] for r in _tool_payload(raw2)["git"]["sub_repos"])
                    # matches main repo by name and the worktree via worktree_of
                    self.assertEqual(paths, ["pollen-db-perf", "voice"])

                    st3, _, raw3 = await _asgi_call(
                        app, "POST", "/mcp", headers=hdr, json_body=_call("workspace_spec", {"include": ["git"], "query": "perf/db"})
                    )
                    self.assertEqual([r["path"] for r in _tool_payload(raw3)["git"]["sub_repos"]], ["pollen-db-perf"])
                finally:
                    _close_app(app)

        asyncio.run(_run())

    def test_02_default_tool_path_dirs(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gb_path_") as td:
            good = Path(td) / "bin"
            good.mkdir()
            missing = Path(td) / "nope"
            self.assertEqual(cfg.default_tool_path_dirs("off"), [])
            self.assertEqual(cfg.default_tool_path_dirs(os.pathsep.join([str(good), str(missing), "relative/bin"])), [str(good)])
            if os.name != "nt":
                os.chmod(good, 0o777)
                self.assertEqual(cfg.default_tool_path_dirs(str(good)), [])
                os.chmod(good, 0o755)
            self.assertEqual(cfg.default_tool_path_dirs("", platform="win32"), [])
            with patch.dict(os.environ, {"PATH": "/usr/bin"}):
                self.assertEqual(cfg.augment_process_path([str(good), "/usr/bin"]), [str(good)])
                self.assertEqual(os.environ["PATH"], os.pathsep.join(["/usr/bin", str(good)]))
                self.assertEqual(cfg.augment_process_path([str(good)]), [])

    @unittest.skipIf(os.name == "nt", "POSIX shell semantics")
    def test_03_stdin_command_and_shell_job_upgrade(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory(prefix="gb_stdin_") as td:
                app, _ws, hdr = self._make_app(Path(td).resolve())
                try:
                    body_md = "Line with `backticks` and $(not-a-subshell)\n'quotes' \"dq\"\n"
                    st, _, raw = await _asgi_call(
                        app, "POST", "/mcp", headers=hdr, json_body=_call("shell_exec", {"command": "cat", "stdin": body_md})
                    )
                    self.assertEqual(st, 200)
                    res = _tool_payload(raw)
                    self.assertTrue(res["ok"], res)
                    self.assertEqual(res["stdout"], body_md)

                    # job_submit accepts command= directly, plus stdin
                    st2, _, raw2 = await _asgi_call(
                        app,
                        "POST",
                        "/mcp",
                        headers=hdr,
                        json_body=_call("job_submit", {"tool": "shell", "command": "wc -l", "stdin": "a\nb\nc\n", "wait_sec": 10}),
                    )
                    self.assertEqual(st2, 200)
                    job = _tool_payload(raw2)
                    self.assertEqual(job["status"], "succeeded", job)
                    self.assertEqual(job["job"]["stdout"].strip(), "3")

                    # bash-style args=["-lc", cmd] is tolerated
                    st3, _, raw3 = await _asgi_call(
                        app,
                        "POST",
                        "/mcp",
                        headers=hdr,
                        json_body=_call("job_submit", {"tool": "shell", "args": ["-lc", "echo hi"], "wait_sec": 10}),
                    )
                    self.assertEqual(st3, 200)
                    self.assertEqual(_tool_payload(raw3)["job"]["stdout"].strip(), "hi")

                    # command and args together is rejected
                    st4, _, raw4 = await _asgi_call(
                        app,
                        "POST",
                        "/mcp",
                        headers=hdr,
                        json_body=_call("job_submit", {"tool": "shell", "command": "echo a", "args": ["echo b"]}),
                    )
                    self.assertTrue(json.loads(raw4)["result"]["isError"])

                    # shell_exec with timeout_sec > 30 runs as a background job and long-polls
                    st5, _, raw5 = await _asgi_call(
                        app,
                        "POST",
                        "/mcp",
                        headers=hdr,
                        json_body=_call("shell_exec", {"command": "echo upgraded", "timeout_sec": 120}),
                    )
                    self.assertEqual(st5, 200)
                    up = _tool_payload(raw5)
                    self.assertTrue(up["upgraded_to_job"], up)
                    self.assertTrue(up["job_id"].startswith("job_"))
                    self.assertEqual(up["status"], "succeeded")
                    self.assertEqual(up["job"]["stdout"].strip(), "upgraded")

                    # exec_tool stdin (git hash-object --stdin is read-only)
                    rc, out_b, _ = exec_policy._run_sync_proc(
                        ["git", "hash-object", "--stdin"], Path(td), dict(os.environ), 10, stdin_data=b"hello\n"
                    )
                    self.assertEqual(rc, 0)
                    self.assertEqual(out_b.decode().strip(), "ce013625030ba8dba906f756967f9e9ca394464a")
                    with self.assertRaises(ValueError):
                        exec_policy.coerce_stdin_payload(123)
                finally:
                    _close_app(app)

        asyncio.run(_run())

    @unittest.skipIf(os.name == "nt", "POSIX shell semantics")
    def test_04_files_patch_verify_chain(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory(prefix="gb_vchain_") as td:
                app, ws, hdr = self._make_app(Path(td).resolve())
                try:
                    target = ws / "m.py"
                    target.write_text("x = 1\n", encoding="utf-8")
                    st, _, raw = await _asgi_call(
                        app,
                        "POST",
                        "/mcp",
                        headers=hdr,
                        json_body=_call(
                            "files_patch",
                            {
                                "path": "m.py",
                                "edits": [{"target": "x = 1", "replacement": "x = 2"}],
                                "verify": ["true", "echo step2", "exit 3", "echo never"],
                                "rollback_on_fail": True,
                            },
                        ),
                    )
                    self.assertEqual(st, 200)
                    res = _tool_payload(raw)
                    v = res["verify"]
                    self.assertFalse(v["ok"])
                    self.assertEqual(v["tool"], "chain")
                    self.assertEqual(v["failed_step"], 2)
                    self.assertEqual(v["steps_run"], 3)
                    self.assertEqual(v["steps_total"], 4)
                    self.assertEqual(v["exit_code"], 3)
                    self.assertTrue(res["rolled_back"])
                    self.assertEqual(target.read_text(encoding="utf-8"), "x = 1\n")

                    st2, _, raw2 = await _asgi_call(
                        app,
                        "POST",
                        "/mcp",
                        headers=hdr,
                        json_body=_call(
                            "files_patch",
                            {
                                "path": "m.py",
                                "edits": [{"target": "x = 1", "replacement": "x = 5"}],
                                "verify": ["true", {"tool": "python_check", "args": ["py_compile", "m.py"]}],
                            },
                        ),
                    )
                    res2 = _tool_payload(raw2)
                    self.assertTrue(res2["ok"], res2)
                    self.assertTrue(res2["verify"]["ok"])
                    self.assertEqual(res2["verify"]["steps_run"], 2)
                    self.assertEqual(target.read_text(encoding="utf-8"), "x = 5\n")
                finally:
                    _close_app(app)

        asyncio.run(_run())

    def test_05_sse_keepalive_detection(self) -> None:
        self.assertTrue(_wants_sse_keepalive({"name": "job_status", "arguments": {"job_id": "j", "wait_sec": 45}}))
        self.assertFalse(_wants_sse_keepalive({"name": "job_status", "arguments": {"job_id": "j", "wait_sec": 10}}))
        self.assertTrue(_wants_sse_keepalive({"name": "shell_exec", "arguments": {"command": "x", "timeout_sec": 120}}))
        self.assertFalse(_wants_sse_keepalive({"name": "files_read", "arguments": {"path": "a", "wait_sec": 50}}))
        self.assertFalse(_wants_sse_keepalive({"name": "job_status", "arguments": {"wait_sec": True}}))
        with patch.dict(os.environ, {"TASK_GATEWAY_SSE_KEEPALIVE": "0"}):
            self.assertFalse(_wants_sse_keepalive({"name": "job_status", "arguments": {"wait_sec": 45}}))

    @unittest.skipIf(os.name == "nt", "POSIX shell semantics")
    def test_06_sse_keepalive_stream_without_progress_token(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory(prefix="gb_sse_ka_") as td:
                app, _ws, hdr = self._make_app(Path(td).resolve())
                try:
                    st, _, raw = await _asgi_call(
                        app,
                        "POST",
                        "/mcp",
                        headers=hdr,
                        json_body=_call("job_submit", {"tool": "shell", "command": "sleep 0.4; echo done"}),
                    )
                    job_id = _tool_payload(raw)["job_id"]
                    sse_hdr = {
                        **hdr,
                        "Accept": "application/json, text/event-stream",
                        "MCP-Protocol-Version": "2025-11-25",
                        "X-GemBridge-Progress-Interval": "0.08",
                    }
                    st2, hdrs2, raw2 = await _asgi_call(
                        app, "POST", "/mcp", headers=sse_hdr, json_body=_call("job_status", {"job_id": job_id, "wait_sec": 40}, req_id=7)
                    )
                    self.assertEqual(st2, 200)
                    self.assertIn("text/event-stream", hdrs2.get("content-type", ""))
                    text = raw2.decode("utf-8")
                    self.assertIn(": keepalive job_status", text)
                    frames = [json.loads(ln[6:]) for ln in text.splitlines() if ln.startswith("data: ")]
                    self.assertEqual(len(frames), 1, frames)
                    self.assertEqual(frames[0]["id"], 7)
                    inner = json.loads(frames[0]["result"]["content"][0]["text"])
                    self.assertEqual(inner["job"]["status"], "succeeded")
                    self.assertEqual(inner["job"]["stdout"].strip(), "done")

                    # Short waits stay plain JSON
                    st3, hdrs3, _ = await _asgi_call(
                        app, "POST", "/mcp", headers=sse_hdr, json_body=_call("job_status", {"job_id": job_id, "wait_sec": 5}, req_id=8)
                    )
                    self.assertEqual(st3, 200)
                    self.assertIn("application/json", hdrs3.get("content-type", ""))
                finally:
                    _close_app(app)

        asyncio.run(_run())

    def test_07_patch_hint_large_target_is_fast(self) -> None:
        lines = [f"  const widget{i} = createWidget({{ id: {i}, label: 'w{i}', size: {i % 7} }});" for i in range(1500)]
        text = "\n".join(lines) + "\n"
        tgt = lines[900:1100]
        tgt[120] = tgt[120].replace("size", "sise")
        t0 = time.monotonic()
        hint = code_tools.find_closest_patch_hint(text, "\n".join(tgt))
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertIn("Closest match near L901-L1100", hint)
        self.assertIn("First differing line: L1021", hint)
        self.assertIn("99% similar", hint)

        # No shared lines at all still returns within budget
        noisy = "\n".join(f"zz{i} unrelated {i * 7}" for i in range(300))
        t1 = time.monotonic()
        code_tools.find_closest_patch_hint(text, noisy, time_budget_s=0.05)
        self.assertLess(time.monotonic() - t1, 1.0)

        # Single-line typos still use character-level similarity
        self.assertIn("near L13-L13", code_tools.find_closest_patch_hint(text, "const widget12 = createWidget({ id: 12, labl: 'w12'"))

    def test_08_files_patch_line_range_edits(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory(prefix="gb_lines_") as td:
                app, ws, hdr = self._make_app(Path(td).resolve(), profile="standard")
                try:
                    f = ws / "w.ts"
                    f.write_text("".join(f"line{i}\n" for i in range(1, 11)), encoding="utf-8")

                    async def patch(edits: list[dict[str, Any]]) -> dict[str, Any]:
                        st, _, raw = await _asgi_call(app, "POST", "/mcp", headers=hdr, json_body=_call("files_patch", {"path": "w.ts", "edits": edits}))
                        self.assertEqual(st, 200)
                        return json.loads(raw)["result"]

                    # Two ranges numbered against the original file, plus a target edit
                    res = await patch(
                        [
                            {"start_line": 2, "end_line": 4, "replacement": ""},
                            {"start_line": 8, "end_line": 8, "replacement": "EIGHT\nEIGHT-B\n"},
                            {"target": "line10", "replacement": "TEN"},
                        ]
                    )
                    self.assertFalse(res["isError"], res)
                    self.assertEqual(
                        f.read_text(encoding="utf-8"),
                        "line1\nline5\nline6\nline7\nEIGHT\nEIGHT-B\nline9\nTEN\n",
                    )

                    before = f.read_text(encoding="utf-8")
                    oob = await patch([{"start_line": 7, "end_line": 99, "replacement": "x"}])
                    self.assertTrue(oob["isError"])
                    self.assertIn("out of bounds", oob["content"][0]["text"])
                    overlap = await patch(
                        [{"start_line": 1, "end_line": 3, "replacement": "a"}, {"start_line": 3, "end_line": 4, "replacement": "b"}]
                    )
                    self.assertTrue(overlap["isError"])
                    both = await patch([{"target": "line1", "start_line": 1, "replacement": "x"}])
                    self.assertTrue(both["isError"])
                    self.assertEqual(f.read_text(encoding="utf-8"), before)
                finally:
                    _close_app(app)

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
