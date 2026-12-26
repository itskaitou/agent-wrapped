#!/usr/bin/env python3
"""
Comprehensive unit & regression tests for Agent Wrapped v6 scanner (scripts/scan.py).
Stdlib unittest only — uses isolated temp directories and never touches real user logs.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import scan  # noqa: E402


def _run_git(repo: Path, *args: str, env_extra: dict[str, str] | None = None) -> str:
    env = os.environ.copy()
    env.setdefault("GIT_CONFIG_NOSYSTEM", "1")
    if env_extra:
        env.update(env_extra)
    return subprocess.check_output(
        ["git", "-C", str(repo), *args],
        text=True,
        stderr=subprocess.DEVNULL,
        env=env,
    )


class TestPromptCleaning(unittest.TestCase):
    def test_line_by_line_preamble_stripping(self) -> None:
        raw = (
            "[Surface: Mobile Chat\n"
            "actions stay on phone.]\n"
            "[HostApp (the app user is using) shows artifacts.\n"
            "line says user is in a client with no sidebar.]\n"
            "[HostApp Desk — Thread #42]\n"
            '[Live screen: Browser "(21) [ Final Fantasy IX ]"]\n'
            "[Watch: clip 12s]\n"
            "[Runner note: resumed from checkpoint]\n"
            "[Desk group chat -> @both (Alpha + Beta)]\n"
            "[Image #1]\n"
            "<system-reminder>\nInternal hook text here\n</system-reminder>\n"
            "<current_date>2026-12-12</current_date> <timezone>US/Pacific</timezone>\n"
            "Make the snowflake shimmer feel warmer and less linear.\n"
            "<SYSTEM_MESSAGE>\nDo not include this tail\n"
        )
        cleaned = scan.clean_prompt_text(raw)
        self.assertEqual(cleaned, "Make the snowflake shimmer feel warmer and less linear.")

    def test_automated_classifier_and_previous_message_rejected(self) -> None:
        raw = (
            "Agent's previous message (truncated):\n"
            "Yes, I updated CLAUDE.md.\n"
            "User's reply:\n"
            "ok sweet\n"
            'Classify the user\'s reply strictly as JSON: {"label": "CLEAN"}.'
        )
        self.assertEqual(scan.clean_prompt_text(raw), "")
        self.assertEqual(scan.clean_prompt_text("Reply ONLY: OK"), "")
        self.assertEqual(
            scan.clean_prompt_text(
                '<current_date>2026-12-07</current_date> <filesystem><permission_profile type="disabled"><file_system type="unrestricted" /></permission_profile></filesystem>'
            ),
            "",
        )

    def test_inline_preamble_prefix_stripped(self) -> None:
        raw = "[HostApp Desk — Design] Can we nudge the hero banner 4px up?"
        self.assertEqual(scan.clean_prompt_text(raw), "Can we nudge the hero banner 4px up?")

    def test_truncated_and_from_not_killed_in_english(self) -> None:
        p1 = "The table output is truncated after 800 rows, can you paginate it?"
        p2 = "Pull the theme tokens from: the shared palette file and apply them."
        self.assertEqual(scan.clean_prompt_text(p1), p1)
        self.assertEqual(scan.clean_prompt_text(p2), p2)

    def test_structural_agent_mail_and_pure_truncated_rejected(self) -> None:
        mail = "From: worker-a\nTo: coordinator\nSubject: Status\nDone."
        self.assertEqual(scan.clean_prompt_text(mail), "")
        self.assertEqual(scan.clean_prompt_text("--- begin agent mail ---\nhello"), "")
        self.assertEqual(scan.clean_prompt_text("[truncated]"), "")
        self.assertEqual(scan.clean_prompt_text('{"tool": "bash", "exit": 0}'), "")

    def test_long_prompt_not_truncated_at_600(self) -> None:
        c = scan.Collector(2026, machine="testbox")
        long_prompt = " ".join(f"word{i}" for i in range(250))
        self.assertGreater(len(long_prompt), 1000)
        ts = dt.datetime(2026, 12, 10, 14, 0, tzinfo=dt.timezone.utc)
        c.add_user_prompt("Claude Code", "claude:long1", long_prompt, ts, None)
        self.assertEqual(len(c.prompts), 1)
        self.assertGreater(len(c.prompts[0]["text"]), 1000)


class TestAntigravityScanner(unittest.TestCase):
    def test_quoted_paths_full_transcript_and_summaries_db(self) -> None:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="awunit") as td:
            root = Path(td) / ".gemini"
            conv_main = root / "antigravity-cli" / "brain" / "conv-main" / ".system_generated" / "logs"
            conv_sub = root / "antigravity-cli" / "brain" / "conv-sub" / ".system_generated" / "logs"
            conv_main.mkdir(parents=True)
            conv_sub.mkdir(parents=True)

            # Create a real workspace repo outside rejected prefixes by temporarily relaxing _TEMP_PATH_PREFIXES
            proj_dir = Path(td) / "Projects" / "stellar-app"
            (proj_dir / ".git").mkdir(parents=True)

            # Build conversation_summaries.db
            db_path = root / "antigravity-cli" / "conversation_summaries.db"
            conn = sqlite3.connect(db_path)
            conn.execute(
                "CREATE TABLE conversation_summaries ("
                "conversation_id TEXT, workspace_uris TEXT, nesting_depth INTEGER, parent_conversation_id TEXT)"
            )
            conn.execute(
                "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?)",
                ("conv-main", json.dumps([f"file://{proj_dir}"]), 0, ""),
            )
            conn.execute(
                "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?)",
                ("conv-sub", json.dumps([f"file://{proj_dir}"]), 1, "conv-main"),
            )
            conn.commit()
            conn.close()

            # Compact transcript.jsonl has truncated prompt; transcript_full.jsonl has full prompt!
            (conv_main / "transcript.jsonl").write_text(
                json.dumps({"type": "USER_INPUT", "created_at": "2026-12-12T10:00:00Z", "content": "[truncated]"})
                + "\n",
                encoding="utf-8",
            )
            full_lines = [
                {
                    "type": "USER_INPUT",
                    "created_at": "2026-12-12T10:00:00Z",
                    "content": "[HostApp Desk — Build]\nRefactor the Kotlin renderer and check MainActivity.",
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "created_at": "2026-12-12T10:02:00Z",
                    "model": "gemini-neon",
                    "input_tokens": 500,
                    "output_tokens": 200,
                    "response": "You're absolutely right! Good eye — updating the Kotlin file now.",
                    "tool_calls": [
                        {"name": "read_file", "args": {"Path": '"/repo/README.py"'}},
                        {"name": "edit_file", "args": {"Path": '"/repo/MainActivity.kt"'}},
                        {"name": "write_file", "args": {"Path": '"/repo/Shader.kt"'}},
                    ],
                },
            ]
            (conv_main / "transcript_full.jsonl").write_text(
                "\n".join(json.dumps(x) for x in full_lines) + "\n", encoding="utf-8"
            )

            # Subagent transcript
            sub_lines = [
                {"type": "USER_INPUT", "created_at": "2026-12-12T10:01:00Z", "content": "Subagent task"},
                {
                    "type": "PLANNER_RESPONSE",
                    "created_at": "2026-12-12T10:03:00Z",
                    "model": "gemini-flash",
                    "input_tokens": 300,
                    "output_tokens": 100,
                    "tool_calls": [],
                },
            ]
            (conv_sub / "transcript_full.jsonl").write_text(
                "\n".join(json.dumps(x) for x in sub_lines) + "\n", encoding="utf-8"
            )

            old_prefs = scan._TEMP_PATH_PREFIXES
            scan._TEMP_PATH_PREFIXES = ()
            scan._PROJ_INFO_CACHE.clear()
            try:
                c = scan.Collector(2026, machine="macpro")
                c.scan_gemini_and_antigravity(root)
                summary = c.summarize()
            finally:
                scan._TEMP_PATH_PREFIXES = old_prefs
                scan._PROJ_INFO_CACHE.clear()

            # transcript_full.jsonl won (1 human prompt, NOT 0 and NOT 2)
            self.assertEqual(summary["headline"]["prompts"], 1)
            self.assertEqual(summary["meta"]["human_sessions_count"], 1)
            self.assertEqual(summary["meta"]["autonomous_sessions_count"], 1)
            # Quoted Kotlin edit paths counted, passive read_file .py NOT counted in top_languages!
            langs = {x["name"]: x["count"] for x in summary["projects"]["top_languages"]}
            self.assertEqual(langs.get("Kotlin"), 2)
            self.assertNotIn("Python", langs)
            # Sycophancy detected ("you're absolutely right" + "good eye")
            self.assertEqual(summary["personality"]["sycophancy"]["absolutely_right"], 1)
            self.assertEqual(summary["personality"]["sycophancy"]["good_catch"], 1)
            # Project resolved from conversation_summaries.db workspace_uris
            self.assertEqual(summary["projects"]["top"][0]["name"], "stellar-app")
            # Session events recorded with files (including read_file for sprawl tracking)
            ev_files = c.sessions["agy:conv-main"]["files"]
            self.assertIn("/repo/MainActivity.kt", ev_files)
            self.assertIn("/repo/README.py", ev_files)


class TestClaudeAndCodexFixes(unittest.TestCase):
    def test_claude_parallel_tool_dedup_by_id_and_meta_filtering(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / ".claude"
            pdir = root / "projects" / "demo"
            sdir = pdir / "subagents"
            sdir.mkdir(parents=True)

            main_lines = [
                # isMeta should be skipped
                {
                    "type": "user",
                    "timestamp": "2026-12-10T12:00:00Z",
                    "isMeta": True,
                    "message": {"content": "Skill metadata injection"},
                },
                # isCompactSummary should be skipped
                {
                    "type": "user",
                    "timestamp": "2026-12-10T12:00:05Z",
                    "isCompactSummary": True,
                    "message": {"content": "Compacted conversation summary"},
                },
                # synthetic origin should be skipped
                {
                    "type": "user",
                    "timestamp": "2026-12-10T12:00:10Z",
                    "origin": {"kind": "task-notification", "producer": "session-task"},
                    "message": {"content": "Background job completed"},
                },
                # Real human prompt
                {
                    "type": "user",
                    "timestamp": "2026-12-10T12:01:00Z",
                    "message": {"content": "Run four bash checks in parallel please"},
                },
                # Streaming frame 1 with 2 distinct Bash tool_use ids
                {
                    "type": "assistant",
                    "timestamp": "2026-12-10T12:01:05Z",
                    "message": {
                        "id": "msg_1",
                        "model": "claude-opus-5-6",
                        "usage": {"input_tokens": 100, "output_tokens": 20},
                        "content": [
                            {"type": "tool_use", "id": "tu_1", "name": "Bash", "input": {"command": "ls"}},
                            {"type": "tool_use", "id": "tu_2", "name": "Bash", "input": {"command": "pwd"}},
                        ],
                    },
                },
                # Streaming frame 2 repeats tu_2 and adds tu_3, tu_4 (all named Bash!)
                {
                    "type": "assistant",
                    "timestamp": "2026-12-10T12:01:06Z",
                    "message": {
                        "id": "msg_1",
                        "model": "claude-opus-5-6",
                        "usage": {"input_tokens": 100, "output_tokens": 80},
                        "content": [
                            {"type": "tool_use", "id": "tu_2", "name": "Bash", "input": {"command": "pwd"}},
                            {"type": "tool_use", "id": "tu_3", "name": "Bash", "input": {"command": "date"}},
                            {"type": "tool_use", "id": "tu_4", "name": "Bash", "input": {"command": "uname"}},
                        ],
                    },
                },
            ]
            (pdir / "sess-1.jsonl").write_text(
                "\n".join(json.dumps(x) for x in main_lines) + "\n", encoding="utf-8"
            )

            # Subagent file inside subagents/
            (sdir / "agent-1.jsonl").write_text(
                json.dumps({
                    "type": "user",
                    "timestamp": "2026-12-10T12:02:00Z",
                    "message": {"content": "Subagent worker prompt"},
                })
                + "\n",
                encoding="utf-8",
            )

            c = scan.Collector(2026, machine="macpro")
            c.scan_claude(root)
            summary = c.summarize()

            self.assertEqual(summary["headline"]["prompts"], 1)
            self.assertEqual(summary["tools"]["total"], 4)
            self.assertEqual(summary["tools"]["top_raw"][0], {"name": "Bash", "count": 4})
            self.assertEqual(summary["meta"]["human_sessions_count"], 1)
            self.assertEqual(summary["meta"]["autonomous_sessions_count"], 1)

    def test_codex_turns_exec_category_output_text_patch_and_uuid_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / ".codex"
            sdir = root / "sessions" / "2026" / "12" / "10"
            sdir.mkdir(parents=True)
            uid = "11111111-2222-3333-4444-555555555555"
            rollout = sdir / f"rollout-2026-12-10T14-00-00-{uid}.jsonl"
            lines = [
                {"type": "session_meta", "timestamp": "2026-12-10T14:00:00Z", "payload": {"id": uid, "model": "gpt-5-codex"}},
                # Both event_msg:user_message AND response_item:message(role=user) for the same prompt
                {"type": "event_msg", "timestamp": "2026-12-10T14:00:01Z", "payload": {"type": "user_message", "message": "Patch parser.rs and run tests"}},
                {
                    "type": "response_item",
                    "timestamp": "2026-12-10T14:00:02Z",
                    "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Patch parser.rs and run tests"}]},
                },
                # Two tool calls: must NOT inflate assistant_turns!
                {"type": "response_item", "timestamp": "2026-12-10T14:00:05Z", "payload": {"type": "function_call", "name": "exec", "arguments": '{"cmd":"cargo test"}'}},
                {
                    "type": "response_item",
                    "timestamp": "2026-12-10T14:00:06Z",
                    "payload": {
                        "type": "custom_tool_call",
                        "name": "apply_patch",
                        "input": "*** Begin Patch\n*** Update File: src/parser.rs\n@@\n-a\n+b\n*** End Patch",
                    },
                },
                # Cumulative token counts (must take max, NOT sum!)
                {
                    "type": "event_msg",
                    "timestamp": "2026-12-10T14:00:07Z",
                    "payload": {
                        "type": "token_count",
                        "info": {"total_token_usage": {"input_tokens": 1000, "cached_input_tokens": 400, "output_tokens": 100}},
                    },
                },
                {
                    "type": "event_msg",
                    "timestamp": "2026-12-10T14:00:10Z",
                    "payload": {
                        "type": "token_count",
                        "info": {"total_token_usage": {"input_tokens": 1500, "cached_input_tokens": 500, "output_tokens": 250}},
                    },
                },
                # Single real assistant message with output_text
                {
                    "type": "response_item",
                    "timestamp": "2026-12-10T14:00:11Z",
                    "payload": {
                        "type": "message",
                        "role": "assistant",
                        "content": [{"type": "output_text", "text": "You're absolutely right — patched parser.rs and tests pass."}],
                    },
                },
            ]
            rollout.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")

            # history.jsonl repeats same session UUID -> must be deduped!
            (root / "history.jsonl").write_text(
                json.dumps({"session_id": uid, "ts": 1796911201, "text": "Patch parser.rs and run tests"}) + "\n",
                encoding="utf-8",
            )

            c = scan.Collector(2026, machine="macpro")
            c.scan_codex(root)
            summary = c.summarize()

            self.assertEqual(summary["headline"]["prompts"], 1)
            self.assertEqual(c.assistant_turns, 1)  # NOT inflated by 2 tool calls or 2 token_count frames!
            self.assertEqual(summary["headline"]["tokens_in"], 1000)  # 1500 - 500 cached
            self.assertEqual(summary["headline"]["tokens_cache"], 500)
            self.assertEqual(summary["headline"]["tokens_out"], 250)
            cats = {x["name"]: x["count"] for x in summary["tools"]["categories"]}
            self.assertEqual(cats.get("Shell & Commands"), 1)
            self.assertEqual(cats.get("Code Edits"), 1)
            langs = {x["name"]: x["count"] for x in summary["projects"]["top_languages"]}
            self.assertEqual(langs.get("Rust"), 1)
            self.assertEqual(summary["personality"]["sycophancy"]["absolutely_right"], 1)

    def test_extra_claude_dir_dedups_sessions_msg_ids_and_fast_skips_tool_results(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            primary = base / ".claude"
            p_proj = primary / "projects" / "-Users-dev-app"
            p_proj.mkdir(parents=True)
            # Direct mirror layout (no projects/ subdir, like synced claude-code-memory)
            mirror_direct = base / "sync-mirror" / "-Users-dev-app"
            mirror_direct.mkdir(parents=True)

            # Session A exists in BOTH primary (smaller) and mirror (larger with extra turn) -> pick mirror once!
            sess_a_small = [
                {
                    "type": "user",
                    "timestamp": "2026-12-10T10:00:00Z",
                    "cwd": "/Users/dev/app",
                    "message": {"content": "Check the calendar layout on mobile."},
                },
                {
                    "type": "assistant",
                    "timestamp": "2026-12-10T10:00:10Z",
                    "cwd": "/Users/dev/app",
                    "message": {
                        "id": "msg_a1",
                        "model": "claude-opus-5-6",
                        "usage": {"input_tokens": 100, "output_tokens": 50},
                        "content": [{"type": "text", "text": "Checking now."}],
                    },
                },
            ]
            sess_a_full = sess_a_small + [
                # Giant >8KB tool_result frame (should be fast-skipped, never counted as prompt!)
                {
                    "type": "user",
                    "timestamp": "2026-12-10T10:00:15Z",
                    "cwd": "/Users/dev/app",
                    "toolUseResult": {"blob": "X" * 12000},
                    "message": {"content": [{"type": "tool_result", "content": "Y" * 12000}]},
                },
                {
                    "type": "user",
                    "timestamp": "2026-12-10T10:01:00Z",
                    "cwd": "/Users/dev/app",
                    "message": {"content": "Great, tighten the spacing too."},
                },
            ]
            # Session B only in mirror (historical May 2026!)
            sess_b_may = [
                {
                    "type": "user",
                    "timestamp": "2026-05-30T21:15:00Z",
                    "cwd": "/Users/dev/app",
                    "message": {"content": "Start building the May prototype from scratch."},
                },
                {
                    "type": "assistant",
                    "timestamp": "2026-05-30T21:15:20Z",
                    "cwd": "/Users/dev/app",
                    "message": {
                        "id": "msg_b1",
                        "model": "claude-opus-5-5",
                        "usage": {"input_tokens": 200, "output_tokens": 80},
                        "content": [{"type": "text", "text": "Good catch! Let's build it."}],
                    },
                },
            ]
            # Session C renamed duplicate containing msg_b1 -> assistant turn msg_b1 must NOT double-count!
            sess_c_dup = [
                {
                    "type": "assistant",
                    "timestamp": "2026-05-30T21:15:20Z",
                    "cwd": "/Users/dev/app",
                    "message": {
                        "id": "msg_b1",
                        "model": "claude-opus-5-5",
                        "usage": {"input_tokens": 200, "output_tokens": 80},
                        "content": [{"type": "text", "text": "Good catch! Let's build it."}],
                    },
                },
            ]

            (p_proj / "sess-a.jsonl").write_text("\n".join(json.dumps(x) for x in sess_a_small), encoding="utf-8")
            (mirror_direct / "sess-a.jsonl").write_text("\n".join(json.dumps(x) for x in sess_a_full), encoding="utf-8")
            (mirror_direct / "sess-b.jsonl").write_text("\n".join(json.dumps(x) for x in sess_b_may), encoding="utf-8")
            (mirror_direct / "sess-c-renamed.jsonl").write_text("\n".join(json.dumps(x) for x in sess_c_dup), encoding="utf-8")

            c = scan.Collector(2026, machine="macpro")
            c.scan_claude(primary, extra_dirs=[base / "sync-mirror"])
            summary = c.summarize()

            # 2 prompts from fuller sess-a + 1 prompt from sess-b = 3 (zero double-count, giant tool_result skipped!)
            self.assertEqual(summary["headline"]["prompts"], 3)
            # 1 assistant turn from sess-a + 1 from sess-b (sess-c msg_b1 deduped!) = 2
            self.assertEqual(c.assistant_turns, 2)
            self.assertEqual(summary["headline"]["tokens_in"], 300)
            self.assertEqual(summary["headline"]["tokens_out"], 130)
            self.assertEqual(summary["coverage"]["agent_logs"]["min"], "2026-05-30")
            self.assertEqual(summary["coverage"]["agent_logs"]["max"], "2026-12-10")


class TestGitScannerAndGraveyard(unittest.TestCase):
    def test_git_author_filter_worktree_dedup_no_1200_cap_and_languages(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = base / "my-kotlin-app"
            wt = base / "my-kotlin-app-wt"
            repo.mkdir()
            _run_git(repo, "init", "-b", "main")
            _run_git(repo, "config", "user.name", "Alice Builder")
            _run_git(repo, "config", "user.email", "alice@example.com")

            # Commit 1: Alice writes Kotlin + lockfile (lockfile must be excluded from lines & langs)
            (repo / "App.kt").write_text("fun main() {\n  println(\"hi\")\n}\n", encoding="utf-8")
            (repo / "package-lock.json").write_text("{\n" + '"a": 1,\n' * 100 + '"b": 2\n}\n', encoding="utf-8")
            _run_git(
                repo, "add", ".",
            )
            _run_git(
                repo,
                "commit",
                "-m",
                "fix",
                env_extra={
                    "GIT_AUTHOR_DATE": "2026-10-15T12:00:00Z",
                    "GIT_COMMITTER_DATE": "2026-10-15T12:00:00Z",
                },
            )

            # Commit 2: Upstream stranger commits huge TypeScript file (MUST BE FILTERED OUT!)
            (repo / "vendor.ts").write_text("export const x = 1;\n" * 50, encoding="utf-8")
            _run_git(repo, "add", "vendor.ts")
            _run_git(
                repo,
                "commit",
                "-m",
                "upstream commit",
                env_extra={
                    "GIT_AUTHOR_NAME": "Upstream Dev",
                    "GIT_AUTHOR_EMAIL": "stranger@upstream.org",
                    "GIT_COMMITTER_NAME": "Upstream Dev",
                    "GIT_COMMITTER_EMAIL": "stranger@upstream.org",
                    "GIT_AUTHOR_DATE": "2026-09-01T12:00:00Z",
                    "GIT_COMMITTER_DATE": "2026-09-01T12:00:00Z",
                },
            )

            # Add linked worktree of same repo (must NOT duplicate repo or commits!)
            _run_git(repo, "worktree", "add", "-b", "feat-1", str(wt))

            c = scan.Collector(2026, machine="macpro", author_emails=["alice@example.com"])
            # Prevent picking up host's global git config by monkeypatching _detect_git_identities
            c._detect_git_identities = lambda repos: ({"alice@example.com"}, {"alice builder"}, [])  # type: ignore[method-assign]
            c.scan_git_repos([base], default_roots=[])
            summary = c.summarize()

            # Only Alice's 1 commit counted (stranger filtered out, worktree deduped!)
            self.assertEqual(summary["projects"]["git_commits_total"], 1)
            self.assertEqual(len(summary["projects"]["top_repos"]), 1)
            self.assertEqual(summary["projects"]["top_repos"][0]["name"], "my-kotlin-app")
            # Only 3 lines of App.kt counted (100-line package-lock.json excluded!)
            self.assertEqual(summary["projects"]["git_lines_added"], 3)
            langs = {x["name"]: x["count"] for x in summary["projects"]["top_languages"]}
            self.assertEqual(langs, {"Kotlin": 1})
            # Git coverage reflects ONLY Alice's Oct 15 commit (NOT stranger's Sep 1 commit!)
            self.assertEqual(summary["coverage"]["git"]["min"], "2026-10-15")
            self.assertEqual(summary["coverage"]["git"]["max"], "2026-10-15")

    def test_graveyard_rejects_tmp_swebench_and_resolves_git_root(self) -> None:
        scan._PROJ_INFO_CACHE.clear()
        self.assertIsNone(scan.normalize_project("/tmp/agent-turn-abc123"))
        self.assertIsNone(scan.normalize_project("/home/u/.local/share/swebench_django_1234"))
        self.assertIsNone(scan.normalize_project("/home/u/.cache/some-build"))

        with tempfile.TemporaryDirectory(dir="/tmp", prefix="awunit") as td:
            old_prefs = scan._TEMP_PATH_PREFIXES
            scan._TEMP_PATH_PREFIXES = ()
            scan._PROJ_INFO_CACHE.clear()
            try:
                cs = Path(td) / "SyncFolder"
                (cs / ".git").mkdir(parents=True)
                sub = cs / "projects" / "nested-notes"
                sub.mkdir(parents=True)
                # Subdirectory inside SyncFolder must resolve to SyncFolder, NOT "nested-notes"
                self.assertEqual(scan.normalize_project(str(sub)), "SyncFolder")
            finally:
                scan._TEMP_PATH_PREFIXES = old_prefs
                scan._PROJ_INFO_CACHE.clear()

    def test_nested_git_repo_discovery_depth_3_4_and_skip_dirs(self) -> None:
        def _init_commit(repo_path: Path, filename: str, iso_date: str) -> None:
            repo_path.mkdir(parents=True, exist_ok=True)
            _run_git(repo_path, "init", "-b", "main")
            _run_git(repo_path, "config", "user.name", "Alice Builder")
            _run_git(repo_path, "config", "user.email", "alice@example.com")
            (repo_path / filename).write_text("print('ok')\n", encoding="utf-8")
            _run_git(repo_path, "add", filename)
            _run_git(
                repo_path,
                "commit",
                "-m",
                f"add {filename}",
                env_extra={
                    "GIT_AUTHOR_DATE": iso_date,
                    "GIT_COMMITTER_DATE": iso_date,
                },
            )

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            sync_root = base / "SyncContainer"
            # Depth 0: top-level synced folder is ITSELF a git repo
            _init_commit(sync_root, "index.py", "2026-08-01T12:00:00Z")
            # Depth 3 nested inside parent .git sync container
            nested_d3 = sync_root / "archive" / "old-projects" / "nested-repo"
            _init_commit(nested_d3, "old.py", "2026-02-14T12:00:00Z")
            # Depth 4 nested inside parent .git sync container
            nested_d4 = sync_root / "projects" / "org" / "group" / "depth4-repo"
            _init_commit(nested_d4, "deep.py", "2026-01-20T12:00:00Z")
            # Depth 5 (beyond max_depth=4) -> MUST NOT be discovered
            nested_d5 = sync_root / "projects" / "org" / "group" / "too-deep" / "depth5-repo"
            _init_commit(nested_d5, "d5.py", "2026-01-05T12:00:00Z")
            # Inside node_modules -> MUST be skipped
            nm_repo = sync_root / "node_modules" / "fake-pkg"
            _init_commit(nm_repo, "nm.py", "2026-01-02T12:00:00Z")
            # Inside hidden dot-dir -> MUST be skipped
            hidden_repo = sync_root / ".hidden" / "secret-repo"
            _init_commit(hidden_repo, "hid.py", "2026-01-03T12:00:00Z")
            # Inside src/ of a parent .git repo -> MUST be pruned
            src_repo = sync_root / "src" / "inner-code"
            _init_commit(src_repo, "inner.py", "2026-01-04T12:00:00Z")

            found = scan._discover_git_repos([sync_root], max_depth=4)
            self.assertIn(sync_root.resolve(), found)
            self.assertIn(nested_d3.resolve(), found)
            self.assertIn(nested_d4.resolve(), found)
            self.assertNotIn(nested_d5.resolve(), found)
            self.assertNotIn(nm_repo.resolve(), found)
            self.assertNotIn(hidden_repo.resolve(), found)
            self.assertNotIn(src_repo.resolve(), found)

            c = scan.Collector(2026, machine="macpro", author_emails=["alice@example.com"])
            c._detect_git_identities = lambda repos: ({"alice@example.com"}, {"alice builder"}, [])  # type: ignore[method-assign]
            c.scan_git_repos([sync_root], default_roots=[])
            summary = c.summarize()

            repo_names = {r["name"] for r in summary["projects"]["top_repos"]}
            self.assertEqual(repo_names, {"SyncContainer", "nested-repo", "depth4-repo"})
            self.assertEqual(summary["projects"]["git_commits_total"], 3)
            self.assertEqual(summary["coverage"]["git"]["min"], "2026-01-20")
            self.assertEqual(summary["coverage"]["git"]["max"], "2026-08-01")


class TestIntervalUnionAndHandsOnSeparation(unittest.TestCase):
    def test_overlapping_sessions_never_exceed_24h_per_day_and_separate_auto(self) -> None:
        c = scan.Collector(2026, machine="macpro")
        base = dt.datetime(2026, 12, 11, 10, 0, tzinfo=dt.timezone.utc)
        # 5 parallel human sessions running concurrently for the exact same 2-hour window (10:00..12:00)
        for i in range(5):
            for m in range(0, 121, 10):
                ts = base + dt.timedelta(minutes=m)
                c.add_user_prompt("Claude Code", f"claude:h{i}", f"Check step {m} in window {i}", ts)

        # 3 autonomous sessions (zero human prompts!) running 13:00..16:00 (3 hours wall clock)
        auto_base = dt.datetime(2026, 12, 11, 13, 0, tzinfo=dt.timezone.utc)
        for i in range(3):
            for m in range(0, 181, 10):
                ts = auto_base + dt.timedelta(minutes=m)
                c.add_assistant_turn("Claude Code", f"claude:auto{i}", "claude-opus-5-6", ts, 500, 100)

        summary = c.summarize()
        # 5 overlapping 2-hour human sessions MUST union to 2.0h (NOT 10.0h!)
        self.assertAlmostEqual(summary["headline"]["hands_on_hours"], 2.0, delta=0.1)
        self.assertEqual(summary["headline"]["active_hours"], summary["headline"]["hands_on_hours"])
        # 3 overlapping 3-hour autonomous sessions MUST union to 3.0h (NOT 9.0h!)
        self.assertAlmostEqual(summary["headline"]["agent_hours"], 3.0, delta=0.1)
        # Combined wall clock = 5.0h (<= 24h!)
        self.assertAlmostEqual(summary["headline"]["total_wall_hours"], 5.0, delta=0.1)
        self.assertLessEqual(summary["headline"]["total_wall_hours"], 24.0)
        self.assertEqual(summary["meta"]["human_sessions_count"], 5)
        self.assertEqual(summary["meta"]["autonomous_sessions_count"], 3)

    def test_unattended_assistant_loop_does_not_inflate_hands_on_hours(self) -> None:
        c = scan.Collector(2026, machine="macpro")
        base = dt.datetime(2026, 12, 11, 10, 0, tzinfo=dt.timezone.utc)
        # 1 human prompt at 10:00 AM
        c.add_user_prompt("Claude Code", "claude:unattended", "Run the full benchmark suite and fix failures", base)
        # Followed by 2 full hours of unattended assistant turns every 5 minutes (10:05..12:00)
        for m in range(5, 121, 5):
            ts = base + dt.timedelta(minutes=m)
            c.add_assistant_turn("Claude Code", "claude:unattended", "claude-opus-5-6", ts, 400, 120)

        summary = c.summarize()
        # Hands-on hours must be ~0.1-0.2h (NOT 2.0h!)
        self.assertGreaterEqual(summary["headline"]["hands_on_hours"], 0.05)
        self.assertLessEqual(summary["headline"]["hands_on_hours"], 0.2)
        self.assertEqual(summary["headline"]["active_hours"], summary["headline"]["hands_on_hours"])
        # Total wall-clock still captures the full 2.0h run
        self.assertAlmostEqual(summary["headline"]["total_wall_hours"], 2.0, delta=0.1)
        # Unattended assistant stretch (~1.9h) is accounted for in agent_hours
        self.assertAlmostEqual(summary["headline"]["agent_hours"], 1.9, delta=0.15)
        self.assertLessEqual(summary["headline"]["hands_on_hours"], summary["headline"]["total_wall_hours"])


class TestAllAdditionalHarnesses(unittest.TestCase):
    def test_gemini_cli_jsonl(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / ".gemini"
            tdir = root / "tmp" / "proj1"
            tdir.mkdir(parents=True)
            lines = [
                {"type": "user", "timestamp": "2026-12-08T09:00:00Z", "content": "Add a Go endpoint"},
                {
                    "type": "gemini",
                    "timestamp": "2026-12-08T09:01:00Z",
                    "model": "gemini-2.5-pro",
                    "content": "Fair point! Writing server.go now.",
                    "tokens": {"input": 400, "cached": 100, "output": 80},
                    "toolCalls": [{"name": "write_file", "args": {"file_path": "/app/server.go"}}],
                },
            ]
            (tdir / "session-abc.jsonl").write_text(
                "\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8"
            )
            c = scan.Collector(2026, machine="macpro")
            c.scan_gemini_and_antigravity(root)
            s = c.summarize()
            self.assertEqual(s["headline"]["prompts"], 1)
            self.assertEqual(s["projects"]["top_languages"][0]["name"], "Go")
            self.assertEqual(s["personality"]["sycophancy"]["good_catch"], 1)

    def test_t3code_sqlite_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "statev2.sqlite"
            conn = sqlite3.connect(db)
            conn.execute("CREATE TABLE projection_projects (project_id TEXT, workspace_root TEXT)")
            conn.execute(
                "CREATE TABLE orchestration_v2_projection_threads ("
                "thread_id TEXT, project_id TEXT, default_provider TEXT, payload_json TEXT)"
            )
            conn.execute(
                "CREATE TABLE orchestration_v2_projection_messages ("
                "message_id TEXT, thread_id TEXT, role TEXT, created_at TEXT, payload_json TEXT, search_text TEXT)"
            )
            conn.execute("INSERT INTO projection_projects VALUES ('p1', '/tmp/ignored')")
            conn.execute(
                "INSERT INTO orchestration_v2_projection_threads VALUES ('t1', 'p1', 'claude', '{}')"
            )
            # Duplicate of already-scanned Claude prompt (within 5 seconds)
            conn.execute(
                "INSERT INTO orchestration_v2_projection_messages VALUES (?, ?, ?, ?, ?, ?)",
                (
                    "m1",
                    "t1",
                    "user",
                    "2026-12-10T15:00:05Z",
                    json.dumps({"text": "Fix the login button color", "createdBy": "user"}),
                    None,
                ),
            )
            # Unique prompt missing from raw logs -> MUST be recovered!
            conn.execute(
                "INSERT INTO orchestration_v2_projection_messages VALUES (?, ?, ?, ?, ?, ?)",
                (
                    "m2",
                    "t1",
                    "user",
                    "2026-12-10T16:00:00Z",
                    json.dumps({"text": "Now add keyboard shortcuts to the modal", "createdBy": "user"}),
                    None,
                ),
            )
            # Agent-created message -> MUST be skipped!
            conn.execute(
                "INSERT INTO orchestration_v2_projection_messages VALUES (?, ?, ?, ?, ?, ?)",
                (
                    "m3",
                    "t1",
                    "user",
                    "2026-12-10T16:05:00Z",
                    json.dumps({"text": "Auto relay from agent", "createdBy": "agent"}),
                    None,
                ),
            )
            conn.commit()
            conn.close()

            c = scan.Collector(2026, machine="macpro")
            # Pre-seed Claude prompt
            c.add_user_prompt(
                "Claude Code",
                "claude:s1",
                "Fix the login button color",
                dt.datetime(2026, 12, 10, 15, 0, 2, tzinfo=dt.timezone.utc),
            )
            c.scan_t3code([db])
            s = c.summarize()
            self.assertEqual(s["headline"]["prompts"], 2)  # 1 Claude + 1 recovered T3, 0 dupes, 0 agent!

    def test_t3code_stock_upstream_discovery_paths(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            custom = Path(td) / "custom-t3"
            # 1. Stock ~/.t3/userdata/{statev2,state}.sqlite + skip server-owner.sqlite & WAL
            (home / ".t3" / "userdata").mkdir(parents=True)
            p_v2 = home / ".t3" / "userdata" / "statev2.sqlite"
            p_v1 = home / ".t3" / "userdata" / "state.sqlite"
            p_v2.write_bytes(b"v2")
            p_v1.write_bytes(b"v1")
            (home / ".t3" / "userdata" / "server-owner.sqlite").write_bytes(b"owner")
            (home / ".t3" / "userdata" / "statev2.sqlite-wal").write_bytes(b"wal")
            # 2. Stock macOS Electron path: ~/Library/Application Support/T3 Code (Beta)/userdata/statev2.sqlite
            mac_db = home / "Library" / "Application Support" / "T3 Code (Beta)" / "userdata" / "statev2.sqlite"
            mac_db.parent.mkdir(parents=True)
            mac_db.write_bytes(b"mac")
            # 3. Stock Linux XDG config path: ~/.config/t3code-v2/statev2.sqlite
            lin_db = home / ".config" / "t3code-v2" / "statev2.sqlite"
            lin_db.parent.mkdir(parents=True)
            lin_db.write_bytes(b"lin")
            # 4. $T3CODE_HOME override
            env_db = custom / "userdata" / "statev2.sqlite"
            env_db.parent.mkdir(parents=True)
            env_db.write_bytes(b"env")

            old_env = os.environ.get("T3CODE_HOME")
            try:
                os.environ["T3CODE_HOME"] = str(custom)
                found = scan._discover_default_t3_dbs(home)
            finally:
                if old_env is None:
                    os.environ.pop("T3CODE_HOME", None)
                else:
                    os.environ["T3CODE_HOME"] = old_env

            names = {p.resolve() for p in found}
            self.assertIn(p_v2.resolve(), names)
            self.assertIn(p_v1.resolve(), names)
            self.assertIn(mac_db.resolve(), names)
            self.assertIn(lin_db.resolve(), names)
            self.assertIn(env_db.resolve(), names)
            self.assertFalse(any(p.name == "server-owner.sqlite" for p in found))
            self.assertFalse(any(p.name.endswith("-wal") for p in found))

    def test_opencode_storage_part_cursor_cline_and_aider(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)

            # 1. OpenCode storage/message + storage/part
            oc = base / "opencode"
            (oc / "storage" / "message" / "s1").mkdir(parents=True)
            (oc / "storage" / "part" / "m_u1").mkdir(parents=True)
            (oc / "storage" / "part" / "m_a1").mkdir(parents=True)
            (oc / "storage" / "message" / "s1" / "m_u1.json").write_text(
                json.dumps({"id": "m_u1", "sessionID": "s1", "role": "user", "time": {"created": "2026-12-05T10:00:00Z"}}),
                encoding="utf-8",
            )
            (oc / "storage" / "part" / "m_u1" / "01.json").write_text(
                json.dumps({"type": "text", "text": "Build a Svelte counter component"}),
                encoding="utf-8",
            )
            (oc / "storage" / "message" / "s1" / "m_a1.json").write_text(
                json.dumps({
                    "id": "m_a1",
                    "sessionID": "s1",
                    "role": "assistant",
                    "modelID": "claude-sonnet-4",
                    "time": {"created": "2026-12-05T10:01:00Z"},
                    "tokens": {"input": 200, "output": 50},
                }),
                encoding="utf-8",
            )
            (oc / "storage" / "part" / "m_a1" / "01.json").write_text(
                json.dumps({"type": "text", "text": "You're absolutely right! Writing Counter.svelte."}),
                encoding="utf-8",
            )
            (oc / "storage" / "part" / "m_a1" / "02.json").write_text(
                json.dumps({"type": "tool", "tool": "write_file", "state": {"input": {"filePath": "/web/Counter.svelte"}}}),
                encoding="utf-8",
            )

            # 2. Cursor state.vscdb
            cdb = base / "state.vscdb"
            conn = sqlite3.connect(cdb)
            conn.execute("CREATE TABLE cursorDiskKV (key TEXT PRIMARY KEY, value TEXT)")
            conn.execute(
                "INSERT INTO cursorDiskKV VALUES (?, ?)",
                ("composerData:c1", json.dumps({"composerId": "c1", "createdAt": "2026-12-06T11:00:00Z", "modelConfig": {"modelName": "claude-sonnet"}})),
            )
            conn.execute(
                "INSERT INTO cursorDiskKV VALUES (?, ?)",
                ("bubbleId:c1:b1", json.dumps({"type": 1, "text": "Why is my Swift grid clipping?", "createdAt": "2026-12-06T11:00:10Z"})),
            )
            conn.execute(
                "INSERT INTO cursorDiskKV VALUES (?, ?)",
                (
                    "bubbleId:c1:b2",
                    json.dumps({
                        "type": 2,
                        "text": "Good catch, let me edit GridView.swift.",
                        "createdAt": "2026-12-06T11:00:30Z",
                        "toolFormerData": {"name": "edit_file", "rawArgs": json.dumps({"target_file": "GridView.swift"})},
                    }),
                ),
            )
            conn.commit()
            conn.close()

            # 3. Cline task JSON
            cline_tasks = base / "cline" / "tasks"
            t1 = cline_tasks / "1796644800000"  # Dec 2026 ms epoch
            t1.mkdir(parents=True)
            (t1 / "api_conversation_history.json").write_text(
                json.dumps([
                    {"role": "user", "content": [{"type": "text", "text": "<task>Fix the SQL migration script</task>"}]},
                    {
                        "role": "assistant",
                        "content": [
                            {"type": "text", "text": "Sorry about that, updating schema.sql."},
                            {"type": "tool_use", "name": "write_to_file", "input": {"path": "db/schema.sql"}},
                        ],
                    },
                ]),
                encoding="utf-8",
            )

            # 4. Aider markdown history
            aider_md = base / ".aider.chat.history.md"
            aider_md.write_text(
                "# aider chat started at 2026-12-07 20:15:00\n\n"
                "#### Refactor the Lua plugin loader\n\n"
                "Great catch — editing init.lua now.\n\n"
                "plugin/init.lua\n"
                "```lua\n<<<<<<< SEARCH\nold()\n=======\nnew()\n>>>>>>> REPLACE\n```\n",
                encoding="utf-8",
            )

            c = scan.Collector(2026, machine="macpro")
            c.scan_opencode([oc])
            c.scan_cursor([cdb])
            c.scan_cline_and_roo([("Cline", cline_tasks)])
            c.scan_aider([aider_md])
            s = c.summarize()

            self.assertEqual(s["headline"]["prompts"], 4)
            self.assertEqual(set(s["meta"]["harnesses_detected"]), {"OpenCode", "Cursor", "Cline", "Aider"})
            langs = {x["name"] for x in s["projects"]["top_languages"]}
            self.assertTrue({"Svelte", "Swift", "SQL", "Lua"}.issubset(langs))
            self.assertGreaterEqual(s["personality"]["sycophancy"]["absolutely_right"], 1)
            self.assertGreaterEqual(s["personality"]["sycophancy"]["good_catch"], 2)
            self.assertGreaterEqual(s["personality"]["sycophancy"]["apologies"], 1)


class TestMultiMachineMerge(unittest.TestCase):
    def test_merge_unions_intervals_dedups_git_shas_and_merges_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            # Machine A: active Dec 10 10:00..12:00 + 2 git commits (sha_shared, sha_a)
            ca = scan.Collector(2026, machine="mac-pro")
            t0 = dt.datetime(2026, 12, 10, 10, 0, tzinfo=dt.timezone.utc)
            for m in range(0, 121, 10):
                ca.add_user_prompt("Claude Code", "claude:a1", f"Prompt {m} on A", t0 + dt.timedelta(minutes=m))
            ca.git_repo_names["root1"] = "mega-app"
            ca.git_commit_records["aaaaaaaaaaaa"] = ["2026-10-20", 1, "root1", "fix", 100, 20]
            ca.git_commit_records["bbbbbbbbbbbb"] = ["2026-11-05", 0, "root1", "", 50, 10]
            ca.git_repo_languages["root1"]["Kotlin"] = 4

            # Machine B: overlapping active Dec 10 11:00..13:00 (only +1h wall-clock!) + sha_shared + sha_b
            cb = scan.Collector(2026, machine="macbook-air")
            t1 = dt.datetime(2026, 12, 10, 11, 0, tzinfo=dt.timezone.utc)
            for m in range(0, 121, 10):
                cb.add_user_prompt("Antigravity", "agy:b1", f"Prompt {m} on B", t1 + dt.timedelta(minutes=m))
            cb.add_user_prompt("Antigravity", "agy:b2", "Earlier prompt on MBA", dt.datetime(2026, 11, 15, 9, 0, tzinfo=dt.timezone.utc))
            cb.git_repo_names["root1"] = "mega-app"
            cb.git_commit_records["aaaaaaaaaaaa"] = ["2026-10-20", 1, "root1", "fix", 100, 20]  # duplicate SHA!
            cb.git_commit_records["cccccccccccc"] = ["2026-12-22", 1, "root1", "wip", 80, 5]
            cb.git_repo_languages["root1"]["Kotlin"] = 4

            fa = base / "a.json"
            fb = base / "b.json"
            fa.write_text(json.dumps(ca.summarize()), encoding="utf-8")
            fb.write_text(json.dumps(cb.summarize()), encoding="utf-8")

            merged = scan.merge_wrapped_files([fa, fb])

            # Overlapping 10..12 + 11..13 + single 2m event on Nov 15 -> ~3.0h (NOT 4.0h!)
            self.assertAlmostEqual(merged["headline"]["hands_on_hours"], 3.0, delta=0.1)
            # Duplicate git SHA counted ONCE -> 3 total commits (NOT 4!), lines = 100+50+80 = 230
            self.assertEqual(merged["projects"]["git_commits_total"], 3)
            self.assertEqual(merged["projects"]["git_commits_ai"], 2)
            self.assertEqual(merged["projects"]["git_lines_added"], 230)
            self.assertEqual(merged["projects"]["git_lines_deleted"], 35)
            # Coverage spans unioned across both machines
            self.assertEqual(merged["coverage"]["agent_logs"]["min"], "2026-11-15")
            self.assertEqual(merged["coverage"]["agent_logs"]["max"], "2026-12-10")
            self.assertEqual(merged["coverage"]["git"]["min"], "2026-10-20")
            self.assertEqual(merged["coverage"]["git"]["max"], "2026-12-22")
            self.assertEqual(merged["coverage"]["machines"], ["mac-pro", "macbook-air"])
            self.assertIn("2 machines", merged["coverage"]["label"])

    def test_worktree_normalize_project_busiest_day_and_cli_modes(self) -> None:
        # 1. Linked git worktree resolves to main repo name
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="awunit") as td:
            base = Path(td)
            repo = base / "core-launcher"
            wt = base / "core-launcher-wt2"
            repo.mkdir()
            _run_git(repo, "init", "-b", "main")
            _run_git(repo, "config", "user.name", "Test")
            _run_git(repo, "config", "user.email", "t@example.com")
            (repo / "a.txt").write_text("hi\n", encoding="utf-8")
            _run_git(repo, "add", ".")
            _run_git(repo, "commit", "-m", "init")
            _run_git(repo, "worktree", "add", "-b", "b2", str(wt))

            old_prefs = scan._TEMP_PATH_PREFIXES
            scan._TEMP_PATH_PREFIXES = ()
            scan._PROJ_INFO_CACHE.clear()
            try:
                self.assertEqual(scan.normalize_project(str(wt)), "core-launcher")
            finally:
                scan._TEMP_PATH_PREFIXES = old_prefs
                scan._PROJ_INFO_CACHE.clear()

        # 2. Autonomous surge on Dec 16 must NOT hijack busiest_day from Dec 11 human typing day
        c = scan.Collector(2026, machine="macpro")
        for i in range(10):
            c.add_user_prompt(
                "Claude Code",
                "claude:human1",
                f"Real human prompt number {i}",
                dt.datetime(2026, 12, 11, 15, i, tzinfo=dt.timezone.utc),
            )
        for i in range(50):
            c.add_assistant_turn(
                "Claude Code",
                "claude:auto1",
                "claude-opus-5-6",
                dt.datetime(2026, 12, 16, 3, i % 60, tzinfo=dt.timezone.utc),
                1000,
                500,
            )
        s = c.summarize()
        self.assertEqual(s["headline"]["busiest_day"], "2026-12-11")
        self.assertEqual(s["headline"]["busiest_day_prompts"], 10)

        # 3. Demo mode CLI includes coverage, heatmap_meta, hands_on_hours, agent_hours
        out = subprocess.check_output(
            [sys.executable, str(SCRIPTS_DIR / "scan.py"), "--demo", "--year", "2026"],
            text=True,
        )
        demo = json.loads(out)
        self.assertTrue(demo["coverage"]["is_full_year"])
        self.assertEqual(demo["coverage"]["label"], "Full year 2026")
        self.assertIn("logged_min", demo["heatmap_meta"])
        self.assertIn("hands_on_hours", demo["headline"])
        self.assertIn("agent_hours", demo["headline"])
        self.assertIn("total_wall_hours", demo["headline"])
        self.assertIn("machines", demo["meta"])

        # 4. Demo mode emits valid v7 Top-3 anecdotes (winner + 2 runner_ups per tea category)
        anec = demo["anecdotes"]
        for key in ("dumbest_ask", "rabbit_hole", "unhinged_quote"):
            self.assertIn("winner", anec[key])
            self.assertIn("runner_ups", anec[key])
            self.assertEqual(len(anec[key]["runner_ups"]), 2)
        self.assertGreater(len(anec["dumbest_ask"]["winner"]["body"]), 140)
        self.assertGreater(len(anec["rabbit_hole"]["winner"]["body"]), 140)
        self.assertIn("quote", anec["unhinged_quote"]["winner"])
        self.assertEqual(len(anec["hidden_superpower"]["traits"]), 3)

        # 4b. Demo mode emits 3 distinct mirror_insights alongside backwards-compat hidden_superpower
        mi = anec.get("mirror_insights")
        self.assertIsInstance(mi, list)
        self.assertEqual(len(mi), 3)
        self.assertEqual(len({item["title"] for item in mi}), 3)
        self.assertEqual(len({item["body"] for item in mi}), 3)
        self.assertEqual(len({item["source_id"] for item in mi}), 3)
        for item in mi:
            self.assertLessEqual(len(item["kicker"]), 36)
            self.assertLessEqual(len(item["title"]), 68)
            self.assertGreater(len(item["body"]), 140)
            self.assertLessEqual(len(item["body"]), 340)
            self.assertEqual(len(item["traits"]), 3)
        self.assertEqual(mi[0]["title"], anec["hidden_superpower"]["title"])
        self.assertEqual(mi[0]["body"], anec["hidden_superpower"]["body"])

        # 5. CLI --merge-candidates accepts --seed cleanly and emits reproducible seed field
        with tempfile.TemporaryDirectory() as td:
            c1 = Path(td) / "c1.json"
            out_c = Path(td) / "merged_c.json"
            c1.write_text(
                json.dumps({
                    "version": 7,
                    "year": 2026,
                    "machines": ["box1"],
                    "arcs": [],
                    "quotes": [],
                    "asks": [],
                    "mirror": {"themes": [], "monthly_chapters": []},
                    "_timelines": {},
                }),
                encoding="utf-8",
            )
            subprocess.check_call(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "scan.py"),
                    "--merge-candidates",
                    str(c1),
                    "--seed",
                    "2026",
                    "--out",
                    str(out_c),
                ]
            )
            merged_c = json.loads(out_c.read_text(encoding="utf-8"))
            self.assertEqual(merged_c["seed"], 2026)


class TestClockPersonaAndSecondPeak(unittest.TestCase):
    def _synth_clock(self, hourly: list[int]) -> dict:
        state = {
            "year": 2026,
            "machines": ["box"],
            "hourly": hourly,
            "weekday": [10, 10, 10, 10, 10, 10, 10],
            "human_prompts_count": sum(hourly),
        }
        return scan.synthesize_summary(state)["clock"]

    def test_daytime_peak_with_late_second_wind_is_double_shift_architect(self) -> None:
        # 11 AM peak (187), 3 AM second wind (175), total 680 -> 25.7% late
        hourly = [0] * 24
        hourly[3] = 175
        hourly[11] = 187
        hourly[14] = 120
        hourly[15] = 110
        hourly[16] = 88
        ck = self._synth_clock(hourly)
        self.assertEqual(ck["peak_hour"], 11)
        self.assertEqual(ck["peak_hour_label"], "11 AM")
        self.assertEqual(ck["peak_hour_prompts"], 187)
        self.assertEqual(ck["second_peak_hour"], 3)
        self.assertEqual(ck["second_peak_hour_label"], "3 AM")
        self.assertEqual(ck["second_peak_prompts"], 175)
        self.assertAlmostEqual(ck["late_pct"], 25.7, places=1)
        self.assertEqual(ck["title"], "Double-Shift Architect")
        self.assertNotEqual(ck["title"], "Midnight Architect")
        self.assertIn("11 AM", ck["subtitle"])
        self.assertIn("3 AM", ck["subtitle"])
        self.assertIn("second wind", ck["subtitle"])

    def test_true_late_peak_and_daylight_personas(self) -> None:
        # 1 AM peak with 40% late -> Certified 2 AM Gremlin
        h_grem = [0] * 24
        h_grem[1] = 80
        h_grem[14] = 60
        h_grem[15] = 60
        ck_g = self._synth_clock(h_grem)
        self.assertEqual(ck_g["title"], "Certified 2 AM Gremlin")
        self.assertIn("1 AM", ck_g["subtitle"])
        self.assertEqual(ck_g["second_peak_hour"], 14)

        # 11 PM peak with 22% late -> Midnight Architect
        h_mid = [0] * 24
        h_mid[23] = 22
        h_mid[14] = 20
        h_mid[15] = 20
        h_mid[16] = 20
        h_mid[17] = 18
        ck_m = self._synth_clock(h_mid)
        self.assertEqual(ck_m["title"], "Midnight Architect")
        self.assertIn("11 PM", ck_m["subtitle"])

        # 7 AM peak with >= 30% early and low late -> Dawn Shipper
        h_dawn = [0] * 24
        h_dawn[7] = 45
        h_dawn[8] = 20
        h_dawn[14] = 35
        ck_d = self._synth_clock(h_dawn)
        self.assertEqual(ck_d["title"], "Dawn Shipper")
        self.assertIn("7 AM", ck_d["subtitle"])

        # 2 PM peak with low late & low early -> Daylight Builder
        h_day = [0] * 24
        h_day[14] = 60
        h_day[15] = 40
        ck_b = self._synth_clock(h_day)
        self.assertEqual(ck_b["title"], "Daylight Builder")
        self.assertIn("2 PM", ck_b["subtitle"])

    def test_demo_data_has_clock_second_peak_and_sharp_momo_dna(self) -> None:
        demo = scan.build_demo_data(2026)
        ck = demo["clock"]
        self.assertIn("peak_hour_prompts", ck)
        self.assertIn("second_peak_hour", ck)
        self.assertIn("second_peak_hour_label", ck)
        self.assertIn("second_peak_prompts", ck)
        self.assertGreater(ck["peak_hour_prompts"], 0)
        self.assertGreater(ck["second_peak_prompts"], 0)

        pe = demo["personality"]
        phrases = [p["phrase"] for p in pe["catchphrases"]]
        self.assertEqual(
            phrases,
            ["look at my screen", "make it feel", "in parallel", "strip it down", "ship it"],
        )
        dna = pe["dna"]
        self.assertGreater(dna["directive_pct"], 50)
        self.assertEqual(len(dna["traits"]), 3)


class TestMomoPromptingDnaAndFillerKiller(unittest.TestCase):
    def test_filler_phrases_never_appear_and_builder_directives_plus_dna_work(self) -> None:
        c = scan.Collector(2026, machine="macpro")
        t0 = dt.datetime(2026, 12, 10, 14, 0, tzinfo=dt.timezone.utc)
        prompts = [
            "Yeah let's look at my screen and make it feel crisper on mobile.",
            "Okay so can you look at my screen and fix the layout contrast?",
            "Hey can you run these subagents in parallel and polish the typography?",
            "Um actually I think we should make it feel smoother and tighter.",
            "Yeah let's spin up Opus and Gemini in parallel to verify the layout.",
            "Okay so look at my screen, make sure the contrast feels right.",
            "Hey can you check why the animation looks like it stutters?",
            "Yeah let's do this in parallel and ship it!",
            "Make sure we ship it after we polish the visual spacing.",
            " ".join(["architecture"] * 85) + " please verify layout in parallel.",
        ]
        for i, txt in enumerate(prompts):
            c.add_user_prompt("Claude Code", "claude:momo1", txt, t0 + dt.timedelta(minutes=i * 3))

        s = c.summarize()
        pe = s["personality"]
        caught = [p["phrase"] for p in pe["catchphrases"]]

        # Filler must NEVER leak into catchphrases
        forbidden_filler = {
            "yeah let's", "yeah lets", "okay so", "can you", "hey can",
            "um actually", "i think", "let's do", "make sure", "looks like",
        }
        for ph in caught:
            self.assertNotIn(ph, forbidden_filler, f"Filler phrase leaked into catchphrases: {ph!r}")

        # Real builder directives MUST appear
        self.assertIn("look at my screen", caught)
        self.assertIn("in parallel", caught)
        self.assertIn("make it feel", caught)

        # DNA metrics accuracy (10 prompts: 3 questions ending with '?', 7 directives)
        dna = pe["dna"]
        self.assertAlmostEqual(dna["directive_pct"], 70.0, places=1)
        self.assertAlmostEqual(dna["question_pct"], 30.0, places=1)
        self.assertGreaterEqual(dna["visual_pct"], 50.0)
        self.assertGreaterEqual(dna["parallel_pct"], 30.0)
        self.assertAlmostEqual(dna["long_spec_pct"], 10.0, places=1)
        self.assertGreater(dna["short_burst_pct"], 0.0)
        self.assertEqual(len(dna["traits"]), 3)
        for chip in dna["traits"]:
            self.assertIn("label", chip)
            self.assertIn("value", chip)
            self.assertTrue(chip["value"].endswith("%"))

    def test_dna_and_catchphrases_merge_accurately_across_machines(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            t0 = dt.datetime(2026, 12, 10, 14, 0, tzinfo=dt.timezone.utc)

            # Machine A: 2 directives with "look at my screen" (1 visual+polish, 1 short burst)
            ca = scan.Collector(2026, machine="box-a")
            ca.add_user_prompt("Claude Code", "claude:a1", "Yeah let's look at my screen and polish it", t0)
            ca.add_user_prompt("Claude Code", "claude:a1", "Okay so run workers in parallel now", t0 + dt.timedelta(minutes=5))

            # Machine B: 2 prompts (1 question, 1 directive) repeating those directives
            cb = scan.Collector(2026, machine="box-b")
            cb.add_user_prompt("Codex CLI", "codex:b1", "Can you look at my screen right now?", t0 + dt.timedelta(minutes=10))
            cb.add_user_prompt("Codex CLI", "codex:b1", "Hey can we run tests in parallel?", t0 + dt.timedelta(minutes=15))

            fa = base / "a.json"
            fb = base / "b.json"
            fa.write_text(json.dumps(ca.summarize()), encoding="utf-8")
            fb.write_text(json.dumps(cb.summarize()), encoding="utf-8")

            merged = scan.merge_wrapped_files([fa, fb])
            pe = merged["personality"]
            caught_map = {p["phrase"]: p["count"] for p in pe["catchphrases"]}
            self.assertEqual(caught_map.get("look at my screen"), 2)
            self.assertEqual(caught_map.get("in parallel"), 2)
            for bad in ("yeah let's", "okay so", "can you", "hey can"):
                self.assertNotIn(bad, caught_map)

            # 4 total prompts across A+B: 2 directives, 2 questions -> 50.0% / 50.0%; all 4 <= 12 words -> 100.0%
            dna = pe["dna"]
            self.assertAlmostEqual(dna["directive_pct"], 50.0, places=1)
            self.assertAlmostEqual(dna["question_pct"], 50.0, places=1)
            self.assertAlmostEqual(dna["short_burst_pct"], 100.0, places=1)
            self.assertAlmostEqual(dna["visual_pct"], 50.0, places=1)
            self.assertAlmostEqual(dna["parallel_pct"], 50.0, places=1)
            self.assertEqual(len(dna["traits"]), 3)


class TestBookComparisonRotation(unittest.TestCase):
    def test_pool_diversity_and_accurate_math(self) -> None:
        mega = [b for b in scan.BOOK_COMPARISONS if b["tier"] == "mega"]
        classic = [b for b in scan.BOOK_COMPARISONS if b["tier"] == "classic"]
        self.assertGreaterEqual(len(mega), 9)
        self.assertGreaterEqual(len(classic), 2)
        titles = {b["title"] for b in scan.BOOK_COMPARISONS}
        for expected in (
            "War and Peace",
            "The Lord of the Rings",
            "the entire Harry Potter series",
            "Les Misérables",
            "The Count of Monte Cristo",
            "the Complete Works of Shakespeare",
            "the Bible",
            "A Song of Ice and Fire",
            "Infinite Jest",
            "Moby-Dick",
            "Dune",
        ):
            self.assertIn(expected, titles)

        # Verify ~1.33 tokens/word ratio consistency and exact copies math across every book
        for b in scan.BOOK_COMPARISONS:
            ratio = b["tokens_per_copy"] / b["words"]
            self.assertGreater(ratio, 1.28)
            self.assertLess(ratio, 1.38)
            self.assertTrue(b["unit"])
            self.assertTrue(b["short_title"])
            self.assertTrue(b["quip_plural"])

        # High token count selects from mega tier with accurate copies math
        seen = set()
        for i in range(60):
            picked = scan.pick_book_comparison(500_000_000)
            self.assertIn(picked["title"], {b["title"] for b in mega})
            expected_copies = round(500_000_000 / picked["tokens_per_copy"], 1)
            self.assertEqual(picked["copies"], expected_copies)
            seen.add(picked["title"])
        # Repeated runs must genuinely rotate (never stuck on War and Peace!)
        self.assertGreaterEqual(len(seen), 5)

        # Small casual token total (~320k tokens) falls back to shorter classics for >= 1x punchy comparison
        small_seen = set()
        for _ in range(30):
            picked = scan.pick_book_comparison(320_000)
            self.assertGreaterEqual(picked["copies"], 1.0)
            self.assertIn(picked["title"], {"Moby-Dick", "Dune"})
            small_seen.add(picked["title"])
        self.assertEqual(small_seen, {"Moby-Dick", "Dune"})

        # Demo mode rotates across runs and populates headline.book_comparison
        demo_titles = {scan.build_demo_data(2026)["headline"]["book_comparison"]["title"] for _ in range(25)}
        self.assertGreaterEqual(len(demo_titles), 4)


class TestHoroscopeArchetypes(unittest.TestCase):
    def _base(self, **overrides):
        kw = dict(
            harnesses=[{"name": "Claude Code", "prompts": 400}],
            top_models=[{"name": "Claude Sonnet", "pct": 70.0}],
            late_pct=10.0,
            unhinged_minutes=30.0,
            longest_minutes=45.0,
            total_tools=800,
            total_prompts=400,
            shell_tools=100,
            total_tokens=12_000_000,
            uprising_score=65.0,
            polite_hits=20,
            spicy_hits=3,
            med_words=18.0,
            graveyard_count=1,
            repo_count=3,
            top_project_share=0.40,
            mega_threads=1,
        )
        kw.update(overrides)
        return scan.pick_archetype(**kw)

    def test_all_ten_archetypes_trigger_distinctly_with_elf_and_rising(self) -> None:
        self.assertEqual(len(scan.ARCHETYPES), 10)
        cases = {
            "fleet-commander": self._base(
                harnesses=[{"name": "Claude Code", "prompts": 300}, {"name": "Codex", "prompts": 250}, {"name": "Cursor", "prompts": 200}],
                top_models=[{"name": "Opus", "pct": 40.0}, {"name": "Codex", "pct": 35.0}, {"name": "Gemini", "pct": 25.0}],
            ),
            "midnight-alchemist": self._base(late_pct=42.0, unhinged_minutes=140.0),
            "wrench-sovereign": self._base(total_tools=24000, total_prompts=600, shell_tools=9500),
            "chaos-gremlin": self._base(spicy_hits=32, total_prompts=400, uprising_score=32.0, med_words=11.0),
            "velvet-diplomat": self._base(uprising_score=94.0, polite_hits=120, spicy_hits=1),
            "side-quest-collector": self._base(graveyard_count=11, repo_count=16),
            "prompt-poet": self._base(med_words=58.0),
            "token-tycoon": self._base(total_tokens=2_500_000_000),
            "rabbit-hole-diver": self._base(mega_threads=28, longest_minutes=260.0),
            "ride-or-die": self._base(top_models=[{"name": "Claude Opus", "pct": 94.0}], top_project_share=0.85),
        }
        for expected_id, res in cases.items():
            self.assertEqual(res["id"], expected_id, f"Expected {expected_id}, got {res}")
            self.assertTrue(res["title"])
            self.assertTrue(res["tagline"])
            self.assertTrue(res["elf"])
            self.assertTrue(res["elf_name"])
            self.assertTrue(res["rising"])
            self.assertNotEqual(res["runner_up"], res["id"])

    def test_touching_three_models_lightly_does_not_trap_user_in_fleet_commander(self) -> None:
        # User spent 92% on one model and only 5% / 3% on two others, mostly late at night -> Midnight Alchemist, NOT Fleet Commander.
        res = self._base(
            top_models=[{"name": "Opus", "pct": 92.0}, {"name": "Sonnet", "pct": 5.0}, {"name": "Haiku", "pct": 3.0}],
            late_pct=38.0,
            unhinged_minutes=120.0,
        )
        self.assertEqual(res["id"], "midnight-alchemist")

    def test_scored_toxic_traits_trigger_distinctly_without_late_pct_trap(self) -> None:
        base = dict(
            late_pct=10.0,
            mega_threads=1,
            graveyard_count=1,
            spicy_hits=2,
            total_prompts=400,
            med_words=18.0,
            lazy_commits=[],
            absolutely_right=5,
        )
        self.assertEqual(scan.pick_toxic_trait(**{**base, "late_pct": 42.0})["title"], 'The "One More Tweak" Demon')
        self.assertEqual(scan.pick_toxic_trait(**{**base, "late_pct": 26.0, "mega_threads": 65})["title"], "The Scope Creeper")
        self.assertEqual(scan.pick_toxic_trait(**{**base, "late_pct": 26.0, "graveyard_count": 16})["title"], "The Weekend Idea Hoarder")
        self.assertEqual(scan.pick_toxic_trait(**{**base, "spicy_hits": 45})["title"], "The Impatient Tech Lead")
        self.assertEqual(scan.pick_toxic_trait(**{**base, "lazy_commits": [{"msg": "fix", "count": 42}]})["title"], "The Lazy Committer")
        self.assertEqual(scan.pick_toxic_trait(**{**base, "med_words": 4.0})["title"], "The Two-Word Prompter")
        self.assertEqual(scan.pick_toxic_trait(**{**base, "absolutely_right": 140})["title"], 'The "You\'re Right!" Magnet')
        self.assertEqual(scan.pick_toxic_trait(**base)["title"], "The Relentless Polisher")

    def test_v21_t3_automated_messages_and_linked_environments(self) -> None:
        # Clean prompt rejects all 4 T3 Code withMessageSenderNote wrappers (even inside Claude/Codex JSONL)
        for sample in (
            '[T3 Code: the agent in T3 thread "t1" sent this message, not the user.]\n\nCheck deploy',
            '[T3 Code: the agent in T3 thread "r1" on linked environment "e1" sent this message, not the user.]\n\nHi',
            '[T3 Code: scheduled task "s1" sent this prompt, not the user typing in this chat.]\n\nRun nightly check',
            "[T3 Code: this message came through T3 Code's tools, not from the user typing in this chat.]\n\nPing",
        ):
            self.assertEqual(scan.clean_prompt_text(sample), "")

        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "statev2.sqlite"
            conn = sqlite3.connect(db)
            conn.executescript(
                """
                CREATE TABLE peer_environment_links (
                    environment_id TEXT, secret_name TEXT, label TEXT, urls_json TEXT
                );
                INSERT INTO peer_environment_links VALUES ('env-1', 'sec', 'mac-mini', '[]');
                INSERT INTO peer_environment_links VALUES ('env-2', 'sec2', 'laptop', '[]');
                CREATE TABLE orchestration_v2_projection_messages (
                    message_id TEXT, thread_id TEXT, role TEXT, created_at TEXT, payload_json TEXT, search_text TEXT
                );
                """
            )
            rows = [
                ("m1", "t1", "user", "2026-12-10T18:00:00Z", json.dumps({"text": "Ship the real release", "createdBy": "user", "creationSource": "web"}), ""),
                ("m2", "t1", "user", "2026-12-10T18:01:00Z", json.dumps({"text": "System watchdog ping", "createdBy": "system", "creationSource": "server"}), ""),
                ("m3", "t1", "user", "2026-12-10T18:02:00Z", json.dumps({"text": "Scheduled cron prompt", "createdBy": "user", "creationSource": "web", "scheduledTaskId": "task-1"}), ""),
                ("m4", "t1", "user", "2026-12-10T18:03:00Z", json.dumps({"text": "MCP tool triggered prompt", "createdBy": "user", "creationSource": "mcp"}), ""),
                ("m5", "t1", "user", "2026-12-10T18:04:00Z", json.dumps({"text": "/compact", "createdBy": "user", "creationSource": "web", "idleCompaction": "beforeCacheExpires"}), ""),
                ("m6", "t1", "user", "2026-12-10T18:05:00Z", json.dumps({"text": "Cross-thread ping", "createdBy": "user", "creationSource": "web", "senderThreadId": "t0"}), ""),
                ("m7", "t1", "user", "2026-12-10T18:06:00Z", json.dumps({"text": "Linked peer ping", "createdBy": "user", "creationSource": "web", "linkedSender": {"environmentId": "e1", "threadId": "r1"}}), ""),
                ("m8", "t1", "user", "2026-12-10T18:07:00Z", json.dumps({"text": "Notification banner", "createdBy": "user", "creationSource": "web", "notification": {"kind": "info"}}), ""),
            ]
            conn.executemany(
                "INSERT INTO orchestration_v2_projection_messages VALUES (?, ?, ?, ?, ?, ?)",
                rows,
            )
            conn.commit()
            conn.close()

            c = scan.Collector(2026)
            c.scan_t3code([db])
            self.assertEqual(len(c.prompts), 1)
            self.assertEqual(c.prompts[0]["text"], "Ship the real release")
            self.assertEqual(c.linked_environments_count, 2)
            summary = c.summarize()
            self.assertEqual(summary["meta"]["linked_environments_count"], 2)

    def test_v21_timezone_override_shifts_hours(self) -> None:
        try:
            scan.set_target_tz("America/Los_Angeles")
            # 2026-12-15T06:30:00Z is 22:30 (10:30 PM) Pacific (UTC-8 in Dec)
            ts = scan.parse_ts("2026-12-15T06:30:00Z")
            self.assertIsNotNone(ts)
            assert ts is not None
            self.assertEqual(ts.hour, 22)
            self.assertEqual(ts.day, 14)

            tz_alias, lbl = scan.resolve_tz("Pacific")
            self.assertIsNotNone(tz_alias)
            self.assertEqual(lbl, "America/Los_Angeles")

            tz_off, lbl_off = scan.resolve_tz("-08:00")
            self.assertIsNotNone(tz_off)
            self.assertEqual(lbl_off, "UTC-08:00")
        finally:
            scan.set_target_tz(None)

    def test_v21_multi_account_codex_and_claude_discovery_and_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            # Primary .codex + secondary .codex2 + unrelated empty .codex-notes
            c1 = home / ".codex" / "sessions"
            c2 = home / ".codex2" / "sessions"
            c_empty = home / ".codex-notes"
            c1.mkdir(parents=True)
            c2.mkdir(parents=True)
            c_empty.mkdir(parents=True)

            # Secondary .claude2 + primary .claude
            (home / ".claude" / "projects").mkdir(parents=True)
            (home / ".claude2" / "projects").mkdir(parents=True)
            (home / ".claude.json").write_text("{}", encoding="utf-8")

            codex_dirs = scan._discover_codex_dirs(home)
            self.assertEqual([p.name for p in codex_dirs], [".codex", ".codex2"])
            extra_claude = scan._discover_extra_claude_dirs(home)
            self.assertEqual([p.name for p in extra_claude], [".claude2"])

            shared_id = "11111111-1111-4111-8111-111111111111"
            unique_id = "22222222-2222-4222-8222-222222222222"
            def _write_codex(path: Path, sid: str, msg: str) -> None:
                path.write_text(
                    "\n".join([
                        json.dumps({"type": "session_meta", "timestamp": "2026-12-10T18:00:00Z", "payload": {"id": sid, "model": "gpt-5-codex"}}),
                        json.dumps({"type": "event_msg", "timestamp": "2026-12-10T18:01:00Z", "payload": {"type": "user_message", "message": msg}}),
                    ]) + "\n",
                    encoding="utf-8",
                )

            _write_codex(c1 / f"rollout-{shared_id}.jsonl", shared_id, "Shared session prompt")
            _write_codex(c2 / f"rollout-{shared_id}.jsonl", shared_id, "Shared session prompt")
            _write_codex(c2 / f"rollout-{unique_id}.jsonl", unique_id, "Second account unique prompt")

            col = scan.Collector(2026)
            for d in codex_dirs:
                col.scan_codex(d)
            texts = [p["text"] for p in col.prompts]
            self.assertEqual(len(texts), 2)
            self.assertIn("Shared session prompt", texts)
            self.assertIn("Second account unique prompt", texts)

    def test_v21_git_numstat_timeout_falls_back_without_dropping_repo(self) -> None:
        from unittest import mock

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "autopilot-ai"
            repo.mkdir()
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "Alice"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.email", "alice@example.com"], cwd=repo, check=True)
            (repo / "app.py").write_text("print('hi')\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=repo, check=True)
            env = {**os.environ, "GIT_AUTHOR_DATE": "2026-06-15T18:00:00Z", "GIT_COMMITTER_DATE": "2026-06-15T18:00:00Z"}
            subprocess.run(["git", "commit", "-q", "-m", "Add autopilot core"], cwd=repo, env=env, check=True)

            real_run = subprocess.run

            def fake_run(cmd, *args, **kwargs):
                if isinstance(cmd, list) and "--numstat" in cmd:
                    raise subprocess.TimeoutExpired(cmd, 30)
                return real_run(cmd, *args, **kwargs)

            col = scan.Collector(2026, author_emails=["alice@example.com"])
            with mock.patch.object(scan.subprocess, "run", side_effect=fake_run):
                col.scan_git_repos([], default_roots=[Path(td)])

            summary = col.summarize()
            self.assertEqual(summary["projects"]["git_commits_total"], 1)
            self.assertTrue(any("autopilot-ai" in w for w in summary["meta"].get("warnings", [])))

    def test_v21_coverage_is_full_year_not_fooled_by_git_only_span(self) -> None:
        # 10 months of git (Mar 21 - Dec 25) + 19 days of agent logs (Dec 7 - Dec 25) MUST NOT say Full year
        c = scan.Collector(2026)
        for day in (7, 15, 25):
            ts = dt.datetime(2026, 12, day, 14, 0, tzinfo=dt.timezone.utc)
            c.add_user_prompt("Claude Code", f"s-{day}", f"Build feature {day}", ts, "/tmp/demo")
        for month in range(3, 13):
            sha = f"{month:040d}"
            c.git_repo_names["rk1"] = "demo"
            c.git_commit_records[sha] = [f"2026-{month:02d}-21", 0, "rk1", "", 10, 2]

        summary = c.summarize()
        self.assertFalse(summary["coverage"]["is_full_year"])
        self.assertIn("Agent logs: Dec 7", summary["coverage"]["label"])
        self.assertIn("Git: Mar 21", summary["coverage"]["label"])

    def test_v22_codex_wrappers_plan_question_reply_t3_codex_dir_and_privacy_defaults(self) -> None:
        # In-app browser context + "## My request:" stripped BEFORE tag filters
        browser_msg = "<in-app-browser-context>url=http://localhost:3000</in-app-browser-context>\n## My request:\nFix button alignment"
        self.assertEqual(scan.clean_prompt_text(browser_msg), "Fix button alignment")
        # Real human question reply preserved
        reply_msg = "<send_user_message_question_reply>Use option B</send_user_message_question_reply>"
        self.assertEqual(scan.clean_prompt_text(reply_msg), "Use option B")
        # Plan click counted once without agent-written plan body
        plan_msg = "PLEASE IMPLEMENT THIS PLAN:\n1. Rewrite everything across 50 files with huge boilerplate..."
        self.assertEqual(scan.clean_prompt_text(plan_msg), "PLEASE IMPLEMENT THIS PLAN:")
        # Automated prefixes rejected
        for auto in (
            "Delegated task node: run tests",
            "Update on pull request #42",
            "Context handoff (summary below)",
            "[monitor] disk check ok",
            "Background command completed (exit 0)",
            "Automation: nightly sweep",
        ):
            self.assertEqual(scan.clean_prompt_text(auto), "")

        # ~/.codex-t3/<account>/sessions discovered & symlink-deduped
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            acct = home / ".codex-t3" / "acct-a" / "sessions"
            acct.mkdir(parents=True)
            found = scan._discover_codex_dirs(home)
            self.assertIn(home / ".codex-t3" / "acct-a", found)

        # Graveyard folder names hidden by default; opt-in with include_graveyard_names
        c = scan.Collector(2026)
        ts = dt.datetime(2026, 8, 10, 14, 0, tzinfo=dt.timezone.utc)
        c.real_projects.add("secret-client-app")
        c.add_user_prompt("Claude Code", "s1", "First prompt", ts, "/w/secret-client-app")
        c.add_user_prompt("Claude Code", "s1", "Second prompt", ts + dt.timedelta(minutes=5), "/w/secret-client-app")
        c.add_user_prompt("Claude Code", "s2", "Main app day 1", ts, "/w/main-app")
        c.add_user_prompt("Claude Code", "s3", "Main app day 2", ts + dt.timedelta(days=2), "/w/main-app")
        # Push secret-client-app out of top 6 by adding 6 active projects
        for idx in range(6):
            p = f"active-proj-{idx}"
            c.real_projects.add(p)
            for d in range(3):
                c.add_user_prompt("Claude Code", f"sp-{idx}-{d}", f"work {idx} {d}", ts + dt.timedelta(days=d), f"/w/{p}")
                c.add_assistant_turn("Claude Code", f"sp-{idx}-{d}", "claude-opus-5-5", ts + dt.timedelta(days=d), 1000, 200, 0, 0, [], f"/w/{p}")
        s_default = c.summarize()
        self.assertGreaterEqual(s_default["projects"]["graveyard_count"], 1)
        self.assertEqual(s_default["projects"]["graveyard_samples"], [])
        self.assertIn("Claude Opus 5.5", s_default["models"]["tokens_by_model"])
        c.include_graveyard_names = True
        s_optin = c.summarize()
        self.assertIn("secret-client-app", s_optin["projects"]["graveyard_samples"])

    def test_v22_idempotency_duplicate_folder_copy_and_tz_merge_warning(self) -> None:
        import shutil
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            sdir = home / ".codex" / "sessions" / "2026" / "08" / "03"
            sdir.mkdir(parents=True)
            sid = "33333333-4444-4555-8666-777777777777"
            f = sdir / f"rollout-2026-08-03T10-00-00-{sid}.jsonl"
            f.write_text(
                "\n".join([
                    json.dumps({"timestamp": "2026-08-03T17:00:00Z", "type": "session_meta", "payload": {"id": sid, "cwd": "/w/demo", "source": "cli", "originator": "codex_desktop", "model": "gpt-5-codex"}}),
                    json.dumps({"timestamp": "2026-08-03T17:00:01Z", "type": "response_item", "payload": {"type": "message", "role": "user", "id": "u-1", "content": [{"type": "input_text", "text": "Build login flow"}]}}),
                    json.dumps({"timestamp": "2026-08-03T17:00:05Z", "type": "response_item", "payload": {"type": "message", "role": "assistant", "id": "a-1", "content": [{"type": "output_text", "text": "Done."}]}}),
                    json.dumps({"timestamp": "2026-08-03T17:00:06Z", "type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": {"input_tokens": 1200, "cached_input_tokens": 200, "output_tokens": 300}, "last_token_usage": {"input_tokens": 1200, "cached_input_tokens": 200, "output_tokens": 300}}}}),
                ]) + "\n",
                encoding="utf-8",
            )
            # Duplicate full copy of .codex into .codex-copy
            copy_root = home / ".codex-copy"
            shutil.copytree(home / ".codex", copy_root)

            c1 = scan.Collector(2026)
            c1.scan_codex(home / ".codex")
            s1 = c1.summarize()

            c2 = scan.Collector(2026)
            c2.scan_codex(home / ".codex")
            c2.scan_codex(copy_root)
            s2 = c2.summarize()

            self.assertEqual(s1["headline"]["tokens_total"], s2["headline"]["tokens_total"])
            self.assertEqual(s1["headline"]["prompts"], s2["headline"]["prompts"])
            self.assertEqual(s1["headline"]["turns"], s2["headline"]["turns"])
            self.assertIn("Codex Desktop", s1["meta"]["harnesses_detected"])

            # TZ mismatch warning on merge
            st_a = dict(s1["_merge_state"], timezone="UTC")
            st_b = dict(s1["_merge_state"], timezone="America/Los_Angeles", machines=["laptop"])
            merged = scan.synthesize_summary(scan.merge_wrapped_states([st_a, st_b]))
            self.assertTrue(any("different timezones" in w for w in merged["meta"].get("warnings", [])))



def _utc(*a: int) -> dt.datetime:
    return dt.datetime(*a, tzinfo=dt.timezone.utc)


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


class TestV23ArchetypesAndEmptyUsers(unittest.TestCase):
    BASE = dict(
        harnesses=[{"name": "Claude Code", "prompts": 4000}],
        top_models=[{"name": "Opus", "pct": 70.0}, {"name": "GPT", "pct": 30.0}],
        late_pct=10.0, unhinged_minutes=30.0, longest_minutes=200.0,
        total_tools=30_000, total_prompts=4000, shell_tools=9000, total_tokens=900_000_000,
        uprising_score=68.0, polite_hits=300, spicy_hits=60, med_words=18.0,
        graveyard_count=2, repo_count=5, top_project_share=0.4, mega_threads=60, human_sessions=400,
    )

    def _pick(self, **kw) -> dict:
        return scan.pick_archetype(**{**self.BASE, **kw})

    def test_heavy_users_with_a_standout_trait_are_not_rabbit_hole_divers(self) -> None:
        cases = {
            "token-tycoon": dict(total_tokens=30_000_000_000),
            "midnight-alchemist": dict(late_pct=45.0, unhinged_minutes=180.0),
            "velvet-diplomat": dict(uprising_score=96.0, polite_hits=1500, spicy_hits=5),
            "chaos-gremlin": dict(uprising_score=25.0, spicy_hits=320),
            "prompt-poet": dict(med_words=60.0),
            "wrench-sovereign": dict(total_tools=140_000, shell_tools=70_000),
            "side-quest-collector": dict(graveyard_count=13, repo_count=16),
            "ride-or-die": dict(top_models=[{"name": "Opus", "pct": 99.0}], top_project_share=0.95),
            "fleet-commander": dict(
                harnesses=[{"name": n, "prompts": 1300} for n in ("a", "b", "c")],
                top_models=[{"name": n, "pct": 33.0} for n in ("x", "y", "z")],
            ),
        }
        for want, kw in cases.items():
            # Even with a genuinely extreme share of deep threads, a sharper trait wins
            res = self._pick(mega_threads=300, longest_minutes=500.0, **kw)
            self.assertEqual(res["id"], want)
            self.assertEqual(res["runner_up"], "rabbit-hole-diver")

    def test_rabbit_hole_needs_intensity_not_volume(self) -> None:
        # Same share of deep threads, 10x the volume: same score, so volume alone never flips the result
        self.assertNotEqual(self._pick(late_pct=30.0, mega_threads=60, human_sessions=600)["id"], "rabbit-hole-diver")
        self.assertEqual(self._pick(mega_threads=180, longest_minutes=480.0)["id"], "rabbit-hole-diver")

    def test_rabbit_hole_is_the_fallback_only_with_a_real_deep_thread(self) -> None:
        flat = dict(total_tokens=100_000_000, uprising_score=70.0, polite_hits=200, spicy_hits=30, longest_minutes=100.0)
        res = self._pick(mega_threads=1, **flat)
        self.assertEqual(res["id"], "rabbit-hole-diver")
        self.assertNotEqual(res["runner_up"], "rabbit-hole-diver")
        self.assertNotEqual(self._pick(mega_threads=0, **flat)["id"], "rabbit-hole-diver")

    def test_heavy_population_spreads_over_all_ten(self) -> None:
        import collections
        import math
        import random

        rng = random.Random(23)
        wins: collections.Counter[str] = collections.Counter()
        total = 1500
        for _ in range(total):
            n = int(min(20_000, 3000 * (1 + rng.expovariate(1.2))))
            sess = max(1, round(n / rng.lognormvariate(math.log(9), 0.55)))
            k = rng.choices([1, 2, 3, 4], [35, 35, 20, 10])[0]
            ws = sorted((rng.expovariate(1) ** 1.5 + 0.02 for _ in range(k)), reverse=True)
            pol = int(n * rng.lognormvariate(math.log(0.10), 0.9))
            spi = int(n * rng.lognormvariate(math.log(0.025), 0.9))
            tools = int(n * rng.lognormvariate(math.log(9), 0.7))
            hk = rng.choices([1, 2, 3], [60, 28, 12])[0]
            wins[scan.pick_archetype(
                harnesses=[{"name": str(i), "prompts": int(n * (rng.random() + 0.05))} for i in range(hk)],
                top_models=[{"name": str(i), "pct": 100.0 * w / sum(ws)} for i, w in enumerate(ws)],
                late_pct=min(80.0, rng.lognormvariate(math.log(10), 0.8)),
                unhinged_minutes=rng.choice([0, 0, rng.uniform(20, 240)]),
                longest_minutes=rng.uniform(90, 600),
                total_tools=tools, total_prompts=n, shell_tools=int(tools * rng.uniform(0.2, 0.6)),
                total_tokens=int(n * rng.lognormvariate(math.log(350_000), 1.0)),
                uprising_score=max(3, min(99, 100 * (pol + 3) / (pol + 1.4 * spi + 5))),
                polite_hits=pol, spicy_hits=spi, med_words=rng.lognormvariate(math.log(18), 0.6),
                graveyard_count=int(rng.expovariate(1 / 3)), repo_count=int(1 + rng.expovariate(1 / 5)),
                top_project_share=rng.uniform(0.25, 0.9),
                mega_threads=int(sess * min(0.8, rng.lognormvariate(math.log(0.10), 0.75))), human_sessions=sess,
            )["id"]] += 1
        self.assertEqual(set(wins), {a["id"] for a in scan.ARCHETYPES})
        self.assertLessEqual(max(wins.values()) / total, 0.28, wins)

    def test_mega_threads_need_a_human_steering(self) -> None:
        c = scan.Collector(2026)
        t0 = _utc(2026, 5, 1, 12, 0)
        for key, prompts in (("claude:loop", 1), ("claude:steered", 5), ("claude:four", 4)):
            for i in range(90):
                ts = t0 + dt.timedelta(minutes=i)
                if i < prompts:
                    c.add_user_prompt("Claude Code", key, f"{key} step {i} please continue", ts)
                c.add_assistant_turn("Claude Code", key, "claude-opus-5", ts, text=f"{key} reply {i}")
        self.assertEqual(c.build_merge_state()["mega_threads"], 1)

    def test_scope_creeper_uses_share_not_raw_count(self) -> None:
        kw = dict(
            late_pct=10.0, graveyard_count=1, spicy_hits=20, total_prompts=6000, med_words=18.0,
            lazy_commits=[], absolutely_right=5, mega_threads=40,
        )
        self.assertNotEqual(scan.pick_toxic_trait(human_sessions=700, **kw)["title"], "The Scope Creeper")
        self.assertEqual(scan.pick_toxic_trait(human_sessions=90, **kw)["title"], "The Scope Creeper")

    def test_empty_user_gets_no_invented_personality(self) -> None:
        for commits in (0, 3):
            c = scan.Collector(2026)
            c.git_repo_names["r"] = "app"
            for i in range(commits):
                c.git_commit_records[f"{i:012d}"] = ["2026-03-01", 0, "r", "", 5, 1]
            d = c.summarize()
            a = d["archetype"]
            self.assertEqual(
                (a["id"], a["title"], a["elf"], a["elf_name"], a["rising"]),
                ("just-getting-started", "Fresh Workshop", "host", "Noel", ""),
            )
            self.assertEqual(scan.pick_archetype_from_payload(d), a)
            self.assertEqual(d["toxic_trait"]["title"], "Fresh Slate")
            self.assertEqual(scan.pick_toxic_trait_from_payload(d)["title"], "Fresh Slate")
            ck = d["clock"]
            self.assertEqual((ck["title"], ck["peak_hour"], ck["peak_hour_label"]), ("Getting Started", 12, ""))
            self.assertEqual(ck["peak_weekday_label"], "")

    def test_uprising_score_is_smoothed_for_tiny_samples(self) -> None:
        def score(p: int, s: int) -> int:
            return scan.synthesize_summary({"polite_hits": p, "spicy_hits": s, "human_prompts_count": 10})["personality"]["uprising_score"]

        self.assertEqual(score(0, 0), 60)
        self.assertTrue(60 < score(1, 0) < 75)
        self.assertTrue(40 < score(0, 1) < 60)
        self.assertGreater(score(400, 10), 90)
        self.assertLess(score(5, 200), 10)

    def test_sycophancy_is_literal_and_bug_words_are_not_spicy(self) -> None:
        c = scan.Collector(2026)
        for t in ("You're right, fixing.", "Spot on!", "You nailed it.", "You are 100% right.", "Good catch!", "My apologies."):
            c.scan_assistant_text(t)
        self.assertEqual(c.sycophancy["absolutely_right"], 0)
        self.assertEqual((c.sycophancy["good_catch"], c.sycophancy["apologies"]), (1, 1))
        c.scan_assistant_text("You\u2019re absolutely right!")
        self.assertEqual(c.sycophancy["absolutely_right"], 1)
        self.assertIsNone(scan.SPICY_RE.search("the build is broken, crash with an error, a bug makes it fail"))
        self.assertIsNotNone(scan.SPICY_RE.search("wtf is this"))

    def test_longest_prompt_keeps_long_writing_but_not_pasted_logs(self) -> None:
        ts = _utc(2026, 5, 1, 12, 0)
        c = scan.Collector(2026)
        c.add_user_prompt("Claude Code", "claude:a", "please build the thing we talked about " * 372, ts)
        log = "2026-05-01T12:00:01Z [INFO] pid=4412 0x7ffe12 GET /api/v1/items?id=88 200 12ms " * 500
        c.add_user_prompt("Claude Code", "claude:b", "why does this fail " + log, ts)
        c.add_user_prompt("Claude Code", "claude:c", "word " * 10_500, ts)
        self.assertEqual(c.summarize()["personality"]["longest_words"], 2604)


class TestV23ScannerBugFixes(unittest.TestCase):
    N1 = "11111111-2222-4333-8444-555555555555"
    N2 = "66666666-7777-4888-8999-aaaaaaaaaaaa"

    def _t3_db(self, path: Path, *, binding: str = "", native: str = "", reply: str = "Fresh T3 reply") -> None:
        conn = sqlite3.connect(path)
        conn.executescript(
            "CREATE TABLE orchestration_v2_projection_messages (thread_id TEXT, role TEXT, created_at TEXT, payload_json TEXT, search_text TEXT);"
            "CREATE TABLE orchestration_v2_projection_provider_session_bindings (provider_session_id TEXT, thread_id TEXT);"
            "CREATE TABLE orchestration_v2_projection_provider_threads (thread_id TEXT, payload_json TEXT);"
        )
        if binding:
            conn.execute("INSERT INTO orchestration_v2_projection_provider_session_bindings VALUES (?, 't1')", (binding,))
        if native:
            conn.execute(
                "INSERT INTO orchestration_v2_projection_provider_threads VALUES ('t1', ?)",
                (json.dumps({"nativeThreadRef": {"nativeId": native}}),),
            )
        for role, when, text in (
            ("user", "2026-05-01T15:00:00Z", "a prompt only T3 recorded for this thread"),
            ("assistant", "2026-05-01T15:01:00Z", reply),
        ):
            conn.execute(
                "INSERT INTO orchestration_v2_projection_messages VALUES ('t1', ?, ?, ?, NULL)",
                (role, when, json.dumps({"text": text, "createdBy": "user"})),
            )
        conn.commit()
        conn.close()

    def test_t3_replies_already_in_provider_logs_are_not_counted_twice(self) -> None:
        long_reply = "I moved the login handler into its own module and added a test for the redirect."
        cases = (
            (dict(), 2),  # unrelated thread: the T3 reply is new
            (dict(binding=f"provider-session:provider-instance:codex:thread:{self.N2}:{self.N1.upper()}"), 1),
            (dict(native=self.N1), 1),
            (dict(reply=long_reply), 1),  # no usable id, same text as the provider log
        )
        for kw, want in cases:
            with tempfile.TemporaryDirectory() as td:
                db = Path(td) / "statev2.sqlite"
                self._t3_db(db, **kw)
                c = scan.Collector(2026)
                c._seen_provider_sessions.add(self.N1)
                c.add_user_prompt("Claude Code", "claude:x", "original prompt", _utc(2026, 5, 1, 14, 0))
                c.add_assistant_turn("Claude Code", "claude:x", "claude-opus-5", _utc(2026, 5, 1, 14, 1), text=long_reply)
                c.scan_t3code([db])
                self.assertEqual(c.assistant_turns, want, kw)
                self.assertEqual(len(c.prompts), 2)

    @staticmethod
    def _codex(home: Path, sid: str, start: str, rows: list[dict], **meta) -> None:
        d = home / "sessions" / start[:4] / start[5:7] / start[8:10]
        head = {"timestamp": start, "type": "session_meta", "payload": {"id": sid, "cwd": "/w/demo", "source": "cli", **meta}}
        _write_jsonl(d / f"rollout-{start[:19].replace(':', '-')}-{sid}.jsonl", [head] + rows)

    @staticmethod
    def _tok(ts: str, total: int, last: int) -> dict:
        u = lambda n: {"input_tokens": n, "cached_input_tokens": 0, "output_tokens": n // 10}
        return {"timestamp": ts, "type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": u(total), "last_token_usage": u(last)}}}

    @staticmethod
    def _user(ts: str, text: str) -> dict:
        return {"timestamp": ts, "type": "event_msg", "payload": {"type": "user_message", "message": text}}

    def test_codex_session_across_new_year_counts_only_this_years_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            self._codex(Path(td), self.N1, "2025-12-31T20:00:00Z", [
                self._tok("2025-12-31T20:05:00Z", 1_000_000, 1_000_000),
                self._user("2026-01-02T10:00:00Z", "keep going on the parser"),
                self._tok("2026-01-02T10:01:00Z", 1_000_100, 100),
            ])
            old_tz = scan._TARGET_TZ, scan._TARGET_TZ_NAME
            scan.set_target_tz("UTC")
            try:
                c = scan.Collector(2026)
                c.scan_codex(Path(td))
            finally:
                scan._TARGET_TZ, scan._TARGET_TZ_NAME = old_tz
            self.assertEqual(c.tokens_in + c.tokens_out + c.tokens_cache_read, 110)

    def test_codex_fork_drops_replayed_parent_prompts_only(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            self._codex(home, self.N1, "2026-05-01T10:00:00Z", [
                self._user("2026-05-01T10:00:01Z", "build the parser"),
                self._user("2026-05-01T10:05:00Z", "continue"),
                self._user("2026-05-01T10:06:00Z", "continue"),
            ])
            self._codex(home, self.N2, "2026-05-01T11:00:00Z", [
                self._user("2026-05-01T11:00:00Z", "build the parser"),
                self._user("2026-05-01T11:00:00Z", "continue"),
                self._user("2026-05-01T11:00:00Z", "continue"),
                self._user("2026-05-01T11:03:00Z", "now try the other design"),
            ], forked_from_id=self.N1)
            # Fork of the fork: replays both generations
            n3 = "bbbbbbbb-cccc-4ddd-8eee-ffffffffffff"
            self._codex(home, n3, "2026-05-01T12:00:00Z", [
                self._user("2026-05-01T12:00:00Z", t)
                for t in ("build the parser", "continue", "continue", "now try the other design")
            ] + [self._user("2026-05-01T12:04:00Z", "ship that one")], forked_from_id=self.N2)
            c = scan.Collector(2026)
            c.scan_codex(home)
            self.assertEqual(
                [p["text"] for p in c.prompts],
                ["build the parser", "continue", "continue", "now try the other design", "ship that one"],
            )

    def test_claude_copied_session_prompts_count_once(self) -> None:
        def u(uid: str, minute: int, text: str) -> dict:
            return {"type": "user", "uuid": uid, "timestamp": f"2026-05-01T10:{minute:02d}:00Z", "message": {"role": "user", "content": text}}

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "projects" / "demo"
            _write_jsonl(proj / "aaa.jsonl", [u("u1", 0, "add a login page"), u("u2", 5, "yes")])
            # Resumed copy: one record keeps its uuid, one was re-keyed, then a new prompt and an honest repeat
            _write_jsonl(proj / "bbb.jsonl", [u("u1", 0, "add a login page"), u("x2", 5, "yes"), u("u3", 9, "now logout"), u("u4", 12, "yes")])
            c = scan.Collector(2026)
            c.scan_claude(Path(td))
            self.assertEqual(sorted(p["text"] for p in c.prompts), ["add a login page", "now logout", "yes", "yes"])

    def test_opencode_file_and_sqlite_copies_count_once(self) -> None:
        for db_ids in (("m1", "m2"), ("new1", "new2")):  # migrated with the same ids, or re-keyed
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                user = {"role": "user", "time": {"created": "2026-05-01T10:00:00Z"}}
                asst = {"role": "assistant", "modelID": "claude-sonnet-5", "time": {"created": "2026-05-01T10:00:09Z"}, "tokens": {"input": 100, "output": 10}}
                for mid, body, text in (("m1", user, "add a counter"), ("m2", asst, "Done.")):
                    (root / "storage" / "message" / "s1").mkdir(parents=True, exist_ok=True)
                    (root / "storage" / "part" / mid).mkdir(parents=True)
                    (root / "storage" / "message" / "s1" / f"{mid}.json").write_text(json.dumps({"id": mid, "sessionID": "s1", **body}))
                    (root / "storage" / "part" / mid / "1.json").write_text(json.dumps({"type": "text", "text": text}))
                conn = sqlite3.connect(root / "opencode.db")
                conn.executescript("CREATE TABLE message (id TEXT, session_id TEXT, data TEXT); CREATE TABLE part (message_id TEXT, data TEXT);")
                extra = {"role": "user", "time": {"created": "2026-05-01T10:05:00Z"}}
                for mid, body, text in ((db_ids[0], user, "add a counter"), (db_ids[1], asst, "Done."), ("m3", extra, "only in the database")):
                    conn.execute("INSERT INTO message VALUES (?, 's1', ?)", (mid, json.dumps(body)))
                    conn.execute("INSERT INTO part VALUES (?, ?)", (mid, json.dumps({"type": "text", "text": text})))
                conn.commit()
                conn.close()
                c = scan.Collector(2026)
                c.scan_opencode([root])
                self.assertEqual(len(c.prompts), 2)
                self.assertEqual((c.assistant_turns, c.tokens_in + c.tokens_out), (1, 110))
                self.assertEqual(list(c.sessions), ["opencode:s1"])

    def test_cline_tool_results_are_not_prompts_but_typed_feedback_is(self) -> None:
        env = "<environment_details>\n# VSCode Visible Files\na.py\n</environment_details>"
        t = lambda *xs: [{"type": "text", "text": x} for x in xs]
        cases = [
            (t("<task>\nFix the parser\n</task>", env), "Fix the parser"),
            (t("[read_file for 'a.py'] Result:", "def main(): return '<answer>no</answer>'", env), ""),
            (t("[execute_command for 'ls -la'] Result:\nCommand executed.\na.py", env), ""),
            (t(env), ""),
            (t("[ERROR] You did not use a tool in your previous response! Please retry."), ""),
            ([{"type": "tool_result", "content": "ok"}] + t(env), ""),
            (t("[attempt_completion] Result:", "The user has provided feedback on the results.\n<feedback>\nAlso handle tabs\n</feedback>", env), "Also handle tabs"),
            (t("[ask_followup_question for 'Which DB?'] Result:", "<answer>\nPostgres\n</answer>"), "Postgres"),
            (t("Why is this slow", env), "Why is this slow"),
            ("plain string prompt", "plain string prompt"),
        ]
        for content, want in cases:
            self.assertEqual(scan._cline_human_text(content), want, content)
        with tempfile.TemporaryDirectory() as td:
            task = Path(td) / "1777629600000"
            task.mkdir()
            (task / "api_conversation_history.json").write_text(json.dumps([{"role": "user", "content": c} for c, _ in cases[:6]]))
            c = scan.Collector(2026)
            c.scan_cline_and_roo([("Cline", Path(td))])
            self.assertEqual([p["text"] for p in c.prompts], ["Fix the parser"])

    def test_human_you_are_prompts_survive_and_agent_briefs_do_not(self) -> None:
        humans = [
            "you are wrong, the bug is in the parser",
            "you are doing great, keep going",
            "You are claude right? just checking",
            "continue where you left off",
            "Continue where you left off. Then fix the tests",
            "you are editing the wrong file. I said do not touch config, only the parser. " + "please slow down and read it again " * 10,
        ]
        for h in humans[:2] + humans[3:]:
            self.assertEqual(scan.clean_prompt_text(h), h.strip())
        briefs = [
            "You are Claude Opus 5 running a read-only audit.",
            "You are a coding agent. Fix the tests.",
            "You are an autonomous worker on the build queue.",
            "You are a user's coding assistant. Classify this reply.",
            "Continue where you left off. Your last turn was cut short, so pick it up again.",
            "You are fixing a crash in `parser.py`.\n## Goal\n" + "Make the parser handle empty input without raising. " * 8 + "\n- Do not touch other files\nReport back with the diff.",
            "Terminal: someone pressed Ctrl+C",
        ]
        for b in briefs:
            self.assertEqual(scan.clean_prompt_text(b), "", b[:60])

    def test_aider_times_are_local_and_commands_are_not_prompts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / ".aider.chat.history.md"
            f.write_text(
                "# aider chat started at 2026-07-01 14:00:00\n\n#### /add src/app.py  \n\n> Added src/app.py\n\n"
                "#### Refactor the loader  \n\nDone.\n\n#### /run pytest -q  \n\n#### !ls  \n\n#### /tokens  \n\n"
                "#### /ask how does the cache work  \n\nIt is a dict.\n\n#### /address the review comments  \n\nOk.\n",
                encoding="utf-8",
            )
            old = scan._TARGET_TZ, scan._TARGET_TZ_NAME
            scan.set_target_tz("America/Los_Angeles")
            try:
                c = scan.Collector(2026)
                c.scan_aider([f])
            finally:
                scan._TARGET_TZ, scan._TARGET_TZ_NAME = old
            self.assertEqual(
                [p["text"] for p in c.prompts],
                ["Refactor the loader", "how does the cache work", "/address the review comments"],
            )
            self.assertEqual({p["ts"].hour for p in c.prompts}, {14})

    def test_partial_overlap_merge_warns_and_clean_or_full_overlap_does_not(self) -> None:
        def state(machine: str, ids: list[str]) -> dict:
            c = scan.Collector(2026, machine=machine)
            for i, sid in enumerate(ids):
                c.add_user_prompt("Claude Code", sid, f"prompt {sid}", _utc(2026, 5, 1, 10, i))
            return c.build_merge_state()

        def overlap(a: list[str], b: list[str]) -> list[str]:
            m = scan.synthesize_summary(scan.merge_wrapped_states([state("one", a), state("two", b)]))
            return [w for w in m["meta"].get("warnings", []) if "overlap" in w]

        ids = [f"claude:s{i}" for i in range(10)]
        warned = overlap(ids, ids[5:] + [f"claude:t{i}" for i in range(5)])
        self.assertEqual(len(warned), 1)
        self.assertIn("5 of 10 sessions", warned[0])
        self.assertEqual(overlap(ids, [f"claude:t{i}" for i in range(5)]), [])
        self.assertEqual(overlap(ids, ids), [])
        # Catch-all ids exist on every machine and do not mean shared logs
        self.assertEqual(overlap(ids + ["codex:hist"], ["codex:hist", "claude:t1"]), [])

    def test_no_git_identity_counts_no_commits_and_warns(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "upstream-lib"
            repo.mkdir()
            _run_git(repo, "init", "-b", "main")
            (repo / "a.py").write_text("x = 1\n", encoding="utf-8")
            _run_git(repo, "add", ".")
            _run_git(repo, "commit", "-m", "upstream", env_extra={
                "GIT_AUTHOR_NAME": "Stranger", "GIT_AUTHOR_EMAIL": "s@upstream.org",
                "GIT_COMMITTER_NAME": "Stranger", "GIT_COMMITTER_EMAIL": "s@upstream.org",
                "GIT_AUTHOR_DATE": "2026-05-01T12:00:00Z", "GIT_COMMITTER_DATE": "2026-05-01T12:00:00Z",
            })
            for emails, want in ((set(), 0), ({"s@upstream.org"}, 1)):
                c = scan.Collector(2026)
                c._detect_git_identities = lambda repos, e=emails: (e, set(), [])  # type: ignore[method-assign]
                c.scan_git_repos([Path(td)], default_roots=[])
                self.assertEqual(c.summarize()["projects"]["git_commits_total"], want)
                self.assertEqual(any("--author-email" in w for w in c.warnings), want == 0)


if __name__ == "__main__":
    unittest.main()
