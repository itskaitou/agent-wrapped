#!/usr/bin/env python3
"""Comprehensive unit tests for scripts/juicy.py and scripts/build_wrapped.py (Track B, v6)."""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_wrapped  # noqa: E402
import juicy  # noqa: E402


TZ = dt.timezone(dt.timedelta(hours=-8))


def make_dt(year: int, month: int, day: int, hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(year, month, day, hour, minute, tzinfo=TZ)


class TestPiiScrubber(unittest.TestCase):
    def test_scrub_pii_all_patterns(self) -> None:
        jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
        hex32 = "a1b2c3d4e5f60718293a4b5c6d7e8f90"
        raw = (
            f"Check https://secret.internal.org/path?token=1 and wss://sock.dev/ws "
            f"mail alice.smith+test@company.io on 198.51.100.42:8080 or 2001:0db8:85a3:0000:0000:8a2e:0370:7334 "
            f"and fe80::1 or box.tail999.ts.net:8080 and ip-10-0-1-2.ec2.internal "
            f"files /Users/alice/code/app.py /home/bob/work/x.ts C:\\Users\\charlie\\proj\\main.rs "
            f"keys sk-proj-abc1234567890123 ghp_1234567890abcdef12 gho_abcdef1234567890 "
            f"ghu_abcdef1234567890 ghs_abcdef1234567890 xoxb-123456789012-abcd xoxp-999999999999-zzzz "
            f"AIzaSyD-1234567890abcdef AKIAIOSFODNN7EXAMPLE Bearer supersecrettoken123456 {jwt} "
            f"id {hex32} ssn 123-45-6789 card 4111-2222-3333-4444 phone (415) 555-1234 "
            f"addr 742 Evergreen Terrace paid $4.5k and USD 500 and $123"
        )
        scrubbed = juicy.scrub_pii(raw)
        for forbidden in (
            "secret.internal.org",
            "sock.dev",
            "alice.smith",
            "198.51.100.42",
            "2001:0db8",
            "fe80::1",
            "tail999.ts.net",
            "ip-10-0-1-2",
            "/Users/alice",
            "/home/bob",
            "charlie",
            "sk-proj-",
            "ghp_",
            "gho_",
            "ghu_",
            "ghs_",
            "xoxb-",
            "xoxp-",
            "AIzaSy",
            "AKIAIOSFODNN7",
            "supersecrettoken",
            "eyJhbGci",
            hex32,
            "123-45-6789",
            "4111-2222-3333-4444",
            "555-1234",
            "742 Evergreen Terrace",
            "$4.5k",
            "USD 500",
            "$123",
        ):
            self.assertNotIn(forbidden, scrubbed, f"Failed to scrub {forbidden!r} -> {scrubbed}")

        for marker in ("[url]", "[email]", "[ip]", "~", "[secret]", "[id]", "[redacted]", "[phone]", "[address]", "[amount]"):
            self.assertIn(marker, scrubbed)

    def test_scrub_preserves_timestamps_and_cpp_namespaces(self) -> None:
        text = "At 12:34:56 std::vector and fade::cafe ran fine on port 3000"
        scrubbed = juicy.scrub_pii(text)
        self.assertIn("12:34:56", scrubbed)
        self.assertIn("std::vector", scrubbed)
        self.assertIn("fade::cafe", scrubbed)

    def test_sensitive_highlight_re_and_safe_prompt(self) -> None:
        unsafe_prompts = [
            "Can you calculate our mortgage escrow and down payment?",
            "Draft a reply to my lawyer about the custody court date",
            "What do these blood test diagnosis symptoms mean?",
            "Help me roll over my 401(k) into a Roth IRA brokerage account",
            "Where should I store my seed phrase and 2FA recovery code?",
            "Update my address on file and passport renewal form",
            "My girlfriend and I had a rough breakup last night",
            "Incoming agent mail from worker-2: check build status",
            "Call me at 415-555-9876 about the server",
            "Ship the package to 1234 Oak Street tomorrow",
            "My salary went up by $12,000 this year",
        ]
        for p in unsafe_prompts:
            self.assertFalse(juicy.is_safe_human_prompt(p), f"Should reject unsafe prompt: {p!r}")

        safe_prompts = [
            "Make the current button feel different from the parent container with a crisp hover glow",
            "Wait make it feel less like software and more like a velvet holiday snowglobe!",
            "As a courtesy to mobile users, tighten the spacing on the card header",
            "Why isn't the dev server responding on localhost?",
        ]
        for p in safe_prompts:
            self.assertTrue(juicy.is_safe_human_prompt(p), f"Should accept safe prompt: {p!r}")


class TestRabbitHoleArcs(unittest.TestCase):
    def test_sitting_split_scoring_and_timelines(self) -> None:
        # Sitting 1: casual opening, high drift, multi-extension sprawl, late night (crosses past 11 PM)
        s1_events = [
            {"role": "user", "text": "Just a quick tiny nudge to shift the submit button 2px left", "ts": make_dt(2026, 12, 11, 22, 50), "tools": [], "files": []},
            {"role": "assistant", "text": "Updated button margin in styles.css", "ts": make_dt(2026, 12, 11, 22, 52), "tools": ["edit_file", "read_file"], "files": ["web/styles.css"]},
            {"role": "user", "text": "Actually wait, what if the whole card had spring physics on hover?", "ts": make_dt(2026, 12, 11, 23, 5), "tools": [], "files": []},
            {"role": "assistant", "text": "Added damped spring solver in physics.ts", "ts": make_dt(2026, 12, 11, 23, 18), "tools": ["write_file", "edit_file", "run_command"], "files": ["src/motion/physics.ts", "tests/physics.test.ts"]},
            {"role": "user", "text": "Now synthesize a cozy lo-fi chime with WebAudio when it settles!", "ts": make_dt(2026, 12, 11, 23, 35), "tools": [], "files": []},
            {"role": "assistant", "text": "Built WebAudio Rhodes synth in audio/synth.js", "ts": make_dt(2026, 12, 11, 23, 50), "tools": ["write_file", "run_command", "edit_file", "read_file"], "files": ["audio/synth.js", "scripts/normalize.py"]},
            {"role": "user", "text": "Wait let's also render falling golden snow particles on a canvas shader", "ts": make_dt(2026, 12, 12, 0, 15), "tools": [], "files": []},
            {"role": "assistant", "text": "Added particle canvas and fragment shader", "ts": make_dt(2026, 12, 12, 0, 32), "tools": ["write_file", "edit_file"], "files": ["shaders/snow.glsl", "web/deck.html"]},
            {"role": "user", "text": "Ship the custom snowglobe shader and lo-fi audio engine now!", "ts": make_dt(2026, 12, 12, 0, 48), "tools": [], "files": []},
            # Gap > 45 minutes -> Sitting 2 (only 2 human prompts -> should be rejected!)
            {"role": "user", "text": "Morning quick check on the readme typo", "ts": make_dt(2026, 12, 12, 9, 10), "tools": [], "files": []},
            {"role": "assistant", "text": "Fixed typo", "ts": make_dt(2026, 12, 12, 9, 11), "tools": ["edit_file"], "files": ["README.md"]},
            {"role": "user", "text": "Looks good thanks", "ts": make_dt(2026, 12, 12, 9, 12), "tools": [], "files": []},
        ]
        # Daytime low-drift session for score comparison
        s2_events = [
            {"role": "user", "text": "Refactor the database pagination query in our backend module carefully with tests and benchmarks and error handling", "ts": make_dt(2026, 12, 10, 14, 0), "tools": [], "files": []},
            {"role": "assistant", "text": "Done", "ts": make_dt(2026, 12, 10, 14, 5), "tools": ["edit_file"], "files": ["db.py"]},
            {"role": "user", "text": "Update the database pagination query cursor logic", "ts": make_dt(2026, 12, 10, 14, 10), "tools": [], "files": []},
            {"role": "user", "text": "Check the database pagination query offset handling", "ts": make_dt(2026, 12, 10, 14, 15), "tools": [], "files": []},
            {"role": "user", "text": "Verify the database pagination query unit tests pass", "ts": make_dt(2026, 12, 10, 14, 20), "tools": [], "files": []},
        ]
        # Subagent & non-human sessions (MUST be excluded!)
        sub_session = {
            "session_key": "sub-1",
            "harness": "Claude Code",
            "project": "secret-sub",
            "machine": "macpro",
            "is_subagent": True,
            "has_human_prompt": True,
            "timestamps": [make_dt(2026, 12, 11, 23, 0)],
            "user_turns": 5,
            "assistant_turns": 5,
            "tool_calls": 99,
            "files": {"a.py", "b.ts"},
            "events": s1_events[:9],
        }
        auto_session = {
            "session_key": "auto-1",
            "harness": "Codex CLI",
            "project": "cron-bot",
            "machine": "macpro",
            "is_subagent": False,
            "has_human_prompt": False,
            "timestamps": [make_dt(2026, 12, 11, 23, 0)],
            "user_turns": 5,
            "assistant_turns": 5,
            "tool_calls": 99,
            "files": {"a.py"},
            "events": s1_events[:9],
        }

        sessions = {
            "sess-wild": {
                "session_key": "sess-wild",
                "harness": "Claude Code",
                "project": "snowglobe",
                "machine": "macpro",
                "is_subagent": False,
                "has_human_prompt": True,
                "timestamps": [e["ts"] for e in s1_events],
                "user_turns": 7,
                "assistant_turns": 5,
                "tool_calls": 12,
                "files": set(),
                "events": s1_events,
            },
            "sess-calm": {
                "session_key": "sess-calm",
                "harness": "Codex CLI",
                "project": "backend",
                "machine": "macpro",
                "is_subagent": False,
                "has_human_prompt": True,
                "timestamps": [e["ts"] for e in s2_events],
                "user_turns": 4,
                "assistant_turns": 1,
                "tool_calls": 1,
                "files": {"db.py"},
                "events": s2_events,
            },
            "sub-1": sub_session,
            "auto-1": auto_session,
        }

        doc = juicy.build_candidates(sessions, [], 2026, machine="macpro")
        self.assertEqual(doc["version"], 7)
        self.assertIsInstance(doc["seed"], int)
        self.assertEqual(len(doc["arcs"]), 2)
        top = doc["arcs"][0]
        self.assertEqual(top["id"], "arc-01")
        self.assertEqual(top["project"], "snowglobe")
        self.assertEqual(top["human_prompts"], 5)  # Sitting 2 (2 prompts) was split off & rejected!
        self.assertGreater(top["drift"], doc["arcs"][1]["drift"])
        self.assertGreater(top["score"], doc["arcs"][1]["score"])
        self.assertIn("styles.css", top["files"])
        self.assertGreaterEqual(len(top["pivots"]), 2)
        self.assertIn("arc-01", doc["_timelines"])
        self.assertLessEqual(len(doc["_timelines"]["arc-01"]), 12)
        self.assertGreaterEqual(len(doc["_timelines"]["arc-01"]), 4)


class TestQuotesAndStratification(unittest.TestCase):
    def test_self_idf_wit_month_stratification_and_dedup(self) -> None:
        prompts = []
        # Populate 40 bland Dec prompts so common words have low IDF and Dec tries to crowd out earlier months
        for i in range(40):
            prompts.append({
                "text": f"Please update the button component layout margin variant number {i} now",
                "words": 10,
                "ts": make_dt(2026, 12, 1 + (i % 20), 15, i % 60),
                "harness": "Claude Code",
                "project": "webapp",
                "session_key": f"dec-{i}",
                "machine": "macpro",
            })
        # Earlier months with vivid quotables
        prompts.extend([
            {
                "text": "Earlier prompt for context before the snowglobe line",
                "words": 8,
                "ts": make_dt(2026, 3, 14, 2, 10),
                "harness": "Claude Code",
                "project": "snowglobe",
                "session_key": "mar-1",
                "machine": "macpro",
            },
            {
                "text": "Wait make it feel less like software and more like a velvet holiday snowglobe!",
                "words": 15,
                "ts": make_dt(2026, 3, 14, 2, 14),
                "harness": "Claude Code",
                "project": "snowglobe",
                "session_key": "mar-1",
                "machine": "macpro",
            },
            # Near-duplicate of the above -> should be deduped by Jaccard >= 0.65
            {
                "text": "Wait make it feel less like software and more like a velvet holiday snowglobe?!",
                "words": 15,
                "ts": make_dt(2026, 3, 14, 2, 15),
                "harness": "Claude Code",
                "project": "snowglobe",
                "session_key": "mar-1",
                "machine": "macpro",
            },
            {
                "text": "Hear me out — what if our terminal gremlin speaks exclusively in haiku?!",
                "words": 13,
                "ts": make_dt(2026, 7, 4, 23, 45),
                "harness": "Antigravity",
                "project": "shell",
                "session_key": "jul-1",
                "machine": "macpro",
            },
            # CLI / code dump -> must be rejected
            {
                "text": "git commit -m 'update' && python3 scripts/run.py --flag=true",
                "words": 8,
                "ts": make_dt(2026, 5, 1, 12, 0),
                "harness": "Claude Code",
                "project": "shell",
                "session_key": "may-1",
                "machine": "macpro",
            },
            {
                "text": "const fn = (a, b) => { return a::b != c && d == e; };",
                "words": 13,
                "ts": make_dt(2026, 5, 1, 12, 5),
                "harness": "Claude Code",
                "project": "shell",
                "session_key": "may-1",
                "machine": "macpro",
            },
        ])

        doc = juicy.build_candidates({}, prompts, 2026, machine="macpro")
        quotes = doc["quotes"]
        self.assertLessEqual(len(quotes), 36)
        months_present = {q["month"] for q in quotes}
        self.assertIn("2026-03", months_present)
        self.assertIn("2026-07", months_present)
        self.assertIn("2026-12", months_present)

        # Vivid quotes should outrank bland prompts
        top_texts = [q["text"] for q in quotes[:3]]
        self.assertTrue(any("velvet holiday snowglobe" in t for t in top_texts))
        self.assertTrue(any("terminal gremlin" in t for t in top_texts))

        # Dedup check: snowglobe appears only once
        snowglobe_hits = [q for q in quotes if "velvet holiday snowglobe" in q["text"]]
        self.assertEqual(len(snowglobe_hits), 1)
        self.assertIn("Earlier prompt for context", snowglobe_hits[0]["before"])

        # CLI & code dumps excluded
        for q in quotes:
            self.assertFalse(q["text"].startswith("git commit"))
            self.assertNotIn("const fn", q["text"])


class TestDumbestAsks(unittest.TestCase):
    def test_all_three_ask_kinds_and_ranking(self) -> None:
        events = [
            # 1. self_own within 4 minutes
            {"role": "user", "text": "Why isn't localhost loading on my phone browser right now?", "ts": make_dt(2026, 12, 12, 1, 30), "tools": [], "files": []},
            {"role": "assistant", "text": "Let's check the firewall rules and bind host.", "ts": make_dt(2026, 12, 12, 1, 31), "tools": ["run_command"], "files": []},
            {"role": "user", "text": "Oh lmao my bad I hadn't started the dev server yet", "ts": make_dt(2026, 12, 12, 1, 34), "tools": [], "files": []},
            # 2. reality_check (assistant gently corrects premise)
            {"role": "user", "text": "Can you install Tailwind and configure PostCSS in this repo?", "ts": make_dt(2026, 12, 12, 15, 0), "tools": [], "files": []},
            {"role": "assistant", "text": "Actually, Tailwind is already installed and configured in postcss.config.js.", "ts": make_dt(2026, 12, 12, 15, 1), "tools": ["read_file"], "files": ["postcss.config.js"]},
            # 3. late_naive standalone 2 AM question
            {"role": "user", "text": "Wait do squirrels actually remember where they hide every single acorn?", "ts": make_dt(2026, 12, 13, 2, 42), "tools": [], "files": []},
            {"role": "assistant", "text": "Mostly through spatial memory and smell!", "ts": make_dt(2026, 12, 13, 2, 43), "tools": [], "files": []},
            # 4. self_own too far apart (>20 min) -> should NOT classify as self_own
            {"role": "user", "text": "Why is the build failing on CI?", "ts": make_dt(2026, 12, 14, 10, 0), "tools": [], "files": []},
            {"role": "assistant", "text": "Checking the logs.", "ts": make_dt(2026, 12, 14, 10, 1), "tools": [], "files": []},
            {"role": "user", "text": "Oh nvm found it later", "ts": make_dt(2026, 12, 14, 10, 45), "tools": [], "files": []},
        ]
        sessions = {
            "s-asks": {
                "session_key": "s-asks",
                "harness": "Claude Code",
                "project": "demo",
                "machine": "macpro",
                "is_subagent": False,
                "has_human_prompt": True,
                "timestamps": [e["ts"] for e in events],
                "user_turns": 6,
                "assistant_turns": 4,
                "tool_calls": 2,
                "files": set(),
                "events": events,
            }
        }
        doc = juicy.build_candidates(sessions, [], 2026, machine="macpro")
        asks = doc["asks"]
        kinds = [a["kind"] for a in asks]
        self.assertEqual(kinds, ["self_own", "reality_check", "late_naive"])
        self.assertEqual(asks[0]["id"], "ask-01")
        self.assertEqual(asks[0]["gap_min"], 4.0)
        self.assertIn("hadn't started", asks[0]["followup"])
        self.assertIn("ask-01", doc["_timelines"])
        self.assertGreaterEqual(len(doc["_timelines"]["ask-01"]), 3)


class TestMirrorThemes(unittest.TestCase):
    def test_multi_week_themes_and_monthly_chapters(self) -> None:
        prompts = [
            # Craft/polish across 4 distinct weeks (Jan, Feb, Mar, Apr)
            {"text": "Make it look cleaner with crisper spacing and contrast on the header", "words": 12, "ts": make_dt(2026, 1, 8, 16, 0), "project": "studio", "session_key": "m1", "machine": "macpro"},
            {"text": "Let's polish the animation feel and tighten the padding by two pixels", "words": 12, "ts": make_dt(2026, 2, 12, 17, 0), "project": "studio", "session_key": "m2", "machine": "macpro"},
            {"text": "Give the glass card a smoother vibe and cleaner contrast overall", "words": 11, "ts": make_dt(2026, 3, 19, 18, 0), "project": "deck", "session_key": "m3", "machine": "macpro"},
            {"text": "One more polish pass so the typography feels super crisp and smooth", "words": 12, "ts": make_dt(2026, 4, 22, 19, 0), "project": "deck", "session_key": "m4", "machine": "macpro"},
            # Multi-model orchestration in only 1 week (should rank below 4-week craft theme!)
            {"text": "Spin up Opus and Gemini subagents in parallel to compare and review", "words": 12, "ts": make_dt(2026, 4, 23, 10, 0), "project": "deck", "session_key": "m5", "machine": "macpro"},
            {"text": "Ask Codex for a second opinion and parallel review on this patch", "words": 12, "ts": make_dt(2026, 4, 23, 11, 0), "project": "deck", "session_key": "m5", "machine": "macpro"},
            {"text": "Delegate to another Opus subagent worker to verify the parallel branch", "words": 11, "ts": make_dt(2026, 4, 23, 12, 0), "project": "deck", "session_key": "m5", "machine": "macpro"},
            {"text": "Compare Claude Sonnet against Gemini on this parallel review task", "words": 10, "ts": make_dt(2026, 4, 23, 13, 0), "project": "deck", "session_key": "m5", "machine": "macpro"},
        ]
        doc = juicy.build_candidates({}, prompts, 2026, machine="macpro")
        mirror = doc["mirror"]
        themes = mirror["themes"]
        self.assertGreaterEqual(len(themes), 2)
        self.assertEqual(themes[0]["id"], "mirror-01")
        self.assertEqual(themes[0]["theme"], "craft_polish")
        self.assertEqual(themes[0]["dimension"], "craft_taste")
        self.assertEqual(themes[0]["weeks_seen"], 4)
        self.assertEqual(themes[0]["pct_of_prompts"], 50.0)
        self.assertEqual(len(themes[0]["sample_quotes"]), 3)
        self.assertIn("4 distinct weeks", themes[0]["evidence"])
        self.assertEqual(themes[1]["id"], "mirror-02")
        self.assertEqual(themes[1]["dimension"], "orchestration_leverage")
        self.assertEqual(len({t["dimension"] for t in themes}), len(themes))

        # Inspect works cleanly for mirror-01.. and lists mirror IDs on missing target
        rep_m1 = juicy.inspect_candidate("mirror-01", doc)
        self.assertIn("=== mirror-01 (Mirror Theme — craft_taste) ===", rep_m1)
        self.assertIn("Relentless Craft & Polish Loop", rep_m1)
        self.assertIn("50.0% of prompts", rep_m1)
        self.assertIn("Sample Quotes (3)", rep_m1)

        rep_m2 = juicy.inspect_candidate("mirror-02", doc)
        self.assertIn("=== mirror-02 (Mirror Theme — orchestration_leverage) ===", rep_m2)

        rep_miss = juicy.inspect_candidate("mirror-99", doc)
        self.assertIn(f"Available mirror ({len(themes)}): mirror-01, mirror-02", rep_miss)

        chapters = mirror["monthly_chapters"]
        self.assertEqual([c["month"] for c in chapters], ["2026-01", "2026-02", "2026-03", "2026-04"])
        self.assertEqual(chapters[0]["top_projects"], ["studio"])
        self.assertEqual(chapters[-1]["prompts"], 5)


class TestMergeAndInspect(unittest.TestCase):
    def test_merge_candidates_dedups_reids_and_preserves_timelines(self) -> None:
        doc_a = {
            "version": 6,
            "year": 2026,
            "machines": ["macpro"],
            "arcs": [
                {
                    "id": "arc-01",
                    "machine": "macpro",
                    "date": "2026-12-11",
                    "start": "23:10",
                    "end": "01:40",
                    "minutes": 150,
                    "project": "wrapped",
                    "harness": "Claude Code",
                    "human_prompts": 14,
                    "total_turns": 30,
                    "tool_calls": 45,
                    "files": ["deck.js", "deck.css"],
                    "drift": 0.85,
                    "score": 12.5,
                    "opening": "Just a quick tweak to the button",
                    "pivots": ["Add spring physics"],
                    "finale": "Ship the snowglobe shader",
                },
            ],
            "quotes": [
                {
                    "id": "q-01",
                    "ts": "2026-02-10 01:15",
                    "date_label": "Feb 10 1:15 AM",
                    "month": "2026-02",
                    "machine": "macpro",
                    "project": "wrapped",
                    "score": 8.2,
                    "text": "Wait make it feel like a velvet holiday snowglobe!",
                    "before": "Let's tune the card",
                },
            ],
            "asks": [
                {
                    "id": "ask-01",
                    "ts": "2026-12-12 01:30",
                    "date_label": "Dec 12 1:30 AM",
                    "machine": "macpro",
                    "project": "wrapped",
                    "kind": "self_own",
                    "ask": "Why isn't localhost loading on my phone?",
                    "reply_gist": "Check your firewall.",
                    "followup": "Oh my bad I hadn't started the server",
                    "gap_min": 3.0,
                    "score": 11.5,
                },
            ],
            "mirror": {
                "themes": [
                    {
                        "theme": "craft_polish",
                        "label": "Relentless Craft & Polish Loop",
                        "weeks_seen": 2,
                        "weeks": ["2026-W06", "2026-W50"],
                        "prompt_count": 10,
                        "sample_quotes": ["Feb 10: Make it look crisper"],
                        "evidence": "10 prompts across 2 distinct weeks.",
                    }
                ],
                "monthly_chapters": [
                    {"month": "2026-02", "prompts": 25, "top_projects": ["wrapped"], "dominant_vibe": "Craft & Polish"}
                ],
            },
            "_timelines": {
                "arc-01": [{"ts": "23:10", "role": "user", "text": "Just a quick tweak", "tools_count": 0}],
                "ask-01": [{"ts": "01:30", "role": "user", "text": "Why isn't localhost loading?", "tools_count": 0}],
            },
        }

        doc_b = {
            "version": 6,
            "year": 2026,
            "machines": ["macbook"],
            "arcs": [
                # Higher-scored arc on macbook -> becomes arc-01, pushing macpro arc to arc-02!
                {
                    "id": "arc-01",
                    "machine": "macbook",
                    "date": "2026-11-20",
                    "start": "23:40",
                    "end": "03:10",
                    "minutes": 210,
                    "project": "synth",
                    "harness": "Antigravity",
                    "human_prompts": 22,
                    "total_turns": 50,
                    "tool_calls": 70,
                    "files": ["synth.py", "audio.rs"],
                    "drift": 0.91,
                    "score": 18.4,
                    "opening": "Quick test to play one sine wave",
                    "pivots": ["Now build a full MIDI sequencer"],
                    "finale": "Export a 3-track lo-fi holiday album",
                },
            ],
            "quotes": [
                # Duplicate of doc_a quote -> must dedup
                {
                    "id": "q-01",
                    "ts": "2026-02-10 01:15",
                    "date_label": "Feb 10 1:15 AM",
                    "month": "2026-02",
                    "machine": "macbook",
                    "project": "wrapped",
                    "score": 8.0,
                    "text": "Wait make it feel like a velvet holiday snowglobe!",
                    "before": "",
                },
                # Unique quote from another month
                {
                    "id": "q-02",
                    "ts": "2026-09-03 23:55",
                    "date_label": "Sep 3 11:55 PM",
                    "month": "2026-09",
                    "machine": "macbook",
                    "project": "synth",
                    "score": 9.1,
                    "text": "Hear me out — what if the synth purrs like a cosmic espresso machine?!",
                    "before": "",
                },
            ],
            "asks": [
                {
                    "id": "ask-01",
                    "ts": "2026-11-21 02:10",
                    "date_label": "Nov 21 2:10 AM",
                    "machine": "macbook",
                    "project": "synth",
                    "kind": "self_own",
                    "ask": "Why is there zero audio output from the speakers?",
                    "reply_gist": "Check your output device.",
                    "followup": "Oops my laptop was muted lol",
                    "gap_min": 2.0,
                    "score": 12.8,
                },
            ],
            "mirror": {
                "themes": [
                    {
                        "theme": "craft_polish",
                        "label": "Relentless Craft & Polish Loop",
                        "weeks_seen": 2,
                        "weeks": ["2026-W36", "2026-W50"],  # W50 overlaps with doc_a -> union = 3 distinct weeks!
                        "prompt_count": 7,
                        "sample_quotes": ["Sep 03: Polish the synth reverb"],
                        "evidence": "7 prompts across 2 distinct weeks.",
                    }
                ],
                "monthly_chapters": [
                    {"month": "2026-02", "prompts": 15, "top_projects": ["synth"], "dominant_vibe": "Midnight Momentum"},
                    {"month": "2026-09", "prompts": 40, "top_projects": ["synth"], "dominant_vibe": "Craft & Polish"},
                ],
            },
            "_timelines": {
                "arc-01": [{"ts": "23:40", "role": "user", "text": "Quick test to play one sine wave", "tools_count": 0}],
                "ask-01": [{"ts": "02:10", "role": "user", "text": "Why is there zero audio output?", "tools_count": 0}],
            },
        }

        merged = juicy.merge_candidates([doc_a, doc_b])
        self.assertEqual(merged["machines"], ["macpro", "macbook"])
        self.assertEqual([a["id"] for a in merged["arcs"]], ["arc-01", "arc-02"])
        self.assertEqual(merged["arcs"][0]["machine"], "macbook")
        self.assertEqual(merged["arcs"][1]["machine"], "macpro")

        # Verify timelines remapped accurately to NEW IDs!
        self.assertIn("sine wave", merged["_timelines"]["arc-01"][0]["text"])
        self.assertIn("quick tweak", merged["_timelines"]["arc-02"][0]["text"])
        self.assertIn("zero audio", merged["_timelines"]["ask-01"][0]["text"])
        self.assertIn("localhost", merged["_timelines"]["ask-02"][0]["text"])

        # Quotes deduped across machines
        self.assertEqual(len(merged["quotes"]), 2)
        self.assertEqual([q["id"] for q in merged["quotes"]], ["q-01", "q-02"])

        # Mirror themes unioned exact ISO weeks (W06, W36, W50 = 3 weeks, 17 prompts)
        th = merged["mirror"]["themes"][0]
        self.assertEqual(th["id"], "mirror-01")
        self.assertEqual(th["dimension"], "craft_taste")
        self.assertEqual(th["weeks_seen"], 3)
        self.assertEqual(th["prompt_count"], 17)
        self.assertAlmostEqual(th["pct_of_prompts"], round(100.0 * 17 / 80, 1), places=1)
        self.assertEqual(len(th["sample_quotes"]), 2)

        # Monthly chapters summed
        feb = [c for c in merged["mirror"]["monthly_chapters"] if c["month"] == "2026-02"][0]
        self.assertEqual(feb["prompts"], 40)

        # Inspect works cleanly on remapped arc, ask, quote, and missing ID
        rep_arc = juicy.inspect_candidate("arc-02", merged)
        self.assertIn("=== arc-02 (Wildest Rabbit Hole) ===", rep_arc)
        self.assertIn("Machine: macpro", rep_arc)
        self.assertIn("[23:10] USER: Just a quick tweak", rep_arc)

        rep_ask = juicy.inspect_candidate("ask-01", merged)
        self.assertIn("=== ask-01 (Dumbest Ask — self_own) ===", rep_ask)
        self.assertIn("laptop was muted", rep_ask)

        rep_quote = juicy.inspect_candidate("q-01", merged)
        self.assertIn("=== q-01 (Real Quote Candidate", rep_quote)
        self.assertIn("cosmic espresso machine", rep_quote)

        rep_missing = juicy.inspect_candidate("arc-99", merged)
        self.assertIn("Candidate 'arc-99' not found", rep_missing)
        self.assertIn("arc-01", rep_missing)
        self.assertIn("ask-01", rep_missing)


class TestBuildWrappedUpgrades(unittest.TestCase):
    def test_strips_merge_state_and_verifies_quotes(self) -> None:
        candidates = {
            "version": 6,
            "arcs": [{"id": "arc-01", "opening": "Nudge button 2px", "finale": "Built a spring engine", "pivots": []}],
            "asks": [{"id": "ask-01", "ask": "Why won't localhost load?", "followup": "Never started server"}],
            "quotes": [
                {"id": "q-01", "text": "Wait make it feel less like software and more like a velvet holiday snowglobe."}
            ],
            "mirror": {"themes": [{"id": "mirror-01", "theme": "craft_polish", "sample_quotes": ["Polish the spacing"]}]},
            "_timelines": {
                "arc-01": [{"ts": "23:10", "role": "user", "text": "Can we add golden confetti too?", "tools_count": 0}]
            },
        }

        # Verified anecdotes (including curly quote normalization and source_id)
        good_anecdotes = {
            "dumbest_ask": {"source_id": "ask-01", "title": "Forgot the dev server", "body": "Debugged localhost before starting it."},
            "rabbit_hole": {"source_id": "arc-01", "title": "The 2px Crusade", "body": "Started as a 2px nudge and ended with spring physics."},
            "unhinged_quote": {
                "source_id": "q-01",
                "quote": "\u201cWait make it feel less like software and more like a velvet holiday snowglobe.\u201d",
                "context": "2:14 AM",
            },
            "hidden_superpower": {
                "source_id": "craft_polish",
                "title": "Relentless Polish",
                "body": "You always close the last 5%.",
                "traits": ["Taste Driven", "Sharp Eye", "Fast Shipper"],
            },
        }
        res_good = build_wrapped.verify_anecdotes(good_anecdotes, candidates)
        levels = {lvl for lvl, _ in res_good}
        self.assertIn("verify", levels)
        self.assertNotIn("warn", levels, f"Unexpected warnings: {res_good}")

        # Unverified fabricated quote + unknown source_id -> warns cleanly without raising
        bad_anecdotes = {
            "rabbit_hole": {"source_id": "arc-99", "title": "X" * 75, "body": "Fine"},
            "unhinged_quote": {"quote": "Totally invented quote that never happened anywhere", "context": "3 AM"},
            "hidden_superpower": {"title": "OK", "body": "OK", "traits": ["Only One"]},
        }
        res_bad = build_wrapped.verify_anecdotes(bad_anecdotes, candidates)
        warns = [msg for lvl, msg in res_bad if lvl == "warn"]
        self.assertTrue(any("not found verbatim" in m for m in warns))
        self.assertTrue(any("arc-99" in m for m in warns))
        self.assertTrue(any("recommended <= 68" in m for m in warns))
        self.assertTrue(any("exactly 3" in m for m in warns))

        # Verify build_html strips _merge_state from embedded DATA_JSON
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            data_path = tmp_path / "wrapped_data.json"
            anec_path = tmp_path / "anecdotes.json"
            cand_path = tmp_path / "candidates.json"
            out_html = tmp_path / "out.html"

            sample_data = {
                "meta": {"year": 2026, "is_demo": True, "harnesses_detected": ["Claude Code"], "sessions_count": 1},
                "headline": {"prompts": 10, "turns": 20, "tool_calls": 5, "tokens_total": 1000, "tokens_in": 400, "tokens_out": 600, "tokens_cache": 0, "war_and_peace_equiv": 0.1, "active_hours": 1.0, "active_days": 1, "longest_streak": 1, "busiest_day": "2026-12-11", "busiest_day_events": 10},
                "_merge_state": {"seen_commit_shas": ["deadbeef1234567890"], "intervals": [[1, 2]]},
                "_internal_debug": "should_never_leak",
            }
            data_path.write_text(json.dumps(sample_data), encoding="utf-8")
            anec_path.write_text(json.dumps(good_anecdotes), encoding="utf-8")
            cand_path.write_text(json.dumps(candidates), encoding="utf-8")

            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "build_wrapped.py"),
                    "--data", str(data_path),
                    "--anecdotes", str(anec_path),
                    "--candidates", str(cand_path),
                    "--no-music",
                    "--out", str(out_html),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f"stderr: {proc.stderr}")
            self.assertIn("[verify]", proc.stderr)
            self.assertIn("unhinged_quote verified verbatim", proc.stderr)

            html_text = out_html.read_text(encoding="utf-8")
            self.assertNotIn("_merge_state", html_text)
            self.assertNotIn("deadbeef1234567890", html_text)
            self.assertNotIn("should_never_leak", html_text)

            # Verify CLI warning path (exits 0 and prints [warn] to stderr)
            bad_anec_path = tmp_path / "bad_anecdotes.json"
            bad_anec_path.write_text(json.dumps(bad_anecdotes), encoding="utf-8")
            proc_warn = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "build_wrapped.py"),
                    "--data", str(data_path),
                    "--anecdotes", str(bad_anec_path),
                    "--candidates", str(cand_path),
                    "--no-music",
                    "--out", str(tmp_path / "out_warn.html"),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_warn.returncode, 0, f"stderr: {proc_warn.stderr}")
            self.assertIn("[warn]", proc_warn.stderr)
            self.assertIn("not found verbatim", proc_warn.stderr)

    def test_empty_inputs_and_sitting_duration_cap(self) -> None:
        empty = juicy.build_candidates({}, [], 2026)
        self.assertEqual(empty["version"], 7)
        self.assertIsInstance(empty["seed"], int)
        self.assertEqual(empty["arcs"], [])
        self.assertEqual(empty["quotes"], [])
        self.assertEqual(empty["asks"], [])
        self.assertEqual(empty["mirror"]["themes"], [])
        self.assertEqual(juicy.merge_candidates([])["arcs"], [])

        # Continuous 12-hour sitting (every 30 min) must cap at <= 600 min per sitting
        marathon = []
        base = make_dt(2026, 12, 1, 8, 0)
        for step in range(25):  # 24 * 30 = 720 min
            ts = base + dt.timedelta(minutes=step * 30)
            marathon.append({
                "role": "user",
                "text": f"Quick step number {step} refining the custom widget module layout",
                "ts": ts,
                "tools": [],
                "files": [],
            })
        doc = juicy.build_candidates(
            {
                "marathon": {
                    "session_key": "marathon",
                    "harness": "Claude Code",
                    "project": "epic",
                    "machine": "macpro",
                    "is_subagent": False,
                    "has_human_prompt": True,
                    "timestamps": [e["ts"] for e in marathon],
                    "user_turns": len(marathon),
                    "assistant_turns": 0,
                    "tool_calls": 0,
                    "files": set(),
                    "events": marathon,
                }
            },
            [],
            2026,
            machine="macpro",
        )
        self.assertGreaterEqual(len(doc["arcs"]), 2)
        for arc in doc["arcs"]:
            self.assertLessEqual(arc["minutes"], 600)


class TestV7WisdomQuotesAndSeedFreshness(unittest.TestCase):
    def test_wisdom_quotes_beat_pedantic_sprite_padding_and_errand_nitpicks(self) -> None:
        prompts = [
            # Hard-hitting builder wisdom quotes (including richer 24-30 word aphorism!)
            {
                "text": "Good tools should feel like an extension of your thinking, not a maze of settings you have to babysit every single morning.",
                "words": 23,
                "ts": make_dt(2026, 4, 10, 1, 15),
                "project": "studio",
                "session_key": "w1",
                "machine": "macpro",
            },
            {
                "text": "At the end of the day, simplicity is never an accident — you earn it by deleting complexity until only what actually matters remains.",
                "words": 25,
                "ts": make_dt(2026, 8, 19, 23, 40),
                "project": "core",
                "session_key": "w2",
                "machine": "macpro",
            },
            # Pedantic sprite/pixel/padding nitpick with rare words trying to hijack self-IDF
            {
                "text": "Make sure the navbar icon pixel fidelity and button padding hex color stay locked at 2px on the navbar.",
                "words": 19,
                "ts": make_dt(2026, 12, 5, 14, 10),
                "project": "ui",
                "session_key": "n1",
                "machine": "macpro",
            },
            # Shopping / hardware-plug errand with rare words
            {
                "text": "Can you check the price and buy a docking station from the store while plugging in the monitor is on sale?",
                "words": 21,
                "ts": make_dt(2026, 11, 2, 16, 20),
                "project": "errands",
                "session_key": "n2",
                "machine": "macpro",
            },
            # Pure micro-edit bug request
            {
                "text": "Can you fix the icon border margin and file a bug screenshot for the tooltip width right now?",
                "words": 18,
                "ts": make_dt(2026, 10, 1, 11, 0),
                "project": "ui",
                "session_key": "n3",
                "machine": "macpro",
            },
        ]

        doc = juicy.build_candidates({}, prompts, 2026, machine="macpro", seed=42)
        quotes = doc["quotes"]
        self.assertGreaterEqual(len(quotes), 5)
        # Top 2 MUST be the two hard-hitting builder wisdom quotes, tagged kind="wisdom"!
        self.assertEqual(quotes[0]["kind"], "wisdom")
        self.assertEqual(quotes[1]["kind"], "wisdom")
        top2 = " ".join(q["text"].lower() for q in quotes[:2])
        self.assertIn("extension of your thinking", top2)
        self.assertIn("simplicity is never an accident", top2)
        # Nitpicks must be demoted below both wisdom quotes
        wisdom_min_score = min(q["score"] for q in quotes[:2])
        nitpick_quotes = [q for q in quotes if "navbar icon" in q["text"].lower() or "docking station" in q["text"].lower() or "tooltip" in q["text"].lower()]
        self.assertEqual(len(nitpick_quotes), 3)
        for nq in nitpick_quotes:
            self.assertLess(nq["score"], wisdom_min_score)
            self.assertEqual(nq["kind"], "wit")

    def test_seed_is_deterministic_and_rotates_secondary_candidates(self) -> None:
        # Build 12 arcs, 30 quotes, 15 asks, and 8 mirror samples with close scores so secondary ranks rotate cleanly
        sessions: dict[str, dict] = {}
        prompts: list[dict] = []
        for i in range(12):
            base = make_dt(2026, 1 + (i % 12), 10, 22, 0)
            evs = [
                {"role": "user", "text": f"Just a quick tweak to module alpha{i} before bedtime", "ts": base, "tools": [], "files": []},
                {"role": "assistant", "text": "Updated alpha module.", "ts": base + dt.timedelta(minutes=2), "tools": ["edit_file"], "files": [f"src/a{i}.py"]},
                {"role": "user", "text": f"Wait let's also add telemetry charts to widget beta{i}", "ts": base + dt.timedelta(minutes=8), "tools": [], "files": []},
                {"role": "assistant", "text": "Added charts.", "ts": base + dt.timedelta(minutes=15), "tools": ["write_file"], "files": [f"web/b{i}.js"]},
                {"role": "user", "text": f"Why isn't the preview server on port {3000 + i} loading right now?", "ts": base + dt.timedelta(minutes=20), "tools": [], "files": []},
                {"role": "assistant", "text": "Checking port binding.", "ts": base + dt.timedelta(minutes=21), "tools": ["run_command"], "files": []},
                {"role": "user", "text": f"Oh lmao my bad I forgot to start the preview server number {i} first", "ts": base + dt.timedelta(minutes=23), "tools": [], "files": []},
                {"role": "user", "text": f"Ship the complete custom synthesizer engine gamma{i} now!", "ts": base + dt.timedelta(minutes=35), "tools": [], "files": []},
            ]
            # Give first 4 arcs higher turn counts so they stay deterministic locks; 5..12 have similar scores
            if i < 4:
                for extra in range(4 - i):
                    evs.append({
                        "role": "user",
                        "text": f"Polish detail round {extra} for flagship project {i} with extra shader glow",
                        "ts": base + dt.timedelta(minutes=40 + extra * 5),
                        "tools": [],
                        "files": [],
                    })
            sk = f"s-{i:02d}"
            sessions[sk] = {
                "session_key": sk,
                "harness": "Claude Code",
                "project": f"proj-{i:02d}",
                "machine": "macpro",
                "is_subagent": False,
                "has_human_prompt": True,
                "timestamps": [e["ts"] for e in evs],
                "user_turns": sum(1 for e in evs if e["role"] == "user"),
                "assistant_turns": sum(1 for e in evs if e["role"] == "assistant"),
                "tool_calls": 3,
                "files": {f"src/a{i}.py", f"web/b{i}.js"},
                "events": evs,
            }

        topics = [
            "astronomy telescopes orbiting lanterns",
            "ceramics pottery kiln glazes",
            "espresso grinders roasting beans",
            "botanical greenhouses winter ferns",
            "origami cranes folded blueprints",
            "vinyl turntables analog warmth",
            "glacier rivers alpine valleys",
            "lighthouse beams foggy harbors",
            "clockwork gears brass pendulums",
            "calligraphy brushes walnut ink",
            "sailboats compasses midnight tides",
            "woodworking chisels cedar shavings",
            "symphony cellos velvet acoustics",
            "typography kerning letterpress blocks",
            "cartography atlases mountain ridges",
            "beekeeping honeycombs clover meadows",
            "stargazing observatories meteor showers",
            "stained glass cathedrals amber light",
            "bicycle frames titanium welds",
            "archival libraries leather bindings",
            "solstice bonfires cedar smoke",
            "kinetic sculptures copper wire",
            "mountain railways snowbound bridges",
            "fountain pens emerald nibs",
            "acoustic guitars spruce soundboards",
            "tidal pools coral anemones",
            "paper lanterns autumn courtyards",
            "polaroid film silver halide",
            "canyon echoes desert twilight",
            "northern lights frozen fjords",
        ]
        for i in range(30):
            ts = make_dt(2026, 1 + (i % 12), 1 + (i % 25), 23, i % 59)
            prompts.append({
                "text": f"Honestly great design always respects simple craft like {topics[i]}!",
                "words": 12,
                "ts": ts,
                "project": f"proj-{i % 8:02d}",
                "session_key": f"q-sess-{i}",
                "machine": "macpro",
            })
            # Add distinct-date mirror polish samples so sample_quotes pool > 3
            if i < 8:
                prompts.append({
                    "text": f"Let's polish the visual layout contrast for {topics[i]} so it feels smooth",
                    "words": 14,
                    "ts": make_dt(2026, 1 + i, 5 + i, 18, 0),
                    "project": f"proj-{i:02d}",
                    "session_key": f"m-sess-{i}",
                    "machine": "macpro",
                })

        doc_a1 = juicy.build_candidates(sessions, prompts, 2026, machine="macpro", seed=101)
        doc_a2 = juicy.build_candidates(sessions, prompts, 2026, machine="macpro", seed=101)
        doc_b = juicy.build_candidates(sessions, prompts, 2026, machine="macpro", seed=909)

        # Identical seed -> 100% deterministic output
        self.assertEqual(doc_a1, doc_a2)
        self.assertEqual(doc_a1["seed"], 101)
        self.assertEqual(doc_b["seed"], 909)

        # Top-4 arcs stay locked across seeds; secondary arcs rotate!
        self.assertEqual([a["project"] for a in doc_a1["arcs"][:4]], [a["project"] for a in doc_b["arcs"][:4]])
        self.assertNotEqual([a["project"] for a in doc_a1["arcs"][4:]], [a["project"] for a in doc_b["arcs"][4:]])

        # Every emitted arc and ask MUST have a _timelines entry
        for arc in doc_a1["arcs"]:
            self.assertIn(arc["id"], doc_a1["_timelines"])
            self.assertGreater(len(doc_a1["_timelines"][arc["id"]]), 0)
        for ask in doc_a1["asks"]:
            self.assertIn(ask["id"], doc_a1["_timelines"])
            self.assertGreater(len(doc_a1["_timelines"][ask["id"]]), 0)

        # Secondary quotes & mirror sample_quotes rotate across seeds
        self.assertNotEqual([q["text"] for q in doc_a1["quotes"][5:]], [q["text"] for q in doc_b["quotes"][5:]])
        craft_a = [t for t in doc_a1["mirror"]["themes"] if t["theme"] == "craft_polish"][0]
        craft_b = [t for t in doc_b["mirror"]["themes"] if t["theme"] == "craft_polish"][0]
        self.assertNotEqual(craft_a["sample_quotes"], craft_b["sample_quotes"])

    def test_v7_top3_anecdotes_verification_and_mirror_prefix(self) -> None:
        candidates = {
            "version": 7,
            "seed": 42,
            "arcs": [
                {"id": "arc-01", "opening": "Nudge button 2px", "finale": "Built spring engine", "pivots": []},
                {"id": "arc-02", "opening": "Test one sine wave", "finale": "Shipped lo-fi album", "pivots": []},
                {"id": "arc-03", "opening": "Pretty git log", "finale": "Live telemetry chart", "pivots": []},
            ],
            "asks": [
                {"id": "ask-01", "ask": "Why won't localhost load?", "followup": "Never started server"},
                {"id": "ask-02", "ask": "Install Tailwind please", "followup": "Already installed"},
                {"id": "ask-03", "ask": "No audio from speakers", "followup": "Laptop was muted"},
            ],
            "quotes": [
                {"id": "q-01", "kind": "wisdom", "text": "Good tools should feel like an extension of your thinking, not a maze of settings."},
                {"id": "q-02", "kind": "wit", "text": "Wait make it feel less like software and more like a velvet holiday snowglobe."},
                {"id": "q-03", "kind": "wisdom", "text": "If a feature takes a paragraph to explain, we haven't finished designing it yet."},
            ],
            "mirror": {"themes": [{"id": "mirror-01", "theme": "craft_polish", "sample_quotes": ["Polish the spacing"]}]},
            "_timelines": {},
        }

        v7_good = {
            "dumbest_ask": {
                "winner": {
                    "source_id": "ask-01",
                    "title": "Debugged localhost before starting it",
                    "body": "At 1:40 AM you audited CORS headers, LAN bindings, and firewall rules for 14 full minutes before admitting you had never actually started the dev server.",
                },
                "runner_ups": [
                    {"source_id": "ask-02", "title": "Asked to install Tailwind twice", "body": "We gently pointed at tailwind.config.ts sitting in the repo since March."},
                    {"source_id": "ask-03", "title": "Blamed WebAudio while muted", "body": "Audited gain nodes at 2 AM before noticing the laptop mute LED."},
                ],
            },
            "rabbit_hole": {
                "winner": {
                    "source_id": "arc-01",
                    "title": "The Great 3 AM Padding Crusade",
                    "body": "Started at 11:14 PM as a quick 2px button nudge and snowballed 94 turns later into a spring physics engine, falling snow shader, and three lo-fi tracks.",
                },
                "runner_ups": [
                    {"source_id": "arc-02", "title": "Sine wave to full jukebox", "body": "Opened a 5-minute audio check and shipped a synth album by 3 AM."},
                    {"source_id": "arc-03", "title": "Git alias to telemetry app", "body": "Wanted prettier commit logs and built a live terminal dashboard."},
                ],
            },
            "unhinged_quote": {
                "winner": {
                    "source_id": "q-01",
                    "quote": "Good tools should feel like an extension of your thinking, not a maze of settings.",
                    "context": "Dropped at 1:18 AM while cutting 40 toggles down to one default",
                },
                "runner_ups": [
                    {"source_id": "q-02", "quote": "Wait make it feel less like software and more like a velvet holiday snowglobe.", "context": "2:17 AM polish pass"},
                    {"source_id": "q-03", "quote": "If a feature takes a paragraph to explain, we haven't finished designing it yet.", "context": "Mid-refactor"},
                ],
            },
            "hidden_superpower": {
                "source_id": "mirror-01",
                "title": "Relentless Taste Calibration",
                "body": "You never stop at 'technically works' — you always stay to close the last 5% that makes software feel alive.",
                "traits": ["Taste Driven", "Sharp Eye", "Fast Shipper"],
            },
        }
        res_good = build_wrapped.verify_anecdotes(v7_good, candidates)
        warns_good = [m for lvl, m in res_good if lvl == "warn"]
        verifies_good = [m for lvl, m in res_good if lvl == "verify"]
        self.assertEqual(warns_good, [], f"Unexpected warnings on valid v7 anecdotes: {warns_good}")
        self.assertTrue(any("unhinged_quote.winner verified verbatim" in m for m in verifies_good))
        self.assertTrue(any("unhinged_quote.runner_ups[0] verified verbatim" in m for m in verifies_good))
        self.assertTrue(any("unhinged_quote.runner_ups[1] verified verbatim" in m for m in verifies_good))
        self.assertTrue(any("hidden_superpower.source_id 'mirror-01' matched" in m for m in verifies_good))

        # Test catching a fabricated runner-up quote, bad runner-up source_id, and over-length runner-up body
        v7_bad = {
            "dumbest_ask": {
                "winner": {"source_id": "ask-01", "title": "OK", "body": "B" * 370},
                "runner_ups": [
                    {"source_id": "ask-99", "title": "Bad ID", "body": "R" * 190},
                ],
            },
            "unhinged_quote": {
                "winner": {"source_id": "q-01", "quote": "Good tools should feel like an extension of your thinking, not a maze of settings.", "context": "OK"},
                "runner_ups": [
                    {"source_id": "q-02", "quote": "Totally paraphrased fake runner-up quote", "context": "OK"},
                ],
            },
        }
        res_bad = build_wrapped.verify_anecdotes(v7_bad, candidates)
        warns_bad = [m for lvl, m in res_bad if lvl == "warn"]
        self.assertTrue(any("dumbest_ask.winner.body" in m and "360" in m for m in warns_bad))
        self.assertTrue(any("dumbest_ask.runner_ups[0].body" in m and "180" in m for m in warns_bad))
        self.assertTrue(any("ask-99" in m for m in warns_bad))
        self.assertTrue(any("unhinged_quote.runner_ups[0] was not found verbatim" in m for m in warns_bad))

    def test_mirror_insights_verification_elves_and_legacy_compat(self) -> None:
        # ELVES & MATTES include mirror-2 and mirror-3 right after mirror
        m_idx = build_wrapped.ELVES.index("mirror")
        self.assertEqual(build_wrapped.ELVES[m_idx : m_idx + 3], ("mirror", "mirror-2", "mirror-3"))
        self.assertEqual(build_wrapped.MATTES[m_idx : m_idx + 3], ("mirror", "mirror-2", "mirror-3"))

        candidates = {
            "version": 7,
            "seed": 7,
            "arcs": [],
            "asks": [],
            "quotes": [],
            "mirror": {
                "total_prompts": 200,
                "themes": [
                    {
                        "id": "mirror-01",
                        "theme": "craft_polish",
                        "dimension": "craft_taste",
                        "label": "Relentless Craft & Polish Loop",
                        "weeks_seen": 5,
                        "prompt_count": 40,
                        "pct_of_prompts": 20.0,
                        "sample_quotes": ["Feb 10: Polish the contrast and spacing"],
                    },
                    {
                        "id": "mirror-02",
                        "theme": "multi_model_orchestration",
                        "dimension": "orchestration_leverage",
                        "label": "Multi-Model Orchestration",
                        "weeks_seen": 4,
                        "prompt_count": 30,
                        "pct_of_prompts": 15.0,
                        "sample_quotes": ["Mar 12: Spin up parallel subagents to review"],
                    },
                    {
                        "id": "mirror-03",
                        "theme": "persistence_comeback",
                        "dimension": "persistence_recovery",
                        "label": "Comeback Persistence",
                        "weeks_seen": 6,
                        "prompt_count": 50,
                        "pct_of_prompts": 25.0,
                        "sample_quotes": ["Apr 04: Still not quite there, let's verify one more time"],
                    },
                ],
                "monthly_chapters": [],
            },
            "_timelines": {},
        }

        good_mirror = {
            "mirror_insights": [
                {
                    "source_id": "mirror-01",
                    "kicker": "What you don't notice",
                    "title": "Relentless Taste Calibration",
                    "body": "Across five separate weeks you returned for one final polish pass after everything already worked, chasing the last 5% that turns a utility into something memorable.",
                    "traits": ["Taste Driven", "Visual Eye", "Last-5% Finisher"],
                },
                {
                    "source_id": "multi_model_orchestration",
                    "kicker": "How you solve hard problems",
                    "title": "Routing Work Like a Pit Crew",
                    "body": "Instead of arguing with one model in circles, you dispatch parallel second opinions and combine strengths across harnesses without losing momentum.",
                    "traits": ["Multi-Model Lead", "Parallel Thinker", "Systems Leverage"],
                },
                {
                    "source_id": "Comeback Persistence",
                    "kicker": "Your quiet builder rhythm",
                    "title": "Calm Stubbornness Under Fire",
                    "body": "Fifty prompts across six distinct weeks show the same pattern: when a build breaks late at night, you never rage quit — you isolate, verify, and ship.",
                    "traits": ["Comeback Grit", "Calm Debugger", "Steady Finisher"],
                },
            ],
            "hidden_superpower": {
                "source_id": "mirror",
                "title": "Relentless Taste Calibration",
                "body": "You always close the last 5% gap between functional and unforgettable.",
                "traits": ["Taste Driven", "Visual Eye", "Last-5% Finisher"],
            },
        }
        res_ok = build_wrapped.verify_anecdotes(good_mirror, candidates)
        warns_ok = [m for lvl, m in res_ok if lvl == "warn"]
        verifies_ok = [m for lvl, m in res_ok if lvl == "verify"]
        self.assertEqual(warns_ok, [], f"Unexpected warnings: {warns_ok}")
        self.assertTrue(any("mirror_insights[0].source_id 'mirror-01' matched" in m for m in verifies_ok))
        self.assertTrue(any("mirror_insights[1].source_id 'multi_model_orchestration' matched" in m for m in verifies_ok))
        self.assertTrue(any("mirror_insights[2].source_id 'Comeback Persistence' matched" in m for m in verifies_ok))
        self.assertTrue(any("hidden_superpower.source_id 'mirror' matched" in m for m in verifies_ok))

        # Test warnings: fewer than 3 items, bad source_id, kicker/title/body overflow, wrong traits count
        bad_mirror = {
            "mirror_insights": [
                {
                    "source_id": "nonexistent_theme",
                    "kicker": "K" * 40,
                    "title": "T" * 72,
                    "body": "B" * 350,
                    "traits": ["Only One", "Only Two"],
                }
            ]
        }
        res_bad = build_wrapped.verify_anecdotes(bad_mirror, candidates)
        warns_bad = [m for lvl, m in res_bad if lvl == "warn"]
        self.assertTrue(any("recommended 3 distinct insights" in m for m in warns_bad))
        self.assertTrue(any("mirror_insights[0].kicker" in m and "36" in m for m in warns_bad))
        self.assertTrue(any("mirror_insights[0].title" in m and "68" in m for m in warns_bad))
        self.assertTrue(any("mirror_insights[0].body" in m and "340" in m for m in warns_bad))
        self.assertTrue(any("mirror_insights[0].traits" in m and "exactly 3" in m for m in warns_bad))
        self.assertTrue(any("nonexistent_theme" in m for m in warns_bad))

        # Backwards compatibility: legacy hidden_superpower alone still passes cleanly
        legacy_only = {
            "hidden_superpower": {
                "source_id": "craft_polish",
                "title": "Relentless Polish",
                "body": "You always close the last 5%.",
                "traits": ["Taste Driven", "Sharp Eye", "Fast Shipper"],
            }
        }
        res_legacy = build_wrapped.verify_anecdotes(legacy_only, candidates)
        self.assertEqual([m for lvl, m in res_legacy if lvl == "warn"], [])
        self.assertTrue(any("hidden_superpower.source_id 'craft_polish' matched" in m for lvl, m in res_legacy if lvl == "verify"))


class TestVoiceCandidatesAndPromptingDna(unittest.TestCase):
    def test_voice_extraction_merge_and_inspect(self) -> None:
        prompts_a = [
            {"text": "Yeah let's look at my screen and make it feel crisper", "words": 10, "ts": make_dt(2026, 5, 1, 10, 0), "project": "ui", "session_key": "va1", "machine": "box-a"},
            {"text": "Okay so can you look at my screen and check the contrast?", "words": 11, "ts": make_dt(2026, 5, 1, 10, 5), "project": "ui", "session_key": "va1", "machine": "box-a"},
            {"text": "Hey can you run these workers in parallel and polish the layout?", "words": 12, "ts": make_dt(2026, 5, 2, 11, 0), "project": "ui", "session_key": "va2", "machine": "box-a"},
            {"text": "Um actually I think we should make it feel smoother now", "words": 10, "ts": make_dt(2026, 5, 2, 11, 5), "project": "ui", "session_key": "va2", "machine": "box-a"},
        ]
        prompts_b = [
            {"text": "Yeah let's look at my screen and run tests in parallel", "words": 11, "ts": make_dt(2026, 6, 1, 14, 0), "project": "app", "session_key": "vb1", "machine": "box-b"},
            {"text": "Okay so strip it down and ship it cleanly!", "words": 9, "ts": make_dt(2026, 6, 1, 14, 5), "project": "app", "session_key": "vb1", "machine": "box-b"},
            {"text": "Um actually strip it down and ship it right away", "words": 10, "ts": make_dt(2026, 6, 2, 15, 0), "project": "app", "session_key": "vb2", "machine": "box-b"},
        ]
        doc_a = juicy.build_candidates({}, prompts_a, 2026, machine="box-a", seed=11)
        doc_b = juicy.build_candidates({}, prompts_b, 2026, machine="box-b", seed=22)

        voice_a = doc_a["voice"]
        self.assertEqual(voice_a["total_prompts"], 4)
        phrases_a = {p["phrase"]: p["count"] for p in voice_a["phrases"]}
        self.assertEqual(phrases_a.get("look at my screen"), 2)
        self.assertEqual(phrases_a.get("make it feel"), 2)
        for bad in ("yeah let's", "okay so", "can you", "hey can", "um actually", "i think"):
            self.assertNotIn(bad, phrases_a)
        self.assertAlmostEqual(voice_a["dna"]["directive_pct"], 50.0, places=1)
        self.assertAlmostEqual(voice_a["dna"]["short_burst_pct"], 100.0, places=1)

        merged = juicy.merge_candidates([doc_a, doc_b], seed=33)
        mv = merged["voice"]
        self.assertEqual(mv["total_prompts"], 7)
        m_phrases = {p["phrase"]: p["count"] for p in mv["phrases"]}
        self.assertLessEqual(len(mv["phrases"]), 12)
        self.assertEqual(m_phrases.get("look at my screen"), 3)
        self.assertEqual(m_phrases.get("in parallel"), 2)
        self.assertEqual(m_phrases.get("strip it down"), 2)
        self.assertEqual(m_phrases.get("ship it"), 2)
        # 5 directives, 2 questions across 7 total -> 71.4%
        self.assertAlmostEqual(mv["dna"]["directive_pct"], 71.4, places=1)
        self.assertEqual(len(mv["dna"]["traits"]), 3)

        rep_voice = juicy.inspect_candidate("voice", merged)
        self.assertIn("=== voice (Prompting DNA & Signature Directives) ===", rep_voice)
        self.assertIn("look at my screen", rep_voice)
        self.assertIn("71.4% directives", rep_voice)

    def test_build_wrapped_validates_optional_prompting_dna_gently(self) -> None:
        candidates = {
            "version": 7,
            "seed": 1,
            "arcs": [],
            "asks": [],
            "quotes": [],
            "mirror": {"themes": [], "monthly_chapters": []},
            "voice": {
                "total_prompts": 50,
                "avg_words": 23.4,
                "median_words": 18,
                "phrases": [
                    {"phrase": "look at my screen", "count": 42},
                    {"phrase": "make it feel", "count": 31},
                    {"phrase": "in parallel", "count": 24},
                    {"phrase": "ship it", "count": 19},
                ],
                "dna": {"directive_pct": 74.0, "question_pct": 26.0, "traits": []},
            },
            "_timelines": {},
        }

        # Omitting prompting_dna produces zero warnings and never crashes
        res_empty = build_wrapped.verify_anecdotes({}, candidates)
        self.assertEqual(res_empty, [])

        # Valid prompting_dna verifies cleanly against candidates["voice"]
        good_pdna = {
            "prompting_dna": {
                "style_title": "Visual-First Director",
                "roast": "You treat screenshots as unit tests and steer in 23-word bursts until the vibe clicks.",
                "phrases": [
                    {"phrase": "look at my screen", "count": 42, "note": "your real test suite"},
                    {"phrase": "make it feel", "count": 31, "note": "vibes-driven QA"},
                    {"phrase": "in parallel", "count": 24, "note": "never waits in line"},
                    {"phrase": "ship it", "count": 19, "note": "when the spark lands"},
                ],
            }
        }
        res_good = build_wrapped.verify_anecdotes(good_pdna, candidates)
        warns_good = [m for lvl, m in res_good if lvl == "warn"]
        verifies_good = [m for lvl, m in res_good if lvl == "verify"]
        self.assertEqual(warns_good, [], f"Unexpected warnings: {warns_good}")
        self.assertEqual(len(verifies_good), 4)

        # Filler phrase + over-length roast + over-length style_title warn gently without crashing
        bad_pdna = {
            "prompting_dna": {
                "style_title": "A" * 45,
                "roast": "R" * 150,
                "phrases": [
                    {"phrase": "okay so", "count": 99, "note": "filler"},
                    {"phrase": "not in candidates phrase", "count": 5, "note": "N" * 70},
                ],
            }
        }
        res_bad = build_wrapped.verify_anecdotes(bad_pdna, candidates)
        warns_bad = [m for lvl, m in res_bad if lvl == "warn"]
        self.assertTrue(any("style_title" in m and "40" in m for m in warns_bad))
        self.assertTrue(any("roast" in m and "140" in m for m in warns_bad))
        self.assertTrue(any("conversational filler" in m for m in warns_bad))
        self.assertTrue(any("not found in candidates.voice" in m for m in warns_bad))
        self.assertTrue(any("recommended <= 64" in m for m in warns_bad))



class TestV23QuestionsAndMirrorThemes(unittest.TestCase):
    @staticmethod
    def _is_question(text: str) -> bool:
        counts = juicy.empty_dna_counts()
        juicy.accumulate_dna_counts(counts, text)
        return counts["questions"] == 1

    def test_questions_without_a_question_mark(self) -> None:
        for t in (
            "how do I fix the borrow checker error", "what is the best way to batch inserts", "why does the build fail in CI",
            "where is the config loaded", "when does the cron run", "which crate is smaller", "who owns this buffer",
            "can you explain lifetimes", "could you check the logs", "should we use a queue", "do you think this is fine",
            "does it handle utf8", "is there a faster allocator", "are we leaking memory", "would this deadlock",
            "ok so what\u2019s the difference",
        ):
            self.assertTrue(self._is_question(t), t)
        for t in (
            "when the build finishes, deploy it", "what I want is a smaller binary", "fix the borrow checker error",
            "where possible use iterators", "do the migration now", "would love a dark mode", "whichever is faster",
        ):
            self.assertFalse(self._is_question(t), t)

    def _themes(self, text: str) -> set[str]:
        doc = juicy.build_candidates(
            {}, [{"text": text, "words": len(text.split()), "ts": make_dt(2026, 5, 5, 14), "project": "p", "session_key": "s", "machine": "m"}],
            2026, machine="m",
        )
        return {t["theme"] for t in doc["mirror"]["themes"]}

    def test_backend_prompts_get_backend_themes(self) -> None:
        self.assertEqual(self._themes("sqlx offline mode fails in CI"), {"backend_data", "debugging_rigor"})
        self.assertEqual(self._themes("why is the release binary 40 MB"), {"systems_performance"})
        self.assertEqual(self._themes("schema design for the orders table"), {"backend_data"})
        self.assertEqual(self._themes("the worker pool deadlocks under load"), {"systems_performance"})
        self.assertIn("shipping_oss", self._themes("open source it with a readme new users can follow"))
        self.assertIn("simplicity_empathy", self._themes("make setup one-click and easy to use"))
        self.assertIn("visual_taste", self._themes("look at my screen, the header design is off"))

    def test_no_personal_words_in_shipped_scripts(self) -> None:
        for name in ("scan.py", "juicy.py"):
            src = (ROOT / "scripts" / name).read_text(encoding="utf-8").lower()
            for word in ("mo" + "ogle", "thunder" + "bolt", "bo" + "ss"):
                self.assertNotIn(word, src, name)


if __name__ == "__main__":
    unittest.main()
