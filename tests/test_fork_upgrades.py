#!/usr/bin/env python3
"""Unit + in-process ASGI tests for fork upgrades:
1. files_patch(dry_run=True) single-file and multi-file unified diff preview without disk writes/checkpoints
2. workspace_spec(path=...) scoped tree/git/manifests + multi-repo sub_repos discovery
3. Standard-mode runners for uv, tsc, and swift_check (swift + xcodebuild) + Swift log compaction
"""

from __future__ import annotations

import asyncio
import json
import secrets
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from gateway import exec_policy  # noqa: E402
from gateway import service, wt  # noqa: E402
from gateway.task_gateway import create_app  # noqa: E402
from gateway.verify_and_compact import (  # noqa: E402
    _try_parse_standard_verify_string,
    compact_command_output,
)


async def _asgi_call(
    app: Any,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
    query: str = "",
) -> tuple[int, dict[str, str], bytes]:
    body = b""
    hdrs = [(k.lower().encode("latin1"), v.encode("latin1")) for k, v in (headers or {}).items()]
    if json_body is not None:
        body = json.dumps(json_body).encode("utf-8")
        if not any(k == b"content-type" for k, _ in hdrs):
            hdrs.append((b"content-type", b"application/json"))
        hdrs.append((b"content-length", str(len(body)).encode("latin1")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("latin1"),
        "query_string": query.encode("latin1"),
        "headers": hdrs,
        "client": ("127.0.0.1", 55443),
        "server": ("127.0.0.1", 8787),
    }
    sent = False
    status = 0
    resp_headers: dict[str, str] = {}
    chunks: list[bytes] = []

    async def receive() -> dict[str, Any]:
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        await asyncio.sleep(0.01)
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        nonlocal status
        if message["type"] == "http.response.start":
            status = int(message["status"])
            resp_headers.update(
                {k.decode("latin1").lower(): v.decode("latin1") for k, v in message.get("headers", [])}
            )
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))

    await app(scope, receive, send)
    return status, resp_headers, b"".join(chunks)


def _close_app(app: Any) -> None:
    ctx = getattr(getattr(app, "state", None), "ctx", None)
    if ctx is not None:
        ctx.flush_and_close_log_handles()


class TestForkUpgrades(unittest.TestCase):
    def test_01_files_patch_dry_run_single_and_multi(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory(prefix="gb_dryrun_") as td:
                root = Path(td).resolve()
                ws = root / "ws"
                home = root / "home"
                ws.mkdir()
                home.mkdir()
                f1 = ws / "alpha.py"
                f2 = ws / "beta.py"
                f1.write_text("x = 1\n", encoding="utf-8")
                f2.write_text("y = 2\n", encoding="utf-8")
                tok = secrets.token_hex(32)
                app = create_app(
                    home_dir=home,
                    env_overrides={
                        "TASK_GATEWAY_TOKEN": tok,
                        "TASK_GATEWAY_WORKSPACE_ROOT": str(ws),
                        "TASK_GATEWAY_SECURITY_PROFILE": "standard",
                    },
                )
                try:
                    hdr = {"Authorization": f"Bearer {tok}"}
                    st, _, raw = await _asgi_call(
                        app,
                        "POST",
                        "/mcp",
                        headers=hdr,
                        json_body={
                            "jsonrpc": "2.0",
                            "id": 1,
                            "method": "tools/call",
                            "params": {
                                "name": "files_patch",
                                "arguments": {
                                    "path": "alpha.py",
                                    "edits": [{"target": "x = 1", "replacement": "x = 42"}],
                                    "dry_run": True,
                                },
                            },
                        },
                    )
                    self.assertEqual(st, 200)
                    payload = json.loads(json.loads(raw)["result"]["content"][0]["text"])
                    self.assertTrue(payload["ok"])
                    self.assertTrue(payload["dry_run"])
                    self.assertIn("-x = 1", payload["diff"])
                    self.assertIn("+x = 42", payload["diff"])
                    self.assertEqual(f1.read_text(encoding="utf-8"), "x = 1\n")

                    # Multi-file dry_run
                    st2, _, raw2 = await _asgi_call(
                        app,
                        "POST",
                        "/v1/files/patch",
                        headers=hdr,
                        json_body={
                            "files": [
                                {"path": "alpha.py", "edits": [{"target": "x = 1", "replacement": "x = 10"}]},
                                {"path": "beta.py", "edits": [{"target": "y = 2", "replacement": "y = 20"}]},
                            ],
                            "dry_run": True,
                        },
                    )
                    self.assertEqual(st2, 200)
                    d2 = json.loads(raw2)
                    self.assertTrue(d2["dry_run"])
                    self.assertEqual(d2["total_files"], 2)
                    self.assertIn("+x = 10", d2["files"][0]["diff"])
                    self.assertIn("+y = 20", d2["files"][1]["diff"])
                    self.assertEqual(f1.read_text(encoding="utf-8"), "x = 1\n")
                    self.assertEqual(f2.read_text(encoding="utf-8"), "y = 2\n")

                    # Zero checkpoints created during dry_run
                    st_cp, _, raw_cp = await _asgi_call(app, "GET", "/v1/checkpoints", headers=hdr)
                    self.assertEqual(st_cp, 200)
                    self.assertEqual(json.loads(raw_cp)["checkpoints"], [])
                finally:
                    _close_app(app)

        asyncio.run(_run())

    def test_02_workspace_spec_scoped_path_and_sub_repos(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory(prefix="gb_multirepo_") as td:
                root = Path(td).resolve()
                ws = root / "code"
                extra = root / "extra_swift"
                home = root / "home"
                ws.mkdir()
                extra.mkdir()
                home.mkdir()

                repo_a = ws / "repo_a"
                repo_a.mkdir()
                subprocess.run(["git", "init", "-q", "-b", "feature/test"], cwd=str(repo_a), check=True)
                subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(repo_a), check=True)
                subprocess.run(["git", "config", "user.name", "Test"], cwd=str(repo_a), check=True)
                (repo_a / "package.json").write_text(
                    json.dumps({"name": "repo-a", "scripts": {"test": "vitest", "typecheck": "tsc --noEmit"}}),
                    encoding="utf-8",
                )
                (repo_a / "pyproject.toml").write_text("[project]\nname='a'\n# pytest ruff\n", encoding="utf-8")
                subprocess.run(["git", "add", "."], cwd=str(repo_a), check=True)
                subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=str(repo_a), check=True)

                (extra / "Package.swift").write_text("// swift-tools-version: 5.9\n", encoding="utf-8")

                tok = secrets.token_hex(32)
                app = create_app(
                    home_dir=home,
                    env_overrides={
                        "TASK_GATEWAY_TOKEN": tok,
                        "TASK_GATEWAY_WORKSPACE_ROOT": str(ws),
                        "TASK_GATEWAY_EXTRA_ROOTS": f"ios:ro={extra}",
                        "TASK_GATEWAY_SECURITY_PROFILE": "standard",
                    },
                )
                try:
                    hdr = {"Authorization": f"Bearer {tok}"}
                    # 1) Multi-repo root discovers sub_repos
                    st, _, raw = await _asgi_call(
                        app,
                        "POST",
                        "/mcp",
                        headers=hdr,
                        json_body={
                            "jsonrpc": "2.0",
                            "id": 1,
                            "method": "tools/call",
                            "params": {"name": "workspace_spec", "arguments": {"include": ["git"]}},
                        },
                    )
                    self.assertEqual(st, 200)
                    spec_root = json.loads(json.loads(raw)["result"]["content"][0]["text"])
                    self.assertFalse(spec_root["git"]["is_repo"])
                    self.assertEqual(spec_root["git"]["sub_repos"], [{"path": "repo_a", "branch": "feature/test"}])

                    # 2) Scoped path on sub-repo returns git + tree + manifests
                    st2, _, raw2 = await _asgi_call(
                        app,
                        "POST",
                        "/mcp",
                        headers=hdr,
                        json_body={
                            "jsonrpc": "2.0",
                            "id": 2,
                            "method": "tools/call",
                            "params": {
                                "name": "workspace_spec",
                                "arguments": {"path": "repo_a", "include": ["tree", "git"]},
                            },
                        },
                    )
                    self.assertEqual(st2, 200)
                    spec_a = json.loads(json.loads(raw2)["result"]["content"][0]["text"])
                    self.assertEqual(spec_a["target_path"], "repo_a")
                    self.assertTrue(spec_a["git"]["is_repo"])
                    self.assertEqual(spec_a["git"]["branch"], "feature/test")
                    self.assertEqual(spec_a["manifests"]["package_scripts"], ["test", "typecheck"])
                    self.assertIn("pytest", spec_a["manifests"]["python_hints"])
                    self.assertTrue(any(e["path"] == "repo_a/package.json" for e in spec_a["tree"]["entries"]))

                    # 3) Scoped path on @mount works too
                    st3, _, raw3 = await _asgi_call(
                        app,
                        "POST",
                        "/mcp",
                        headers=hdr,
                        json_body={
                            "jsonrpc": "2.0",
                            "id": 3,
                            "method": "tools/call",
                            "params": {"name": "workspace_spec", "arguments": {"path": "@ios", "include": ["tree"]}},
                        },
                    )
                    self.assertEqual(st3, 200)
                    spec_m = json.loads(json.loads(raw3)["result"]["content"][0]["text"])
                    self.assertEqual(spec_m["target_path"], "@ios")
                    self.assertTrue(spec_m["manifests"]["swift_package"])
                    self.assertTrue(any(e["path"] == "@ios/Package.swift" for e in spec_m["tree"]["entries"]))
                finally:
                    _close_app(app)

        asyncio.run(_run())

    def test_03_uv_tsc_swift_runners_and_compactor(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gb_runners_") as td:
            root = Path(td).resolve()
            ws = root / "ws"
            home = root / "home"
            ws.mkdir()
            home.mkdir()
            (ws / "tsconfig.json").write_text("{}", encoding="utf-8")
            (ws / "App.xcodeproj").mkdir()
            app = create_app(
                home_dir=home,
                env_overrides={
                    "TASK_GATEWAY_TOKEN": secrets.token_hex(32),
                    "TASK_GATEWAY_WORKSPACE_ROOT": str(ws),
                    "TASK_GATEWAY_SECURITY_PROFILE": "standard",
                },
            )
            try:
                ctx = app.state.ctx
                # uv run validation
                with patch("gateway.config.find_executable_safe", return_value="/usr/local/bin/uv"):
                    argv_uv = exec_policy._build_allowlisted_argv(
                        ctx, "python_check", ["uv", "run", "--frozen", "pytest", "-q"], ws, effective_profile="standard"
                    )[0]
                    self.assertEqual(argv_uv, ["/usr/local/bin/uv", "run", "--frozen", "pytest", "-q"])
                with self.assertRaises(exec_policy.GatewayPermissionError):
                    exec_policy._build_allowlisted_argv(
                        ctx, "python_check", ["uv", "run", "--with", "evil", "pytest"], ws, effective_profile="standard"
                    )
                with self.assertRaises(exec_policy.GatewayPermissionError):
                    exec_policy._build_allowlisted_argv(
                        ctx, "python_check", ["uv", "run", "bash", "-c", "id"], ws, effective_profile="standard"
                    )

                # tsc direct fallback in npm_test
                with patch("gateway.config.find_executable_safe", return_value="/usr/local/bin/tsc"):
                    argv_tsc = exec_policy._build_allowlisted_argv(
                        ctx, "npm_test", ["tsc", "--noEmit", "-p", "tsconfig.json"], ws, effective_profile="standard"
                    )[0]
                    self.assertEqual(argv_tsc, ["/usr/local/bin/tsc", "--noEmit", "-p", "tsconfig.json"])
                with self.assertRaises(exec_policy.GatewayPermissionError):
                    exec_policy._build_allowlisted_argv(
                        ctx, "npm_test", ["tsc", "--outDir", "../evil"], ws, effective_profile="standard"
                    )

                # swift_check (swift + xcodebuild)
                with patch("gateway.exec_policy._find_safe_exec", side_effect=lambda _c, _n, tool: f"/usr/bin/{tool}"):
                    argv_sw = exec_policy._build_allowlisted_argv(
                        ctx, "swift_check", ["test", "--filter", "UnitTests"], ws, effective_profile="standard"
                    )[0]
                    self.assertEqual(argv_sw, ["/usr/bin/swift", "test", "--filter", "UnitTests"])
                    argv_xb = exec_policy._build_allowlisted_argv(
                        ctx, "swift_check", ["xcodebuild", "-project", "App.xcodeproj", "-list"], ws, effective_profile="standard"
                    )[0]
                    self.assertEqual(argv_xb, ["/usr/bin/xcodebuild", "-project", "App.xcodeproj", "-list"])
                with self.assertRaises(exec_policy.GatewayPermissionError):
                    exec_policy._build_allowlisted_argv(
                        ctx, "swift_check", ["build", "-Xswiftc", "-O"], ws, effective_profile="standard"
                    )
                with self.assertRaises(exec_policy.GatewayPermissionError):
                    exec_policy._build_allowlisted_argv(
                        ctx, "swift_check", ["xcodebuild", "-xcconfig", "../bad.xcconfig", "build"], ws, effective_profile="standard"
                    )

                # Standard verify string mapping
                self.assertEqual(_try_parse_standard_verify_string("uv run ruff check ."), ("python_check", ["uv", "run", "ruff", "check", "."]))
                self.assertEqual(_try_parse_standard_verify_string("npx tsc --noEmit"), ("npm_test", ["tsc", "--noEmit"]))
                self.assertEqual(_try_parse_standard_verify_string("swift test --parallel"), ("swift_check", ["test", "--parallel"]))
                self.assertEqual(_try_parse_standard_verify_string("xcodebuild -list"), ("swift_check", ["xcodebuild", "-list"]))

                # Swift/xcodebuild log compaction
                swift_fail = "\n".join([
                    "CompileSwift normal arm64 Foo.swift",
                    "Sources/App/Foo.swift:12:5: error: cannot find 'bar' in scope",
                    "Test Case '-[AppTests.FooTests testBar]' failed (0.012 seconds).",
                    "** TEST FAILED **",
                ])
                c_res = compact_command_output(swift_fail, "", tool="swift_check", exit_code=1)
                self.assertEqual(c_res["framework"], "swift")
                self.assertIn("Foo.swift:12:5: error", c_res["summary"])
                self.assertIn("** TEST FAILED **", c_res["summary"])
            finally:
                _close_app(app)

    def test_04_launchd_path_audit_tool_names_and_wt_node_modules(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory(prefix="gb_obs_") as td:
                root = Path(td).resolve()
                ws = root / "ws"
                home = root / "home"
                ws.mkdir()
                home.mkdir()
                plist = service.render_launchd_plist(home)
                self.assertIn("<key>EnvironmentVariables</key>", plist)
                self.assertIn("<key>PATH</key>", plist)
                self.assertIn("/usr/bin", plist)

                big_file = ws / "big.js"
                big_file.write_text("// initial\n", encoding="utf-8")
                tok = secrets.token_hex(32)
                app = create_app(
                    home_dir=home,
                    env_overrides={
                        "TASK_GATEWAY_TOKEN": tok,
                        "TASK_GATEWAY_WORKSPACE_ROOT": str(ws),
                        "TASK_GATEWAY_SECURITY_PROFILE": "standard",
                    },
                )
                try:
                    hdr = {"Authorization": f"Bearer {tok}"}
                    # 1) Failing files_patch logs tool + is_error + 409 in audit log
                    st, _, _ = await _asgi_call(
                        app,
                        "POST",
                        "/mcp",
                        headers=hdr,
                        json_body={
                            "jsonrpc": "2.0",
                            "id": 1,
                            "method": "tools/call",
                            "params": {
                                "name": "files_patch",
                                "arguments": {"path": "big.js", "edits": [{"target": "missing", "replacement": "x"}]},
                            },
                        },
                    )
                    self.assertEqual(st, 200)
                    # 2) Large overwrite includes files_patch tip
                    st_w, _, raw_w = await _asgi_call(
                        app,
                        "POST",
                        "/v1/files/write",
                        headers=hdr,
                        json_body={"path": "big.js", "content": "a" * 20000, "overwrite": True},
                    )
                    self.assertEqual(st_w, 200)
                    self.assertIn("files_patch", json.loads(raw_w).get("tip", ""))
                finally:
                    _close_app(app)

                audit_lines = [
                    json.loads(ln)
                    for ln in (home / "logs" / "task_gateway_audit.jsonl").read_text(encoding="utf-8").splitlines()
                    if ln.strip()
                ]
                self.assertTrue(
                    any(r["path"] == "/mcp" and (r.get("detail") or {}).get("tool") == "files_patch" and (r.get("detail") or {}).get("is_error") for r in audit_lines)
                )
                self.assertTrue(any(r["path"] == "/v1/files/patch" and r["status"] == 409 for r in audit_lines))

                # 3) wt create symlinks gitignored node_modules & wt clean removes cleanly
                repo = root / "jsrepo"
                repo.mkdir()
                subprocess.run(["git", "init", "-q", "-b", "main"], cwd=str(repo), check=True)
                subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(repo), check=True)
                subprocess.run(["git", "config", "user.name", "Test"], cwd=str(repo), check=True)
                (repo / ".gitignore").write_text("node_modules/\n", encoding="utf-8")
                (repo / "index.js").write_text("console.log(1);\n", encoding="utf-8")
                (repo / "node_modules").mkdir()
                (repo / "node_modules" / "marker.txt").write_text("ok", encoding="utf-8")
                subprocess.run(["git", "add", ".gitignore", "index.js"], cwd=str(repo), check=True)
                subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=str(repo), check=True)

                wt.main(["create", str(repo), "feat1"])
                wt_path = repo.parent / f"{repo.name}-worktrees" / "feat1"
                self.assertTrue((wt_path / "node_modules").is_symlink())
                self.assertEqual((wt_path / "node_modules" / "marker.txt").read_text(encoding="utf-8"), "ok")
                wt.main(["clean", str(repo), "feat1"])
                self.assertFalse(wt_path.exists())

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
