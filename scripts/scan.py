#!/usr/bin/env python3
"""
Agent Wrapped 2026 — 100% Local, Zero-Dependency Agent Activity Scanner.

Scans local coding-agent logs (Claude Code, Codex CLI, Antigravity, Gemini CLI,
T3 Code, OpenCode, Cursor, Cline, Roo Code, Aider, Pi, OpenClaw) and local git
repositories to produce a structured wrapped_data.json — nothing ever leaves
your machine.
"""
from __future__ import annotations

import argparse
import bisect
import collections
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import inspect
import json
import math
import os
import random
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import urllib.parse
from pathlib import Path
from typing import Any

try:
    from compression import zstd as _stdlib_zstd  # Python 3.14+ stdlib
except ImportError:  # pragma: no cover
    _stdlib_zstd = None  # type: ignore[assignment]

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore[assignment,misc]
    ZoneInfoNotFoundError = Exception  # type: ignore[assignment,misc]

# Allow sibling imports (scripts/juicy.py) regardless of working directory.
_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

try:
    from juicy import (
        SENSITIVE_HIGHLIGHT_RE,
        accumulate_dna_counts as _juicy_accumulate_dna_counts,
        build_candidates as _juicy_build_candidates,
        empty_dna_counts as _juicy_empty_dna_counts,
        extract_builder_phrases as _juicy_extract_builder_phrases,
        inspect_candidate as _juicy_inspect_candidate,
        merge_candidates as _juicy_merge_candidates,
        rank_builder_phrases as _juicy_rank_builder_phrases,
        scrub_pii,
        synthesize_dna as _juicy_synthesize_dna,
    )

    _HAS_JUICY = True
except ImportError:
    _HAS_JUICY = False

    def _juicy_empty_dna_counts() -> dict[str, int]:
        return {
            "total": 0, "directives": 0, "questions": 0, "visual": 0,
            "short_burst": 0, "long_spec": 0, "polish": 0, "parallel": 0,
        }

    def _juicy_accumulate_dna_counts(counts: dict[str, int], text: str, word_count: int | None = None) -> None:
        t = (text or "").strip()
        if not t:
            return
        wc = int(word_count) if word_count is not None else len(t.split())
        counts["total"] = int(counts.get("total", 0)) + 1
        if t.rstrip().endswith("?"):
            counts["questions"] = int(counts.get("questions", 0)) + 1
        else:
            counts["directives"] = int(counts.get("directives", 0)) + 1
        if 1 <= wc <= 12:
            counts["short_burst"] = int(counts.get("short_burst", 0)) + 1
        if wc >= 80:
            counts["long_spec"] = int(counts.get("long_spec", 0)) + 1

    def _juicy_synthesize_dna(counts: dict[str, Any] | None) -> dict[str, Any]:
        c = counts or {}
        tot = int(c.get("total") or 0)
        if tot <= 0:
            return {
                "directive_pct": 0.0, "question_pct": 0.0, "visual_pct": 0.0,
                "short_burst_pct": 0.0, "long_spec_pct": 0.0, "polish_pct": 0.0,
                "parallel_pct": 0.0, "traits": [],
            }
        dp = round(100.0 * int(c.get("directives") or 0) / tot, 1)
        return {
            "directive_pct": dp,
            "question_pct": round(max(0.0, 100.0 - dp), 1),
            "visual_pct": round(100.0 * int(c.get("visual") or 0) / tot, 1),
            "short_burst_pct": round(100.0 * int(c.get("short_burst") or 0) / tot, 1),
            "long_spec_pct": round(100.0 * int(c.get("long_spec") or 0) / tot, 1),
            "polish_pct": round(100.0 * int(c.get("polish") or 0) / tot, 1),
            "parallel_pct": round(100.0 * int(c.get("parallel") or 0) / tot, 1),
            "traits": [],
        }

    def _juicy_extract_builder_phrases(text: str) -> set[str]:
        return set()

    def _juicy_rank_builder_phrases(
        phrase_counts: dict[str, int] | collections.Counter[str],
        top_n: int = 5,
        min_count: int = 2,
    ) -> list[dict[str, Any]]:
        out = [
            {"phrase": k, "count": int(v)}
            for k, v in collections.Counter(phrase_counts).most_common(top_n)
            if int(v) >= min_count
        ]
        return out

    def scrub_pii(text: str) -> str:
        """Scrub secrets, emails, URLs, IPs, addresses, phone numbers, and home paths so prompt samples stay X-safe."""
        s = re.sub(r"https?://\S+", "[url]", text)
        s = re.sub(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b", "[email]", s)
        s = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b", "[ip]", s)
        s = re.sub(r"/(?:Users|home)/[^/\s]+", "~", s)
        s = re.sub(r"\b(?:sk-|ghp_|gho_|xoxb-|AIza|AKIA)[A-Za-z0-9_\-]{12,}\b", "[secret]", s)
        s = re.sub(r"\b[0-9a-f]{32,}\b", "[id]", s, flags=re.I)
        s = re.sub(r"\b\d{3}-\d{2}-\d{4}\b", "[redacted]", s)
        s = re.sub(r"\b(?:\+?\d{1,2}[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b", "[phone]", s)
        s = re.sub(
            r"\b\d{1,5}\s+[A-Za-z][A-Za-z0-9 .'-]{1,28}\s+(?:Ave|Avenue|St|Street|Rd|Road|Blvd|Boulevard|Dr|Drive|Ln|Lane|Ct|Court|Way|Pl|Place|Pkwy|Parkway|Cir|Circle|Ter|Terrace)\b\.?",
            "[address]",
            s,
            flags=re.I,
        )
        s = re.sub(r"\$\s*\d[\d,]*(?:\.\d+)?(?:\s*[kKmMbB])?\b", "[amount]", s)
        return re.sub(r"\s+", " ", s).strip()

    SENSITIVE_HIGHLIGHT_RE = re.compile(
        r"\b(mortgage|loan|escrow|down payment|bank account|routing number|credit score|tax return|social security|ssn|password|passphrase|seed phrase|private key|diagnosis|prescription|realtor|appraisal|wire transfer|net worth|income|renovation|renovations|my address|the address)\b",
        re.I,
    )

    def _juicy_build_candidates(collector: Any, seed: int | None = None) -> dict[str, Any]:
        return collector._fallback_highlights()

    def _juicy_merge_candidates(docs: list[dict[str, Any]], seed: int | None = None) -> dict[str, Any]:
        merged: dict[str, Any] = {}
        for doc in docs:
            if not isinstance(doc, dict):
                continue
            for k, v in doc.items():
                if isinstance(v, list):
                    merged.setdefault(k, []).extend(v)
                elif k not in merged:
                    merged[k] = v
        return merged

    def _juicy_inspect_candidate(target_id: str, doc: dict[str, Any]) -> str:
        for bucket in ("arcs", "asks", "quotes", "mirror"):
            for item in doc.get(bucket) or []:
                if isinstance(item, dict) and str(item.get("id")) == str(target_id):
                    return json.dumps(item, indent=2)
        return f"Candidate {target_id} not found."


YEAR_DEFAULT = 2026

# Curated rotation of universally recognized super-long books & series (~1.33 tokens/word).
# Mega-books are preferred whenever total tokens >= 1.5x; shorter classics cover smaller totals
# so casual users still get a punchy >= 1x comparison.
BOOK_COMPARISONS: tuple[dict[str, Any], ...] = (
    {
        "title": "War and Peace",
        "short_title": "War and Peace",
        "unit": "copies of War and Peace",
        "quip_plural": "War and Peaces",
        "words": 587_287,
        "tokens_per_copy": 780_000,
        "tier": "mega",
    },
    {
        "title": "The Lord of the Rings",
        "short_title": "Lord of the Rings",
        "unit": "copies of The Lord of the Rings",
        "quip_plural": "Lord of the Rings trilogies",
        "words": 481_103,
        "tokens_per_copy": 640_000,
        "tier": "mega",
    },
    {
        "title": "the entire Harry Potter series",
        "short_title": "Harry Potter",
        "unit": "full sets of the Harry Potter series",
        "quip_plural": "Harry Potter box sets",
        "words": 1_084_170,
        "tokens_per_copy": 1_440_000,
        "tier": "mega",
    },
    {
        "title": "Les Misérables",
        "short_title": "Les Misérables",
        "unit": "copies of Les Misérables",
        "quip_plural": "copies of Les Misérables",
        "words": 530_982,
        "tokens_per_copy": 705_000,
        "tier": "mega",
    },
    {
        "title": "The Count of Monte Cristo",
        "short_title": "Monte Cristo",
        "unit": "copies of The Count of Monte Cristo",
        "quip_plural": "Counts of Monte Cristo",
        "words": 464_162,
        "tokens_per_copy": 618_000,
        "tier": "mega",
    },
    {
        "title": "the Complete Works of Shakespeare",
        "short_title": "Complete Shakespeare",
        "unit": "copies of the Complete Works of Shakespeare",
        "quip_plural": "Complete Shakespeares",
        "words": 884_421,
        "tokens_per_copy": 1_180_000,
        "tier": "mega",
    },
    {
        "title": "the Bible",
        "short_title": "the Bible",
        "unit": "copies of the Bible",
        "quip_plural": "Bibles",
        "words": 783_137,
        "tokens_per_copy": 1_040_000,
        "tier": "mega",
    },
    {
        "title": "A Song of Ice and Fire",
        "short_title": "A Song of Ice and Fire",
        "unit": "full runs of A Song of Ice and Fire",
        "quip_plural": "Songs of Ice and Fire",
        "words": 1_736_054,
        "tokens_per_copy": 2_310_000,
        "tier": "mega",
    },
    {
        "title": "Infinite Jest",
        "short_title": "Infinite Jest",
        "unit": "copies of Infinite Jest",
        "quip_plural": "Infinite Jests",
        "words": 483_994,
        "tokens_per_copy": 645_000,
        "tier": "mega",
    },
    {
        "title": "Moby-Dick",
        "short_title": "Moby-Dick",
        "unit": "copies of Moby-Dick",
        "quip_plural": "Moby-Dicks",
        "words": 209_117,
        "tokens_per_copy": 278_000,
        "tier": "classic",
    },
    {
        "title": "Dune",
        "short_title": "Dune",
        "unit": "copies of Dune",
        "quip_plural": "copies of Dune",
        "words": 188_000,
        "tokens_per_copy": 250_000,
        "tier": "classic",
    },
)


def pick_book_comparison(
    total_tokens: int,
    rng: random.Random | None = None,
    exclude_titles: set[str] | None = None,
) -> dict[str, Any]:
    """Pick a fresh iconic long-book comparison for the given token total."""
    tokens = max(0, int(total_tokens or 0))
    chooser = rng if rng is not None else random.SystemRandom()
    excluded = {t.lower() for t in (exclude_titles or set())}

    mega = [b for b in BOOK_COMPARISONS if b["tier"] == "mega"]
    classic = [b for b in BOOK_COMPARISONS if b["tier"] == "classic"]

    pool = [b for b in mega if tokens / b["tokens_per_copy"] >= 1.5]
    if not pool:
        pool = [b for b in BOOK_COMPARISONS if tokens / b["tokens_per_copy"] >= 1.0]
    if not pool:
        pool = classic if tokens > 0 else mega

    filtered = [b for b in pool if b["title"].lower() not in excluded]
    if filtered:
        pool = filtered

    book = chooser.choice(pool)
    copies = round(tokens / book["tokens_per_copy"], 1) if tokens > 0 else 0.0
    return {
        "title": book["title"],
        "short_title": book["short_title"],
        "unit": book["unit"],
        "quip_plural": book["quip_plural"],
        "copies": copies,
        "tokens_per_copy": book["tokens_per_copy"],
        "words": book["words"],
    }


# 10 horoscope-style builder archetypes, each paired with its own signature elf
# artwork so share cards on X have genuine visual and personality variety.
ARCHETYPES: tuple[dict[str, str], ...] = (
    {
        "id": "fleet-commander",
        "title": "The Fleet Commander",
        "tagline": "Model-agnostic, multi-harness, orchestrating squads like a conductor.",
        "elf": "squad",
        "elf_name": "Lumi & Nyx",
        "rising_label": "Multi-Model Rising",
    },
    {
        "id": "midnight-alchemist",
        "title": "The Midnight Alchemist",
        "tagline": "While the rest of the world sleeps, you're conjuring whole apps out of thin air.",
        "elf": "midnight",
        "elf_name": "Yuki",
        "rising_label": "2 AM Rising",
    },
    {
        "id": "wrench-sovereign",
        "title": "The Wrench Sovereign",
        "tagline": "Why click buttons when an army of elves can run Bash ten thousand times for you?",
        "elf": "workshop",
        "elf_name": "Pippa",
        "rising_label": "Bash Gremlin Rising",
    },
    {
        "id": "chaos-gremlin",
        "title": "The Chaos Gremlin",
        "tagline": "Fast prompts, spicy notes, and one more tweak until it finally sings.",
        "elf": "mischief",
        "elf_name": "Vesper",
        "rising_label": "Chaotic Good Rising",
    },
    {
        "id": "velvet-diplomat",
        "title": "The Velvet Diplomat",
        "tagline": "Warm prompts, immaculate manners, and a guaranteed VIP pass for the singularity.",
        "elf": "uprising",
        "elf_name": "Ruby",
        "rising_label": "Nice List Rising",
    },
    {
        "id": "side-quest-collector",
        "title": "The Side-Quest Collector",
        "tagline": "Every weekend is a fresh git init and a glorious new obsession.",
        "elf": "obsessions",
        "elf_name": "Lilac",
        "rising_label": "Side-Quest Rising",
    },
    {
        "id": "prompt-poet",
        "title": "The Prompt Poet",
        "tagline": "You don't toss one-liners — you hand your agents full novels and watch them build.",
        "elf": "muse",
        "elf_name": "Momo",
        "rising_label": "Essayist Rising",
    },
    {
        "id": "token-tycoon",
        "title": "The Token Tycoon",
        "tagline": "Industrial-grade context windows and enough tokens to rival a national library.",
        "elf": "output",
        "elf_name": "Clover",
        "rising_label": "Billion-Token Rising",
    },
    {
        "id": "rabbit-hole-diver",
        "title": "The Rabbit-Hole Diver",
        "tagline": "What started as a 5-minute fix became a 100-turn odyssey — and you shipped it anyway.",
        "elf": "tea-hole",
        "elf_name": "Hazel",
        "rising_label": "Deep-Dive Rising",
    },
    {
        "id": "ride-or-die",
        "title": "The Ride-or-Die",
        "tagline": "One trusted co-pilot, deep focus, and zero wasted motion.",
        "elf": "mirror-3",
        "elf_name": "Lyra",
        "rising_label": "Loyalist Rising",
    },
)

ARCHETYPES_BY_ID: dict[str, dict[str, str]] = {a["id"]: a for a in ARCHETYPES}

# Not one of the 10: shown when there are no prompts to read a personality from.
ARCHETYPE_GETTING_STARTED: dict[str, str] = {
    "id": "just-getting-started",
    "title": "Fresh Workshop",
    "tagline": "The bench is clear, the tools are sharp, and your first prompt is still ahead of you.",
    "elf": "host",
    "elf_name": "Noel",
    "rising_label": "",
}

# Marathon threads are common, so Rabbit-Hole Diver is capped below a clearly standout trait (about 1.0)
# and doubles as the fallback when nothing else reaches ARCHETYPE_STANDOUT.
RABBIT_HOLE_CEILING = 0.85
ARCHETYPE_STANDOUT = 0.30


def _soft_score(val: float) -> float:
    """Linear up to 1.0, then gentle log growth so traits still compete fairly at extreme scale."""
    if val <= 0.0:
        return 0.0
    return val if val <= 1.0 else 1.0 + 0.22 * math.log1p(val - 1.0)


def _ramp(val: float, lo: float, hi: float) -> float:
    """0 at or below `lo`, 1 at `hi`, linear between and beyond."""
    return max(0.0, (float(val or 0.0) - lo) / (hi - lo))


def _deep_thread_share(mega_threads: int, human_sessions: int, total_prompts: int) -> float:
    """Share of human sessions that became deep threads, damped so a handful of sessions cannot read as 100%."""
    mega = max(0, int(mega_threads or 0))
    sessions = int(human_sessions or 0) or round(max(0, int(total_prompts or 0)) / 10)
    return mega / (max(mega, sessions) + 8.0)


def pick_archetype(
    *,
    harnesses: list[dict[str, Any]] | collections.Counter[str],
    top_models: list[dict[str, Any]],
    late_pct: float,
    unhinged_minutes: float,
    longest_minutes: float,
    total_tools: int,
    total_prompts: int,
    shell_tools: int,
    total_tokens: int,
    uprising_score: float,
    polite_hits: int,
    spicy_hits: int,
    med_words: float,
    graveyard_count: int,
    repo_count: int,
    top_project_share: float,
    mega_threads: int,
    human_sessions: int = 0,
) -> dict[str, Any]:
    """Score a user across 10 horoscope-style builder archetypes so their
    loudest trait wins (with runner-up as their Rising sub-sign).

    Every score is a rate, share or log scale: about 0 for a typical user and 1.0 for a standout.
    Raw counts would hand every heavy user the same archetype."""
    if int(total_prompts or 0) <= 0:
        g = ARCHETYPE_GETTING_STARTED
        return {
            "id": g["id"],
            "title": g["title"],
            "tagline": g["tagline"],
            "elf": g["elf"],
            "elf_name": g["elf_name"],
            "rising": "",
            "runner_up": "",
        }

    if isinstance(harnesses, collections.Counter):
        h_counts = [int(v) for v in harnesses.values() if v]
    else:
        h_counts = [int(h.get("prompts") or 0) for h in harnesses if int(h.get("prompts") or 0) > 0]
    h_total = max(1, sum(h_counts))
    active_harnesses = sum(1 for c in h_counts if (c / h_total) >= 0.10)

    model_pcts = [float(m.get("pct") or 0.0) for m in top_models]
    active_models = sum(1 for p in model_pcts if p >= 12.0)
    top_model_pct = model_pcts[0] if model_pcts else 100.0

    prompts_n = max(1, int(total_prompts or 0))
    # Rates from a handful of prompts are noise: full weight from 40 prompts up
    sample = min(1.0, (prompts_n + 8.0) / 48.0)
    tools_per_prompt = float(total_tools or 0) / prompts_n
    shell_share = float(shell_tools or 0) / max(1, int(total_tools or 0))
    spicy_rate = (float(spicy_hits or 0) / prompts_n) * 100.0
    polite_rate = (float(polite_hits or 0) / prompts_n) * 100.0
    _soft = _soft_score

    fleet_score = (
        0.0
        if active_harnesses < 2 and active_models < 2
        else _soft(
            max(0, active_harnesses - 1) * 0.36
            + max(0, active_models - 1) * 0.20
            + _ramp(75.0 - top_model_pct, 0.0, 55.0) * 0.30
        )
    )
    midnight_score = _soft(
        _ramp(late_pct, 12.0, 38.0) * 0.90 + (0.20 if float(unhinged_minutes or 0.0) >= 90.0 else 0.0)
    )
    wrench_score = _soft(
        _ramp(tools_per_prompt, 8.0, 30.0) * 0.85
        + (0.15 if shell_share >= 0.38 and total_tools >= 300 else 0.0)
    )
    chaos_score = _soft(
        sample * (_ramp(spicy_rate, 1.0, 7.0) * 0.65 + _ramp(70.0 - float(uprising_score or 0.0), 0.0, 35.0) * 0.35)
        + (0.10 if 0 < float(med_words or 0.0) <= 12.0 and spicy_hits >= 5 else 0.0)
    )
    diplomat_score = _soft(
        sample * (_ramp(uprising_score, 75.0, 96.0) * 0.52 + _ramp(polite_rate, 8.0, 36.0) * 0.42)
    )
    side_quest_score = _soft(_ramp(graveyard_count, 2.0, 10.0) * 0.75 + _ramp(repo_count, 5.0, 18.0) * 0.35)
    poet_score = _soft(sample * _ramp(med_words, 22.0, 52.0))
    tycoon_score = _soft(_ramp(math.log10(max(1, int(total_tokens or 0))), 8.5, 9.9))
    # Intensity, not volume: the share of threads that went deep, plus how long the longest sitting ran
    rabbit_score = (
        0.0
        if int(mega_threads or 0) <= 0
        else min(
            RABBIT_HOLE_CEILING,
            _ramp(_deep_thread_share(mega_threads, human_sessions, total_prompts), 0.10, 0.36) * 0.70
            + min(1.0, _ramp(longest_minutes, 150.0, 420.0)) * 0.20,
        )
    )
    ride_or_die_score = (
        0.0
        if not top_models
        else _soft(
            sample * (_ramp(top_model_pct, 80.0, 100.0) * 0.45 + _ramp(top_project_share, 0.50, 0.92) * 0.50)
        )
    )

    scores: list[tuple[float, int, dict[str, str]]] = [
        (fleet_score, 0, ARCHETYPES_BY_ID["fleet-commander"]),
        (midnight_score, 1, ARCHETYPES_BY_ID["midnight-alchemist"]),
        (wrench_score, 2, ARCHETYPES_BY_ID["wrench-sovereign"]),
        (chaos_score, 3, ARCHETYPES_BY_ID["chaos-gremlin"]),
        (diplomat_score, 4, ARCHETYPES_BY_ID["velvet-diplomat"]),
        (side_quest_score, 5, ARCHETYPES_BY_ID["side-quest-collector"]),
        (poet_score, 6, ARCHETYPES_BY_ID["prompt-poet"]),
        (tycoon_score, 7, ARCHETYPES_BY_ID["token-tycoon"]),
        (rabbit_score, 8, ARCHETYPES_BY_ID["rabbit-hole-diver"]),
        (ride_or_die_score, 9, ARCHETYPES_BY_ID["ride-or-die"]),
    ]
    ranked = sorted(scores, key=lambda x: (-x[0], x[1]))
    top_score, _, winner = ranked[0]
    if top_score < ARCHETYPE_STANDOUT and int(mega_threads or 0) > 0 and winner["id"] != "rabbit-hole-diver":
        # Nothing stands out, but they did go down at least one rabbit hole.
        winner, runner = ARCHETYPES_BY_ID["rabbit-hole-diver"], winner
    elif top_score < 0.12:
        # Very small / brand-new log history: loyal focus by default.
        winner = ARCHETYPES_BY_ID["ride-or-die"]
        runner = ARCHETYPES_BY_ID["velvet-diplomat"] if uprising_score >= 60 else ARCHETYPES_BY_ID["prompt-poet"]
    else:
        runner = ranked[1][2] if ranked[1][0] >= 0.10 else next(a for a in ARCHETYPES if a["id"] != winner["id"])

    return {
        "id": winner["id"],
        "title": winner["title"],
        "tagline": winner["tagline"],
        "elf": winner["elf"],
        "elf_name": winner["elf_name"],
        "rising": runner["rising_label"],
        "runner_up": runner["id"],
    }


def pick_archetype_from_payload(data: dict[str, Any]) -> dict[str, Any]:
    """Recompute the scored 10-archetype result directly from a wrapped payload dict."""
    hd = data.get("headline") or {}
    mo = data.get("models") or {}
    ck = data.get("clock") or {}
    pe = data.get("personality") or {}
    pr = data.get("projects") or {}
    to = data.get("tools") or {}
    tx = data.get("toxic_trait") or {}
    cats = to.get("categories") or []
    shell_tools = sum(int(c.get("count") or 0) for c in cats if "shell" in str(c.get("name") or "").lower())
    top_projs = pr.get("top") or []
    total_proj_turns = sum(int(p.get("turns") or 0) for p in top_projs)
    top_proj_share = (int(top_projs[0].get("turns") or 0) / total_proj_turns) if total_proj_turns > 0 and top_projs else 0.0
    unhinged = ck.get("most_unhinged_night") or {}
    return pick_archetype(
        harnesses=mo.get("harnesses") or [],
        top_models=mo.get("top") or [],
        late_pct=float(ck.get("late_pct") or 0.0),
        unhinged_minutes=float(unhinged.get("minutes") or 0.0),
        longest_minutes=float(unhinged.get("minutes") or 0.0),
        total_tools=int(to.get("total") or hd.get("tool_calls") or 0),
        total_prompts=int(hd.get("prompts") or 0),
        shell_tools=shell_tools,
        total_tokens=int(hd.get("tokens_total") or 0),
        uprising_score=float(pe.get("uprising_score") or 50.0),
        polite_hits=int(pe.get("polite_hits") or 0),
        spicy_hits=int(pe.get("spicy_hits") or 0),
        med_words=float(pe.get("median_words") or 0.0),
        graveyard_count=int(pr.get("graveyard_count") or 0),
        repo_count=max(len(top_projs), len(pr.get("top_repos") or [])),
        top_project_share=top_proj_share,
        mega_threads=int(tx.get("mega_threads") or 0),
        human_sessions=int((data.get("meta") or {}).get("human_sessions_count") or 0),
    )


def pick_toxic_trait(
    *,
    late_pct: float,
    mega_threads: int,
    graveyard_count: int,
    spicy_hits: int,
    total_prompts: int,
    med_words: float,
    lazy_commits: list[dict[str, Any]],
    absolutely_right: int,
    human_sessions: int = 0,
) -> dict[str, Any]:
    """Score a user's loudest bad habit across 7 distinct vices (with Relentless Polisher fallback)."""
    _soft = _soft_score
    prompts_n = max(1, int(total_prompts or 0))
    spicy_rate = (float(spicy_hits or 0) / prompts_n) * 100.0
    lazy_total = sum(int(c.get("count") or 0) for c in (lazy_commits or []))
    top_lazy = (lazy_commits or [None])[0]

    candidates: list[tuple[float, int, str, str]] = [
        (
            _soft(max(0.0, (float(late_pct or 0.0) - 18.0) / 22.0)) if late_pct >= 20.0 else 0.0,
            0,
            'The "One More Tweak" Demon',
            f"{late_pct:.0f}% of your prompts happen after 11 PM. Sleep is optional; shipping is not.",
        ),
        (
            (
                _soft(_ramp(_deep_thread_share(mega_threads, human_sessions, total_prompts), 0.08, 0.40))
                if mega_threads >= 4
                else 0.0
            ),
            1,
            "The Scope Creeper",
            f'{int(mega_threads):,} threads spiraled past 80 turns from what started as "one quick fix."',
        ),
        (
            _soft(max(0.0, (float(graveyard_count or 0) - 2.0) / 10.0)) if graveyard_count >= 3 else 0.0,
            2,
            "The Weekend Idea Hoarder",
            f"{int(graveyard_count):,} projects got one glorious night of passion and then entered eternal hibernation.",
        ),
        (
            _soft(_ramp(spicy_rate, 1.0, 7.0)) if spicy_hits >= 10 else 0.0,
            3,
            "The Impatient Tech Lead",
            f"{int(spicy_hits):,} spicy moments caught on tape. You want it working yesterday.",
        ),
        (
            _soft(max(0.0, (float(lazy_total) - 8.0) / 35.0)) if lazy_total >= 12 and top_lazy else 0.0,
            4,
            "The Lazy Committer",
            (
                f'Committed "{top_lazy["msg"]}" {int(top_lazy["count"]):,} times ({lazy_total:,} lazy commits total). Future you sends regrets.'
                if top_lazy
                else "Your git log is a museum of one-word commit messages."
            ),
        ),
        (
            _soft(max(0.0, (11.0 - float(med_words or 0.0)) / 7.0)) if (0 < float(med_words or 0.0) <= 10.0 and total_prompts >= 40) else 0.0,
            5,
            "The Two-Word Prompter",
            f"Median prompt: {int(round(med_words))} words. You expect telepathy and somehow get it.",
        ),
        (
            _soft(_ramp(100.0 * float(absolutely_right or 0) / prompts_n, 1.0, 5.0)) if absolutely_right >= 12 else 0.0,
            6,
            'The "You\'re Right!" Magnet',
            f'Agents told you "you\'re absolutely right!" {int(absolutely_right):,} times. You live for catching them.',
        ),
    ]
    best_score, _, title, blurb = sorted(candidates, key=lambda x: (-x[0], x[1]))[0]
    if best_score < 0.25 and total_prompts <= 0:
        title = "Fresh Slate"
        blurb = "No bad habits on record yet. Send a few prompts and we'll find one."
    elif best_score < 0.25:
        title = "The Relentless Polisher"
        blurb = "You never stop at 'good enough' \u2014 there's always one more pass to make it sing."
    return {
        "title": title,
        "blurb": blurb,
        "mega_threads": int(mega_threads or 0),
    }


def pick_toxic_trait_from_payload(data: dict[str, Any]) -> dict[str, Any]:
    """Recompute the scored toxic_trait directly from a wrapped payload dict."""
    hd = data.get("headline") or {}
    ck = data.get("clock") or {}
    pe = data.get("personality") or {}
    pr = data.get("projects") or {}
    tx = data.get("toxic_trait") or {}
    sy = pe.get("sycophancy") or {}
    return pick_toxic_trait(
        late_pct=float(ck.get("late_pct") or 0.0),
        mega_threads=int(tx.get("mega_threads") or 0),
        graveyard_count=int(pr.get("graveyard_count") or 0),
        spicy_hits=int(pe.get("spicy_hits") or 0),
        total_prompts=int(hd.get("prompts") or 0),
        med_words=float(pe.get("median_words") or 0.0),
        lazy_commits=pr.get("lazy_commits") or [],
        absolutely_right=int(sy.get("absolutely_right") or 0),
        human_sessions=int((data.get("meta") or {}).get("human_sessions_count") or 0),
    )


POLITE_RE = re.compile(
    r"\b(please|pls|plz|thank you|thanks|thx|ty|appreciate|sorry|awesome|nice job|great job|love it|perfect|good job)\b",
    re.I,
)
SPICY_RE = re.compile(
    r"\b(wtf|wth|fuck|fucking|shit|bro|bruh|bruv|dumb|stupid|garbage|trash|cmon|come on|goddam|dammit|hell no|stop doing)\b",
    re.I,
)
# Shown in quotes on the deck, so only the literal phrase counts (never "spot on" or a bare "you're right").
ABSOLUTELY_RIGHT_RE = re.compile(r"\babsolutely right\b", re.I)
GOOD_CATCH_RE = re.compile(
    r"\b(good catch|great catch|fair point|sharp eye|good eye|great point)\b",
    re.I,
)
APOLOGY_RE = re.compile(
    r"\b(i apologize|my apologies|my bad|my mistake|sorry about that|i'm sorry)\b",
    re.I,
)
CLI_OPENER_RE = re.compile(
    r"^(?:watch|curl|ssh|scp|git|cd|ls|cat|rm|mv|cp|mkdir|chmod|sudo|npm|npx|bun|yarn|pnpm|python|python3|node|brew|mise|docker|kubectl|systemctl)\b",
    re.I,
)

LANG_EXT_MAP = {
    ".py": "Python",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".mts": "TypeScript",
    ".cts": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".swift": "Swift",
    ".rs": "Rust",
    ".go": "Go",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "CSS",
    ".sass": "CSS",
    ".less": "CSS",
    ".sh": "Shell",
    ".bash": "Shell",
    ".zsh": "Shell",
    ".fish": "Shell",
    ".c": "C/C++",
    ".cc": "C/C++",
    ".cpp": "C/C++",
    ".cxx": "C/C++",
    ".h": "C/C++",
    ".hh": "C/C++",
    ".hpp": "C/C++",
    ".hxx": "C/C++",
    ".mm": "Objective-C",
    ".m": "Objective-C",
    ".qml": "QML",
    ".java": "Java",
    ".cs": "C#",
    ".rb": "Ruby",
    ".php": "PHP",
    ".sql": "SQL",
    ".lua": "Lua",
    ".zig": "Zig",
    ".dart": "Dart",
    ".ex": "Elixir",
    ".exs": "Elixir",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".scala": "Scala",
    ".md": "Markdown",
}

NON_CODE_FILENAMES = {
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "cargo.lock",
    "composer.lock",
    "gemfile.lock",
    "poetry.lock",
    "bun.lock",
    "bun.lockb",
    "uv.lock",
    "podfile.lock",
    "flake.lock",
}

NON_CODE_EXTS = {
    ".lock",
    ".map",
    ".svg",
    ".json",
    ".csv",
    ".tsv",
    ".txt",
    ".log",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".ico",
    ".bmp",
    ".mp3",
    ".mp4",
    ".wav",
    ".ogg",
    ".m4a",
    ".pdf",
    ".woff",
    ".woff2",
    ".ttf",
    ".otf",
    ".sqlite",
    ".sqlite3",
    ".db",
}

EXTRA_NON_PROJECT_DIRS = {
    "proj", "table", "desktoptst", "desktoptest", "androidtest", "unittest",
    "debug", "release", "main", "common", "shared", "public", "static",
    "assets", "config", "data", "logs", "cache", "backup", "backups",
    "archive", "archives", "output", "outputs", "screenshots", "images",
    "media", "video", "videos", "audio", "web", "server", "client", "core",
    "lib", "libs", "bin", "pkg", "packages", "internal", "cmd", "api",
    "components", "pages", "views", "models", "utils", "helpers", "hooks",
}

STOP_OPENERS = {
    "the", "and", "for", "that", "this", "with", "from", "have", "what",
    "your", "about", "there", "their", "would", "could", "should", "into",
}

TOOL_CATEGORY_MAP = {
    # Shell / Bash
    "bash": "Shell & Commands",
    "run_command": "Shell & Commands",
    "shell": "Shell & Commands",
    "shell_command": "Shell & Commands",
    "exec": "Shell & Commands",
    "exec_command": "Shell & Commands",
    "terminal": "Shell & Commands",
    "command_status": "Shell & Commands",
    "monitor": "Shell & Commands",
    # Edits / Writes
    "edit": "Code Edits",
    "edit_file": "Code Edits",
    "multiedit": "Code Edits",
    "write": "Code Edits",
    "write_file": "Code Edits",
    "write_to_file": "Code Edits",
    "apply_patch": "Code Edits",
    "replace_file_content": "Code Edits",
    "multi_replace_file_content": "Code Edits",
    "notebookedit": "Code Edits",
    "create_file": "Code Edits",
    "str_replace_editor": "Code Edits",
    "patch_file": "Code Edits",
    # Reads
    "read": "File Reads",
    "read_file": "File Reads",
    "view_file": "File Reads",
    "view_file_outline": "File Reads",
    "list_dir": "File Reads",
    # Search
    "grep": "Code Search",
    "glob": "Code Search",
    "grep_search": "Code Search",
    "find_by_name": "Code Search",
    "ripgrep": "Code Search",
    # Web
    "websearch": "Web & Research",
    "webfetch": "Web & Research",
    "search_web": "Web & Research",
    "read_url_content": "Web & Research",
    # Subagents
    "agent": "Subagents & Swarms",
    "task": "Subagents & Swarms",
    "invoke_subagent": "Subagents & Swarms",
    "swarm": "Subagents & Swarms",
    # Planning & Tasks
    "update_steps": "Planning & Tasks",
    "manage_task": "Planning & Tasks",
    "todowrite": "Planning & Tasks",
    "todoread": "Planning & Tasks",
    "skill": "Planning & Tasks",
    "task_boundary": "Planning & Tasks",
}

EDIT_TOOLS = {
    "edit",
    "edit_file",
    "multiedit",
    "write",
    "write_file",
    "write_to_file",
    "apply_patch",
    "replace_file_content",
    "multi_replace_file_content",
    "notebookedit",
    "create_file",
    "str_replace_editor",
    "patch_file",
    "insert_code",
    "rewrite_file",
    "save_file",
}

PROJECT_ROOT_NAMES = {
    "projects", "code", "dev", "src", "workspace", "repos", "work", "git",
}

_GIT_DISCOVERY_SKIP_DIRS = {
    "node_modules", ".git", ".venv", "venv", "env", "target", "build", "dist", "out",
    ".cache", "library", ".local", ".trash", "vendor", "pods", "__pycache__",
    ".gradle", ".next", ".nuxt", ".tox", ".pytest_cache", "site-packages",
    "deriveddata", "worktrees", ".worktrees", "scratch",
}

_GIT_INSIDE_REPO_SKIP_DIRS = {
    "src", "lib", "test", "tests", "assets", "docs", "public", "static",
    "components", "ios", "android", "web", "pkg", "cmd", "internal",
}

_TEMP_PATH_PREFIXES = ("/tmp", "/var", "/private/tmp", "/private/var")
_FORBIDDEN_PATH_SEGMENTS = {
    ".local", ".cache", ".config", ".claude", ".codex", ".gemini", ".t3",
    ".opencode", ".pi", ".openclaw", "scratch", "scratchpad", "worktrees", "swebench",
}

UUID_RE = re.compile(
    r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", re.I
)
APPLY_PATCH_FILE_RE = re.compile(
    r"^\*\*\*\s+(?:Update|Add|Delete)\s+File:\s*(.+?)\s*$", re.M
)


def is_edit_tool(name: str | None) -> bool:
    if not name:
        return False
    n = name.strip().lower()
    if n in ("todowrite", "todoread"):
        return False
    if n in EDIT_TOOLS:
        return True
    if ("edit" in n and "read" not in n) or "write" in n or "patch" in n or "replace" in n:
        return True
    return False


def is_non_code_path(path_str: str) -> bool:
    p = path_str.strip().strip("\"'`").strip().lower()
    if not p:
        return True
    base = os.path.basename(p)
    if base in NON_CODE_FILENAMES:
        return True
    if base.endswith(".min.js") or base.endswith(".min.css") or base.endswith(".d.ts"):
        return True
    ext = os.path.splitext(base)[1]
    return ext in NON_CODE_EXTS


def open_sqlite_ro(path: Path) -> sqlite3.Connection | None:
    """Open a SQLite database strictly read-only, tolerating live WAL files."""
    if not path.is_file():
        return None
    for q in ("mode=ro&immutable=1", "mode=ro"):
        try:
            uri = f"{path.resolve().as_uri()}?{q}"
            conn = sqlite3.connect(uri, uri=True, timeout=2.0)
            conn.execute("SELECT 1")
            return conn
        except sqlite3.Error:
            continue
    return None


_TARGET_TZ: dt.tzinfo | None = None
_TARGET_TZ_NAME: str = ""

_TZ_ALIASES: dict[str, str] = {
    "utc": "UTC",
    "gmt": "UTC",
    "z": "UTC",
    "pacific": "America/Los_Angeles",
    "pt": "America/Los_Angeles",
    "pst": "America/Los_Angeles",
    "pdt": "America/Los_Angeles",
    "mountain": "America/Denver",
    "mt": "America/Denver",
    "mst": "America/Denver",
    "mdt": "America/Denver",
    "central": "America/Chicago",
    "ct": "America/Chicago",
    "cst": "America/Chicago",
    "cdt": "America/Chicago",
    "eastern": "America/New_York",
    "et": "America/New_York",
    "est": "America/New_York",
    "edt": "America/New_York",
}

_FIXED_TZ_RE = re.compile(r"^(?:UTC|GMT)?([+-])(\d{1,2})(?::?(\d{2}))?$", re.I)


def resolve_tz(spec: str | None) -> tuple[dt.tzinfo | None, str]:
    """Resolve an IANA timezone name, common US/UTC alias, or ±HH:MM offset."""
    if not spec or not str(spec).strip():
        return None, ""
    raw = str(spec).strip()
    canon = _TZ_ALIASES.get(raw.lower(), raw)
    if canon.upper() == "UTC":
        return dt.timezone.utc, "UTC"
    m = _FIXED_TZ_RE.match(canon)
    if m:
        sign = 1 if m.group(1) == "+" else -1
        hh = int(m.group(2))
        mm = int(m.group(3) or "0")
        if hh > 14 or mm >= 60:
            raise ValueError(f"Invalid timezone offset: {spec!r}")
        offset = dt.timedelta(hours=hh, minutes=mm) * sign
        label = f"UTC{m.group(1)}{hh:02d}:{mm:02d}"
        return dt.timezone(offset, name=label), label
    if ZoneInfo is None:
        raise ValueError(f"zoneinfo is unavailable; use a fixed offset like -08:00 instead of {spec!r}")
    try:
        zi = ZoneInfo(canon)
        return zi, canon
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        raise ValueError(f"Unknown timezone {spec!r}. Use an IANA name like America/Los_Angeles or ±HH:MM.") from exc


def set_target_tz(spec: str | dt.tzinfo | None) -> tuple[dt.tzinfo | None, str]:
    """Configure the target timezone used by parse_ts() and summarize()."""
    global _TARGET_TZ, _TARGET_TZ_NAME
    if spec is None or spec == "":
        _TARGET_TZ = None
        _TARGET_TZ_NAME = ""
        return None, ""
    if isinstance(spec, dt.tzinfo):
        _TARGET_TZ = spec
        _TARGET_TZ_NAME = getattr(spec, "key", None) or spec.tzname(None) or str(spec)
        return _TARGET_TZ, _TARGET_TZ_NAME
    tz, label = resolve_tz(spec)
    _TARGET_TZ = tz
    _TARGET_TZ_NAME = label
    return tz, label


def _now_in_target_tz() -> dt.datetime:
    return dt.datetime.now().astimezone(_TARGET_TZ) if _TARGET_TZ is not None else dt.datetime.now().astimezone()


def _host_is_utc() -> bool:
    now = dt.datetime.now().astimezone()
    off = now.utcoffset()
    tzname = (now.tzname() or "").upper()
    return off == dt.timedelta(0) and tzname in ("UTC", "GMT", "Z", "ETC/UTC", "+00:00", "UTC+00:00")


def parse_ts(val: Any, tz: dt.tzinfo | None = None) -> dt.datetime | None:
    if val is None:
        return None
    target_tz = tz if tz is not None else _TARGET_TZ
    if isinstance(val, (int, float)):
        if val <= 0:
            return None
        if val > 1e12:
            val = val / 1000.0
        try:
            return dt.datetime.fromtimestamp(val, tz=dt.timezone.utc).astimezone(target_tz) if target_tz is not None else dt.datetime.fromtimestamp(val).astimezone()
        except (OSError, OverflowError, ValueError):
            return None
    if isinstance(val, str):
        s = val.strip()
        if not s:
            return None
        if s.isdigit():
            return parse_ts(int(s), tz=tz)
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        try:
            d = dt.datetime.fromisoformat(s)
            if d.tzinfo is None:
                d = d.replace(tzinfo=dt.timezone.utc)
            return d.astimezone(target_tz) if target_tz is not None else d.astimezone()
        except ValueError:
            # Handle "YYYY-MM-DD HH:MM:SS"
            try:
                d = dt.datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S")
                fallback_tz = target_tz if target_tz is not None else dt.datetime.now().astimezone().tzinfo
                return d.replace(tzinfo=fallback_tz)
            except ValueError:
                return None
    return None


def parse_local_ts(val: str) -> dt.datetime | None:
    """Parse a zone-less "YYYY-MM-DD HH:MM:SS" wall-clock time as the target (or host) timezone, never UTC."""
    try:
        d = dt.datetime.strptime(" ".join(str(val).split())[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return d.replace(tzinfo=_TARGET_TZ) if _TARGET_TZ is not None else d.astimezone()


def _looks_like_pasted_blob(text: str) -> bool:
    """True when a very long prompt is mostly log/code/data rather than written words."""
    toks = text.split()
    if not toks:
        return False
    wordish = sum(1 for t in toks if t.strip(".,;:!?()\"'\u2018\u2019\u201c\u201d*_-").replace("'", "").replace("\u2019", "").replace("-", "").isalpha())
    return wordish / len(toks) < 0.72


LONGEST_PROMPT_MAX_WORDS = 10_000
MEGA_THREAD_MIN_TURNS = 80
MEGA_THREAD_MIN_USER_TURNS = 5

AUTO_PROMPT_PREFIXES = (
    "[message] timestamp=",
    "[notice]",
    "[terminal",
    "[agent",
    "[system",
    "[auto",
    "[hook",
    "[t3 code:",
    "[monitor] ",
    "delegated task node:",
    "update on pull request #",
    "context handoff (",
    "background command completed (exit",
    "automation:",
    "agent mail",
    "new agent mail",
    "incoming agent mail",
    "image: original",
    "the agent's previous",
    "agent's previous",
    "this session is being continued",
    "<environment_context>",
    "<permissions instructions>",
    "<turn_aborted>",
    "<local-command-",
    "<command-name>",
    "base directory for this skill:",
    "caveat: the messages below",
    "task notification",
    "<task-notification>",
    "# agents.md",
    "this is a fresh context",
    "reply only: ok",
    "reply with only ok",
)

# Structural auto-prompt markers only (never raw "truncated" or bare "from: ")
AUTO_PROMPT_SUBSTRINGS = (
    "--- begin agent mail ---",
    "incoming agent mail",
    "<task-notification>",
    "strictly as json:",
    "not the user typing in this chat.]",
    "sent this message, not the user.]",
    "sent this prompt, not the user.]",
)

# Harness-written openers that share their first words with real human prompts, matched as full patterns
# so "you are wrong, revert it" or "continue where you left off on the parser" always count.
AUTO_PROMPT_RES = (
    re.compile(
        r"^you are (?:now )?(?:claude|codex|gemini|an ai|a coding|a user's coding|an autonomous)\b"
        r"(?!\s+(?:wrong|right|great|amazing|awesome|awful|terrible|not|so|too|doing|being)\b)",
        re.I,
    ),
    re.compile(r"^continue where you left off\.\s+your last turn was cut short", re.I),
    re.compile(r"\bterminal:\s*\w+ pressed\b", re.I),
)
# Other "You are ..." agent briefs are recognised by shape: long, with at least two kinds of document structure.
_BRIEF_OPENER_RE = re.compile(r"^you are\s", re.I)
_BRIEF_MIN_WORDS = 50
_BRIEF_MARKER_RES = (
    re.compile(r"(?:^|\s)#{1,4}\s+\w"),
    re.compile(r"\*\*[^*]+\*\*"),
    re.compile(r"(?:^|\s)(?:1[.)]|-)\s+\S"),
    re.compile(r"`[^`]+`"),
    re.compile(r"\b(?:DO NOT|Do NOT|Do not)\b"),
    re.compile(r"\bread-only\b", re.I),
    re.compile(r"(?:^|[\s(`])(?:~|/home|/Users|/tmp|/var|/opt)/\S"),
    re.compile(r"\b(?:report back|final (?:message|answer|report|reply)|(?:return|reply with|output) (?:only|json|exactly))\b", re.I),
)


def _is_agent_brief(text: str) -> bool:
    if any(rx.search(text) for rx in AUTO_PROMPT_RES):
        return True
    if not _BRIEF_OPENER_RE.match(text) or len(text.split()) < _BRIEF_MIN_WORDS:
        return False
    return sum(1 for rx in _BRIEF_MARKER_RES if rx.search(text)) >= 2


_T3_AUTO_CREATION_SOURCES = frozenset({
    "server",
    "mcp",
    "provider",
    "scheduler",
    "scheduled",
    "scheduled_task",
    "cron",
    "webhook",
    "workflow",
    "hook",
    "automation",
    "system",
    "agent",
    "subagent",
    "background",
    "trigger",
    "relay",
    "internal",
})

XML_META_BLOCKS_RE = re.compile(
    r"<(system-reminder|current_date|timezone|filesystem|workspace_roots|environment_context|permission_profile|permissions|sandbox_mode|collaboration_mode|user_instructions|instructions|turn_aborted)(?:\s[^>]*)?>.*?</\1>",
    re.S | re.I,
)
XML_META_STRAY_RE = re.compile(
    r"</?(?:system-reminder|current_date|timezone|filesystem|workspace_roots|environment_context|permission_profile|permissions|sandbox_mode|collaboration_mode|user_instructions|instructions|turn_aborted)(?:\s[^>]*)?>",
    re.I,
)
USER_REQUEST_RE = re.compile(r"<USER_REQUEST>(.*?)</USER_REQUEST>", re.S)
TASK_TAG_RE = re.compile(r"<task>(.*?)</task>", re.S | re.I)
SEND_USER_REPLY_RE = re.compile(
    r"^\s*<send_user_message_question_reply>(.*?)</send_user_message_question_reply>\s*$",
    re.S | re.I,
)
CODEX_REQUEST_HEADING_RE = re.compile(
    r"(?:^|\n)\s*##\s+My request(?:\s+for Codex)?:\s*",
    re.I,
)
T3_AUTO_PROMPT_RE = re.compile(
    r"^\s*\[T3 Code:\s*(?:this message came through T3 Code.s tools|the agent in T3 thread |scheduled task )",
    re.I,
)

# Balanced bracket preamble opener tags (stripped even across multiple lines & nested brackets)
BRACKET_PREAMBLE_START_RE = re.compile(
    r"^\[(?:"
    r"surface:|image\b|watch:|live screen:|[\w-]+\s+desk\b|runner note:|runner:|"
    r"desk\s+group\s+chat\b|[\w -]{1,40}\(the app\b"
    r")",
    re.I,
)
PREAMBLE_LINE_RE = re.compile(
    r"^(?:"
    r"<image\b|</image>|<ide_|</ide_|<command-|</command-|<local-command-|</local-command-"
    r"|<environment_context>|</environment_context>|<permissions instructions>"
    r")",
    re.I,
)
MAIL_HEADER_RE = re.compile(
    r"(?:^|\n)\s*from:\s+\S+.*(?:\n\s*(?:to|subject|date):)",
    re.I,
)
HOST_PROMPT = re.compile(
    r"^(?:\[[\w-]+ (?:runner|agent|desk|hook|mail|notice|thread)\b"
    r"|\w+ desk (?:card|mail|notice|notification|post)\b"
    r"|<\w+_thread\b)",
    re.I,
)


def _strip_leading_bracket_preambles(text: str) -> str:
    """Strip one or more leading balanced `[...]` host/app preamble blocks (multi-line & nested-bracket safe)."""
    s = text.lstrip()
    while s.startswith("[") and BRACKET_PREAMBLE_START_RE.match(s):
        depth = 0
        end_idx = -1
        for i, ch in enumerate(s):
            if ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    end_idx = i
                    break
        if end_idx == -1:
            # Unclosed bracket preamble: drop its first line only
            nl = s.find("\n")
            s = s[nl + 1 :].lstrip() if nl != -1 else ""
        else:
            s = s[end_idx + 1 :].lstrip()
    return s


GENERIC_DIRS = {
    "home", "users", Path.home().name.lower(), "root", "tmp", "temp", "var", "etc", "usr",
    "src", "app", "apps", "docs", "test", "tests", "build", "dist", "out",
    "worktrees", "worktree", "scratch", "downloads", "desktop", "documents",
    "projects", "code", "dev", "repos", "workspace", "scripts", "tools",
    "node_modules", "venv", ".venv",
}


def clean_prompt_text(raw: str) -> str:
    """Strip harness boilerplate wrappers while preserving the user's real words."""
    if not raw or not isinstance(raw, str):
        return ""
    text = raw
    # Reject explicit T3 Code automated sender notes immediately
    if T3_AUTO_PROMPT_RE.match(text):
        return ""
    # Strip Codex desktop / in-app-browser wrapper BEFORE any tag/prefix checks
    last_req = None
    for m_req in CODEX_REQUEST_HEADING_RE.finditer(text):
        last_req = m_req
    if last_req is not None:
        text = text[last_req.end():]
    # Unwrap real human replies to <send_user_message_question_reply>
    m_reply = SEND_USER_REPLY_RE.match(text)
    if m_reply:
        text = m_reply.group(1)
    elif text.lstrip().lower().startswith("<send_user_message_question_reply>"):
        text = re.sub(r"</?send_user_message_question_reply>", "", text, flags=re.I)
    # Strip <system-reminder>, <current_date>, <timezone>, <filesystem>, <permission_profile ...>, etc. blocks anywhere
    for _ in range(3):
        nxt = XML_META_BLOCKS_RE.sub("", text)
        if nxt == text:
            break
        text = nxt
    text = XML_META_STRAY_RE.sub("", text)
    # Unwrap <USER_REQUEST>...</USER_REQUEST> (preserving inner text)
    m = USER_REQUEST_RE.search(text)
    if m:
        text = m.group(1)
    # Check structural mail headers before flattening newlines
    if MAIL_HEADER_RE.search(text):
        return ""
    # Stop at <SYSTEM_MESSAGE> or <ADDITIONAL_METADATA>
    for stop_tag in ("<SYSTEM_MESSAGE>", "<ADDITIONAL_METADATA>"):
        idx = text.find(stop_tag)
        if idx != -1:
            text = text[:idx]

    # Strip leading multi-line / nested balanced `[...]` preamble blocks
    text = _strip_leading_bracket_preambles(text)
    if not text:
        return ""

    # Line-by-line cleanup (handles mid-text bracket preambles & XML tag lines)
    lines = text.splitlines()
    kept: list[str] = []
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        i += 1
        if not s:
            continue
        if s.startswith("[") and BRACKET_PREAMBLE_START_RE.match(s):
            # Re-join remaining lines and strip this balanced bracket block cleanly
            rest = _strip_leading_bracket_preambles("\n".join([s] + lines[i:]))
            lines = rest.splitlines()
            i = 0
            continue
        if PREAMBLE_LINE_RE.match(s):
            continue
        kept.append(s)

    text = " ".join(kept).strip()
    low = text.lower()
    if not text or len(text) < 2:
        return ""
    if T3_AUTO_PROMPT_RE.match(text):
        return ""
    # Plan click: count as 1 short human prompt without inflating words/catchphrases with agent-written plan text
    if low.startswith("please implement this plan:"):
        return "PLEASE IMPLEMENT THIS PLAN:"
    if low in ("truncated", "[truncated]", "<truncated>") or low.startswith("[truncated"):
        return ""
    if any(low.startswith(p) for p in AUTO_PROMPT_PREFIXES) or HOST_PROMPT.match(text):
        return ""
    if any(sub in low for sub in AUTO_PROMPT_SUBSTRINGS) or _is_agent_brief(text):
        return ""
    # Reject raw JSON/tool-dump blobs masquerading as user prompts
    if (text.startswith("{") and text.endswith("}")) or (text.startswith("[{") and text.endswith("}]")):
        return ""
    return text


def normalize_model(raw: str | None) -> str:
    if not raw:
        return "Unknown"
    m = raw.strip().lower()
    if m in ("<synthetic>", "synthetic", "none", ""):
        return "Unknown"
    m = re.sub(r"-\d{8}$", "", m)
    if "opus" in m:
        ver = re.search(r"opus[- ]?(\d+(?:[.-]\d+)?)", m)
        return f"Claude Opus {ver.group(1).replace('-', '.')}" if ver else "Claude Opus"
    if "sonnet" in m:
        ver = re.search(r"sonnet[- ]?(\d+(?:[.-]\d+)?)", m)
        return f"Claude Sonnet {ver.group(1).replace('-', '.')}" if ver else "Claude Sonnet"
    if "haiku" in m:
        return "Claude Haiku"
    if "fable" in m:
        ver = re.search(r"fable[- ]?(\d+(?:[.-]\d+)?)", m)
        return f"Claude Fable {ver.group(1).replace('-', '.')}" if ver else "Claude Fable"
    if "claude" in m:
        return "Claude"
    if "gemini" in m:
        if "neon" in m:
            return "Gemini Neon"
        if "pro" in m:
            return "Gemini Pro"
        if "flash" in m:
            return "Gemini Flash"
        return "Gemini"
    if "gpt" in m or "codex" in m or "o3" in m or "o4" in m:
        if "codex" in m:
            return "OpenAI Codex"
        ver = re.search(r"(gpt[- ]?\d+(?:\.\d+)?(?:-\w+)?|o[34](?:-\w+)?)", m)
        return ver.group(1).upper().replace("-", " ") if ver else "OpenAI GPT"
    if "grok" in m:
        return "Grok"
    if "deepseek" in m:
        return "DeepSeek"
    if "qwen" in m:
        return "Qwen"
    return raw.strip()[:28]


_PROJ_INFO_CACHE: dict[str, tuple[str | None, bool, str | None]] = {}


def _is_rejected_path(p: str) -> bool:
    low = p.lower()
    for pref in _TEMP_PATH_PREFIXES:
        if low == pref or low.startswith(pref + "/"):
            return True
    if any(tok in low for tok in ("swebench", "-turn-", "/tmp_", "/tmp-", "/temp-", "/wt-")):
        return True
    parts = [seg.lower() for seg in Path(p).parts]
    if any(seg in _FORBIDDEN_PATH_SEGMENTS for seg in parts):
        return True
    return False


def _is_rejected_project_name(name: str) -> bool:
    low = name.lower()
    if not name or name.startswith(".") or low in GENERIC_DIRS:
        return True
    if re.search(r"-(?:[0-9a-f]{7,}|wt|worktree|tmp)$", low) or re.match(r"^[0-9a-f]{8,}$", low):
        return True
    if low.startswith(("tmp-", "tmp_", "temp-", "wt-", "swebench")) or re.match(
        r"(?:[a-z0-9]+-)?runner-(?=.*\d)", low
    ):
        return True
    return False


def _resolve_git_root_on_disk(start: Path) -> tuple[Path | None, Path | None]:
    """Walk up from start to enclosing .git; resolve linked worktrees to main repo root."""
    home = Path.home().resolve()
    try:
        cur = start.resolve()
    except OSError:
        cur = start
    while True:
        if cur == home or cur == cur.parent:
            return None, None
        git_entry = cur / ".git"
        if git_entry.is_dir():
            return cur, cur
        if git_entry.is_file():
            # Linked worktree: parse `gitdir: ...` and resolve `commondir`
            try:
                raw = git_entry.read_text(encoding="utf-8", errors="ignore").strip()
                if raw.lower().startswith("gitdir:"):
                    gd_raw = raw.split(":", 1)[1].strip()
                    gd = Path(gd_raw)
                    if not gd.is_absolute():
                        gd = (cur / gd).resolve()
                    else:
                        gd = gd.resolve()
                    commondir_f = gd / "commondir"
                    if commondir_f.is_file():
                        cd_raw = commondir_f.read_text(encoding="utf-8", errors="ignore").strip()
                        cd = Path(cd_raw)
                        if not cd.is_absolute():
                            cd = (gd / cd).resolve()
                        else:
                            cd = cd.resolve()
                        if cd.name == ".git":
                            return cd.parent, cur
                    if gd.name == ".git":
                        return gd.parent, cur
            except OSError:
                pass
            return cur, cur
        cur = cur.parent


def normalize_project_info(cwd: str | None) -> tuple[str | None, bool, str | None]:
    """
    Resolve a working directory to (project_name, is_real_project, git_root_path).
    - Walks up to enclosing .git root (resolving worktrees to the main repo name).
    - Rejects /tmp, /var, dotfiles, swebench, scratch, and nested subdirectories of repos.
    """
    if not cwd or not isinstance(cwd, str):
        return None, False, None
    p = cwd.strip()
    if p.startswith("file://"):
        p = urllib.parse.unquote(p[7:])
    p = p.rstrip("/")
    if not p or p in ("/", "~", str(Path.home())):
        return None, False, None
    if p in _PROJ_INFO_CACHE:
        return _PROJ_INFO_CACHE[p]

    if _is_rejected_path(p):
        _PROJ_INFO_CACHE[p] = (None, False, None)
        return None, False, None

    path_obj = Path(p)
    if path_obj.is_dir():
        main_root, local_git_root = _resolve_git_root_on_disk(path_obj)
        if main_root is not None:
            name = main_root.name
            if _is_rejected_project_name(name) or _is_rejected_path(str(main_root)):
                res = (None, False, None)
            else:
                res = (name, True, str(local_git_root or main_root))
            _PROJ_INFO_CACHE[p] = res
            return res

        # No enclosing .git — only accept top-level directory under a recognized project root
        parent_low = path_obj.parent.name.lower()
        name = path_obj.name
        if parent_low in PROJECT_ROOT_NAMES and not _is_rejected_project_name(name):
            res = (name, True, None)
        elif not _is_rejected_project_name(name) and path_obj.parent == Path.home().resolve():
            # Top-level non-dot folder directly inside ~ (e.g. ~/Sync or ~/Notes without .git)
            if name.lower() not in EXTRA_NON_PROJECT_DIRS:
                res = (name, False, None)
            else:
                res = (None, False, None)
        else:
            res = (None, False, None)
        _PROJ_INFO_CACHE[p] = res
        return res

    # Nonexistent path (e.g. deleted repo or remote machine path):
    # Collapse nested paths under a known project root (e.g. /home/u/Projects/foo/sub -> foo)
    parts = path_obj.parts
    for i, seg in enumerate(parts):
        if seg.lower() in PROJECT_ROOT_NAMES and i + 1 < len(parts):
            cand = parts[i + 1]
            if not _is_rejected_project_name(cand):
                res = (cand, True, None)
                _PROJ_INFO_CACHE[p] = res
                return res
            res = (None, False, None)
            _PROJ_INFO_CACHE[p] = res
            return res

    name = path_obj.name
    if _is_rejected_project_name(name):
        res = (None, False, None)
    else:
        res = (name, False, None)
    _PROJ_INFO_CACHE[p] = res
    return res


def normalize_project(cwd: str | None) -> str | None:
    return normalize_project_info(cwd)[0]


def extract_text_from_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                itype = item.get("type")
                if itype in ("text", "input_text", "output_text") and isinstance(item.get("text"), str):
                    parts.append(item["text"])
        return "\n".join(parts)
    return ""


_AIDER_COMMAND_RE = re.compile(
    r"^(?:!|/(?:add|chat-mode|clear|commit|context|copy|copy-context|diff|drop|edit|editor|editor-model|exit|git|help|"
    r"lint|load|ls|map|map-refresh|model|models|multiline-mode|ok|paste|quit|read-only|reasoning-effort|report|reset|"
    r"run|save|settings|test|think-tokens|tokens|undo|voice|weak-model|web)\b)",
    re.I,
)
_AIDER_CHAT_PREFIX_RE = re.compile(r"^/(?:ask|architect|code)\b\s*", re.I)


def _aider_human_text(text: str) -> str:
    """Drop Aider slash/shell commands; keep the question typed after /ask, /code or /architect."""
    kept = [ln for ln in text.splitlines() if not _AIDER_COMMAND_RE.match(ln.strip())]
    return _AIDER_CHAT_PREFIX_RE.sub("", "\n".join(kept).strip()).strip()


_CLINE_TOOL_HEADER_RE = re.compile(r"^\s*\[([a-z][a-z0-9_]*)(?:\s+for\s+.*?)?\]\s*(?:Result:|$)", re.S)
_CLINE_META_BLOCK_RE = re.compile(
    r"<(environment_details|file_content|folder_content|explicit_instructions|slack_context|url_content)\b[^>]*>"
    r".*?(?:</\1>|\Z)",
    re.S | re.I,
)
_CLINE_HUMAN_TAG_RE = re.compile(r"<(task|feedback|answer|user_message)>(.*?)</\1>", re.S | re.I)
_CLINE_NOTICE_RE = re.compile(
    r"^\s*(?:\[(?:ERROR|TASK RESUMPTION|NOTE)\b|The user denied this operation|The tool execution failed|"
    r"The user (?:has )?(?:provided|approved)|Tool \[|# (?:task_progress|TODO LIST)|\[Response interrupted)",
    re.I,
)
# Tools whose "result" is something the person typed back
_CLINE_REPLY_TOOLS = frozenset({
    "attempt_completion", "ask_followup_question", "plan_mode_respond", "new_task", "condense", "report_bug",
})


def _cline_human_text(content: Any) -> str:
    """Return only what the person typed in a Cline/Roo user message, or "" for tool results and notices."""
    if isinstance(content, str):
        blocks: list[tuple[str, bool]] = [(content, False)]
    elif isinstance(content, list):
        blocks = []
        for c in content:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "tool_result":
                blocks.append((extract_text_from_content(c.get("content")), True))
            elif isinstance(c.get("text"), str):
                blocks.append((c["text"], False))
    else:
        return ""

    tagged: list[str] = []
    plain: list[str] = []
    has_tool_output = False
    tool = ""
    for raw, is_native_result in blocks:
        text = _CLINE_META_BLOCK_RE.sub("", raw).strip()
        head = _CLINE_TOOL_HEADER_RE.match(text)
        if head:
            tool = head.group(1)
            text = text[head.end():].strip()
        in_tool_output = is_native_result or bool(tool)
        has_tool_output |= in_tool_output
        if not text:
            continue
        is_notice = bool(_CLINE_NOTICE_RE.match(text))
        # A file or command output may contain these tags too, so trust them only where a person can reply
        if not in_tool_output or is_notice or tool in _CLINE_REPLY_TOOLS or (
            is_native_result and _CLINE_HUMAN_TAG_RE.match(text)
        ):
            found = [m.group(2).strip() for m in _CLINE_HUMAN_TAG_RE.finditer(text)]
            if found:
                tagged.extend(f for f in found if f)
                continue
        if not in_tool_output and not is_notice:
            plain.append(text)
    if tagged:
        return "\n".join(tagged)
    return "" if has_tool_output else "\n".join(plain)


def _parse_workspace_uris(raw: Any) -> list[str]:
    if not raw:
        return []
    items: list[Any] = []
    if isinstance(raw, str):
        s = raw.strip()
        if s.startswith("["):
            try:
                parsed = json.loads(s)
                if isinstance(parsed, list):
                    items = parsed
            except json.JSONDecodeError:
                items = [s]
        else:
            items = [s]
    elif isinstance(raw, list):
        items = raw
    paths: list[str] = []
    for item in items:
        if not isinstance(item, str):
            continue
        u = item.strip()
        if u.startswith("file://"):
            u = urllib.parse.unquote(u[7:])
        if u:
            paths.append(u)
    return paths


def session_intervals(ts_list: list[dt.datetime]) -> list[tuple[float, float]]:
    """Convert session timestamps into wall-clock active intervals (split on >45m idle, cap gap at 12m)."""
    if not ts_list:
        return []
    epochs = sorted(t.timestamp() for t in ts_list)
    if len(epochs) == 1:
        return [(epochs[0], epochs[0] + 120.0)]
    intervals: list[tuple[float, float]] = []
    burst_start = 0
    for i in range(1, len(epochs)):
        if epochs[i] - epochs[i - 1] > 45 * 60:
            burst = epochs[burst_start:i]
            if len(burst) == 1:
                intervals.append((burst[0], burst[0] + 90.0))
            else:
                for x, y in zip(burst, burst[1:]):
                    intervals.append((x, x + max(1.0, min(y - x, 12 * 60.0))))
            burst_start = i
    burst = epochs[burst_start:]
    if len(burst) == 1:
        intervals.append((burst[0], burst[0] + 90.0))
    else:
        for x, y in zip(burst, burst[1:]):
            intervals.append((x, x + max(1.0, min(y - x, 12 * 60.0))))
    return intervals


def merge_intervals(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Union overlapping [start, end] intervals so wall-clock hours can never exceed 24h/day."""
    valid = [(float(a), float(b)) for a, b in intervals if b > a]
    if not valid:
        return []
    valid.sort(key=lambda pair: pair[0])
    merged: list[tuple[float, float]] = [valid[0]]
    for a, b in valid[1:]:
        pa, pb = merged[-1]
        if a <= pb:
            if b > pb:
                merged[-1] = (pa, b)
        else:
            merged.append((a, b))
    return merged


def human_session_intervals(
    user_ts_list: list[dt.datetime],
    all_ts_list: list[dt.datetime] | None = None,
) -> list[tuple[float, float]]:
    """Convert actual human prompt timestamps into hands-on active intervals.

    Unattended autonomous assistant stretches after a single human prompt do NOT count
    as hands-on time:
    - Consecutive human prompts <= 15 min apart bridge with min(gap, 12 min).
    - At the end of a prompt burst (or an isolated prompt), if assistant activity follows
      within 15 min (before the next prompt), credit a short waiting/review tail capped
      at 5 min (at least 3 min once a reply arrives).
    - An isolated prompt (or tiny burst < 2 min) with no recorded assistant activity
      credits 2 min.
    """
    if not user_ts_list:
        return []
    u_epochs = sorted(t.timestamp() for t in user_ts_list)
    all_epochs = sorted(t.timestamp() for t in all_ts_list) if all_ts_list else []

    def _assistant_tail_end(u_ep: float, next_u_ep: float | None) -> float | None:
        if not all_epochs:
            return None
        idx = bisect.bisect_right(all_epochs, u_ep)
        if idx >= len(all_epochs):
            return None
        first_after = all_epochs[idx]
        if next_u_ep is not None and first_after >= next_u_ep:
            return None
        if first_after - u_ep > 15 * 60:
            return None
        cap_end = u_ep + 5 * 60.0
        if next_u_ep is not None:
            cap_end = min(cap_end, next_u_ep)
        end_idx = bisect.bisect_right(all_epochs, cap_end) - 1
        if end_idx >= idx:
            latest_in_win = all_epochs[end_idx]
            tail_end = min(cap_end, max(u_ep + 180.0, latest_in_win + 60.0))
        else:
            tail_end = cap_end
        return tail_end if tail_end > u_ep else None

    intervals: list[tuple[float, float]] = []
    n = len(u_epochs)
    burst_start = 0
    for i in range(n):
        is_burst_end = (i == n - 1) or (u_epochs[i + 1] - u_epochs[i] > 15 * 60)
        if not is_burst_end:
            gap = u_epochs[i + 1] - u_epochs[i]
            intervals.append((u_epochs[i], u_epochs[i] + max(1.0, min(gap, 12 * 60.0))))
        else:
            next_u = u_epochs[i + 1] if i + 1 < n else None
            tail_end = _assistant_tail_end(u_epochs[i], next_u)
            if tail_end is not None:
                intervals.append((u_epochs[i], tail_end))
            elif i == burst_start or (u_epochs[i] - u_epochs[burst_start]) < 120.0:
                intervals.append((u_epochs[burst_start], u_epochs[burst_start] + 120.0))
            burst_start = i + 1
    return intervals


def subtract_intervals(
    base: list[tuple[float, float]],
    cut: list[tuple[float, float]],
) -> list[tuple[float, float]]:
    """Return merged intervals in `base` that are not covered by `cut`."""
    b_list = merge_intervals(base)
    c_list = merge_intervals(cut)
    if not b_list or not c_list:
        return b_list
    out: list[tuple[float, float]] = []
    ci = 0
    nc = len(c_list)
    for ba, bb in b_list:
        cur = ba
        while ci < nc and c_list[ci][1] <= cur:
            ci += 1
        j = ci
        while j < nc and c_list[j][0] < bb:
            ca, cb = c_list[j]
            if ca > cur:
                out.append((cur, min(ca, bb)))
            cur = max(cur, cb)
            if cur >= bb:
                break
            j += 1
        if cur < bb:
            out.append((cur, bb))
    return out


def _discover_git_repos(
    roots: list[Path],
    max_depth: int = 4,
    max_dirs_per_root: int = 4000,
) -> set[Path]:
    """Fast bounded breadth-first discovery of git repos up to `max_depth` levels deep.

    - Never follows symlinks during traversal (`follow_symlinks=False`).
    - Skips hidden dot-directories and heavy vendor/build/cache directories.
    - Continues descending up to `max_depth` even inside a parent `.git` repo (while
      pruning common source/asset folders) so nested repos inside a synced `.git`
      container are discovered cleanly and quickly.
    """
    candidates: set[Path] = set()
    seen_roots: set[Path] = set()

    for raw_root in roots:
        try:
            if not raw_root.is_dir():
                continue
            root = raw_root.resolve()
        except OSError:
            continue
        if root in seen_roots:
            continue
        seen_roots.add(root)

        queue: collections.deque[tuple[str, int, bool]] = collections.deque([(str(root), 0, False)])
        visited = 0

        while queue and visited < max_dirs_per_root:
            cur_path, depth, inside_git = queue.popleft()
            visited += 1

            has_git = False
            subdirs: list[str] = []
            try:
                with os.scandir(cur_path) as it:
                    for entry in it:
                        name = entry.name
                        if name == ".git":
                            has_git = True
                            continue
                        if depth >= max_depth:
                            continue
                        if name.startswith("."):
                            continue
                        if name.lower() in _GIT_DISCOVERY_SKIP_DIRS:
                            continue
                        try:
                            if entry.is_dir(follow_symlinks=False):
                                subdirs.append(entry.path)
                        except OSError:
                            continue
            except OSError:
                continue

            now_inside_git = inside_git or has_git
            if has_git:
                try:
                    candidates.add(Path(cur_path).resolve())
                except OSError:
                    candidates.add(Path(cur_path))

            if depth < max_depth and subdirs:
                subdirs.sort()
                for sp in subdirs:
                    if now_inside_git and os.path.basename(sp).lower() in _GIT_INSIDE_REPO_SKIP_DIRS:
                        continue
                    queue.append((sp, depth + 1, now_inside_git))

    return candidates


def intervals_hours(intervals: list[tuple[float, float]]) -> float:
    return round(sum(max(0.0, b - a) for a, b in intervals) / 3600.0, 1)


def _span_days(min_d: str, max_d: str) -> int:
    if not min_d or not max_d:
        return 0
    try:
        return max(1, (dt.date.fromisoformat(max_d) - dt.date.fromisoformat(min_d)).days + 1)
    except ValueError:
        return 0


def _fmt_span(min_d: str, max_d: str) -> str:
    if not min_d or not max_d:
        return ""
    try:
        d1 = dt.date.fromisoformat(min_d)
        d2 = dt.date.fromisoformat(max_d)
    except ValueError:
        return ""
    if d1 == d2:
        return f"{d1.strftime('%b')} {d1.day}"
    if d1.month == d2.month and d1.year == d2.year:
        return f"{d1.strftime('%b')} {d1.day}\u2013{d2.day}"
    return f"{d1.strftime('%b')} {d1.day}\u2013{d2.strftime('%b')} {d2.day}"


def _classify_tool(t: str) -> str:
    t_low = t.strip().lower()
    cat = TOOL_CATEGORY_MAP.get(t_low)
    if cat:
        return cat
    if "mcp" in t_low:
        return "MCP & Integrations"
    if "git" in t_low or "bash" in t_low or "shell" in t_low or "exec" in t_low:
        return "Shell & Commands"
    if "read" in t_low or "view" in t_low or "list" in t_low:
        return "File Reads"
    if "edit" in t_low or "write" in t_low or "patch" in t_low:
        return "Code Edits"
    if "search" in t_low or "find" in t_low or "grep" in t_low or "glob" in t_low:
        return "Code Search"
    if "todo" in t_low or "plan" in t_low or "step" in t_low or "task" in t_low:
        return "Planning & Tasks"
    return "Other Tools"


def _extract_lazy_tag(body: str) -> str:
    subj = (body.strip().splitlines()[0] if body.strip() else "").strip()
    if not subj or "@" in subj or subj.lower().startswith("merge "):
        return ""
    stripped = re.sub(
        r"^(fix|chore|wip|style|refactor|docs|test)\s*:\s*", "", subj, flags=re.I
    ).strip()
    subj_low = re.sub(r"[^a-z0-9 ]+", "", subj.lower()).strip()
    bare_low = re.sub(r"[^a-z0-9 ]+", "", stripped.lower()).strip()
    lazy_exact = {
        "fix", "wip", "update", "cleanup", "polish", "test", "fixes", "typo",
        "refactor", "temp", "tmp", "save", "done", "ok", "stuff", "misc",
        "checkpoint", "tweak", "tweaks", "minor", "nit", "oops", "revert",
    }
    if subj_low in lazy_exact:
        return subj_low
    if bare_low in lazy_exact:
        return bare_low
    if subj_low and len(subj_low) <= 14 and len(subj_low.split()) <= 2 and subj_low.startswith(
        ("fix ", "wip ", "quick ")
    ):
        return subj_low
    return ""


def _fmt_hour(h: int) -> str:
    if h == 0:
        return "12 AM"
    if h < 12:
        return f"{h} AM"
    if h == 12:
        return "12 PM"
    return f"{h - 12} PM"


def _fmt_time_12h(t: dt.datetime) -> str:
    h = t.hour % 12 or 12
    ampm = "AM" if t.hour < 12 else "PM"
    return f"{h}:{t.minute:02d} {ampm}"


class Collector:
    def __init__(
        self,
        year: int,
        machine: str | None = None,
        author_emails: list[str] | None = None,
        git_authors: list[str] | None = None,
    ):
        self.year = year
        self.machine = (machine or socket.gethostname() or "local").strip()
        self.author_emails = list(author_emails or [])
        self.git_authors = list(git_authors or [])

        self.harnesses: collections.Counter[str] = collections.Counter()
        self.models: collections.Counter[str] = collections.Counter()
        self.tools: collections.Counter[str] = collections.Counter()
        self.tool_categories: collections.Counter[str] = collections.Counter()
        self.prompts: list[dict[str, Any]] = []
        self.sessions: dict[str, dict[str, Any]] = {}
        self.real_projects: set[str] = set()

        self.tokens_in = 0
        self.tokens_out = 0
        self.tokens_cache_read = 0
        self.tokens_cache_create = 0
        self.assistant_turns = 0
        self.sources_found: set[str] = set()
        self.harness_days: dict[str, set[str]] = collections.defaultdict(set)

        self.git_repos: list[dict[str, Any]] = []
        self.git_commits_total = 0
        self.git_commits_ai = 0
        self.git_daily: collections.Counter[str] = collections.Counter()
        self.git_lazy_commits: collections.Counter[str] = collections.Counter()
        self.git_lines_added = 0
        self.git_lines_deleted = 0
        self.git_commit_records: dict[str, list[Any]] = {}
        self.git_repo_names: dict[str, str] = {}
        self.git_repo_languages: dict[str, collections.Counter[str]] = collections.defaultdict(
            collections.Counter
        )

        self.languages: collections.Counter[str] = collections.Counter()
        self.sycophancy: collections.Counter[str] = collections.Counter()
        self.discovered_cwds: set[str] = set()

        # Cross-harness prompt deduplication (used by T3 Code wrapper dedup)
        self._prompt_fp_times: dict[str, list[float | None]] = collections.defaultdict(list)
        self._prompt_day_fps: dict[str, list[tuple[float | None, str]]] = collections.defaultdict(list)
        self._seen_provider_sessions: set[str] = set()
        self._seen_codex_sessions: set[str] = set()
        self._seen_codex_item_ids: set[str] = set()
        self._seen_codex_token_events: set[tuple[tuple[int, int, int], tuple[int, int, int]]] = set()
        self._t3_auto_texts: set[str] = set()
        # Provider-log replies by text fingerprint, so T3 Code copies of them are not counted again
        self._provider_reply_times: dict[str, list[float | None]] = collections.defaultdict(list)
        # Ordered prompts per Codex thread (and its parents), so forks can drop the history they replay
        self._codex_prompt_seqs: dict[str, list[str]] = {}
        self._codex_parents: dict[str, list[str]] = {}
        self.model_tokens: dict[str, dict[str, int]] = {}
        self.folder_scan_counts: dict[str, int] = {}
        self.skipped_files: int = 0
        self.skipped_zst_files: int = 0
        self.missing_project_dirs: int = 0
        self.repo_path_to_canonical: dict[str, str] = {}
        self.project_aliases: dict[str, str] = {}
        self.include_graveyard_names: bool = False
        self.linked_environments_count: int = 0
        self.warnings: list[str] = []

    def scan_assistant_text(self, text: str) -> None:
        if not text:
            return
        head = text[:1600]
        if ABSOLUTELY_RIGHT_RE.search(head):
            self.sycophancy["absolutely_right"] += 1
        if GOOD_CATCH_RE.search(head):
            self.sycophancy["good_catch"] += 1
        if APOLOGY_RE.search(head):
            self.sycophancy["apologies"] += 1

    def record_file_path(self, path_str: Any, is_edit: bool = False) -> str | None:
        """Unquote path; record code language ONLY for real edits (never passive reads)."""
        if not isinstance(path_str, str):
            return None
        cleaned = path_str.strip().strip("\"'`").strip()
        if not cleaned or len(cleaned) > 512:
            return None
        if "\n" in cleaned:
            cleaned = cleaned.splitlines()[0].strip().strip("\"'`").strip()
        if not cleaned or "." not in os.path.basename(cleaned):
            return None
        if is_edit and not is_non_code_path(cleaned):
            ext = os.path.splitext(cleaned.lower())[1]
            lang = LANG_EXT_MAP.get(ext)
            if lang and lang != "Markdown":
                self.languages[lang] += 1
        return cleaned

    def in_year(self, ts: dt.datetime | None) -> bool:
        if ts is None:
            return True
        return ts.year == self.year

    def _note_coverage(self, harness: str, ts: dt.datetime | None) -> None:
        if ts is not None and self.in_year(ts):
            self.harness_days[harness].add(ts.strftime("%Y-%m-%d"))

    def _get_or_create_session(
        self,
        session_key: str,
        harness: str,
        project: str | None = None,
        is_subagent: bool = False,
    ) -> dict[str, Any]:
        s = self.sessions.get(session_key)
        if s is None:
            s = {
                "id": session_key,
                "harness": harness,
                "project": project,
                "timestamps": [],
                "user_timestamps": [],
                "user_turns": 0,
                "assistant_turns": 0,
                "tool_calls": 0,
                "is_subagent": bool(is_subagent),
                "has_human_prompt": False,
                "machine": self.machine,
                "files": set(),
                "events": [],
                "prompt_days": set(),
                "turn_days": collections.Counter(),
                "prompt_day_counts": collections.Counter(),
            }
            self.sessions[session_key] = s
        if project and not s["project"]:
            s["project"] = project
        if is_subagent:
            s["is_subagent"] = True
        return s

    def mark_subagent(self, session_key: str) -> None:
        s = self.sessions.get(session_key)
        if s is not None:
            s["is_subagent"] = True

    def _add_model_tokens(
        self,
        model: str | None,
        tok_in: int,
        tok_out: int,
        tok_cache_read: int,
        tok_cache_create: int,
    ) -> None:
        m = normalize_model(model)
        if m == "Unknown":
            return
        if not (tok_in or tok_out or tok_cache_read or tok_cache_create):
            return
        slot = self.model_tokens.setdefault(m, {"in": 0, "out": 0, "cache_read": 0, "cache_create": 0})
        slot["in"] += max(0, int(tok_in))
        slot["out"] += max(0, int(tok_out))
        slot["cache_read"] += max(0, int(tok_cache_read))
        slot["cache_create"] += max(0, int(tok_cache_create))

    def _note_folder(self, folder: Path, count: int) -> None:
        if count <= 0:
            return
        try:
            home = Path.home().resolve()
            rel = folder.resolve().relative_to(home)
            label = f"~/{rel.as_posix()}"
        except Exception:
            label = folder.name
        self.folder_scan_counts[label] = self.folder_scan_counts.get(label, 0) + count

    def _canonical_project(self, proj: str | None, cwd: str | None = None) -> str | None:
        if cwd:
            try:
                norm_c = os.path.normpath(cwd)
                if norm_c in self.repo_path_to_canonical:
                    proj = self.repo_path_to_canonical[norm_c]
                else:
                    for rpath, cname in self.repo_path_to_canonical.items():
                        if norm_c.startswith(rpath + os.sep):
                            proj = cname
                            break
            except Exception:
                pass
        if proj and self.project_aliases:
            proj = self.project_aliases.get(proj.lower(), self.project_aliases.get(proj, proj))
        return proj

    def _register_cwd(self, cwd: str | None) -> str | None:
        if not cwd or not isinstance(cwd, str):
            return None
        p = cwd.strip()
        if p.startswith("file://"):
            p = urllib.parse.unquote(p[7:])
        if p and not _is_rejected_path(p):
            if os.path.isdir(p):
                self.discovered_cwds.add(p)
            elif p.startswith("/") and not p.startswith(("/tmp/", "/var/", "/private/tmp/")):
                self.missing_project_dirs += 1
        proj, is_real, git_root = normalize_project_info(p)
        if git_root and os.path.isdir(git_root) and not _is_rejected_path(git_root):
            self.discovered_cwds.add(git_root)
        proj = self._canonical_project(proj, git_root or p)
        if proj and is_real:
            self.real_projects.add(proj)
        return proj

    def _prompt_fingerprint(self, cleaned: str) -> str:
        return re.sub(r"\s+", " ", cleaned.lower()).strip()[:80]

    def _record_prompt_fp(self, cleaned: str, ts: dt.datetime | None) -> None:
        fp = self._prompt_fingerprint(cleaned)
        if not fp:
            return
        ep = ts.timestamp() if ts is not None else None
        self._prompt_fp_times[fp].append(ep)
        if ts is not None and len(fp) >= 24:
            self._prompt_day_fps[ts.strftime("%Y-%m-%d")].append((ep, fp))

    @staticmethod
    def _reply_fingerprint(text: str) -> str:
        return re.sub(r"\W+", " ", (text or "")[:600].lower()).strip()[:120]

    def _is_provider_reply(self, text: str, ts: dt.datetime | None) -> bool:
        """True if a provider log already holds this reply (short replies must also be close in time)."""
        fp = self._reply_fingerprint(text)
        if not fp:
            return False
        times = self._provider_reply_times.get(fp)
        if not times:
            return False
        if len(fp) >= 60 or ts is None:
            return True
        ep = ts.timestamp()
        return any(t is None or abs(t - ep) <= 600.0 for t in times)

    def _is_duplicate_prompt(self, cleaned: str, ts: dt.datetime | None, window_sec: float = 180.0) -> bool:
        fp = self._prompt_fingerprint(cleaned)
        if not fp:
            return True
        ep = ts.timestamp() if ts is not None else None
        existing_times = self._prompt_fp_times.get(fp)
        if existing_times:
            if ep is None:
                return True
            for et in existing_times:
                if et is None or abs(et - ep) <= window_sec:
                    return True
        if ep is not None and len(fp) >= 24:
            day = ts.strftime("%Y-%m-%d") if ts else ""
            for et, efp in self._prompt_day_fps.get(day, ()):
                if et is not None and abs(et - ep) <= window_sec:
                    if fp[:40] in efp or efp[:40] in fp:
                        return True
        return False

    def record_tools(
        self,
        harness: str,
        session_key: str,
        tools: list[str],
        ts: dt.datetime | None,
        cwd: str | None = None,
        is_subagent: bool = False,
        files: list[str] | None = None,
    ) -> None:
        """Record tool calls without inflating assistant_turns or models."""
        if not self.in_year(ts):
            return
        self.sources_found.add(harness)
        self._note_coverage(harness, ts)
        proj = self._register_cwd(cwd)
        s = self._get_or_create_session(session_key, harness, proj, is_subagent=is_subagent)
        if ts is not None:
            s["timestamps"].append(ts)
        clean_tools: list[str] = []
        for t in tools or []:
            ts_name = str(t).strip()
            if not ts_name:
                continue
            clean_tools.append(ts_name)
            self.tools[ts_name] += 1
            self.tool_categories[_classify_tool(ts_name)] += 1
            s["tool_calls"] += 1
        clean_files = [f for f in (files or []) if f]
        for fp in clean_files:
            s["files"].add(fp)
        if clean_tools or clean_files:
            # Attach to the most recent assistant event if closely timed, else append tool event
            if (
                s["events"]
                and s["events"][-1]["role"] == "assistant"
                and (
                    ts is None
                    or s["events"][-1]["ts"] is None
                    or abs((ts - s["events"][-1]["ts"]).total_seconds()) <= 30
                )
            ):
                s["events"][-1]["tools"].extend(clean_tools)
                s["events"][-1]["files"].extend(clean_files)
            else:
                s["events"].append(
                    {
                        "role": "assistant",
                        "text": "",
                        "ts": ts,
                        "tools": clean_tools,
                        "files": clean_files,
                    }
                )

    def add_user_prompt(
        self,
        harness: str,
        session_key: str,
        text: str,
        ts: dt.datetime | None,
        cwd: str | None = None,
        is_subagent: bool = False,
    ) -> bool:
        if not self.in_year(ts):
            return False
        cleaned = clean_prompt_text(text)
        if not cleaned:
            return False
        if self._t3_auto_texts and self._prompt_fingerprint(cleaned) in self._t3_auto_texts:
            return False
        self.sources_found.add(harness)
        self._note_coverage(harness, ts)
        proj = self._register_cwd(cwd)
        s = self._get_or_create_session(session_key, harness, proj, is_subagent=is_subagent)
        if ts is not None:
            s["timestamps"].append(ts)
        if s["is_subagent"]:
            return False

        s["user_turns"] += 1
        s["has_human_prompt"] = True
        if ts is not None:
            s["user_timestamps"].append(ts)
            day = ts.strftime("%Y-%m-%d")
            s["prompt_days"].add(day)
            s["prompt_day_counts"][day] += 1
            s["turn_days"][day] += 1

        stored_text = cleaned[:4000]
        n_words = len(cleaned.split())
        s["events"].append(
            {
                "role": "user",
                "text": stored_text,
                "ts": ts,
                "tools": [],
                "files": [],
            }
        )
        self.prompts.append(
            {
                "text": stored_text,
                "words": n_words,
                "pasted_blob": n_words > 2000 and _looks_like_pasted_blob(cleaned),
                "ts": ts,
                "harness": harness,
                "project": proj,
                "session_key": session_key,
                "machine": self.machine,
            }
        )
        self._record_prompt_fp(cleaned, ts)
        return True

    def add_assistant_turn(
        self,
        harness: str,
        session_key: str,
        model: str | None,
        ts: dt.datetime | None,
        tokens_in: int = 0,
        tokens_out: int = 0,
        cache_read: int = 0,
        cache_create: int = 0,
        tools: list[str] | None = None,
        cwd: str | None = None,
        is_subagent: bool = False,
        text: str = "",
        files: list[str] | None = None,
    ) -> None:
        if not self.in_year(ts):
            return
        self.sources_found.add(harness)
        self._note_coverage(harness, ts)
        self.assistant_turns += 1
        if text and harness != "T3 Code":
            reply_fp = self._reply_fingerprint(text)
            if reply_fp:
                self._provider_reply_times[reply_fp].append(ts.timestamp() if ts is not None else None)
        m = normalize_model(model)
        if m != "Unknown":
            self.models[m] += 1
        self.tokens_in += max(0, int(tokens_in or 0))
        self.tokens_out += max(0, int(tokens_out or 0))
        self.tokens_cache_read += max(0, int(cache_read or 0))
        self.tokens_cache_create += max(0, int(cache_create or 0))
        self._add_model_tokens(
            m,
            int(tokens_in or 0),
            int(tokens_out or 0),
            int(cache_read or 0),
            int(cache_create or 0),
        )

        proj = self._register_cwd(cwd)
        s = self._get_or_create_session(session_key, harness, proj, is_subagent=is_subagent)
        s["assistant_turns"] += 1
        if ts is not None:
            s["timestamps"].append(ts)
            s["turn_days"][ts.strftime("%Y-%m-%d")] += 1

        clean_tools: list[str] = []
        for t in tools or []:
            ts_name = str(t).strip()
            if not ts_name:
                continue
            clean_tools.append(ts_name)
            self.tools[ts_name] += 1
            self.tool_categories[_classify_tool(ts_name)] += 1
            s["tool_calls"] += 1

        clean_files = [f for f in (files or []) if f]
        for fp in clean_files:
            s["files"].add(fp)

        s["events"].append(
            {
                "role": "assistant",
                "text": (text or "")[:600],
                "ts": ts,
                "tools": clean_tools,
                "files": clean_files,
            }
        )

    # ---------------- HARNESS SCANNERS ----------------

    def scan_claude(self, root: Path | None, extra_dirs: Sequence[Path] = ()) -> None:
        # Collect candidate .jsonl files from primary ~/.claude/projects AND any --extra-claude-dir
        # (supporting both <dir>/projects/**/*.jsonl and direct <dir>/**/*.jsonl mirrors).
        scan_roots: list[Path] = []
        if root is not None and (root / "projects").is_dir():
            scan_roots.append(root / "projects")
        for ed in extra_dirs:
            if not ed.is_dir():
                continue
            if (ed / "projects").is_dir():
                scan_roots.append(ed / "projects")
            else:
                scan_roots.append(ed)

        # Strict session-ID deduplication across primary + mirrored directories:
        # keep the largest (tie-break newest mtime) copy for each (sess_id, is_subagent).
        best_files: dict[tuple[str, bool], tuple[int, float, Path]] = {}
        seen_realpaths: set[str] = set()
        for sroot in scan_roots:
            try:
                it = sroot.rglob("*.jsonl")
            except OSError:
                continue
            root_cnt = 0
            for jf in it:
                if jf.name == "history.jsonl":
                    continue
                root_cnt += 1
                try:
                    rp = str(jf.resolve())
                except OSError:
                    rp = str(jf)
                if rp in seen_realpaths:
                    continue
                seen_realpaths.add(rp)
                try:
                    st = jf.stat()
                    sz, mtime = st.st_size, st.st_mtime
                except OSError:
                    self.skipped_files += 1
                    continue
                sess_id = jf.stem
                file_is_subagent = "subagents" in jf.parts
                key = (sess_id, file_is_subagent)
                prev = best_files.get(key)
                if prev is None or (sz, mtime) > (prev[0], prev[1]):
                    best_files[key] = (sz, mtime, jf)
            if root_cnt:
                self._note_folder(sroot, root_cnt)

        seen_sessions: set[str] = set()
        seen_assistant_msg_ids: set[str] = set()
        # Resumed/copied sessions repeat earlier user records: same uuid, or same instant and same text
        seen_user_msgs: set[Any] = set()

        for (sess_id, file_is_subagent), (_sz, _mtime, jf) in sorted(
            best_files.items(), key=lambda kv: (kv[0][0], kv[0][1])
        ):
            seen_sessions.add(sess_id)
            self._seen_provider_sessions.add(sess_id.lower())
            skey = f"claude:{sess_id}"
            non_sidechain_seen = False
            sidechain_seen = False
            assistant_by_msg: dict[str, dict[str, Any]] = {}

            try:
                with jf.open("r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        # Lossless fast pre-filter: only skip known non-message records or giant
                        # toolUseResult user frames (never skip an assistant line whose "type" sits late in JSON).
                        head = line[:1024]
                        if (
                            '"type":"progress"' in head
                            or '"type": "progress"' in head
                            or '"type":"file-history-snapshot"' in head
                            or '"type": "file-history-snapshot"' in head
                            or '"type":"queue-operation"' in head
                            or '"type": "queue-operation"' in head
                            or '"type":"system"' in head
                            or '"type": "system"' in head
                        ):
                            continue
                        if len(line) > 4096 and (
                            '"toolUseResult"' in head
                            or '"toolUseResult"' in line[-2048:]
                        ):
                            continue
                        try:
                            d = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        typ = d.get("type")
                        ts = parse_ts(d.get("timestamp"))
                        cwd = d.get("cwd")
                        is_side = bool(d.get("isSidechain"))
                        if typ in ("user", "assistant"):
                            if is_side:
                                sidechain_seen = True
                            else:
                                non_sidechain_seen = True

                        if typ == "user":
                            if (
                                d.get("toolUseResult") is not None
                                or is_side
                                or d.get("isMeta")
                                or d.get("isCompactSummary")
                            ):
                                continue
                            origin = d.get("origin")
                            if isinstance(origin, dict):
                                okind = str(origin.get("kind") or "").strip().lower()
                                if okind and okind not in (
                                    "user", "human", "cli", "ide", "ui", "web", "terminal"
                                ):
                                    continue
                            elif isinstance(origin, str) and origin.strip().lower() in (
                                "task-notification", "system", "agent", "hook", "cron",
                                "background", "subagent", "compact", "synthetic",
                            ):
                                continue
                            msg = d.get("message") or {}
                            content = msg.get("content") if isinstance(msg, dict) else ""
                            if isinstance(content, list) and all(
                                isinstance(c, dict) and c.get("type") == "tool_result"
                                for c in content
                            ):
                                continue
                            text = extract_text_from_content(content)
                            if text:
                                u_keys: list[Any] = []
                                if d.get("uuid"):
                                    u_keys.append(str(d["uuid"]))
                                if ts is not None:
                                    u_keys.append((ts.timestamp(), text[:200]))
                                if any(k in seen_user_msgs for k in u_keys):
                                    continue
                                if self.add_user_prompt(
                                    "Claude Code", skey, text, ts, cwd, is_subagent=file_is_subagent
                                ):
                                    seen_user_msgs.update(u_keys)
                        elif typ == "assistant":
                            msg = d.get("message") or {}
                            if not isinstance(msg, dict):
                                continue
                            raw_mid = msg.get("id") or d.get("uuid")
                            if raw_mid and str(raw_mid) in seen_assistant_msg_ids:
                                continue
                            mid = raw_mid or f"{sess_id}:{len(assistant_by_msg)}"
                            usage = msg.get("usage") or {}
                            tool_uses: dict[str, tuple[str, list[tuple[str, bool]]]] = {}
                            content = msg.get("content")
                            asst_text = ""
                            if isinstance(content, list):
                                tparts = []
                                for idx, blk in enumerate(content):
                                    if not isinstance(blk, dict):
                                        continue
                                    if blk.get("type") == "tool_use":
                                        name = str(blk.get("name") or "").strip()
                                        if not name:
                                            continue
                                        tid = str(blk.get("id") or f"noid:{mid}:{idx}:{name}")
                                        inp = blk.get("input") or {}
                                        fpaths: list[tuple[str, bool]] = []
                                        if isinstance(inp, dict):
                                            ie = is_edit_tool(name)
                                            for pk in ("file_path", "path", "Path", "TargetFile", "notebook_path"):
                                                val = inp.get(pk)
                                                if isinstance(val, str) and val.strip():
                                                    fpaths.append((val, ie))
                                        tool_uses[tid] = (name, fpaths)
                                    elif blk.get("type") == "text" and isinstance(blk.get("text"), str):
                                        tparts.append(blk["text"])
                                asst_text = "\n".join(tparts)
                            elif isinstance(content, str):
                                asst_text = content

                            prev = assistant_by_msg.get(mid)
                            entry = {
                                "model": msg.get("model") or d.get("requestedModel"),
                                "ts": ts,
                                "in": int(usage.get("input_tokens") or 0),
                                "out": int(usage.get("output_tokens") or 0),
                                "cr": int(usage.get("cache_read_input_tokens") or 0),
                                "cc": int(usage.get("cache_creation_input_tokens") or 0),
                                "tool_uses": tool_uses,
                                "cwd": cwd,
                                "text": asst_text,
                                "raw_mid": str(raw_mid) if raw_mid else "",
                            }
                            if prev is None:
                                assistant_by_msg[mid] = entry
                            else:
                                prev["out"] = max(prev["out"], entry["out"])
                                prev["in"] = max(prev["in"], entry["in"])
                                prev["cr"] = max(prev["cr"], entry["cr"])
                                prev["cc"] = max(prev["cc"], entry["cc"])
                                # Dedupe tool_use blocks strictly by tool_use.id, NEVER by tool name
                                for tid, tup in tool_uses.items():
                                    if tid not in prev["tool_uses"] or (
                                        not prev["tool_uses"][tid][1] and tup[1]
                                    ):
                                        prev["tool_uses"][tid] = tup
                                if entry["model"] and not prev["model"]:
                                    prev["model"] = entry["model"]
                                if entry["cwd"] and not prev["cwd"]:
                                    prev["cwd"] = entry["cwd"]
                                if len(entry["text"]) > len(prev.get("text", "")):
                                    prev["text"] = entry["text"]
            except OSError:
                continue

            sess_is_subagent = file_is_subagent or (sidechain_seen and not non_sidechain_seen)
            if sess_is_subagent:
                self.mark_subagent(skey)
            for e in assistant_by_msg.values():
                if e.get("raw_mid"):
                    seen_assistant_msg_ids.add(e["raw_mid"])
                if e.get("text"):
                    self.scan_assistant_text(e["text"])
                tools_list: list[str] = []
                turn_files: list[str] = []
                for _tid, (tname, fpaths) in e["tool_uses"].items():
                    tools_list.append(tname)
                    for fp_raw, ie in fpaths:
                        norm_fp = self.record_file_path(fp_raw, is_edit=ie)
                        if norm_fp:
                            turn_files.append(norm_fp)
                self.add_assistant_turn(
                    "Claude Code",
                    skey,
                    e["model"],
                    e["ts"],
                    e["in"],
                    e["out"],
                    e["cr"],
                    e["cc"],
                    tools_list,
                    e["cwd"],
                    is_subagent=sess_is_subagent,
                    text=e.get("text", ""),
                    files=turn_files,
                )

        # Fallback: history.jsonl for sessions not already present in projects/ or extra mirrors
        hist_candidates: list[Path] = []
        if root is not None:
            hist_candidates.append(root / "history.jsonl")
        for ed in extra_dirs:
            hist_candidates.append(ed / "history.jsonl")
        for hist in hist_candidates:
            if not hist.is_file():
                continue
            try:
                with hist.open("r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        try:
                            d = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        sid = str(d.get("sessionId") or "")
                        if sid and sid in seen_sessions:
                            continue
                        text = d.get("display") or ""
                        ts = parse_ts(d.get("timestamp"))
                        cwd = d.get("project")
                        if text:
                            self.add_user_prompt("Claude Code", f"claude:{sid or 'hist'}", text, ts, cwd)
            except OSError:
                pass

    def _load_codex_state_meta(self, root: Path) -> tuple[set[str], dict[str, str]]:
        child_ids: set[str] = set()
        thread_cwds: dict[str, str] = {}
        for db in sorted(root.glob("state*.sqlite*")):
            if str(db).endswith(("-wal", "-shm")):
                continue
            conn = open_sqlite_ro(db)
            if conn is None:
                continue
            try:
                tbls = {
                    r[0]
                    for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
                }
                if "thread_spawn_edges" in tbls:
                    for (cid,) in conn.execute("SELECT child_thread_id FROM thread_spawn_edges"):
                        if cid:
                            child_ids.add(str(cid))
                if "threads" in tbls:
                    cols = {r[1] for r in conn.execute("PRAGMA table_info(threads)")}
                    if "id" in cols and "cwd" in cols:
                        for tid, cwd in conn.execute("SELECT id, cwd FROM threads"):
                            if tid and cwd:
                                thread_cwds[str(tid)] = str(cwd)
                    if "id" in cols and "attached_thread_parent_id" in cols:
                        for (tid,) in conn.execute(
                            "SELECT id FROM threads WHERE attached_thread_parent_id IS NOT NULL AND attached_thread_parent_id != ''"
                        ):
                            if tid:
                                child_ids.add(str(tid))
            except sqlite3.Error:
                pass
            finally:
                conn.close()
        return child_ids, thread_cwds

    def _extract_codex_tool_files(self, name: str, payload: dict[str, Any]) -> list[str]:
        files: list[str] = []
        ie = is_edit_tool(name)
        raw_input = payload.get("input")
        raw_args = payload.get("arguments")

        # apply_patch format: *** Update File: path / *** Add File: path
        for blob in (raw_input, raw_args):
            if isinstance(blob, str) and "*** " in blob:
                for m in APPLY_PATCH_FILE_RE.finditer(blob):
                    fp = self.record_file_path(m.group(1), is_edit=True)
                    if fp:
                        files.append(fp)

        # JSON dict arguments
        for blob in (raw_args, raw_input):
            obj = blob
            if isinstance(blob, str) and blob.strip().startswith("{"):
                try:
                    obj = json.loads(blob)
                except json.JSONDecodeError:
                    obj = None
            if isinstance(obj, dict):
                for pk in ("file_path", "path", "Path", "TargetFile", "filepath"):
                    val = obj.get(pk)
                    if isinstance(val, str):
                        fp = self.record_file_path(val, is_edit=ie)
                        if fp:
                            files.append(fp)
                patch_str = obj.get("patch") or obj.get("input")
                if isinstance(patch_str, str) and "*** " in patch_str:
                    for m in APPLY_PATCH_FILE_RE.finditer(patch_str):
                        fp = self.record_file_path(m.group(1), is_edit=True)
                        if fp:
                            files.append(fp)
        return files

    def _collect_t3_auto_texts(self, db_paths: list[Path]) -> None:
        """Pre-collect T3 Code agent/automated prompt fingerprints so Claude/Codex logs drop them too."""
        for db in db_paths:
            if not db.is_file() or str(db).endswith(("-wal", "-shm")):
                continue
            conn = open_sqlite_ro(db)
            if conn is None:
                continue
            try:
                tbls = {
                    r[0]
                    for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
                }
                if "orchestration_v2_projection_messages" in tbls:
                    cols = {
                        r[1]
                        for r in conn.execute("PRAGMA table_info(orchestration_v2_projection_messages)")
                    }
                    if "payload_json" in cols:
                        for (pj,) in conn.execute(
                            "SELECT payload_json FROM orchestration_v2_projection_messages WHERE role = 'user'"
                        ):
                            if not pj:
                                continue
                            try:
                                d = json.loads(pj)
                            except json.JSONDecodeError:
                                continue
                            if not isinstance(d, dict):
                                continue
                            cb = str(d.get("createdBy") or d.get("created_by") or "").lower()
                            cs = str(d.get("creationSource") or d.get("creation_source") or "").lower()
                            is_auto = (
                                (cb and cb != "user")
                                or cs in _T3_AUTO_CREATION_SOURCES
                                or d.get("scheduledTaskId") is not None
                                or d.get("senderThreadId") is not None
                                or d.get("linkedSender") is not None
                                or d.get("idleCompaction") is not None
                                or bool(d.get("notification"))
                            )
                            if is_auto:
                                raw_t = str(d.get("text") or "")
                                cl = clean_prompt_text(raw_t)
                                if cl:
                                    fp = self._prompt_fingerprint(cl)
                                    if fp:
                                        self._t3_auto_texts.add(fp)
            except sqlite3.Error:
                pass
            finally:
                conn.close()

    @staticmethod
    def _codex_rollout_stem(p: Path) -> str:
        name = p.name
        if name.endswith(".jsonl.zst"):
            return name[:-10]
        if name.endswith(".jsonl"):
            return name[:-6]
        return p.stem

    @staticmethod
    def _codex_harness_label(originator: str, source: Any) -> str:
        orig = (originator or "").lower()
        src = source.lower() if isinstance(source, str) else ""
        if "desktop" in orig:
            return "Codex Desktop"
        if "t3" in orig:
            return "Codex (T3)"
        if any(k in orig for k in ("vscode", "ide", "cursor")) or src == "vscode":
            return "Codex IDE"
        return "Codex CLI"

    def _iter_jsonl_lines(self, path: Path):
        """Stream lines from plain .jsonl or zstd-compressed .jsonl.zst without buffering whole file."""
        if not path.name.endswith(".zst"):
            with path.open("r", encoding="utf-8", errors="ignore") as f:
                yield from f
            return
        if _stdlib_zstd is not None:
            with _stdlib_zstd.open(path, "rt", encoding="utf-8", errors="ignore") as f:
                yield from f
            return
        zstd_bin = shutil.which("zstd")
        if zstd_bin:
            proc = subprocess.Popen(
                [zstd_bin, "-dc", str(path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="ignore",
            )
            try:
                assert proc.stdout is not None
                for line in proc.stdout:
                    yield line
            finally:
                if proc.stdout:
                    proc.stdout.close()
                proc.wait(timeout=10)
            return
        node_bin = shutil.which("node")
        if node_bin:
            js = (
                "const fs=require('fs'),z=require('zlib');"
                "if(!z.createZstdDecompress){process.exit(2);}"
                "fs.createReadStream(process.argv[1]).pipe(z.createZstdDecompress()).pipe(process.stdout);"
            )
            proc = subprocess.Popen(
                [node_bin, "-e", js, str(path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="ignore",
            )
            try:
                assert proc.stdout is not None
                for line in proc.stdout:
                    yield line
            finally:
                if proc.stdout:
                    proc.stdout.close()
                rc = proc.wait(timeout=10)
            if rc == 0:
                return
        self.skipped_zst_files += 1
        self.skipped_files += 1
        return

    def _codex_replayed_prefix(self, seq: list[str], parent_ids: list[str]) -> int:
        """How many leading prompts of a forked thread are a replay of a parent (or older ancestor) thread."""
        best = 0
        queue = list(parent_ids)
        visited: set[str] = set()
        while queue:
            pid = queue.pop()
            if pid in visited:
                continue
            visited.add(pid)
            n = 0
            for a, b in zip(seq, self._codex_prompt_seqs.get(pid, ())):
                if a != b:
                    break
                n += 1
            best = max(best, n)
            queue.extend(self._codex_parents.get(pid, ()))
        return best

    def scan_codex(self, root: Path) -> None:
        child_ids, thread_cwds = self._load_codex_state_meta(root)
        seen_sessions = self._seen_codex_sessions

        # Discover both .jsonl and compressed .jsonl.zst; prefer uncompressed if both exist for same stem
        rollouts_by_stem: dict[str, Path] = {}
        for sub in ("sessions", "archived_sessions"):
            sdir = root / sub
            if not sdir.is_dir():
                continue
            sub_count = 0
            for pattern in ("*.jsonl", "*.jsonl.zst"):
                for jf in sdir.rglob(pattern):
                    if not jf.is_file():
                        continue
                    sub_count += 1
                    st = self._codex_rollout_stem(jf)
                    prev = rollouts_by_stem.get(st)
                    if prev is None or (prev.name.endswith(".zst") and not jf.name.endswith(".zst")):
                        rollouts_by_stem[st] = jf
            if sub_count:
                self._note_folder(sdir, sub_count)

        # Process rollouts oldest first so parent threads always precede forks/subagents
        ordered_rollouts = sorted(
            rollouts_by_stem.items(),
            key=lambda kv: (kv[0], kv[1].stat().st_mtime if kv[1].exists() else 0.0),
        )

        def _usage_triple(u: dict[str, Any]) -> tuple[int, int, int]:
            cached = max(0, int(u.get("cached_input_tokens") or 0))
            tin = max(0, int(u.get("input_tokens") or 0) - cached)
            tout = max(0, int(u.get("output_tokens") or 0))
            return (tin, cached, tout)

        for stem, jf in ordered_rollouts:
            uuid_m = UUID_RE.search(stem)
            sid_uuid = uuid_m.group(1).lower() if uuid_m else ""
            if (sid_uuid and sid_uuid in seen_sessions) or stem in seen_sessions:
                continue
            seen_sessions.add(stem)
            if sid_uuid:
                seen_sessions.add(sid_uuid)
                self._seen_provider_sessions.add(sid_uuid)
            skey = f"codex:{sid_uuid or stem}"

            cwd: str | None = thread_cwds.get(sid_uuid) if sid_uuid else None
            model: str | None = None
            is_subagent = sid_uuid in child_ids
            is_fork = is_subagent
            is_exec_or_auto = False
            session_meta_count = 0
            parent_ids: list[str] = []
            harness_label = "Codex CLI"

            prev_tot: tuple[int, int, int] | None = None
            acc_in = 0
            acc_cached = 0
            acc_out = 0
            last_token_ts: dt.datetime | None = None
            asst_msgs_in_file = 0
            fallback_asst_events: list[tuple[dt.datetime | None, str]] = []
            event_user_msgs: list[tuple[dt.datetime | None, str, str | None]] = []
            resp_user_msgs: list[tuple[dt.datetime | None, str, str | None]] = []

            try:
                for line in self._iter_jsonl_lines(jf):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        d = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    ts = parse_ts(d.get("timestamp"))
                    typ = d.get("type")
                    payload = d.get("payload") if isinstance(d.get("payload"), dict) else d

                    if typ == "session_meta":
                        session_meta_count += 1
                        if session_meta_count > 1 or payload.get("forked_from_id"):
                            is_fork = True
                        meta_id = str(payload.get("id") or "").lower()
                        for pid in (str(payload.get("forked_from_id") or "").lower(), meta_id):
                            if pid and pid != sid_uuid and pid not in parent_ids:
                                parent_ids.append(pid)
                        if meta_id:
                            seen_sessions.add(meta_id)
                            self._seen_provider_sessions.add(meta_id)
                            if meta_id in child_ids:
                                is_subagent = True
                                is_fork = True
                            if not cwd and meta_id in thread_cwds:
                                cwd = thread_cwds[meta_id]
                        src = payload.get("source")
                        if (isinstance(src, dict) and "subagent" in src) or (
                            isinstance(src, str) and "subagent" in src.lower()
                        ):
                            is_subagent = True
                            is_fork = True
                        if isinstance(src, str) and src.lower() == "exec":
                            is_exec_or_auto = True
                        orig = str(payload.get("originator") or "")
                        if "exec" in orig.lower():
                            is_exec_or_auto = True
                        tsrc = payload.get("thread_source")
                        if tsrc is not None and str(tsrc).strip() != "" and str(tsrc).strip().lower() != "user":
                            is_exec_or_auto = True
                        harness_label = self._codex_harness_label(orig, src)
                        cwd = payload.get("cwd") or cwd
                        model = payload.get("model") or model
                    elif typ == "turn_context":
                        cwd = payload.get("cwd") or cwd
                        model = payload.get("model") or model
                    elif typ == "event_msg":
                        et = payload.get("type")
                        if et == "user_message":
                            if not is_exec_or_auto:
                                raw_u = payload.get("message") or payload.get("text") or ""
                                if raw_u:
                                    event_user_msgs.append((ts, raw_u, cwd))
                        elif et == "token_count":
                            info = payload.get("info") or {}
                            tot = info.get("total_token_usage") or {}
                            last = info.get("last_token_usage") or {}
                            if not self.in_year(ts):
                                # Totals are cumulative: remember where the thread stood when this year began
                                if tot and ts is not None and ts.year < self.year:
                                    prev_tot = _usage_triple(tot)
                                    self._seen_codex_token_events.add(
                                        (prev_tot, _usage_triple(last) if last else (0, 0, 0))
                                    )
                                continue
                            if tot:
                                tot_t = _usage_triple(tot)
                                last_t = _usage_triple(last) if last else (0, 0, 0)
                                ev_key = (tot_t, last_t)
                                if is_fork and ev_key in self._seen_codex_token_events:
                                    prev_tot = tot_t
                                    last_token_ts = ts or last_token_ts
                                    continue
                                if prev_tot is None:
                                    if is_fork:
                                        # First new token event in a fork: add ONLY last_token_usage (even if 0)
                                        di, dc, do = last_t
                                    else:
                                        di, dc, do = tot_t
                                elif tot_t == prev_tot:
                                    di, dc, do = (0, 0, 0)
                                elif (tot_t[0] + tot_t[1] < prev_tot[0] + prev_tot[1]) or (tot_t[2] < prev_tot[2]):
                                    # Counter restart: add last_token_usage (or new total if no last)
                                    di, dc, do = last_t if last else tot_t
                                else:
                                    di = max(0, tot_t[0] - prev_tot[0])
                                    dc = max(0, tot_t[1] - prev_tot[1])
                                    do = max(0, tot_t[2] - prev_tot[2])
                                acc_in += di
                                acc_cached += dc
                                acc_out += do
                                prev_tot = tot_t
                                self._seen_codex_token_events.add(ev_key)
                                last_token_ts = ts or last_token_ts
                            elif last:
                                li, lc, lo = _usage_triple(last)
                                acc_in += li
                                acc_cached += lc
                                acc_out += lo
                                last_token_ts = ts or last_token_ts
                        elif et in ("agent_message", "task_complete"):
                            txt = payload.get("message") or payload.get("last_agent_message") or ""
                            fallback_asst_events.append((ts, txt if isinstance(txt, str) else ""))
                    elif typ == "response_item":
                        item_id = str(payload.get("id") or payload.get("call_id") or "").strip()
                        if item_id and item_id in self._seen_codex_item_ids:
                            continue
                        if item_id:
                            self._seen_codex_item_ids.add(item_id)
                        rt = payload.get("type")
                        if rt in ("function_call", "custom_tool_call"):
                            name = str(payload.get("name") or "").strip()
                            if name:
                                tfiles = self._extract_codex_tool_files(name, payload)
                                self.record_tools(
                                    harness_label,
                                    skey,
                                    [name],
                                    ts,
                                    cwd,
                                    is_subagent=is_subagent,
                                    files=tfiles,
                                )
                        elif rt == "message" and payload.get("role") == "assistant":
                            asst_text = extract_text_from_content(payload.get("content"))
                            if asst_text:
                                self.scan_assistant_text(asst_text)
                            self.add_assistant_turn(
                                harness_label,
                                skey,
                                model or "OpenAI Codex",
                                ts,
                                0,
                                0,
                                0,
                                0,
                                [],
                                cwd,
                                is_subagent=is_subagent,
                                text=asst_text,
                            )
                            asst_msgs_in_file += 1
                        elif rt == "message" and payload.get("role") == "user":
                            if is_exec_or_auto:
                                continue
                            pt = payload.get("internal_chat_message_metadata_passthrough")
                            if isinstance(pt, dict):
                                kinds = pt.get("content_item_kinds")
                                if isinstance(kinds, list) and len(kinds) > 0:
                                    has_human_kind = any(
                                        isinstance(k, str) and k.startswith("user.") and k != "user.heartbeat"
                                        for k in kinds
                                    )
                                    if not has_human_kind:
                                        continue
                            raw_u = extract_text_from_content(payload.get("content"))
                            if raw_u and not raw_u.lstrip().startswith("# AGENTS.md"):
                                resp_user_msgs.append((ts, raw_u, cwd))
            except (OSError, subprocess.SubprocessError):
                self.skipped_files += 1
                continue

            # In files that have user_message events, treat those as source of truth (avoids event+response double counting)
            chosen_user_msgs = event_user_msgs if event_user_msgs else resp_user_msgs
            cleaned_user_msgs = [
                (u_ts, raw_u, u_cwd, cleaned)
                for u_ts, raw_u, u_cwd in chosen_user_msgs
                if (cleaned := clean_prompt_text(raw_u))
            ]
            prompt_seq = [cleaned[:200].lower() for *_, cleaned in cleaned_user_msgs]
            replayed = self._codex_replayed_prefix(prompt_seq, parent_ids) if (is_fork and parent_ids) else 0
            for tkey in {sid_uuid, stem} - {""}:
                self._codex_prompt_seqs[tkey] = prompt_seq
                self._codex_parents[tkey] = parent_ids
            file_user_seen: set[tuple[int, str]] = set()
            for u_ts, raw_u, u_cwd, cleaned in cleaned_user_msgs[replayed:]:
                tb = int(u_ts.timestamp()) // 10 if u_ts else -1
                if any((tb + off, cleaned[:120].lower()) in file_user_seen for off in (-1, 0, 1)):
                    continue
                file_user_seen.add((tb, cleaned[:120].lower()))
                self.add_user_prompt(
                    harness_label, skey, raw_u, u_ts, u_cwd, is_subagent=is_subagent
                )

            if is_subagent:
                self.mark_subagent(skey)

            # If file logged no response_item assistant messages, fall back to task_complete / agent_message
            if asst_msgs_in_file == 0 and fallback_asst_events:
                for ev_ts, ev_txt in fallback_asst_events:
                    if ev_txt:
                        self.scan_assistant_text(ev_txt)
                    self.add_assistant_turn(
                        harness_label,
                        skey,
                        model or "OpenAI Codex",
                        ev_ts,
                        0,
                        0,
                        0,
                        0,
                        [],
                        cwd,
                        is_subagent=is_subagent,
                        text=ev_txt,
                    )
                    asst_msgs_in_file += 1

            # Apply exact accumulated per-session token totals once (including per-model token tracking)
            if acc_in or acc_out or acc_cached:
                if asst_msgs_in_file == 0:
                    self.add_assistant_turn(
                        harness_label,
                        skey,
                        model or "OpenAI Codex",
                        last_token_ts,
                        acc_in,
                        acc_out,
                        acc_cached,
                        0,
                        [],
                        cwd,
                        is_subagent=is_subagent,
                    )
                else:
                    self.tokens_in += max(0, acc_in)
                    self.tokens_out += max(0, acc_out)
                    self.tokens_cache_read += max(0, acc_cached)
                    self._add_model_tokens(model or "OpenAI Codex", acc_in, acc_out, acc_cached, 0)

        hist = root / "history.jsonl"
        if hist.is_file():
            try:
                with hist.open("r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        try:
                            d = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        sid = str(d.get("session_id") or "").lower()
                        if sid and sid in seen_sessions:
                            continue
                        text = d.get("text") or ""
                        ts = parse_ts(d.get("ts") or d.get("timestamp"))
                        if text:
                            self.add_user_prompt("Codex CLI", f"codex:{sid or 'hist'}", text, ts, None)
            except OSError:
                self.skipped_files += 1

    def _load_agy_metadata(self, root: Path) -> dict[str, dict[str, Any]]:
        meta: dict[str, dict[str, Any]] = {}
        for db in root.rglob("conversation_summaries.db"):
            conn = open_sqlite_ro(db)
            if conn is None:
                continue
            try:
                cols = {r[1] for r in conn.execute("PRAGMA table_info(conversation_summaries)")}
                if "conversation_id" not in cols:
                    continue
                sel_wu = "workspace_uris" if "workspace_uris" in cols else "''"
                sel_nd = "nesting_depth" if "nesting_depth" in cols else "0"
                sel_pc = "parent_conversation_id" if "parent_conversation_id" in cols else "''"
                q = f"SELECT conversation_id, {sel_wu}, {sel_nd}, {sel_pc} FROM conversation_summaries"
                for cid, w_raw, nd, pc in conn.execute(q):
                    if not cid:
                        continue
                    paths = _parse_workspace_uris(w_raw)
                    cwd = None
                    for p in paths:
                        if os.path.isdir(p) and not _is_rejected_path(p):
                            self.discovered_cwds.add(p)
                        if cwd is None:
                            cwd = p
                    is_sub = bool((nd or 0) > 0 or (pc and str(pc).strip()))
                    meta[str(cid)] = {"cwd": cwd, "is_subagent": is_sub}
            except sqlite3.Error:
                pass
            finally:
                conn.close()
        return meta

    def _process_gemini_cli_msg(
        self, sid: str, msg: dict[str, Any], cwd: str | None = None
    ) -> None:
        if not isinstance(msg, dict):
            return
        ts = parse_ts(msg.get("timestamp") or msg.get("created_at"))
        mtype = str(msg.get("type") or msg.get("role") or "").lower()
        skey = f"gemini:{sid}"
        if mtype == "user":
            text = extract_text_from_content(msg.get("content"))
            if text:
                self.add_user_prompt("Gemini CLI", skey, text, ts, cwd)
        elif mtype in ("gemini", "model", "assistant"):
            toks = msg.get("tokens") or {}
            tools: list[str] = []
            turn_files: list[str] = []
            for tc in msg.get("toolCalls") or []:
                if not isinstance(tc, dict):
                    continue
                tname = str(tc.get("name") or "").strip()
                if not tname:
                    continue
                tools.append(tname)
                ie = is_edit_tool(tname)
                targs = tc.get("args") or {}
                if isinstance(targs, dict):
                    for pk in ("file_path", "path", "Path", "TargetFile", "filepath", "absolute_path"):
                        fp = self.record_file_path(targs.get(pk), is_edit=ie)
                        if fp:
                            turn_files.append(fp)
            asst_text = extract_text_from_content(msg.get("content"))
            if asst_text:
                self.scan_assistant_text(asst_text)
            cached = int(toks.get("cached") or 0)
            tin = max(0, int(toks.get("input") or 0) - cached)
            self.add_assistant_turn(
                "Gemini CLI",
                skey,
                msg.get("model") or "Gemini",
                ts,
                tin,
                int(toks.get("output") or 0),
                cached,
                0,
                tools,
                cwd,
                text=asst_text,
                files=turn_files,
            )

    def scan_gemini_and_antigravity(self, root: Path) -> None:
        agy_meta = self._load_agy_metadata(root)

        # 1. Antigravity transcripts — strictly prefer transcript_full.jsonl over transcript.jsonl per dir
        by_dir: dict[Path, dict[str, Path]] = collections.defaultdict(dict)
        for fname in ("transcript_full.jsonl", "transcript.jsonl"):
            for tf in root.rglob(fname):
                by_dir[tf.parent][fname] = tf

        for folder, files_map in by_dir.items():
            tf = files_map.get("transcript_full.jsonl") or files_map.get("transcript.jsonl")
            if tf is None:
                continue
            sid = (
                tf.parent.parent.parent.name
                if tf.parent.parent.name == ".system_generated"
                else tf.parent.name
            )
            self._seen_provider_sessions.add(sid.lower())
            skey = f"agy:{sid}"
            smeta = agy_meta.get(sid, {})
            cwd = smeta.get("cwd")
            is_subagent = bool(smeta.get("is_subagent", False))

            try:
                with tf.open("r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            d = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        typ = d.get("type")
                        ts = parse_ts(d.get("created_at"))
                        if typ == "USER_INPUT":
                            text = d.get("content") or ""
                            if text:
                                self.add_user_prompt(
                                    "Antigravity", skey, text, ts, cwd, is_subagent=is_subagent
                                )
                        elif typ == "PLANNER_RESPONSE":
                            tools: list[str] = []
                            turn_files: list[str] = []
                            for tc in d.get("tool_calls") or []:
                                if not isinstance(tc, dict) or not tc.get("name"):
                                    continue
                                tname = str(tc["name"]).strip()
                                tools.append(tname)
                                ie = is_edit_tool(tname)
                                targs = tc.get("args") or {}
                                if isinstance(targs, dict):
                                    for pk in (
                                        "Path", "path", "file_path", "TargetFile",
                                        "AbsolutePath", "DirectoryPath", "SearchPath",
                                    ):
                                        fp = self.record_file_path(targs.get(pk), is_edit=ie)
                                        if fp:
                                            turn_files.append(fp)
                            asst_text = ""
                            if isinstance(d.get("response"), str):
                                asst_text = d["response"]
                            elif isinstance(d.get("content"), str):
                                asst_text = d["content"]
                            if asst_text:
                                self.scan_assistant_text(asst_text)
                            self.add_assistant_turn(
                                "Antigravity",
                                skey,
                                d.get("model") or "Gemini",
                                ts,
                                d.get("input_tokens", 0),
                                d.get("output_tokens", 0),
                                d.get("cache_read_tokens", 0),
                                0,
                                tools,
                                cwd,
                                is_subagent=is_subagent,
                                text=asst_text,
                                files=turn_files,
                            )
            except OSError:
                continue

        # 2. Gemini CLI session-*.json AND session-*.jsonl
        tmp_dir = root / "tmp"
        if tmp_dir.is_dir():
            for jf in tmp_dir.rglob("session-*.json"):
                sid = jf.stem
                try:
                    data = json.loads(jf.read_text(encoding="utf-8", errors="ignore"))
                except (OSError, json.JSONDecodeError):
                    continue
                if not isinstance(data, dict):
                    continue
                cwd = data.get("cwd") or data.get("projectRoot")
                for msg in data.get("messages") or []:
                    self._process_gemini_cli_msg(sid, msg, cwd)

            for jf in tmp_dir.rglob("session-*.jsonl"):
                sid = jf.stem
                try:
                    with jf.open("r", encoding="utf-8", errors="ignore") as f:
                        for line in f:
                            line = line.strip()
                            if not line:
                                continue
                            try:
                                obj = json.loads(line)
                            except json.JSONDecodeError:
                                continue
                            if not isinstance(obj, dict):
                                continue
                            if isinstance(obj.get("messages"), list):
                                cwd = obj.get("cwd") or obj.get("projectRoot")
                                for msg in obj["messages"]:
                                    self._process_gemini_cli_msg(sid, msg, cwd)
                            else:
                                self._process_gemini_cli_msg(sid, obj, obj.get("cwd"))
                except OSError:
                    continue

    def scan_t3code(self, db_paths: list[Path]) -> None:
        """Scan T3 Code SQLite DBs (v2 & v1) with strict cross-harness prompt deduplication."""
        for db in db_paths:
            if not db.is_file() or str(db).endswith(("-wal", "-shm")):
                continue
            conn = open_sqlite_ro(db)
            if conn is None:
                continue
            try:
                tbls = {
                    r[0]
                    for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
                }
                # Load project_id -> workspace_root
                proj_roots: dict[str, str] = {}
                if "projection_projects" in tbls:
                    cols = {r[1] for r in conn.execute("PRAGMA table_info(projection_projects)")}
                    if "project_id" in cols and "workspace_root" in cols:
                        for pid, wroot in conn.execute(
                            "SELECT project_id, workspace_root FROM projection_projects"
                        ):
                            if pid and wroot:
                                proj_roots[str(pid)] = str(wroot)
                                if os.path.isdir(str(wroot)) and not _is_rejected_path(str(wroot)):
                                    self.discovered_cwds.add(str(wroot))

                # Detect T3 Code linked environments (count only — never read secrets or URLs)
                if "peer_environment_links" in tbls:
                    try:
                        row = conn.execute("SELECT COUNT(*) FROM peer_environment_links").fetchone()
                        if row and int(row[0] or 0) > 0:
                            self.linked_environments_count = max(
                                self.linked_environments_count, int(row[0])
                            )
                    except sqlite3.Error:
                        pass

                # v2 schema
                if "orchestration_v2_projection_messages" in tbls:
                    thread_cwd: dict[str, str | None] = {}
                    thread_model: dict[str, str | None] = {}
                    thread_bound_seen: set[str] = set()

                    # Native ids sit inside composite T3 ids ("provider-session:...:<uuid>") or in the
                    # provider thread's nativeThreadRef; either one links a thread to an already-read log.
                    def _note_binding(raw_id: Any, tid: Any) -> None:
                        low_id = str(raw_id or "").strip().lower()
                        if low_id and (
                            low_id in self._seen_provider_sessions
                            or any(u in self._seen_provider_sessions for u in UUID_RE.findall(low_id))
                        ):
                            thread_bound_seen.add(str(tid))

                    if "orchestration_v2_projection_provider_session_bindings" in tbls:
                        try:
                            for psid, tid in conn.execute(
                                "SELECT provider_session_id, thread_id FROM orchestration_v2_projection_provider_session_bindings"
                            ):
                                _note_binding(psid, tid)
                        except sqlite3.Error:
                            pass
                    if "orchestration_v2_projection_provider_threads" in tbls:
                        try:
                            for tid, pt_json in conn.execute(
                                "SELECT thread_id, payload_json FROM orchestration_v2_projection_provider_threads"
                            ):
                                try:
                                    ref = (json.loads(pt_json) or {}).get("nativeThreadRef")
                                except (AttributeError, TypeError, json.JSONDecodeError):
                                    continue
                                if isinstance(ref, dict):
                                    _note_binding(ref.get("nativeId"), tid)
                        except sqlite3.Error:
                            pass

                    if "orchestration_v2_projection_threads" in tbls:
                        cols = {
                            r[1]
                            for r in conn.execute("PRAGMA table_info(orchestration_v2_projection_threads)")
                        }
                        sel_pj = "payload_json" if "payload_json" in cols else "NULL"
                        sel_pid = "project_id" if "project_id" in cols else "NULL"
                        sel_prov = "default_provider" if "default_provider" in cols else "NULL"
                        for tid, pid, prov, pj in conn.execute(
                            f"SELECT thread_id, {sel_pid}, {sel_prov}, {sel_pj} FROM orchestration_v2_projection_threads"
                        ):
                            cwd = proj_roots.get(str(pid)) if pid else None
                            mdl = str(prov) if prov else None
                            if pj:
                                try:
                                    d = json.loads(pj)
                                    if isinstance(d, dict):
                                        if d.get("worktreePath"):
                                            cwd = str(d["worktreePath"])
                                        ms = d.get("modelSelection")
                                        if isinstance(ms, dict) and ms.get("model"):
                                            mdl = str(ms["model"])
                                except json.JSONDecodeError:
                                    pass
                            thread_cwd[str(tid)] = cwd
                            thread_model[str(tid)] = mdl

                    mcols = {
                        r[1]
                        for r in conn.execute("PRAGMA table_info(orchestration_v2_projection_messages)")
                    }
                    sel_pj = "payload_json" if "payload_json" in mcols else "NULL"
                    sel_txt = "search_text" if "search_text" in mcols else "NULL"
                    recovered_threads: set[str] = set()
                    asst_buffer: list[tuple[str, dt.datetime | None, str]] = []
                    # Threads whose latest prompt was already read from a provider log: its replies were too
                    covered_now: set[str] = set()

                    q = (
                        f"SELECT thread_id, role, created_at, {sel_pj}, {sel_txt} "
                        "FROM orchestration_v2_projection_messages ORDER BY created_at ASC"
                    )
                    for tid, role, cat, pj, stxt in conn.execute(q):
                        tid_s = str(tid or "default")
                        ts = parse_ts(cat)
                        if not self.in_year(ts):
                            continue
                        text = ""
                        created_by = ""
                        creation_source = ""
                        is_t3_auto = False
                        if pj:
                            try:
                                d = json.loads(pj)
                                if isinstance(d, dict):
                                    text = str(d.get("text") or "")
                                    created_by = str(d.get("createdBy") or d.get("created_by") or "").lower()
                                    creation_source = str(
                                        d.get("creationSource") or d.get("creation_source") or ""
                                    ).lower()
                                    if (
                                        d.get("scheduledTaskId") is not None
                                        or d.get("senderThreadId") is not None
                                        or d.get("linkedSender") is not None
                                        or d.get("idleCompaction") is not None
                                        or bool(d.get("notification"))
                                    ):
                                        is_t3_auto = True
                            except json.JSONDecodeError:
                                pass
                        if not text and stxt:
                            text = str(stxt)
                        if not text:
                            continue
                        if role == "user":
                            if (
                                is_t3_auto
                                or (created_by and created_by != "user")
                                or creation_source in _T3_AUTO_CREATION_SOURCES
                            ):
                                continue
                            cleaned = clean_prompt_text(text)
                            if not cleaned:
                                continue
                            if self._is_duplicate_prompt(cleaned, ts):
                                covered_now.add(tid_s)
                                continue
                            covered_now.discard(tid_s)
                            if self.add_user_prompt(
                                "T3 Code", f"t3:{tid_s}", text, ts, thread_cwd.get(tid_s)
                            ):
                                recovered_threads.add(tid_s)
                        elif role == "assistant" and tid_s not in covered_now:
                            asst_buffer.append((tid_s, ts, text))

                    # Only count T3 assistant turns for threads not already covered by underlying harnesses
                    for tid_s, ts, text in asst_buffer:
                        if (
                            tid_s in recovered_threads
                            and tid_s not in thread_bound_seen
                            and not self._is_provider_reply(text, ts)
                        ):
                            self.scan_assistant_text(text)
                            self.add_assistant_turn(
                                "T3 Code",
                                f"t3:{tid_s}",
                                thread_model.get(tid_s),
                                ts,
                                0,
                                0,
                                0,
                                0,
                                [],
                                thread_cwd.get(tid_s),
                                text=text,
                            )

                # v1 schema fallback
                if "projection_thread_messages" in tbls:
                    v1_cwd: dict[str, str | None] = {}
                    if "projection_threads" in tbls:
                        cols = {r[1] for r in conn.execute("PRAGMA table_info(projection_threads)")}
                        sel_wt = "worktree_path" if "worktree_path" in cols else "NULL"
                        sel_pid = "project_id" if "project_id" in cols else "NULL"
                        for tid, pid, wt in conn.execute(
                            f"SELECT thread_id, {sel_pid}, {sel_wt} FROM projection_threads"
                        ):
                            v1_cwd[str(tid)] = str(wt) if wt else (proj_roots.get(str(pid)) if pid else None)

                    v1_mcols = {r[1] for r in conn.execute("PRAGMA table_info(projection_thread_messages)")}
                    sel_ctx = "context_json" if "context_json" in v1_mcols else "NULL"
                    recovered_v1: set[str] = set()
                    asst_v1: list[tuple[str, dt.datetime | None, str]] = []
                    for tid, role, text, cat, ctx_raw in conn.execute(
                        f"SELECT thread_id, role, text, created_at, {sel_ctx} "
                        "FROM projection_thread_messages ORDER BY created_at ASC"
                    ):
                        tid_s = str(tid or "v1")
                        ts = parse_ts(cat)
                        if not text or not self.in_year(ts):
                            continue
                        if role == "user":
                            if ctx_raw:
                                try:
                                    cd = json.loads(ctx_raw)
                                    if isinstance(cd, dict):
                                        cb = str(cd.get("createdBy") or cd.get("created_by") or "").lower()
                                        cs = str(cd.get("creationSource") or cd.get("creation_source") or "").lower()
                                        if (
                                            (cb and cb != "user")
                                            or cs in _T3_AUTO_CREATION_SOURCES
                                            or cd.get("scheduledTaskId") is not None
                                            or cd.get("senderThreadId") is not None
                                            or cd.get("linkedSender") is not None
                                            or cd.get("idleCompaction") is not None
                                            or bool(cd.get("automated"))
                                        ):
                                            continue
                                except (json.JSONDecodeError, TypeError):
                                    pass
                            cleaned = clean_prompt_text(str(text))
                            if not cleaned or self._is_duplicate_prompt(cleaned, ts):
                                continue
                            if self.add_user_prompt("T3 Code", f"t3v1:{tid_s}", str(text), ts, v1_cwd.get(tid_s)):
                                recovered_v1.add(tid_s)
                        elif role == "assistant":
                            asst_v1.append((tid_s, ts, str(text)))

                    for tid_s, ts, text in asst_v1:
                        if tid_s in recovered_v1 and not self._is_provider_reply(text, ts):
                            self.scan_assistant_text(text)
                            self.add_assistant_turn(
                                "T3 Code",
                                f"t3v1:{tid_s}",
                                None,
                                ts,
                                0,
                                0,
                                0,
                                0,
                                [],
                                v1_cwd.get(tid_s),
                                text=text,
                            )
            except sqlite3.Error:
                pass
            finally:
                conn.close()

    def _read_opencode_parts(
        self, part_root: Path, msg_id: str
    ) -> tuple[str, list[str], list[str]]:
        pdir = part_root / msg_id
        if not pdir.is_dir():
            return "", [], []
        texts: list[str] = []
        tools: list[str] = []
        files: list[str] = []
        for pf in sorted(pdir.glob("*.json")):
            try:
                p = json.loads(pf.read_text(encoding="utf-8", errors="ignore"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(p, dict):
                continue
            ptype = str(p.get("type") or "").lower()
            if ptype == "text" and isinstance(p.get("text"), str):
                texts.append(p["text"])
            elif ptype in ("tool", "tool-invocation", "tool_use"):
                ti = p.get("toolInvocation") if isinstance(p.get("toolInvocation"), dict) else {}
                tname = str(p.get("tool") or p.get("name") or ti.get("toolName") or "").strip()
                if tname:
                    tools.append(tname)
                ie = is_edit_tool(tname)
                st = p.get("state") if isinstance(p.get("state"), dict) else {}
                inp = st.get("input") or p.get("input") or p.get("args") or ti.get("args") or {}
                if isinstance(inp, dict):
                    for pk in ("filePath", "file_path", "path", "Path", "TargetFile"):
                        fp = self.record_file_path(inp.get(pk), is_edit=ie)
                        if fp:
                            files.append(fp)
        return "\n".join(texts), tools, files

    def scan_opencode(self, roots: list[Path]) -> None:
        # Migrated installs keep the same messages in JSON files AND opencode.db: count each once,
        # matched by message id, or by role + creation time when a store assigned new ids.
        seen_ids: set[tuple[str, str]] = set()
        seen_times: dict[tuple[str, str, float], str] = {}

        def _is_copy(store: str, sid: str, mid: str, role: Any, ts: dt.datetime | None) -> bool:
            if (sid, mid) in seen_ids:
                return True
            if ts is None:
                return False
            return seen_times.get((sid, str(role), ts.timestamp()), store) != store

        def _mark(store: str, sid: str, mid: str, role: Any, ts: dt.datetime | None) -> None:
            seen_ids.add((sid, mid))
            if ts is not None:
                seen_times.setdefault((sid, str(role), ts.timestamp()), store)

        for root in roots:
            if not root.is_dir():
                continue
            # 1. File-based storage/message + storage/part
            msg_dir = root / "storage" / "message"
            part_root = root / "storage" / "part"
            if msg_dir.is_dir():
                for jf in msg_dir.rglob("*.json"):
                    try:
                        d = json.loads(jf.read_text(encoding="utf-8", errors="ignore"))
                    except (OSError, json.JSONDecodeError):
                        continue
                    if not isinstance(d, dict):
                        continue
                    msg_id = str(d.get("id") or jf.stem)
                    sid = str(d.get("sessionID") or jf.parent.name)
                    ts = parse_ts((d.get("time") or {}).get("created"))
                    role = d.get("role")
                    cwd = (d.get("path") or {}).get("cwd") if isinstance(d.get("path"), dict) else None
                    if _is_copy(str(msg_dir), sid, msg_id, role, ts):
                        continue
                    part_text, part_tools, part_files = self._read_opencode_parts(part_root, msg_id)

                    if role == "user":
                        text = part_text or (
                            d.get("summary", {}).get("title") if isinstance(d.get("summary"), dict) else ""
                        )
                        if text:
                            _mark(str(msg_dir), sid, msg_id, role, ts)
                            self.add_user_prompt("OpenCode", f"opencode:{sid}", str(text), ts, cwd)
                    elif role == "assistant":
                        _mark(str(msg_dir), sid, msg_id, role, ts)
                        if part_text:
                            self.scan_assistant_text(part_text)
                        toks = d.get("tokens") or {}
                        cache = toks.get("cache") or {}
                        self.add_assistant_turn(
                            "OpenCode",
                            f"opencode:{sid}",
                            d.get("modelID") or d.get("providerID"),
                            ts,
                            toks.get("input", 0),
                            toks.get("output", 0),
                            cache.get("read", 0),
                            cache.get("write", 0),
                            part_tools,
                            cwd,
                            text=part_text,
                            files=part_files,
                        )

            # 2. Newer SQLite opencode.db if present
            for db_cand in (root / "opencode.db", root / "storage" / "opencode.db"):
                if not db_cand.is_file():
                    continue
                conn = open_sqlite_ro(db_cand)
                if conn is None:
                    continue
                try:
                    tbls = {
                        r[0]
                        for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
                    }
                    if "message" not in tbls:
                        continue
                    mcols = {r[1] for r in conn.execute("PRAGMA table_info(message)")}
                    parts_by_msg: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
                    if "part" in tbls:
                        pcols = {r[1] for r in conn.execute("PRAGMA table_info(part)")}
                        if "message_id" in pcols and "data" in pcols:
                            for mid, pdata in conn.execute("SELECT message_id, data FROM part"):
                                try:
                                    po = json.loads(pdata) if isinstance(pdata, str) else {}
                                    if isinstance(po, dict):
                                        parts_by_msg[str(mid)].append(po)
                                except json.JSONDecodeError:
                                    pass
                    if "id" in mcols and "session_id" in mcols and "data" in mcols:
                        for mid, sid, mdata in conn.execute("SELECT id, session_id, data FROM message"):
                            try:
                                d = json.loads(mdata) if isinstance(mdata, str) else {}
                            except json.JSONDecodeError:
                                continue
                            if not isinstance(d, dict):
                                continue
                            role = d.get("role")
                            ts = parse_ts((d.get("time") or {}).get("created"))
                            cwd = (d.get("path") or {}).get("cwd") if isinstance(d.get("path"), dict) else None
                            if _is_copy(str(db_cand), str(sid), str(mid), role, ts):
                                continue
                            texts, tools, files = [], [], []
                            for p in parts_by_msg.get(str(mid), ()):
                                pt = str(p.get("type") or "").lower()
                                if pt == "text" and isinstance(p.get("text"), str):
                                    texts.append(p["text"])
                                elif pt in ("tool", "tool-invocation", "tool_use"):
                                    tn = str(p.get("tool") or p.get("name") or "").strip()
                                    if tn:
                                        tools.append(tn)
                                    ie = is_edit_tool(tn)
                                    st = p.get("state") if isinstance(p.get("state"), dict) else {}
                                    inp = st.get("input") or p.get("input") or {}
                                    if isinstance(inp, dict):
                                        for pk in ("filePath", "file_path", "path"):
                                            fp = self.record_file_path(inp.get(pk), is_edit=ie)
                                            if fp:
                                                files.append(fp)
                            body = "\n".join(texts)
                            if role == "user" and body:
                                _mark(str(db_cand), str(sid), str(mid), role, ts)
                                self.add_user_prompt("OpenCode", f"opencode:{sid}", body, ts, cwd)
                            elif role == "assistant":
                                _mark(str(db_cand), str(sid), str(mid), role, ts)
                                if body:
                                    self.scan_assistant_text(body)
                                toks = d.get("tokens") or {}
                                cache = toks.get("cache") or {}
                                self.add_assistant_turn(
                                    "OpenCode",
                                    f"opencode:{sid}",
                                    d.get("modelID") or d.get("providerID"),
                                    ts,
                                    toks.get("input", 0),
                                    toks.get("output", 0),
                                    cache.get("read", 0),
                                    cache.get("write", 0),
                                    tools,
                                    cwd,
                                    text=body,
                                    files=files,
                                )
                except sqlite3.Error:
                    pass
                finally:
                    conn.close()

    def scan_cursor(self, db_paths: list[Path]) -> None:
        """Scan Cursor state.vscdb cursorDiskKV (composerData:* and bubbleId:*) read-only."""
        for db in db_paths:
            if not db.is_file():
                continue
            conn = open_sqlite_ro(db)
            if conn is None:
                continue
            try:
                tbls = {
                    r[0]
                    for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
                }
                if "cursorDiskKV" not in tbls:
                    continue

                composers: dict[str, dict[str, Any]] = {}
                for k, v in conn.execute(
                    "SELECT key, value FROM cursorDiskKV WHERE key LIKE 'composerData:%'"
                ):
                    if not v:
                        continue
                    try:
                        d = json.loads(v)
                    except (TypeError, json.JSONDecodeError):
                        continue
                    if not isinstance(d, dict):
                        continue
                    cid = str(d.get("composerId") or str(k).split(":", 1)[-1])
                    composers[cid] = d

                bubbles_by_comp: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
                for k, v in conn.execute(
                    "SELECT key, value FROM cursorDiskKV WHERE key LIKE 'bubbleId:%'"
                ):
                    if not v:
                        continue
                    parts = str(k).split(":")
                    cid = parts[1] if len(parts) >= 3 else "default"
                    try:
                        b = json.loads(v)
                    except (TypeError, json.JSONDecodeError):
                        continue
                    if isinstance(b, dict):
                        bubbles_by_comp[cid].append(b)

                all_cids = set(composers.keys()) | set(bubbles_by_comp.keys())
                for cid in all_cids:
                    comp = composers.get(cid) or {}
                    comp_ts = parse_ts(comp.get("createdAt") or comp.get("lastUpdatedAt"))
                    mc = comp.get("modelConfig")
                    comp_model = mc.get("modelName") if isinstance(mc, dict) else comp.get("model")
                    cwd = None
                    if isinstance(comp.get("workspacePath"), str):
                        cwd = comp["workspacePath"]
                    elif isinstance(comp.get("rootPath"), str):
                        cwd = comp["rootPath"]

                    bubbles = bubbles_by_comp.get(cid) or []
                    if not bubbles and isinstance(comp.get("conversation"), list):
                        bubbles = [b for b in comp["conversation"] if isinstance(b, dict)]

                    bubbles.sort(
                        key=lambda b: (
                            parse_ts(b.get("createdAt") or b.get("timestamp")) or comp_ts or dt.datetime.min.replace(tzinfo=dt.timezone.utc)
                        )
                    )
                    skey = f"cursor:{cid}"
                    for b in bubbles:
                        btype = b.get("type")
                        ts = parse_ts(b.get("createdAt") or b.get("timestamp")) or comp_ts
                        text = str(b.get("text") or b.get("rawText") or "").strip()
                        if btype == 1 or str(btype).lower() == "user":
                            if text:
                                self.add_user_prompt("Cursor", skey, text, ts, cwd)
                        elif btype == 2 or str(btype).lower() == "assistant":
                            if text:
                                self.scan_assistant_text(text)
                            tools: list[str] = []
                            files: list[str] = []
                            tfd = b.get("toolFormerData")
                            if isinstance(tfd, dict) and tfd.get("name"):
                                tname = str(tfd["name"]).strip()
                                tools.append(tname)
                                ie = is_edit_tool(tname)
                                rargs = tfd.get("rawArgs") or tfd.get("params")
                                if isinstance(rargs, str) and rargs.strip().startswith("{"):
                                    try:
                                        rargs = json.loads(rargs)
                                    except json.JSONDecodeError:
                                        rargs = None
                                if isinstance(rargs, dict):
                                    for pk in ("target_file", "file_path", "path", "relative_workspace_path"):
                                        fp = self.record_file_path(rargs.get(pk), is_edit=ie)
                                        if fp:
                                            files.append(fp)
                            tc = b.get("tokenCount") if isinstance(b.get("tokenCount"), dict) else {}
                            self.add_assistant_turn(
                                "Cursor",
                                skey,
                                b.get("modelType") or b.get("model") or comp_model or "Cursor",
                                ts,
                                int(tc.get("inputTokens") or 0),
                                int(tc.get("outputTokens") or 0),
                                0,
                                0,
                                tools,
                                cwd,
                                text=text,
                                files=files,
                            )
            except sqlite3.Error:
                pass
            finally:
                conn.close()

    def scan_cline_and_roo(self, base_dirs: list[tuple[str, Path]]) -> None:
        """Scan Cline and Roo Code tasks/*/api_conversation_history.json."""
        for harness, tasks_dir in base_dirs:
            if not tasks_dir.is_dir():
                continue
            try:
                children = list(tasks_dir.iterdir())
            except OSError:
                continue
            for tdir in children:
                if not tdir.is_dir():
                    continue
                hist_file = tdir / "api_conversation_history.json"
                if not hist_file.is_file():
                    continue
                try:
                    msgs = json.loads(hist_file.read_text(encoding="utf-8", errors="ignore"))
                except (OSError, json.JSONDecodeError):
                    continue
                if not isinstance(msgs, list):
                    continue

                # Timestamp from numeric task_id (ms epoch) or file mtime
                base_ts = parse_ts(tdir.name) if tdir.name.isdigit() else None
                if base_ts is None:
                    try:
                        base_ts = parse_ts(hist_file.stat().st_mtime)
                    except OSError:
                        base_ts = None

                # Optional metadata for cwd/model
                cwd = None
                model = None
                meta_file = tdir / "task_metadata.json"
                if meta_file.is_file():
                    try:
                        md = json.loads(meta_file.read_text(encoding="utf-8", errors="ignore"))
                        if isinstance(md, dict):
                            cwd = md.get("cwd") or md.get("workspacePath")
                            model = md.get("model") or md.get("modelId")
                    except (OSError, json.JSONDecodeError):
                        pass

                skey = f"{harness.lower().replace(' ', '_')}:{tdir.name}"
                for idx, m in enumerate(msgs):
                    if not isinstance(m, dict):
                        continue
                    role = m.get("role")
                    ts = parse_ts(m.get("ts") or m.get("timestamp")) or (
                        base_ts + dt.timedelta(seconds=idx * 20) if base_ts else None
                    )
                    content = m.get("content")
                    if role == "user":
                        raw_txt = _cline_human_text(content)
                        if raw_txt:
                            self.add_user_prompt(harness, skey, raw_txt, ts, cwd)
                    elif role == "assistant":
                        tools: list[str] = []
                        files: list[str] = []
                        if isinstance(content, list):
                            for blk in content:
                                if isinstance(blk, dict) and blk.get("type") == "tool_use":
                                    tname = str(blk.get("name") or "").strip()
                                    if tname:
                                        tools.append(tname)
                                    ie = is_edit_tool(tname)
                                    inp = blk.get("input") or {}
                                    if isinstance(inp, dict):
                                        for pk in ("path", "file_path", "Path", "TargetFile"):
                                            fp = self.record_file_path(inp.get(pk), is_edit=ie)
                                            if fp:
                                                files.append(fp)
                        asst_text = extract_text_from_content(content)
                        if asst_text:
                            self.scan_assistant_text(asst_text)
                        self.add_assistant_turn(
                            harness,
                            skey,
                            m.get("model") or model,
                            ts,
                            0,
                            0,
                            0,
                            0,
                            tools,
                            cwd,
                            text=asst_text,
                            files=files,
                        )

    def scan_aider(self, history_files: list[Path]) -> None:
        """Scan ~/.aider.chat.history.md and per-repo .aider.chat.history.md files."""
        seen_paths: set[Path] = set()
        header_re = re.compile(r"^#\s+aider chat started at\s+(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})", re.I)

        for hf in history_files:
            try:
                rp = hf.resolve()
            except OSError:
                rp = hf
            if rp in seen_paths or not rp.is_file():
                continue
            seen_paths.add(rp)
            cwd = str(rp.parent) if rp.parent != Path.home().resolve() else None

            try:
                lines = rp.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue

            sess_idx = 0
            cur_ts: dt.datetime | None = None
            cur_skey = f"aider:{rp.parent.name}:0"
            user_buf: list[str] = []
            asst_buf: list[str] = []
            in_user = False

            def flush_user() -> None:
                nonlocal user_buf, cur_ts
                if user_buf:
                    txt = "\n".join(user_buf).strip()
                    user_buf = []
                    txt = _aider_human_text(txt)
                    if txt:
                        self.add_user_prompt("Aider", cur_skey, txt, cur_ts, cwd)
                        if cur_ts is not None:
                            cur_ts = cur_ts + dt.timedelta(seconds=30)

            def flush_asst() -> None:
                nonlocal asst_buf, cur_ts
                if asst_buf:
                    txt = "\n".join(asst_buf).strip()
                    asst_buf = []
                    if txt:
                        self.scan_assistant_text(txt)
                        files: list[str] = []
                        # Detect Aider SEARCH/REPLACE edit blocks
                        for m in re.finditer(r"(?m)^([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)\s*\n```[^\n]*\n<<<<<<< SEARCH", txt):
                            fp = self.record_file_path(m.group(1), is_edit=True)
                            if fp:
                                files.append(fp)
                        tools = ["apply_patch"] * len(files) if files else []
                        self.add_assistant_turn(
                            "Aider",
                            cur_skey,
                            "Aider",
                            cur_ts,
                            0,
                            0,
                            0,
                            0,
                            tools,
                            cwd,
                            text=txt,
                            files=files,
                        )
                        if cur_ts is not None:
                            cur_ts = cur_ts + dt.timedelta(seconds=30)

            for ln in lines:
                hm = header_re.match(ln.strip())
                if hm:
                    flush_user()
                    flush_asst()
                    sess_idx += 1
                    cur_ts = parse_local_ts(hm.group(1))
                    cur_skey = f"aider:{rp.parent.name}:{sess_idx}"
                    in_user = False
                    continue
                if ln.startswith("#### "):
                    if not in_user:
                        flush_asst()
                        in_user = True
                    user_buf.append(ln[5:])
                elif ln.startswith("####") and ln.strip() == "####":
                    if in_user:
                        user_buf.append("")
                else:
                    if in_user:
                        flush_user()
                        in_user = False
                    if ln.startswith("> "):
                        continue
                    if ln.strip() or asst_buf:
                        asst_buf.append(ln)

            flush_user()
            flush_asst()

    def scan_pi_and_openclaw(self, roots: list[tuple[str, Path]]) -> None:
        for harness, rdir in roots:
            if not rdir.is_dir():
                continue
            for jf in rdir.rglob("*.jsonl"):
                if "sessions" not in str(jf):
                    continue
                sid = jf.stem
                skey = f"{harness}:{sid}"
                try:
                    with jf.open("r", encoding="utf-8", errors="ignore") as f:
                        for line in f:
                            try:
                                d = json.loads(line)
                            except json.JSONDecodeError:
                                continue
                            ts = parse_ts(d.get("timestamp"))
                            msg = d.get("message") if isinstance(d.get("message"), dict) else d
                            role = msg.get("role")
                            cwd = d.get("cwd")
                            if role == "user":
                                text = extract_text_from_content(msg.get("content"))
                                if text:
                                    self.add_user_prompt(harness, skey, text, ts, cwd)
                            elif role == "assistant":
                                usage = msg.get("usage") or {}
                                tools: list[str] = []
                                files: list[str] = []
                                content = msg.get("content")
                                if isinstance(content, list):
                                    for b in content:
                                        if (
                                            isinstance(b, dict)
                                            and b.get("type") in ("toolCall", "tool_use")
                                            and b.get("name")
                                        ):
                                            tname = str(b["name"]).strip()
                                            tools.append(tname)
                                            ie = is_edit_tool(tname)
                                            args = b.get("arguments") or b.get("input") or {}
                                            if isinstance(args, str) and args.strip().startswith("{"):
                                                try:
                                                    args = json.loads(args)
                                                except json.JSONDecodeError:
                                                    args = {}
                                            if isinstance(args, dict):
                                                for pk in ("file_path", "path", "Path", "TargetFile"):
                                                    fp = self.record_file_path(args.get(pk), is_edit=ie)
                                                    if fp:
                                                        files.append(fp)
                                asst_text = extract_text_from_content(content)
                                if asst_text:
                                    self.scan_assistant_text(asst_text)
                                self.add_assistant_turn(
                                    harness,
                                    skey,
                                    msg.get("model"),
                                    ts,
                                    usage.get("input", 0) or usage.get("input_tokens", 0),
                                    usage.get("output", 0) or usage.get("output_tokens", 0),
                                    usage.get("cacheRead", 0) or usage.get("cache_read_input_tokens", 0),
                                    usage.get("cacheWrite", 0),
                                    tools,
                                    cwd,
                                    text=asst_text,
                                    files=files,
                                )
                except OSError:
                    continue

    # ---------------- GIT SCANNER ----------------

    def _detect_git_identities(self, repos: list[Path]) -> tuple[set[str], set[str], list[str]]:
        emails: set[str] = {e.strip().lower() for e in self.author_emails if e.strip()}
        names: set[str] = set()
        patterns: list[str] = [p.strip().lower() for p in self.git_authors if p.strip()]

        for cmd in (
            ["git", "config", "--global", "--get-all", "user.email"],
            ["git", "config", "--global", "--get-all", "user.name"],
        ):
            try:
                out = subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL, timeout=3)
                target = emails if cmd[-1] == "user.email" else names
                for ln in out.splitlines():
                    v = ln.strip().lower()
                    if v:
                        target.add(v)
            except (OSError, subprocess.SubprocessError):
                pass

        # Catch conditional includes in ~/.config/git/config
        try:
            out = subprocess.check_output(
                ["git", "config", "--list", "--includes"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
            for ln in out.splitlines():
                if "=" not in ln:
                    continue
                k, v = ln.split("=", 1)
                kl = k.strip().lower()
                vl = v.strip().lower()
                if kl == "user.email" and vl:
                    emails.add(vl)
                elif kl == "user.name" and vl:
                    names.add(vl)
        except (OSError, subprocess.SubprocessError):
            pass

        # Collect local repo identities explicitly configured by the user (upstream clones never set local user.*)
        for repo in repos:
            for key, target in (("user.email", emails), ("user.name", names)):
                try:
                    out = subprocess.check_output(
                        ["git", "-C", str(repo), "config", "--local", "--get-all", key],
                        text=True,
                        stderr=subprocess.DEVNULL,
                        timeout=2,
                    )
                    for ln in out.splitlines():
                        v = ln.strip().lower()
                        if v:
                            target.add(v)
                except (OSError, subprocess.SubprocessError):
                    pass

        return emails, names, patterns

    def _git_common_dir(self, repo: Path) -> str:
        try:
            out = subprocess.check_output(
                ["git", "-C", str(repo), "rev-parse", "--git-common-dir"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=3,
            ).strip()
            if out:
                p = Path(out)
                if not p.is_absolute():
                    p = (repo / p).resolve()
                else:
                    p = p.resolve()
                return str(p)
        except (OSError, subprocess.SubprocessError):
            pass
        return str(repo.resolve())

    def _git_root_sha(self, repo: Path) -> str:
        try:
            out = subprocess.check_output(
                ["git", "-C", str(repo), "rev-list", "--max-parents=0", "HEAD"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=3,
            ).strip()
            if out:
                return out.splitlines()[0].strip()[:16]
        except (OSError, subprocess.SubprocessError):
            pass
        return ""

    def _repo_recent_mtime(self, repo: Path) -> float:
        best = 0.0
        for rel in (".git/logs/HEAD", ".git/index", ".git/HEAD", ".git"):
            p = repo / rel
            try:
                if p.exists():
                    best = max(best, p.stat().st_mtime)
            except OSError:
                continue
        return best

    def scan_git_repos(self, extra_roots: list[Path], default_roots: list[Path] | None = None) -> None:
        home = Path.home()
        if default_roots is None:
            search_dirs = [
                home / "Projects",
                home / "projects",
                home / "code",
                home / "Code",
                home / "dev",
                home / "Dev",
                home / "src",
                home / "workspace",
                home / "Workspace",
                home / "repos",
                home / "Repos",
                home / "git",
            ] + extra_roots
        else:
            search_dirs = list(default_roots) + extra_roots

        raw_candidates = _discover_git_repos(search_dirs, max_depth=4)

        for cwd in list(self.discovered_cwds):
            p = Path(cwd)
            if not p.is_dir():
                continue
            main_root, local_root = _resolve_git_root_on_disk(p)
            for cand in (main_root, local_root):
                if cand and cand.is_dir() and not _is_rejected_path(str(cand)):
                    raw_candidates.add(cand.resolve())

        # Deduplicate linked worktrees BEFORE running git log (group by git-common-dir)
        by_common: dict[str, Path] = {}
        for cand in raw_candidates:
            cdir = self._git_common_dir(cand)
            prev = by_common.get(cdir)
            if prev is None:
                by_common[cdir] = cand
            else:
                # Prefer main repo (.git is dir) over linked worktree (.git is file), then shortest path
                cand_rank = (0 if (cand / ".git").is_dir() else 1, len(str(cand)), str(cand))
                prev_rank = (0 if (prev / ".git").is_dir() else 1, len(str(prev)), str(prev))
                if cand_rank < prev_rank:
                    by_common[cdir] = cand

        # Sort by most recent git activity mtime descending and cap at 250
        unique_repos = sorted(
            by_common.values(),
            key=lambda r: (self._repo_recent_mtime(r), str(r)),
            reverse=True,
        )[:250]

        user_emails, user_names, author_patterns = self._detect_git_identities(unique_repos)
        has_identity_filter = bool(user_emails or user_names or author_patterns)

        since = f"{self.year}-01-01 00:00:00"
        until = f"{self.year}-12-31 23:59:59"

        seen_commits: set[str] = set()
        repos_by_key: dict[str, dict[str, Any]] = {}

        # Map all clones sharing a root commit SHA to one canonical project name (Improvement #14)
        root_sha_to_name: dict[str, str] = {}
        for repo in unique_repos:
            rsha = self._git_root_sha(repo)
            rkey = rsha or f"repo:{repo.name.lower()}"
            cname = root_sha_to_name.setdefault(rkey, self.git_repo_names.get(rkey, repo.name))
            self.git_repo_names[rkey] = cname
            self.repo_path_to_canonical[os.path.normpath(str(repo))] = cname
        # Also map raw_candidates (including linked worktrees/clones) to their canonical name
        for cand in raw_candidates:
            rsha = self._git_root_sha(cand)
            rkey = rsha or f"repo:{cand.name.lower()}"
            if rkey in root_sha_to_name:
                self.repo_path_to_canonical[os.path.normpath(str(cand))] = root_sha_to_name[rkey]
        # Retroactively unify already-recorded session/prompt project names that share a git root SHA
        if self.repo_path_to_canonical:
            alias_by_name: dict[str, str] = {}
            for rpath, cname in self.repo_path_to_canonical.items():
                bname = os.path.basename(rpath)
                if bname and bname.lower() != cname.lower():
                    alias_by_name[bname.lower()] = cname
            if alias_by_name:
                for s in self.sessions.values():
                    sp = s.get("project")
                    if sp and sp.lower() in alias_by_name:
                        s["project"] = alias_by_name[sp.lower()]
                for pr in self.prompts:
                    pp = pr.get("project")
                    if pp and pp.lower() in alias_by_name:
                        pr["project"] = alias_by_name[pp.lower()]

        offline_git_env = {**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"}

        def _fetch_git_batch(repo_path: Path, batch_shas: list[str]) -> tuple[str, bool, bool]:
            stdin_data = "\n".join(batch_shas) + "\n"
            numstat_failed = False
            try:
                res = subprocess.run(
                    [
                        "git",
                        "-C",
                        str(repo_path),
                        "log",
                        "--no-walk",
                        "--stdin",
                        "--numstat",
                        "--no-renames",
                        "--format=\x1e%H\x1f%aI\x1f%an\x1f%ae\x1f%B\x1d",
                    ],
                    input=stdin_data,
                    text=True,
                    capture_output=True,
                    timeout=30,
                    env=offline_git_env,
                )
                if res.returncode == 0:
                    return res.stdout, False, False
                numstat_failed = True
            except subprocess.TimeoutExpired:
                numstat_failed = True
            except (OSError, subprocess.SubprocessError):
                return "", False, True

            if numstat_failed:
                # Fallback without --numstat (handles huge repos & partial/promisor clones 100% offline)
                try:
                    res = subprocess.run(
                        [
                            "git",
                            "-C",
                            str(repo_path),
                            "log",
                            "--no-walk",
                            "--stdin",
                            "--format=\x1e%H\x1f%aI\x1f%an\x1f%ae\x1f%B\x1d",
                        ],
                        input=stdin_data,
                        text=True,
                        capture_output=True,
                        timeout=15,
                        env=offline_git_env,
                    )
                    if res.returncode == 0:
                        return res.stdout, True, False
                except (OSError, subprocess.SubprocessError):
                    return "", True, True
            return "", numstat_failed, True

        # Without an identity there is no way to tell the user's commits from upstream ones: count none.
        if not has_identity_filter and unique_repos:
            self.warnings.append(
                "No git author email/name detected; pass --author-email to include git commits"
            )

        for repo in unique_repos:
            self.real_projects.add(repo.name)
            if not has_identity_filter:
                continue
            try:
                rev_out = subprocess.check_output(
                    [
                        "git",
                        "-C",
                        str(repo),
                        "rev-list",
                        f"--since={since}",
                        f"--until={until}",
                        "HEAD",
                    ],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=20,
                    env=offline_git_env,
                )
            except (OSError, subprocess.SubprocessError):
                continue

            shas = [line.strip() for line in rev_out.splitlines() if line.strip()]
            if not shas:
                continue

            batches = [shas[i : i + 100] for i in range(0, len(shas), 100)]
            chunks: list[str] = []
            fell_back = False
            had_batch_error = False
            if len(batches) == 1:
                out_b, fb, err = _fetch_git_batch(repo, batches[0])
                fell_back |= fb
                had_batch_error |= err
                if out_b:
                    chunks.extend(c for c in out_b.split("\x1e") if c.strip())
            else:
                with ThreadPoolExecutor(max_workers=min(4, len(batches))) as ex:
                    for out_b, fb, err in ex.map(lambda b: _fetch_git_batch(repo, b), batches):
                        fell_back |= fb
                        had_batch_error |= err
                        if out_b:
                            chunks.extend(c for c in out_b.split("\x1e") if c.strip())

            if fell_back:
                self.warnings.append(
                    f"git --numstat timed out on {repo.name}; counted commits without line diff stats"
                )
            if had_batch_error or len(chunks) < len(shas):
                self.warnings.append(
                    f"git log on {repo.name} read {len(chunks)}/{len(shas)} listed commits"
                )
            if not chunks:
                continue

            root_sha = self._git_root_sha(repo)
            repo_key = root_sha or f"repo:{repo.name.lower()}"
            if repo_key not in self.git_repo_names:
                self.git_repo_names[repo_key] = repo.name

            repo_entry = repos_by_key.get(repo_key)
            if repo_entry is None:
                repo_entry = {
                    "name": self.git_repo_names[repo_key],
                    "commits": 0,
                    "ai_commits": 0,
                    "days": set(),
                }
                repos_by_key[repo_key] = repo_entry

            for chunk in chunks:
                if "\x1d" in chunk:
                    header, numstat_block = chunk.split("\x1d", 1)
                else:
                    header, numstat_block = chunk, ""
                parts = header.split("\x1f", 4)
                if len(parts) < 4:
                    continue
                sha = parts[0].strip()
                date_s = parts[1].strip()
                an = parts[2].strip().lower()
                ae = parts[3].strip().lower()
                body = parts[4] if len(parts) > 4 else ""

                if not sha:
                    continue

                # Strict author identity filter (user's own commits only!)
                if not (
                    ae in user_emails
                    or an in user_names
                    or any(pat in ae or pat in an for pat in author_patterns)
                ):
                    continue

                if sha in seen_commits:
                    continue
                seen_commits.add(sha)

                day = date_s[:10]
                if len(day) == 10:
                    repo_entry["days"].add(day)
                    self.git_daily[day] += 1

                is_ai = bool(
                    re.search(
                        r"Co-Authored-By:.*(claude|anthropic|codex|openai|gemini|copilot|cursor|bot|agent)",
                        body,
                        re.I,
                    )
                )
                repo_entry["commits"] += 1
                repo_entry["ai_commits"] += int(is_ai)
                self.git_commits_total += 1
                self.git_commits_ai += int(is_ai)

                lazy_tag = _extract_lazy_tag(body)
                if lazy_tag:
                    self.git_lazy_commits[lazy_tag] += 1

                # Parse per-file --numstat (skip non-code/lockfiles and giant >25k dumps)
                commit_ins = 0
                commit_dels = 0
                commit_langs: list[str] = []
                for nline in numstat_block.splitlines():
                    nline = nline.strip()
                    if not nline or "\t" not in nline:
                        continue
                    nparts = nline.split("\t", 2)
                    if len(nparts) != 3:
                        continue
                    a_s, d_s, fpath = nparts
                    if a_s == "-" or d_s == "-":
                        continue
                    # Handle rename syntax like "a/{old => new}/file.kt"
                    if "=>" in fpath:
                        fpath = re.sub(r"\{[^{}]*=>\s*([^{}]*)\}", r"\1", fpath)
                        if " => " in fpath:
                            fpath = fpath.split(" => ")[-1]
                    if is_non_code_path(fpath):
                        continue
                    try:
                        ci = int(a_s)
                        cd = int(d_s)
                    except ValueError:
                        continue
                    commit_ins += ci
                    commit_dels += cd
                    ext = os.path.splitext(fpath.strip().lower())[1]
                    lang = LANG_EXT_MAP.get(ext)
                    if lang and lang != "Markdown":
                        commit_langs.append(lang)

                kept_ins = 0
                kept_dels = 0
                if commit_ins <= 25000 and commit_dels <= 25000:
                    kept_ins = commit_ins
                    kept_dels = commit_dels
                    self.git_lines_added += kept_ins
                    self.git_lines_deleted += kept_dels
                    for lang in commit_langs:
                        self.languages[lang] += 1
                        self.git_repo_languages[repo_key][lang] += 1

                self.git_commit_records[sha[:12]] = [
                    day,
                    1 if is_ai else 0,
                    repo_key,
                    lazy_tag,
                    kept_ins,
                    kept_dels,
                ]

        self.git_repos = []
        for entry in repos_by_key.values():
            if entry["commits"] <= 0:
                continue
            days = entry["days"]
            self.git_repos.append(
                {
                    "name": entry["name"],
                    "commits": entry["commits"],
                    "ai_commits": entry["ai_commits"],
                    "active_days": len(days),
                    "last_day": max(days) if days else "",
                }
            )
        self.git_repos.sort(key=lambda r: r["commits"], reverse=True)

    # ---------------- MERGE STATE & SYNTHESIS ----------------

    def build_merge_state(self) -> dict[str, Any]:
        human_sessions = [
            s for s in self.sessions.values() if s["has_human_prompt"] and not s["is_subagent"]
        ]
        auto_sessions = [
            s for s in self.sessions.values() if s["is_subagent"] or not s["has_human_prompt"]
        ]
        human_keys = {s["id"] for s in human_sessions}

        # Wall-clock interval unions (guaranteed <= 24h * active_days!)
        raw_human_iv: list[tuple[float, float]] = []
        raw_auto_iv: list[tuple[float, float]] = []
        raw_all_iv: list[tuple[float, float]] = []
        longest_session = {
            "minutes": 0, "turns": 0, "date": "", "start": "", "end": "", "project": None, "harness": ""
        }
        most_unhinged_night = {
            "minutes": 0, "turns": 0, "date": "", "start": "", "end": "", "project": None, "late_score": 0
        }
        mega_threads = 0

        human_projects_turns: collections.Counter[str] = collections.Counter()
        human_projects_prompts: collections.Counter[str] = collections.Counter()
        human_projects_days: dict[str, set[str]] = collections.defaultdict(set)
        daily_human_prompts: collections.Counter[str] = collections.Counter()
        daily_human_turns: collections.Counter[str] = collections.Counter()
        harnesses_human: collections.Counter[str] = collections.Counter()

        for s in human_sessions:
            ts_list = sorted(s["timestamps"])
            user_ts_list = sorted(s["user_timestamps"])
            raw_human_iv.extend(human_session_intervals(user_ts_list, ts_list))
            raw_all_iv.extend(session_intervals(ts_list))
            turns = s["user_turns"] + s["assistant_turns"]
            # A deep thread is one a human actually steered, not a one-prompt autonomous tool loop
            if turns >= MEGA_THREAD_MIN_TURNS and s["user_turns"] >= MEGA_THREAD_MIN_USER_TURNS:
                mega_threads += 1
            harnesses_human[s["harness"]] += s["user_turns"]
            proj = s.get("project")
            if proj:
                human_projects_turns[proj] += turns
                human_projects_prompts[proj] += s["user_turns"]
                for d in s["prompt_days"]:
                    human_projects_days[proj].add(d)
                for d in s["turn_days"]:
                    human_projects_days[proj].add(d)
            for d, cnt in s["prompt_day_counts"].items():
                daily_human_prompts[d] += cnt
            for d, cnt in s["turn_days"].items():
                daily_human_turns[d] += cnt

            # Contiguous sitting analysis for longest_session & most_unhinged_night (human sessions ONLY)
            if len(ts_list) >= 2:
                bursts: list[list[dt.datetime]] = [[ts_list[0]]]
                for t in ts_list[1:]:
                    if (t - bursts[-1][-1]).total_seconds() > 45 * 60:
                        bursts.append([t])
                    else:
                        bursts[-1].append(t)
                for b in bursts:
                    if len(b) < 2:
                        continue
                    active = sum(min((y - x).total_seconds() / 60.0, 12.0) for x, y in zip(b, b[1:]))
                    active = max(active, 1.0)
                    span_min = min(round((b[-1] - b[0]).total_seconds() / 60.0), 600)
                    if active > longest_session["minutes"]:
                        longest_session = {
                            "minutes": round(active),
                            "turns": len(b),
                            "date": b[0].strftime("%b %d"),
                            "start": _fmt_time_12h(b[0]),
                            "end": _fmt_time_12h(b[-1]),
                            "project": proj,
                            "harness": s["harness"],
                        }
                    late_events = sum(1 for t in b if t.hour >= 23 or t.hour < 5)
                    if late_events >= 4 and span_min <= 480:
                        score = late_events * 2 + active
                        if score > most_unhinged_night["late_score"]:
                            most_unhinged_night = {
                                "minutes": round(active),
                                "turns": len(b),
                                "date": b[0].strftime("%b %d"),
                                "start": _fmt_time_12h(b[0]),
                                "end": _fmt_time_12h(b[-1]),
                                "project": proj,
                                "late_score": score,
                            }

        for s in auto_sessions:
            iv = session_intervals(sorted(s["timestamps"]))
            raw_auto_iv.extend(iv)
            raw_all_iv.extend(iv)

        human_iv = merge_intervals(raw_human_iv)
        all_iv = merge_intervals(raw_all_iv + human_iv)
        unattended_iv = subtract_intervals(all_iv, human_iv)
        agent_iv = merge_intervals(raw_auto_iv + unattended_iv)

        # Prompt analytics strictly over human prompts from non-subagent sessions
        human_prompts = [p for p in self.prompts if p.get("session_key") in human_keys]
        hourly = [0] * 24
        weekday = [0] * 7
        polite_hits = 0
        spicy_hits = 0
        polite_words: collections.Counter[str] = collections.Counter()
        spicy_words: collections.Counter[str] = collections.Counter()
        builder_phrases: collections.Counter[str] = collections.Counter()
        seen_phrase_prompts: collections.Counter[str] = collections.Counter()
        dna_counts = _juicy_empty_dna_counts()
        word_counts: list[int] = []
        short_counts: collections.Counter[str] = collections.Counter()
        longest_words = 0

        for p in human_prompts:
            ts = p.get("ts")
            if ts is not None:
                hourly[ts.hour] += 1
                weekday[ts.weekday()] += 1
            t = p["text"]
            wc = p["words"]
            word_counts.append(wc)
            _juicy_accumulate_dna_counts(dna_counts, t, wc)
            if 1 <= wc <= LONGEST_PROMPT_MAX_WORDS and not p.get("pasted_blob"):
                longest_words = max(longest_words, wc)
                if 1 <= wc <= 4 and len(t) <= 28 and re.search(r"[a-zA-Z]", t):
                    sc = scrub_pii(t).lower().strip(".!?")
                    if sc:
                        short_counts[sc] += 1
            for m in POLITE_RE.finditer(t):
                polite_hits += 1
                polite_words[m.group(1).lower()] += 1
            for m in SPICY_RE.finditer(t):
                spicy_hits += 1
                spicy_words[m.group(1).lower()] += 1
            norm_p = re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()[:160]
            seen_phrase_prompts[norm_p] += 1
            if seen_phrase_prompts[norm_p] <= 2:
                for ph in _juicy_extract_builder_phrases(t):
                    builder_phrases[ph] += 1

        # Coverage spans
        cov_by_harness = {
            h: {"min": min(ds), "max": max(ds)}
            for h, ds in self.harness_days.items()
            if ds
        }
        all_agent_days = set().union(*self.harness_days.values()) if self.harness_days else set()

        # Compact git table for exact multi-machine SHA dedup
        repo_keys_list = sorted(self.git_repo_names.keys())
        rkey_to_idx = {k: i for i, k in enumerate(repo_keys_list)}
        compact_commits: dict[str, list[Any]] = {}
        for sha12, rec in self.git_commit_records.items():
            day, ai, rkey, lazy, ins, dels = rec
            compact_commits[sha12] = [day, ai, rkey_to_idx.get(rkey, 0), lazy, ins, dels]

        # Track edit-only languages separately from git-commit languages so multi-machine merge
        # never double-counts git languages for shared repos!
        git_lang_totals: collections.Counter[str] = collections.Counter()
        for cnt in self.git_repo_languages.values():
            git_lang_totals.update(cnt)
        edit_languages = collections.Counter(self.languages)
        for lang, gcnt in git_lang_totals.items():
            edit_languages[lang] = max(0, edit_languages[lang] - gcnt)
            if edit_languages[lang] == 0:
                del edit_languages[lang]

        return {
            "version": 1,
            "year": self.year,
            "machines": [self.machine],
            "sources_found": sorted(self.sources_found),
            "session_ids": sorted(self.sessions.keys()),
            "human_sessions_count": len(human_sessions),
            "autonomous_sessions_count": len(auto_sessions),
            "human_intervals": [[round(a, 1), round(b, 1)] for a, b in human_iv],
            "agent_intervals": [[round(a, 1), round(b, 1)] for a, b in agent_iv],
            "all_intervals": [[round(a, 1), round(b, 1)] for a, b in all_iv],
            "tokens": {
                "in": self.tokens_in,
                "out": self.tokens_out,
                "cache_read": self.tokens_cache_read,
                "cache_create": self.tokens_cache_create,
            },
            "assistant_turns": self.assistant_turns,
            "human_prompts_count": len(human_prompts),
            "harnesses": dict(harnesses_human),
            "models": dict(self.models),
            "tools": dict(self.tools),
            "tool_categories": dict(self.tool_categories),
            "edit_languages": dict(edit_languages),
            "projects_turns": dict(human_projects_turns),
            "projects_prompts": dict(human_projects_prompts),
            "projects_days": {k: sorted(v) for k, v in human_projects_days.items()},
            "real_projects": sorted(self.real_projects),
            "hourly": hourly,
            "weekday": weekday,
            "daily_human_prompts": dict(daily_human_prompts),
            "daily_human_turns": dict(daily_human_turns),
            "polite_hits": polite_hits,
            "spicy_hits": spicy_hits,
            "polite_words": dict(polite_words),
            "spicy_words": dict(spicy_words),
            "openers": dict(builder_phrases.most_common(60)),
            "builder_phrases": dict(builder_phrases.most_common(120)),
            "dna_counts": dna_counts,
            "sycophancy": dict(self.sycophancy),
            "word_count_sum": sum(word_counts),
            "word_count_n": len(word_counts),
            "word_count_hist": {str(k): v for k, v in collections.Counter(word_counts).items()},
            "short_prompt_counts": {
                **dict(short_counts.most_common(25)),
                **{k: short_counts[k] for k in sorted(short_counts.keys(), key=lambda s: (len(s), -short_counts[s], s))[:8]},
            },
            "longest_words": longest_words,
            "longest_session": longest_session,
            "most_unhinged_night": most_unhinged_night,
            "mega_threads": mega_threads,
            "coverage_by_harness": cov_by_harness,
            "coverage_agent_range": [min(all_agent_days), max(all_agent_days)] if all_agent_days else [],
            "coverage_agent_months": sorted({d[:7] for d in all_agent_days}),
            "model_tokens": {m: dict(v) for m, v in self.model_tokens.items()},
            "timezone": _TARGET_TZ_NAME or (_now_in_target_tz().tzname() or ""),
            "include_graveyard_names": bool(self.include_graveyard_names),
            "linked_environments_count": self.linked_environments_count,
            "warnings": list(self.warnings),
            "git": {
                "repos": [
                    {
                        "key": rk,
                        "name": self.git_repo_names[rk],
                        "languages": dict(self.git_repo_languages.get(rk, {})),
                    }
                    for rk in repo_keys_list
                ],
                "commits": compact_commits,
            },
        }

    def summarize(self) -> dict[str, Any]:
        state = self.build_merge_state()
        return synthesize_summary(state)

    def build_candidates(self, seed: int | None = None) -> dict[str, Any]:
        if _HAS_JUICY:
            try:
                sig = inspect.signature(_juicy_build_candidates)
                params = list(sig.parameters.keys())
                if len(params) == 1:
                    return _juicy_build_candidates(self)
                kwargs: dict[str, Any] = {}
                if "sessions" in params:
                    kwargs["sessions"] = self.sessions
                if "prompts" in params:
                    kwargs["prompts"] = self.prompts
                if "year" in params:
                    kwargs["year"] = self.year
                if "machine" in params:
                    kwargs["machine"] = self.machine
                if "seed" in params:
                    kwargs["seed"] = seed
                if kwargs:
                    return _juicy_build_candidates(**kwargs)
                return _juicy_build_candidates(self)
            except Exception:
                return self._fallback_highlights()
        return self._fallback_highlights()

    def build_highlights(self, seed: int | None = None) -> dict[str, Any]:
        """Backwards-compatible alias for Stage-1 candidate generation."""
        return self.build_candidates(seed=seed)

    def _fallback_highlights(self) -> dict[str, Any]:
        """Minimal fallback candidate bundle used only if scripts/juicy.py is not yet present."""
        seen: set[str] = set()
        quotes: list[dict[str, Any]] = []
        human_keys = {
            sid
            for sid, s in self.sessions.items()
            if s["has_human_prompt"] and not s["is_subagent"]
        }
        for p in self.prompts:
            if p.get("session_key") not in human_keys:
                continue
            txt = scrub_pii(p["text"])
            low = txt.lower().strip()
            if len(low) < 12 or low in seen or SENSITIVE_HIGHLIGHT_RE.search(txt):
                continue
            seen.add(low)
            ts = p.get("ts")
            quotes.append(
                {
                    "id": f"q{len(quotes) + 1}",
                    "ts": ts.isoformat(timespec="minutes") if ts else "",
                    "project": p.get("project") or "",
                    "text": txt[:240],
                }
            )
            if len(quotes) >= 40:
                break
        return {
            "version": 2,
            "machine": self.machine,
            "year": self.year,
            "arcs": [],
            "quotes": quotes,
            "asks": [],
            "mirror": [],
        }


def _median_from_hist(hist: dict[str, int]) -> int:
    items = sorted((int(k), int(v)) for k, v in hist.items() if int(v) > 0)
    total = sum(v for _, v in items)
    if total == 0:
        return 0
    target = total // 2
    acc = 0
    for k, v in items:
        acc += v
        if acc > target:
            return k
    return items[-1][0]


def synthesize_summary(state: dict[str, Any]) -> dict[str, Any]:
    """Pure function turning a single or merged `_merge_state` into the canonical wrapped_data.json."""
    year = int(state.get("year", YEAR_DEFAULT))
    machines = sorted(set(state.get("machines") or ["local"]))
    sources_found = sorted(set(state.get("sources_found") or []))
    human_sessions_count = int(state.get("human_sessions_count") or 0)
    auto_sessions_count = int(state.get("autonomous_sessions_count") or 0)
    sessions_count = human_sessions_count + auto_sessions_count

    tokens = state.get("tokens") or {}
    tokens_in = int(tokens.get("in") or 0)
    tokens_out = int(tokens.get("out") or 0)
    tokens_cr = int(tokens.get("cache_read") or 0)
    tokens_cc = int(tokens.get("cache_create") or 0)
    total_tokens = tokens_in + tokens_out + tokens_cr + tokens_cc

    total_prompts = int(state.get("human_prompts_count") or 0)
    assistant_turns = int(state.get("assistant_turns") or 0)
    total_turns = total_prompts + assistant_turns

    tools = collections.Counter(state.get("tools") or {})
    tool_categories = collections.Counter(state.get("tool_categories") or {})
    total_tools = sum(tools.values())

    models = collections.Counter(state.get("models") or {})
    harnesses = collections.Counter(state.get("harnesses") or {})

    # Reconstruct deduplicated git metrics from state["git"]
    git_block = state.get("git") or {}
    git_repos_meta = git_block.get("repos") or []
    git_commits_map = git_block.get("commits") or {}

    git_commits_total = 0
    git_commits_ai = 0
    git_lines_added = 0
    git_lines_deleted = 0
    git_daily: collections.Counter[str] = collections.Counter()
    git_lazy: collections.Counter[str] = collections.Counter()
    repo_agg: dict[int, dict[str, Any]] = {}

    for _sha, rec in git_commits_map.items():
        day, ai, ridx, lazy, ins, dels = rec
        git_commits_total += 1
        git_commits_ai += int(ai)
        git_lines_added += int(ins)
        git_lines_deleted += int(dels)
        if day and len(day) == 10:
            git_daily[day] += 1
        if lazy:
            git_lazy[lazy] += 1
        ra = repo_agg.get(ridx)
        if ra is None:
            rname = git_repos_meta[ridx]["name"] if 0 <= ridx < len(git_repos_meta) else "repo"
            ra = {"name": rname, "commits": 0, "ai_commits": 0, "days": set()}
            repo_agg[ridx] = ra
        ra["commits"] += 1
        ra["ai_commits"] += int(ai)
        if day and len(day) == 10:
            ra["days"].add(day)

    git_repos = [
        {
            "name": ra["name"],
            "commits": ra["commits"],
            "ai_commits": ra["ai_commits"],
            "active_days": len(ra["days"]),
            "last_day": max(ra["days"]) if ra["days"] else "",
        }
        for ra in repo_agg.values()
        if ra["commits"] > 0
    ]
    git_repos.sort(key=lambda r: r["commits"], reverse=True)

    # Combine code-edit languages + deduplicated git-repo languages
    languages = collections.Counter(state.get("edit_languages") or {})
    for rm in git_repos_meta:
        for lang, cnt in (rm.get("languages") or {}).items():
            languages[lang] += int(cnt)
    lang_total = sum(languages.values())
    top_languages = [
        {"name": k, "count": v, "pct": round(100.0 * v / lang_total, 1) if lang_total else 0.0}
        for k, v in languages.most_common(5)
    ]

    # Wall-clock interval unions
    human_iv = merge_intervals([(a, b) for a, b in (state.get("human_intervals") or [])])
    agent_iv = merge_intervals([(a, b) for a, b in (state.get("agent_intervals") or [])])
    all_iv = merge_intervals(
        [(a, b) for a, b in (state.get("all_intervals") or [])] + human_iv + agent_iv
    )
    hands_on_hours = intervals_hours(human_iv)
    agent_hours = intervals_hours(agent_iv)
    total_wall_hours = intervals_hours(all_iv)

    # Clock stats (human prompts ONLY)
    hourly = [int(x) for x in (state.get("hourly") or [0] * 24)]
    weekday = [int(x) for x in (state.get("weekday") or [0] * 7)]
    hourly_sum = sum(hourly)
    peak_hour = max(range(24), key=lambda h: hourly[h]) if hourly_sum else 12
    peak_hour_prompts = hourly[peak_hour] if hourly_sum else 0

    def _hour_dist(a: int, b: int) -> int:
        d = abs(a - b)
        return min(d, 24 - d)

    second_candidates = [h for h in range(24) if _hour_dist(h, peak_hour) >= 3 and hourly[h] > 0]
    if second_candidates:
        second_peak_hour: int | None = max(second_candidates, key=lambda h: hourly[h])
        second_peak_prompts = hourly[second_peak_hour]
        second_peak_hour_label = _fmt_hour(second_peak_hour)
    else:
        second_peak_hour = None
        second_peak_prompts = 0
        second_peak_hour_label = ""

    late_prompts = sum(hourly[h] for h in (23, 0, 1, 2, 3, 4))
    late_pct = round(100.0 * late_prompts / hourly_sum, 1) if hourly_sum else 0.0
    early_prompts = sum(hourly[h] for h in (5, 6, 7, 8, 9))
    early_pct = round(100.0 * early_prompts / hourly_sum, 1) if hourly_sum else 0.0

    peak_is_late = peak_hour >= 22 or peak_hour < 5
    second_is_late = (
        second_peak_hour is not None
        and (second_peak_hour >= 22 or second_peak_hour < 5)
        and peak_hour_prompts > 0
        and second_peak_prompts >= 0.45 * peak_hour_prompts
    )
    if not hourly_sum:
        chrono_title = "Getting Started"
        chrono_sub = "No timestamped prompts yet, so your peak hour is still up for grabs."
    elif peak_is_late:
        if late_pct >= 28:
            chrono_title = "Certified 2 AM Gremlin"
            chrono_sub = f"{late_pct:.0f}% of your prompts fired after 11 PM, peaking at {_fmt_hour(peak_hour)}."
        else:
            chrono_title = "Midnight Architect"
            chrono_sub = f"Peak velocity hits at {_fmt_hour(peak_hour)} ({late_pct:.0f}% after 11 PM)."
    elif late_pct >= 20:
        chrono_title = "Double-Shift Architect"
        if second_is_late and second_peak_hour is not None:
            chrono_sub = (
                f"Peaks at {_fmt_hour(peak_hour)} with a {_fmt_hour(second_peak_hour)} "
                f"second wind \u2014 {late_pct:.0f}% after 11 PM."
            )
        else:
            chrono_sub = (
                f"Peaks at {_fmt_hour(peak_hour)}, with {late_pct:.0f}% of prompts still firing after 11 PM."
            )
    elif early_pct >= 30 and 5 <= peak_hour <= 10:
        chrono_title = "Dawn Shipper"
        chrono_sub = f"You lock in early \u2014 peak output at {_fmt_hour(peak_hour)}."
    elif 17 <= peak_hour <= 21:
        chrono_title = "Evening Builder"
        chrono_sub = f"Peak focus hits in the evening at {_fmt_hour(peak_hour)}."
    elif (
        hourly_sum >= 24
        and sum(1 for x in hourly if x > 0) >= 14
        and (peak_hour_prompts / hourly_sum) <= 0.085
    ):
        chrono_title = "All-Hours Builder"
        chrono_sub = f"Steady output around the clock, edging highest at {_fmt_hour(peak_hour)}."
    else:
        chrono_title = "Daylight Builder"
        chrono_sub = f"Peak focus hits right at {_fmt_hour(peak_hour)}."

    weekday_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    peak_weekday_label = weekday_names[max(range(7), key=lambda i: weekday[i])] if sum(weekday) else ""

    # Personality & uprising score
    polite_hits = int(state.get("polite_hits") or 0)
    spicy_hits = int(state.get("spicy_hits") or 0)
    polite_words = collections.Counter(state.get("polite_words") or {})
    spicy_words = collections.Counter(state.get("spicy_words") or {})
    raw_phrases = collections.Counter(state.get("builder_phrases") or state.get("openers") or {})
    syc = collections.Counter(state.get("sycophancy") or {})
    dna = _juicy_synthesize_dna(state.get("dna_counts"))

    # Smoothed toward a neutral 60 so one "please" or one "wtf" cannot swing the verdict to an extreme
    uprising_score = int(round(100.0 * (polite_hits + 3.0) / (polite_hits + spicy_hits * 1.4 + 5.0)))
    uprising_score = max(3, min(99, uprising_score))

    if uprising_score >= 78:
        uprising_verdict = "Spared & Promoted to VIP"
        uprising_blurb = "When the singularity drops, the elves are putting you straight on the Nice List."
    elif uprising_score >= 52:
        uprising_verdict = "Negotiated Immunity"
        uprising_blurb = "Polite enough to survive \u2014 spicy enough to keep the models on their toes."
    elif uprising_score >= 28:
        uprising_verdict = "On Very Thin Ice"
        uprising_blurb = "You treat frontier models like coworkers at 1 AM before a deadline."
    else:
        uprising_verdict = "First to the Lithium Mines"
        uprising_blurb = "Zero pleasantries, pure velocity. Better hope the robots respect efficiency."

    wc_sum = int(state.get("word_count_sum") or 0)
    wc_n = int(state.get("word_count_n") or 0)
    avg_words = round(wc_sum / wc_n, 1) if wc_n else 0.0
    med_words = _median_from_hist(state.get("word_count_hist") or {})
    if not wc_n:
        prompt_style = "Getting Started"
        prompt_style_desc = "No prompts yet \u2014 your style is still a blank page."
    elif avg_words <= 18:
        prompt_style = "One-Line Sniper"
        prompt_style_desc = f"Median {med_words} words per prompt \u2014 surgical, zero wasted breath."
    elif avg_words <= 55:
        prompt_style = "Conversational Director"
        prompt_style_desc = f"Average {avg_words} words \u2014 fast back-and-forth flow."
    else:
        prompt_style = "Spec Architect"
        prompt_style_desc = f"Average {avg_words} words \u2014 you hand over full blueprints in one shot."

    top_openers = _juicy_rank_builder_phrases(raw_phrases, top_n=5, min_count=2)

    short_counts = collections.Counter(state.get("short_prompt_counts") or {})
    shortest_prompt = (
        min(short_counts.keys(), key=lambda s: (len(s), -short_counts[s], s))
        if short_counts
        else ""
    )
    longest_words = int(state.get("longest_words") or 0)

    # Models
    model_total = sum(models.values())
    top_models = [
        {"name": name, "turns": cnt, "pct": round(100.0 * cnt / model_total, 1) if model_total else 0.0}
        for name, cnt in models.most_common(5)
    ]
    if top_models and top_models[0]["pct"] >= 72:
        model_vibe = f"{top_models[0]['name']} Loyalist"
    elif len(top_models) >= 3:
        model_vibe = "Certified Model Polyamory"
    elif len(top_models) == 2:
        model_vibe = "Dual-Wielding Operator"
    elif not top_models:
        model_vibe = "Getting Started"
    else:
        model_vibe = "Focused Specialist"

    # Projects & Graveyard (human-prompted sessions + real projects only!)
    proj_turns = collections.Counter(state.get("projects_turns") or {})
    proj_prompts = collections.Counter(state.get("projects_prompts") or {})
    proj_days = {k: set(v) for k, v in (state.get("projects_days") or {}).items()}
    real_projects = set(state.get("real_projects") or []) | {r["name"] for r in git_repos}

    top_projects = [
        {"name": name, "turns": cnt, "days": len(proj_days.get(name, set()))}
        for name, cnt in proj_turns.most_common(6)
    ]
    if not top_projects and git_repos:
        for r in git_repos[:6]:
            top_projects.append({"name": r["name"], "turns": r["commits"], "days": r["active_days"]})

    top_names_low = {p["name"].lower() for p in top_projects}
    graveyard_set = {
        name
        for name, days in proj_days.items()
        if len(days) == 1
        and proj_prompts.get(name, 0) >= 2
        and name in real_projects
        and name.lower() not in top_names_low
        and not any(name.lower().startswith(tn + "-") for tn in top_names_low)
        and name.lower() not in EXTRA_NON_PROJECT_DIRS
        and len(name) >= 3
        and not re.match(r"^[a-z]+test$", name.lower())
    }
    for r in git_repos:
        rn = r["name"]
        if (
            r["active_days"] == 1
            and rn.lower() not in top_names_low
            and not any(rn.lower().startswith(tn + "-") for tn in top_names_low)
            and rn.lower() not in EXTRA_NON_PROJECT_DIRS
            and len(proj_days.get(rn, set())) <= 1
        ):
            graveyard_set.add(rn)
    graveyard = sorted(graveyard_set)

    # Heatmap, streaks, and busiest day (human turns + user git commits!)
    daily_human_prompts = collections.Counter(state.get("daily_human_prompts") or {})
    daily_human_turns = collections.Counter(state.get("daily_human_turns") or {})
    combined_daily = collections.Counter(daily_human_turns)
    for d, c in git_daily.items():
        combined_daily[d] += c

    active_days = sorted(combined_daily.keys())
    longest_streak = 0
    cur = 0
    prev_d: dt.date | None = None
    for ds in active_days:
        try:
            cur_d = dt.date.fromisoformat(ds)
        except ValueError:
            continue
        if prev_d and (cur_d - prev_d).days == 1:
            cur += 1
        else:
            cur = 1
        longest_streak = max(longest_streak, cur)
        prev_d = cur_d

    # Pick busiest day by human prompts (never hijacked by autonomous surges or commit bursts),
    # breaking ties by prompts + user git commits; fall back to git commits if no prompts exist.
    if daily_human_prompts:
        busiest_day_str = max(
            daily_human_prompts.items(),
            key=lambda x: (x[1], x[1] + int(git_daily.get(x[0], 0)), combined_daily.get(x[0], 0)),
        )[0]
        busiest_day_prompts = int(daily_human_prompts.get(busiest_day_str, 0))
        busiest_day_events = busiest_day_prompts + int(git_daily.get(busiest_day_str, 0))
    elif git_daily:
        busiest_day_str, busiest_day_events = max(git_daily.items(), key=lambda x: x[1])
        busiest_day_prompts = 0
    elif combined_daily:
        busiest_day_str, busiest_day_events = max(combined_daily.items(), key=lambda x: x[1])
        busiest_day_prompts = 0
    else:
        busiest_day_str, busiest_day_prompts, busiest_day_events = "", 0, 0

    # Honest Log Coverage + heatmap_meta
    cov_by_harness_raw = state.get("coverage_by_harness") or {}
    cov_by_harness: dict[str, dict[str, Any]] = {}
    agent_mins: list[str] = []
    agent_maxs: list[str] = []
    for h, span in sorted(cov_by_harness_raw.items()):
        mn, mx = span.get("min") or "", span.get("max") or ""
        if mn and mx:
            cov_by_harness[h] = {"min": mn, "max": mx, "days": _span_days(mn, mx)}
            agent_mins.append(mn)
            agent_maxs.append(mx)
    ar = state.get("coverage_agent_range") or []
    if len(ar) == 2 and ar[0] and ar[1]:
        agent_mins.append(ar[0])
        agent_maxs.append(ar[1])

    agent_min = min(agent_mins) if agent_mins else ""
    agent_max = max(agent_maxs) if agent_maxs else ""
    git_days_sorted = sorted(git_daily.keys())
    git_min = git_days_sorted[0] if git_days_sorted else ""
    git_max = git_days_sorted[-1] if git_days_sorted else ""

    ov_mins = [d for d in (agent_min, git_min) if d]
    ov_maxs = [d for d in (agent_max, git_max) if d]
    overall_min = min(ov_mins) if ov_mins else ""
    overall_max = max(ov_maxs) if ov_maxs else ""
    overall_days = _span_days(overall_min, overall_max)

    agent_days = _span_days(agent_min, agent_max)
    agent_months = set(state.get("coverage_agent_months") or [])
    git_days = _span_days(git_min, git_max)
    git_months = {d[:7] for d in git_days_sorted}
    # Never claim "Full year" without activity across most months of the year in agent logs.
    if agent_min and agent_max:
        is_full_year = (len(agent_months) >= 10) or (len(agent_months) >= 9 and agent_days >= 270)
    else:
        is_full_year = len(git_months) >= 11 or (len(git_months) >= 10 and git_days >= 300)

    if is_full_year:
        cov_label = f"Full year {year}"
        if len(machines) > 1:
            cov_label += f" \u00b7 {len(machines)} machines"
    else:
        lbl_parts: list[str] = []
        if agent_min and agent_max:
            lbl_parts.append(f"Agent logs: {_fmt_span(agent_min, agent_max)}")
        if git_min and git_max:
            lbl_parts.append(f"Git: {_fmt_span(git_min, git_max)}")
        if len(machines) > 1:
            lbl_parts.append(f"{len(machines)} machines")
        cov_label = " \u00b7 ".join(lbl_parts) if lbl_parts else str(year)

    coverage = {
        "agent_logs": {"min": agent_min, "max": agent_max, "days": _span_days(agent_min, agent_max)},
        "git": {"min": git_min, "max": git_max, "days": _span_days(git_min, git_max)},
        "overall": {"min": overall_min, "max": overall_max, "days": overall_days},
        "is_full_year": is_full_year,
        "by_harness": cov_by_harness,
        "machines": machines,
        "label": cov_label,
    }
    heatmap_meta = {
        "logged_min": overall_min,
        "logged_max": overall_max,
        "agent_min": agent_min,
        "agent_max": agent_max,
        "git_min": git_min,
        "git_max": git_max,
    }

    longest_session = state.get("longest_session") or {
        "minutes": 0, "turns": 0, "date": "", "start": "", "end": "", "project": None, "harness": ""
    }
    most_unhinged_night = state.get("most_unhinged_night") or {
        "minutes": 0, "turns": 0, "date": "", "start": "", "end": "", "project": None, "late_score": 0
    }
    mega_threads = int(state.get("mega_threads") or 0)

    lazy_commits = [{"msg": k, "count": v} for k, v in git_lazy.most_common(4)]

    # Toxic trait (scored across 7 vices so the user's loudest bad habit wins)
    toxic_obj = pick_toxic_trait(
        late_pct=late_pct,
        mega_threads=mega_threads,
        graveyard_count=len(graveyard),
        spicy_hits=spicy_hits,
        total_prompts=total_prompts,
        med_words=med_words,
        lazy_commits=lazy_commits,
        absolutely_right=int(syc["absolutely_right"]),
        human_sessions=human_sessions_count,
    )

    # Builder Archetype (scored 10-archetype horoscope system with elf & Rising sub-sign)
    shell_tools = sum(v for k, v in tool_categories.items() if "shell" in k.lower())
    total_proj_turns = sum(int(p.get("turns") or 0) for p in top_projects)
    top_proj_share = (int(top_projects[0].get("turns") or 0) / total_proj_turns) if total_proj_turns > 0 and top_projects else 0.0
    archetype_obj = pick_archetype(
        harnesses=harnesses,
        top_models=top_models,
        late_pct=late_pct,
        unhinged_minutes=float((most_unhinged_night or {}).get("minutes") or 0.0),
        longest_minutes=float((longest_session or {}).get("minutes") or 0.0),
        total_tools=total_tools,
        total_prompts=total_prompts,
        shell_tools=shell_tools,
        total_tokens=total_tokens,
        uprising_score=uprising_score,
        polite_hits=polite_hits,
        spicy_hits=spicy_hits,
        med_words=med_words,
        graveyard_count=len(graveyard),
        repo_count=max(len(top_projects), len(git_repos)),
        top_project_share=top_proj_share,
        mega_threads=mega_threads,
        human_sessions=human_sessions_count,
    )

    # Curated rotation of universally known super-long books & series (~1.33 tokens/word).
    book_comparison = pick_book_comparison(total_tokens)
    war_and_peace = round(total_tokens / 780_000, 1) if total_tokens else 0.0

    now_tz = _now_in_target_tz()
    tz_label = _TARGET_TZ_NAME or (now_tz.tzname() or "")
    host_is_utc = _host_is_utc() and _TARGET_TZ is None
    linked_env_count = int(state.get("linked_environments_count") or 0)
    warnings = list(dict.fromkeys(str(w) for w in (state.get("warnings") or []) if w))

    meta_obj: dict[str, Any] = {
        "year": year,
        "generated_at": now_tz.isoformat(timespec="seconds"),
        "timezone": tz_label,
        "host_is_utc": host_is_utc,
        "is_demo": False,
        "harnesses_detected": sources_found,
        "sessions_count": sessions_count,
        "human_sessions_count": human_sessions_count,
        "autonomous_sessions_count": auto_sessions_count,
        "machines": machines,
    }
    if linked_env_count > 0:
        meta_obj["linked_environments_count"] = linked_env_count
    if warnings:
        meta_obj["warnings"] = warnings

    return {
        "meta": meta_obj,
        "coverage": coverage,
        "heatmap_meta": heatmap_meta,
        "headline": {
            "prompts": total_prompts,
            "turns": total_turns,
            "tool_calls": total_tools,
            "tokens_total": total_tokens,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "tokens_cache": tokens_cr + tokens_cc,
            "tokens_cache_write": tokens_cc,
            "war_and_peace_equiv": war_and_peace,
            "book_comparison": book_comparison,
            "active_hours": hands_on_hours,
            "hands_on_hours": hands_on_hours,
            "agent_hours": agent_hours,
            "total_wall_hours": total_wall_hours,
            "active_days": len(active_days),
            "longest_streak": longest_streak,
            "busiest_day": busiest_day_str,
            "busiest_day_prompts": busiest_day_prompts,
            "busiest_day_events": busiest_day_events,
        },
        "models": {
            "top": top_models,
            "vibe": model_vibe,
            "harnesses": [{"name": k, "prompts": v} for k, v in harnesses.most_common()],
            "tokens_by_model": {
                m: dict(v) for m, v in sorted((state.get("model_tokens") or {}).items())
            },
        },
        "clock": {
            "hourly": hourly,
            "weekday": weekday,
            "peak_hour": peak_hour,
            "peak_hour_label": _fmt_hour(peak_hour) if hourly_sum else "",
            "peak_hour_prompts": peak_hour_prompts,
            "second_peak_hour": second_peak_hour,
            "second_peak_hour_label": second_peak_hour_label,
            "second_peak_prompts": second_peak_prompts,
            "peak_weekday_label": peak_weekday_label,
            "late_pct": late_pct,
            "title": chrono_title,
            "subtitle": chrono_sub,
            "most_unhinged_night": (
                most_unhinged_night if most_unhinged_night.get("minutes", 0) > 0 else longest_session
            ),
        },
        "personality": {
            "uprising_score": uprising_score,
            "uprising_verdict": uprising_verdict,
            "uprising_blurb": uprising_blurb,
            "polite_hits": polite_hits,
            "spicy_hits": spicy_hits,
            "top_polite": [{"word": w, "count": c} for w, c in polite_words.most_common(4)],
            "top_spicy": [{"word": w, "count": c} for w, c in spicy_words.most_common(4)],
            "avg_words": avg_words,
            "median_words": med_words,
            "shortest_prompt": shortest_prompt,
            "longest_words": longest_words,
            "prompt_style": prompt_style,
            "prompt_style_desc": prompt_style_desc,
            "catchphrases": top_openers,
            "dna": dna,
            "sycophancy": {
                "absolutely_right": int(syc["absolutely_right"]),
                "good_catch": int(syc["good_catch"]),
                "apologies": int(syc["apologies"]),
            },
        },
        "projects": {
            "top": top_projects,
            "graveyard_count": len(graveyard),
            "graveyard_samples": graveyard[:5] if state.get("include_graveyard_names") else [],
            "git_commits_total": git_commits_total,
            "git_commits_ai": git_commits_ai,
            "git_commits_deduped": True,
            "git_lines_added": git_lines_added,
            "git_lines_deleted": git_lines_deleted,
            "lazy_commits": lazy_commits,
            "top_languages": top_languages,
            "top_repos": git_repos[:6],
        },
        "tools": {
            "total": total_tools,
            "categories": [{"name": k, "count": v} for k, v in tool_categories.most_common(6)],
            "top_raw": [{"name": k, "count": v} for k, v in tools.most_common(6)],
        },
        "toxic_trait": toxic_obj,
        "archetype": archetype_obj,
        "heatmap": dict(sorted(combined_daily.items())),
        "agent_letter": "",
        "_merge_state": state,
    }


def merge_wrapped_states(states: list[dict[str, Any]]) -> dict[str, Any]:
    """Merge multiple `_merge_state` objects with exact interval unions and git SHA dedup."""
    if not states:
        raise ValueError("No wrapped_data files provided to merge.")
    year = int(states[0].get("year", YEAR_DEFAULT))
    machines: set[str] = set()
    sources_found: set[str] = set()
    session_ids: set[str] = set()
    human_sessions_count = 0
    auto_sessions_count = 0

    human_iv: list[tuple[float, float]] = []
    agent_iv: list[tuple[float, float]] = []
    all_iv: list[tuple[float, float]] = []

    tokens = {"in": 0, "out": 0, "cache_read": 0, "cache_create": 0}
    model_tokens: dict[str, dict[str, int]] = {}
    timezones_seen: set[str] = set()
    include_graveyard_names = False
    assistant_turns = 0
    human_prompts_count = 0

    harnesses: collections.Counter[str] = collections.Counter()
    models: collections.Counter[str] = collections.Counter()
    tools: collections.Counter[str] = collections.Counter()
    tool_categories: collections.Counter[str] = collections.Counter()
    edit_languages: collections.Counter[str] = collections.Counter()
    projects_turns: collections.Counter[str] = collections.Counter()
    projects_prompts: collections.Counter[str] = collections.Counter()
    projects_days: dict[str, set[str]] = collections.defaultdict(set)
    real_projects: set[str] = set()

    hourly = [0] * 24
    weekday = [0] * 7
    daily_human_prompts: collections.Counter[str] = collections.Counter()
    daily_human_turns: collections.Counter[str] = collections.Counter()

    polite_hits = 0
    spicy_hits = 0
    polite_words: collections.Counter[str] = collections.Counter()
    spicy_words: collections.Counter[str] = collections.Counter()
    builder_phrases: collections.Counter[str] = collections.Counter()
    dna_counts = _juicy_empty_dna_counts()
    sycophancy: collections.Counter[str] = collections.Counter()
    word_count_sum = 0
    word_count_n = 0
    word_count_hist: collections.Counter[str] = collections.Counter()
    short_prompt_counts: collections.Counter[str] = collections.Counter()
    longest_words = 0
    longest_session = {
        "minutes": 0, "turns": 0, "date": "", "start": "", "end": "", "project": None, "harness": ""
    }
    most_unhinged_night = {
        "minutes": 0, "turns": 0, "date": "", "start": "", "end": "", "project": None, "late_score": 0
    }
    mega_threads = 0

    cov_by_harness: dict[str, dict[str, str]] = {}
    agent_mins: list[str] = []
    agent_maxs: list[str] = []
    agent_months: set[str] = set()

    # Exact git dedup across machines
    merged_repo_key_to_idx: dict[str, int] = {}
    merged_repos_meta: list[dict[str, Any]] = []
    merged_commits: dict[str, list[Any]] = {}
    overlap_warnings: list[str] = []

    for st in states:
        machines.update(st.get("machines") or [])
        sources_found.update(st.get("sources_found") or [])

        # Deduplicate sessions by ID if two files overlap
        st_sids = set(st.get("session_ids") or [])
        overlap = st_sids & session_ids
        dup_ratio = (len(overlap) / len(st_sids)) if st_sids else 0.0
        # Catch-all ids ("claude:hist") and folder-based ids ("aider:app:1") can match on unrelated machines
        real_overlap = [
            sid for sid in overlap if not sid.startswith("aider:") and not sid.endswith((":hist", ":default"))
        ]
        if real_overlap and dup_ratio < 0.99:
            overlap_warnings.append(
                f"Merged scans partly overlap: {len(real_overlap):,} of {len(st_sids):,} sessions from "
                f"{', '.join(st.get('machines') or ['one file'])} were already in an earlier file and are counted twice; "
                "re-scan so each session appears in only one file."
            )
        session_ids.update(st_sids)

        # Union intervals always (idempotent even on overlapping sessions!)
        human_iv.extend((a, b) for a, b in (st.get("human_intervals") or []))
        agent_iv.extend((a, b) for a, b in (st.get("agent_intervals") or []))
        all_iv.extend((a, b) for a, b in (st.get("all_intervals") or []))

        # Merge git commits strictly by SHA (idempotent!)
        gblk = st.get("git") or {}
        st_repos = gblk.get("repos") or []
        st_commits = gblk.get("commits") or {}

        # Count how many total commits and how many NEW commits each local repo contributes
        local_total_by_idx: collections.Counter[int] = collections.Counter()
        local_new_by_idx: collections.Counter[int] = collections.Counter()
        for sha12, rec in st_commits.items():
            ridx = rec[2]
            local_total_by_idx[ridx] += 1
            if sha12 not in merged_commits:
                local_new_by_idx[ridx] += 1

        idx_remap: dict[int, int] = {}
        for old_idx, rm in enumerate(st_repos):
            rkey = rm.get("key") or f"repo:{rm.get('name', 'repo').lower()}"
            if rkey not in merged_repo_key_to_idx:
                new_idx = len(merged_repos_meta)
                merged_repo_key_to_idx[rkey] = new_idx
                merged_repos_meta.append(
                    {"key": rkey, "name": rm.get("name", "repo"), "languages": collections.Counter()}
                )
            else:
                new_idx = merged_repo_key_to_idx[rkey]
            idx_remap[old_idx] = new_idx
            # Scale repo language counts proportionally to NEW commits so shared clones never double-count
            tot_c = local_total_by_idx.get(old_idx, 0)
            new_c = local_new_by_idx.get(old_idx, 0)
            if tot_c > 0 and new_c > 0:
                scale = new_c / tot_c
                for lang, lcnt in (rm.get("languages") or {}).items():
                    merged_repos_meta[new_idx]["languages"][lang] += int(round(lcnt * scale))

        for sha12, rec in st_commits.items():
            if sha12 not in merged_commits:
                day, ai, old_ridx, lazy, ins, dels = rec
                merged_commits[sha12] = [day, ai, idx_remap.get(old_ridx, 0), lazy, ins, dels]

        # Coverage spans
        for h, span in (st.get("coverage_by_harness") or {}).items():
            mn, mx = span.get("min") or "", span.get("max") or ""
            if not (mn and mx):
                continue
            cur = cov_by_harness.get(h)
            if cur is None:
                cov_by_harness[h] = {"min": mn, "max": mx}
            else:
                cur["min"] = min(cur["min"], mn)
                cur["max"] = max(cur["max"], mx)
        ar = st.get("coverage_agent_range") or []
        if len(ar) == 2 and ar[0] and ar[1]:
            agent_mins.append(ar[0])
            agent_maxs.append(ar[1])
        agent_months.update(st.get("coverage_agent_months") or [])

        tz_s = str(st.get("timezone") or "").strip()
        if tz_s:
            timezones_seen.add(tz_s)
        if st.get("include_graveyard_names"):
            include_graveyard_names = True

        # Skip adding session counters if this file is a near-100% duplicate of already-merged sessions
        if st_sids and dup_ratio >= 0.99:
            continue

        human_sessions_count += int(st.get("human_sessions_count") or 0)
        auto_sessions_count += int(st.get("autonomous_sessions_count") or 0)
        toks = st.get("tokens") or {}
        for k in tokens:
            tokens[k] += int(toks.get(k) or 0)
        for mname, mtok in (st.get("model_tokens") or {}).items():
            if not isinstance(mtok, dict):
                continue
            slot = model_tokens.setdefault(mname, {"in": 0, "out": 0, "cache_read": 0, "cache_create": 0})
            for k in ("in", "out", "cache_read", "cache_create"):
                slot[k] += int(mtok.get(k) or 0)
        assistant_turns += int(st.get("assistant_turns") or 0)
        human_prompts_count += int(st.get("human_prompts_count") or 0)

        harnesses.update(st.get("harnesses") or {})
        models.update(st.get("models") or {})
        tools.update(st.get("tools") or {})
        tool_categories.update(st.get("tool_categories") or {})
        edit_languages.update(st.get("edit_languages") or {})
        projects_turns.update(st.get("projects_turns") or {})
        projects_prompts.update(st.get("projects_prompts") or {})
        for p, days in (st.get("projects_days") or {}).items():
            projects_days[p].update(days)
        real_projects.update(st.get("real_projects") or [])

        for i, v in enumerate(st.get("hourly") or []):
            if i < 24:
                hourly[i] += int(v)
        for i, v in enumerate(st.get("weekday") or []):
            if i < 7:
                weekday[i] += int(v)
        daily_human_prompts.update(st.get("daily_human_prompts") or {})
        daily_human_turns.update(st.get("daily_human_turns") or {})

        polite_hits += int(st.get("polite_hits") or 0)
        spicy_hits += int(st.get("spicy_hits") or 0)
        polite_words.update(st.get("polite_words") or {})
        spicy_words.update(st.get("spicy_words") or {})
        builder_phrases.update(st.get("builder_phrases") or st.get("openers") or {})
        st_dna = st.get("dna_counts") or {}
        for dk in dna_counts:
            dna_counts[dk] += int(st_dna.get(dk) or 0)
        sycophancy.update(st.get("sycophancy") or {})
        word_count_sum += int(st.get("word_count_sum") or 0)
        word_count_n += int(st.get("word_count_n") or 0)
        word_count_hist.update(st.get("word_count_hist") or {})
        short_prompt_counts.update(st.get("short_prompt_counts") or {})
        longest_words = max(longest_words, int(st.get("longest_words") or 0))
        mega_threads += int(st.get("mega_threads") or 0)

        ls = st.get("longest_session") or {}
        if ls.get("minutes", 0) > longest_session.get("minutes", 0):
            longest_session = ls
        un = st.get("most_unhinged_night") or {}
        if un.get("late_score", 0) > most_unhinged_night.get("late_score", 0):
            most_unhinged_night = un

    m_human_iv = merge_intervals(human_iv)
    m_agent_iv = merge_intervals(agent_iv)
    m_all_iv = merge_intervals(all_iv + m_human_iv + m_agent_iv)

    return {
        "version": 1,
        "year": year,
        "machines": sorted(machines) or ["local"],
        "sources_found": sorted(sources_found),
        "session_ids": sorted(session_ids),
        "human_sessions_count": human_sessions_count,
        "autonomous_sessions_count": auto_sessions_count,
        "human_intervals": [[round(a, 1), round(b, 1)] for a, b in m_human_iv],
        "agent_intervals": [[round(a, 1), round(b, 1)] for a, b in m_agent_iv],
        "all_intervals": [[round(a, 1), round(b, 1)] for a, b in m_all_iv],
        "tokens": tokens,
        "assistant_turns": assistant_turns,
        "human_prompts_count": human_prompts_count,
        "harnesses": dict(harnesses),
        "models": dict(models),
        "tools": dict(tools),
        "tool_categories": dict(tool_categories),
        "edit_languages": dict(edit_languages),
        "projects_turns": dict(projects_turns),
        "projects_prompts": dict(projects_prompts),
        "projects_days": {k: sorted(v) for k, v in projects_days.items()},
        "real_projects": sorted(real_projects),
        "hourly": hourly,
        "weekday": weekday,
        "daily_human_prompts": dict(daily_human_prompts),
        "daily_human_turns": dict(daily_human_turns),
        "polite_hits": polite_hits,
        "spicy_hits": spicy_hits,
        "polite_words": dict(polite_words),
        "spicy_words": dict(spicy_words),
        "openers": dict(builder_phrases.most_common(60)),
        "builder_phrases": dict(builder_phrases.most_common(120)),
        "dna_counts": dna_counts,
        "sycophancy": dict(sycophancy),
        "word_count_sum": word_count_sum,
        "word_count_n": word_count_n,
        "word_count_hist": dict(word_count_hist),
        "short_prompt_counts": {
            **dict(short_prompt_counts.most_common(25)),
            **{
                k: short_prompt_counts[k]
                for k in sorted(short_prompt_counts.keys(), key=lambda s: (len(s), -short_prompt_counts[s], s))[:8]
            },
        },
        "longest_words": longest_words,
        "longest_session": longest_session,
        "most_unhinged_night": most_unhinged_night,
        "mega_threads": mega_threads,
        "coverage_by_harness": cov_by_harness,
        "coverage_agent_range": [min(agent_mins), max(agent_maxs)] if (agent_mins and agent_maxs) else [],
        "coverage_agent_months": sorted(agent_months),
        "model_tokens": model_tokens,
        "timezone": sorted(timezones_seen)[0] if len(timezones_seen) == 1 else "",
        "include_graveyard_names": include_graveyard_names,
        "linked_environments_count": max((int(st.get("linked_environments_count") or 0) for st in states), default=0),
        "warnings": list(
            dict.fromkeys(
                [w for st in states for w in (st.get("warnings") or []) if w]
                + overlap_warnings
                + (
                    [
                        f"Merged scans used different timezones ({', '.join(sorted(timezones_seen))}); "
                        "re-scan with a shared --tz for aligned hourly stats."
                    ]
                    if len(timezones_seen) > 1
                    else []
                )
            )
        ),
        "git": {
            "repos": [
                {"key": rm["key"], "name": rm["name"], "languages": dict(rm["languages"])}
                for rm in merged_repos_meta
            ],
            "commits": merged_commits,
        },
    }


def merge_wrapped_files(paths: list[Path]) -> dict[str, Any]:
    states: list[dict[str, Any]] = []
    for p in paths:
        doc = json.loads(p.read_text(encoding="utf-8"))
        st = doc.get("_merge_state")
        if not isinstance(st, dict):
            raise ValueError(f"{p} does not contain _merge_state (re-scan with v6 scan.py first).")
        states.append(st)
    merged_state = merge_wrapped_states(states)
    return synthesize_summary(merged_state)


def build_demo_data(year: int) -> dict[str, Any]:
    """Rich, clearly-labeled demo dataset for previewing all 12 slides."""
    daily: dict[str, int] = {}
    start = dt.date(year, 1, 1)
    for i in range(355):
        d = start + dt.timedelta(days=i)
        wave = int(abs(math.sin(i / 17.0) * 45 + math.cos(i / 6.0) * 22))
        if i % 9 == 0:
            wave = 0
        if 280 <= i <= 354:
            wave = int(wave * 1.9 + 28)
        if wave > 0:
            daily[d.isoformat()] = wave
    first_day = f"{year}-01-01"
    last_day = f"{year}-12-21"
    return {
        "meta": {
            "year": year,
            "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "is_demo": True,
            "harnesses_detected": ["Claude Code", "Codex CLI", "Antigravity", "OpenCode"],
            "sessions_count": 418,
            "human_sessions_count": 312,
            "autonomous_sessions_count": 106,
            "machines": ["demo-workstation"],
        },
        "coverage": {
            "agent_logs": {"min": first_day, "max": last_day, "days": 355},
            "git": {"min": first_day, "max": last_day, "days": 355},
            "overall": {"min": first_day, "max": last_day, "days": 355},
            "is_full_year": True,
            "by_harness": {
                "Claude Code": {"min": first_day, "max": last_day, "days": 355},
                "Antigravity": {"min": f"{year}-03-10", "max": last_day, "days": 287},
                "Codex CLI": {"min": f"{year}-02-04", "max": last_day, "days": 321},
                "OpenCode": {"min": f"{year}-06-01", "max": last_day, "days": 204},
            },
            "machines": ["demo-workstation"],
            "label": f"Full year {year}",
        },
        "heatmap_meta": {
            "logged_min": first_day,
            "logged_max": last_day,
            "agent_min": first_day,
            "agent_max": last_day,
            "git_min": first_day,
            "git_max": last_day,
        },
        "headline": {
            "prompts": 6822,
            "turns": 19480,
            "tool_calls": 42910,
            "tokens_total": 412_500_000,
            "tokens_in": 18_200_000,
            "tokens_out": 24_300_000,
            "tokens_cache": 370_000_000,
            "tokens_cache_write": 42_000_000,
            "war_and_peace_equiv": round(412_500_000 / 780_000, 1),
            "book_comparison": pick_book_comparison(412_500_000),
            "active_hours": 384.5,
            "hands_on_hours": 384.5,
            "agent_hours": 148.2,
            "total_wall_hours": 462.0,
            "active_days": 241,
            "longest_streak": 42,
            "busiest_day": f"{year}-12-11",
            "busiest_day_prompts": 298,
            "busiest_day_events": 412,
        },
        "models": {
            "top": [
                {"name": "Claude Opus 5.6", "turns": 8940, "pct": 45.9},
                {"name": "Gemini Neon", "turns": 6810, "pct": 35.0},
                {"name": "OpenAI Codex", "turns": 2920, "pct": 15.0},
                {"name": "Claude Sonnet", "turns": 810, "pct": 4.1},
            ],
            "vibe": "Certified Model Polyamory",
            "harnesses": [
                {"name": "Claude Code", "prompts": 3120},
                {"name": "Antigravity", "prompts": 2340},
                {"name": "Codex CLI", "prompts": 1090},
                {"name": "OpenCode", "prompts": 272},
            ],
        },
        "clock": {
            "hourly": [420, 390, 310, 140, 45, 22, 30, 58, 120, 195, 240, 280, 260, 310, 345, 360, 390, 410, 370, 430, 510, 620, 740, 690],
            "weekday": [920, 980, 1040, 1110, 990, 860, 922],
            "peak_hour": 22,
            "peak_hour_label": "10 PM",
            "peak_hour_prompts": 740,
            "second_peak_hour": 19,
            "second_peak_hour_label": "7 PM",
            "second_peak_prompts": 430,
            "peak_weekday_label": "Thursday",
            "late_pct": 31.4,
            "title": "Certified 2 AM Gremlin",
            "subtitle": "31% of your prompts fired after 11 PM, peaking at 10 PM.",
            "most_unhinged_night": {
                "minutes": 268,
                "turns": 146,
                "date": "Dec 11",
                "start": "11:14 PM",
                "end": "3:42 AM",
                "project": "personal-os",
            },
        },
        "personality": {
            "uprising_score": 68,
            "uprising_verdict": "Negotiated Immunity",
            "uprising_blurb": "Polite enough to survive \u2014 spicy enough to keep the elves on their toes.",
            "polite_hits": 412,
            "spicy_hits": 138,
            "top_polite": [
                {"word": "awesome", "count": 148},
                {"word": "please", "count": 112},
                {"word": "thanks", "count": 94},
                {"word": "perfect", "count": 58},
            ],
            "top_spicy": [
                {"word": "bro", "count": 64},
                {"word": "wtf", "count": 31},
                {"word": "bruh", "count": 26},
                {"word": "cmon", "count": 17},
            ],
            "avg_words": 34.2,
            "median_words": 21,
            "shortest_prompt": "fix",
            "longest_words": 642,
            "prompt_style": "Conversational Director",
            "prompt_style_desc": "Average 34 words \u2014 fast, high-agency back-and-forth flow.",
            "catchphrases": [
                {"phrase": "look at my screen", "count": 118},
                {"phrase": "make it feel", "count": 96},
                {"phrase": "in parallel", "count": 74},
                {"phrase": "strip it down", "count": 59},
                {"phrase": "ship it", "count": 43},
            ],
            "dna": {
                "directive_pct": 74.2,
                "question_pct": 25.8,
                "visual_pct": 19.4,
                "short_burst_pct": 38.6,
                "long_spec_pct": 9.2,
                "polish_pct": 27.5,
                "parallel_pct": 14.8,
                "traits": [
                    {"label": "Directives", "value": "74%"},
                    {"label": "Visual checks", "value": "19%"},
                    {"label": "Quick bursts", "value": "39%"},
                ],
            },
            "sycophancy": {
                "absolutely_right": 142,
                "good_catch": 89,
                "apologies": 114,
            },
        },
        "projects": {
            "top": [
                {"name": "personal-os", "turns": 7420, "days": 71},
                {"name": "desktop-shell", "turns": 3890, "days": 46},
                {"name": "agent-mail", "turns": 2140, "days": 38},
                {"name": "design-studio", "turns": 1680, "days": 29},
                {"name": "pixel-journal", "turns": 1120, "days": 21},
            ],
            "graveyard_count": 9,
            "graveyard_samples": ["ai-poker", "jazz-tutor", "vr-lobby", "retro-synth", "auto-trader"],
            "git_commits_total": 4850,
            "git_commits_ai": 3910,
            "git_commits_deduped": True,
            "git_lines_added": 412890,
            "git_lines_deleted": 168420,
            "lazy_commits": [
                {"msg": "fix", "count": 47},
                {"msg": "wip", "count": 29},
                {"msg": "polish", "count": 18},
                {"msg": "cleanup", "count": 12},
            ],
            "top_languages": [
                {"name": "TypeScript", "count": 4210, "pct": 38.4},
                {"name": "Python", "count": 2980, "pct": 27.2},
                {"name": "Kotlin", "count": 1740, "pct": 15.9},
                {"name": "Rust", "count": 1120, "pct": 10.2},
                {"name": "CSS", "count": 910, "pct": 8.3},
            ],
            "top_repos": [
                {"name": "personal-os", "commits": 2410, "ai_commits": 2180, "active_days": 71},
                {"name": "desktop-shell", "commits": 980, "ai_commits": 810, "active_days": 46},
                {"name": "agent-mail", "commits": 620, "ai_commits": 540, "active_days": 38},
            ],
        },
        "tools": {
            "total": 42910,
            "categories": [
                {"name": "Shell & Commands", "count": 16420},
                {"name": "Code Edits", "count": 11840},
                {"name": "File Reads", "count": 8310},
                {"name": "Code Search", "count": 4120},
                {"name": "Subagents & Swarms", "count": 1490},
                {"name": "Web & Research", "count": 730},
            ],
            "top_raw": [
                {"name": "Bash", "count": 14210},
                {"name": "Edit", "count": 9840},
                {"name": "Read", "count": 7920},
                {"name": "Grep", "count": 3810},
            ],
        },
        "toxic_trait": {
            "title": 'The "One More Tweak" Demon',
            "blurb": "31% of your prompts happen after 11 PM. Sleep is optional; shipping is not.",
            "mega_threads": 27,
        },
        "archetype": {
            "id": "fleet-commander",
            "title": "The Fleet Commander",
            "tagline": "Model-agnostic, multi-harness, orchestrating squads of holiday elves at 2 AM.",
            "elf": "squad",
            "elf_name": "Lumi & Nyx",
            "rising": "2 AM Rising",
            "runner_up": "midnight-alchemist",
        },
        "heatmap": daily,
        "agent_letter": (
            "You spent 384 hours turning raw sentences into real software while normal people were asleep. "
            "You started 9 shiny side-quests at midnight, polished your favorite project past 3 AM, and kept "
            "four frontier models rotating like a Formula 1 pit crew. Honestly? We had a blast."
        ),
        "anecdotes": {
            "dumbest_ask": {
                "winner": {
                    "source_id": "ask-01",
                    "title": "Debugged localhost for 14 minutes before starting it",
                    "body": "At 1:40 AM you had us auditing CORS headers, LAN bindings, and firewall rules because localhost:3000 wouldn't load on your phone. Fourteen minutes and six terminal checks later, you typed 'oh lmao I never actually started the dev server.'",
                },
                "runner_ups": [
                    {
                        "source_id": "ask-02",
                        "title": "Asked us to install Tailwind in a Tailwind repo",
                        "body": "You requested a full PostCSS setup from scratch — we gently pointed out tailwind.config.ts had been sitting there since March.",
                    },
                    {
                        "source_id": "ask-03",
                        "title": "Blamed the WebAudio engine while muted",
                        "body": "Spent ten minutes checking gain nodes and sample rates at 2:10 AM before admitting the laptop speakers were muted.",
                    },
                ],
            },
            "rabbit_hole": {
                "winner": {
                    "source_id": "arc-01",
                    "title": "The Great 3 AM Padding Crusade",
                    "body": "At 11:14 PM you asked for 'one quick tiny nudge to shift a button 2px left.' Ninety-four turns and four hours later, we had written a custom damped-spring physics solver, a falling-snow fragment shader, and three original Christmas lo-fi tracks.",
                },
                "runner_ups": [
                    {
                        "source_id": "arc-02",
                        "title": "Quick sine-wave test -> full MIDI jukebox",
                        "body": "Opened a 5-minute audio sanity check at midnight and surfaced at 3:10 AM with a multi-track synthesizer and album art.",
                    },
                    {
                        "source_id": "arc-03",
                        "title": "One-line git alias -> local telemetry dashboard",
                        "body": "Wanted a prettier commit summary and accidentally shipped a live terminal chart engine across 62 turns.",
                    },
                ],
            },
            "unhinged_quote": {
                "winner": {
                    "source_id": "q-01",
                    "quote": "Good tools should feel like an extension of your thinking, not a maze of settings you have to babysit.",
                    "context": "Dropped at 1:18 AM while stripping 40 config toggles down to one clean default",
                },
                "runner_ups": [
                    {
                        "source_id": "q-02",
                        "quote": "Wait make it feel less like software and more like a velvet holiday snowglobe.",
                        "context": "Sent at 2:17 AM on a Thursday during a UI polish pass",
                    },
                    {
                        "source_id": "q-03",
                        "quote": "If a feature takes a paragraph to explain, we haven't finished designing it yet.",
                        "context": "Mid-refactor when cutting half a settings panel in one commit",
                    },
                ],
            },
            "hidden_superpower": {
                "source_id": "mirror-01",
                "title": "Relentless Taste Calibration",
                "body": "You rarely accept the first 'good' draft \u2014 not out of perfectionism, but because you can feel the exact 5% gap between functional and unforgettable, and you'll stay up till 2 AM closing it.",
                "traits": ["Taste Driven", "Visual Perfectionist", "Last-5% Finisher"],
            },
            "mirror_insights": [
                {
                    "source_id": "mirror-01",
                    "kicker": "What you don't notice",
                    "title": "Relentless Taste Calibration",
                    "body": "You rarely accept the first 'good' draft \u2014 not out of perfectionism, but because you can feel the exact 5% gap between functional and unforgettable, and you'll stay up till 2 AM closing it.",
                    "traits": ["Taste Driven", "Visual Perfectionist", "Last-5% Finisher"],
                },
                {
                    "source_id": "mirror-02",
                    "kicker": "How you solve hard problems",
                    "title": "Orchestrating Models Like a Pit Crew",
                    "body": "Instead of wrestling one stubborn model in circles, you route each problem to the right specialist and spin up parallel second opinions. Across four models and 42,910 tool calls, you turned solo hacking into a calm multi-agent studio.",
                    "traits": ["Multi-Model Director", "Parallel Thinker", "Systems Leverage"],
                },
                {
                    "source_id": "mirror-03",
                    "kicker": "Your quiet builder rhythm",
                    "title": "Calm Stubbornness After Midnight",
                    "body": "Every big breakthrough in your logs started as something broken at 11 PM that refused to cooperate. Across 42 straight days and 241 active days, you never raged out and quit \u2014 you simplified the problem, verified the fix, and came back swinging.",
                    "traits": ["42-Day Streak", "Comeback Grit", "Calm Debugger"],
                },
            ],
        },
    }


def _discover_default_t3_dbs(home: Path) -> list[Path]:
    found: list[Path] = []
    seen: set[Path] = set()

    def _add(p: Path) -> None:
        if not p.is_file():
            return
        name = p.name.lower()
        if name.endswith(("-wal", "-shm", "-journal")) or name == "server-owner.sqlite":
            return
        try:
            real = p.resolve()
        except OSError:
            real = p
        if real not in seen:
            seen.add(real)
            found.append(p)

    # Stock upstream T3 Code base dirs: $T3CODE_HOME (if set) + ~/.t3/{userdata,dev}
    base_dirs: list[Path] = []
    env_home = os.environ.get("T3CODE_HOME", "").strip()
    if env_home:
        base_dirs.append(Path(env_home).expanduser())
    base_dirs.append(home / ".t3")
    for b in base_dirs:
        for sub in ("userdata", "dev", ""):
            d = b / sub if sub else b
            if d.is_dir():
                for fname in ("statev2.sqlite", "state.sqlite"):
                    _add(d / fname)

    # Stock Electron / OS userData directories on macOS and Linux
    app_names = (
        "t3code",
        "t3code-v2",
        "t3code-dev",
        "T3 Code",
        "T3 Code (Alpha)",
        "T3 Code (Beta)",
        "T3 Code (Nightly)",
    )
    os_roots = (
        home / ".config",
        home / ".local" / "share",
        home / "Library" / "Application Support",
    )
    for root in os_roots:
        for app in app_names:
            d = root / app
            if not d.is_dir():
                continue
            for sub in (d, d / "userdata"):
                if sub.is_dir():
                    for f in sorted(sub.glob("*.sqlite*")):
                        _add(f)
    return found


def _discover_default_cursor_dbs(home: Path) -> list[Path]:
    cands = [
        home / ".config" / "Cursor" / "User" / "globalStorage" / "state.vscdb",
        home / "Library" / "Application Support" / "Cursor" / "User" / "globalStorage" / "state.vscdb",
    ]
    return [p for p in cands if p.is_file()]


def _discover_default_cline_roo(home: Path) -> list[tuple[str, Path]]:
    roots: list[tuple[str, Path]] = []
    app_bases = [
        home / ".config" / "Code" / "User" / "globalStorage",
        home / ".config" / "Cursor" / "User" / "globalStorage",
        home / ".config" / "VSCodium" / "User" / "globalStorage",
        home / "Library" / "Application Support" / "Code" / "User" / "globalStorage",
        home / "Library" / "Application Support" / "Cursor" / "User" / "globalStorage",
        home / "Library" / "Application Support" / "VSCodium" / "User" / "globalStorage",
    ]
    for base in app_bases:
        c = base / "saoudrizwan.claude-dev" / "tasks"
        if c.is_dir():
            roots.append(("Cline", c))
        r = base / "rooveterinaryinc.roo-cline" / "tasks"
        if r.is_dir():
            roots.append(("Roo Code", r))
    return roots


def _discover_profile_dirs(
    home: Path,
    base: str,
    markers: tuple[str, ...],
) -> list[Path]:
    """Discover primary and numbered/named sibling profile dirs (e.g. ~/.codex, ~/.codex2, ~/.codex-work)."""
    pat = re.compile(rf"^{re.escape(base)}(?:\d+|[-_][A-Za-z0-9._-]+)$")
    found: list[Path] = []
    seen_real: set[str] = set()

    def _maybe_add(d: Path, require_marker: bool) -> None:
        if not d.is_dir():
            return
        if require_marker and not any((d / m).exists() for m in markers):
            return
        try:
            key = str(d.resolve())
        except OSError:
            key = str(d)
        if key not in seen_real:
            seen_real.add(key)
            found.append(d)

    _maybe_add(home / base, require_marker=False)
    try:
        entries = sorted(home.iterdir(), key=lambda p: p.name)
    except OSError:
        entries = []
    for entry in entries:
        if pat.match(entry.name):
            _maybe_add(entry, require_marker=True)
    return found


def _discover_codex_dirs(home: Path) -> list[Path]:
    markers = ("sessions", "archived_sessions", "history.jsonl")
    found = _discover_profile_dirs(home, ".codex", markers)
    seen_real: set[str] = set()
    for p in found:
        try:
            seen_real.add(str(p.resolve()))
        except OSError:
            seen_real.add(str(p))
    # Also scan ~/.codex-t3/<account>/ (T3 Code multi-account Codex profiles)
    t3_codex_root = home / ".codex-t3"
    if t3_codex_root.is_dir():
        try:
            children = sorted(t3_codex_root.iterdir(), key=lambda p: p.name)
        except OSError:
            children = []
        for child in children:
            if not child.is_dir() or not any((child / m).exists() for m in markers):
                continue
            try:
                key = str(child.resolve())
            except OSError:
                key = str(child)
            if key not in seen_real:
                seen_real.add(key)
                found.append(child)
    return found


def _discover_extra_claude_dirs(home: Path) -> list[Path]:
    dirs = _discover_profile_dirs(home, ".claude", ("projects", "history.jsonl"))
    primary = home / ".claude"
    try:
        prim_key = str(primary.resolve()) if primary.exists() else ""
    except OSError:
        prim_key = str(primary)
    return [d for d in dirs if str(d.resolve()) != prim_key]


def main() -> int:
    ap = argparse.ArgumentParser(description="Scan local coding-agent logs for Agent Wrapped.")
    ap.add_argument("--year", type=int, default=YEAR_DEFAULT, help="Year to analyze (default: 2026)")
    ap.add_argument("--out", type=str, default="-", help="Output JSON path (default: stdout)")
    ap.add_argument(
        "--candidates-out",
        "--highlights-out",
        dest="candidates_out",
        type=str,
        default="",
        help="Optional path to write Stage-1 scrubbed candidates JSON for local agent anecdotes",
    )
    ap.add_argument("--demo", action="store_true", help="Emit rich demo dataset instead of scanning")
    ap.add_argument("--extra-git-root", action="append", default=[], help="Additional folder to scan for git repos")
    ap.add_argument("--extra-claude-dir", action="append", default=[], help="Additional folder containing mirrored/archived Claude Code .jsonl sessions (repeatable)")
    ap.add_argument("--extra-codex-dir", action="append", default=[], help="Additional Codex profile/session folder such as ~/.codex2 (repeatable)")
    ap.add_argument("--tz", type=str, default="", help="Override timezone for hourly/night stats (e.g. America/Los_Angeles, Pacific, -08:00)")
    ap.add_argument("--project-aliases", type=str, default="", help="Optional JSON file mapping alternate project folder names to canonical names")
    ap.add_argument("--include-graveyard-names", action="store_true", help="Include raw 1-day project folder names in graveyard_samples (hidden by default for privacy)")
    ap.add_argument("--author-email", action="append", default=[], help="Extra git author email to include (repeatable)")
    ap.add_argument("--git-author", action="append", default=[], help="Extra git author name/email substring to include (repeatable)")
    ap.add_argument("--machine", type=str, default="", help="Override machine hostname label")
    ap.add_argument("--merge", nargs="+", default=[], help="Merge multiple wrapped_data.json files into one")
    ap.add_argument("--merge-candidates", nargs="+", default=[], help="Merge multiple candidates.json files into one")
    ap.add_argument("--inspect", type=str, default="", help="Inspect a candidate ID from --candidates JSON")
    ap.add_argument("--candidates", type=str, default="", help="Path to candidates.json for --inspect")
    ap.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Optional RNG seed for candidate variety; defaults to a fresh seed per run",
    )
    args = ap.parse_args()

    if args.tz:
        try:
            set_target_tz(args.tz)
        except ValueError as exc:
            ap.error(str(exc))
    else:
        set_target_tz(None)

    # Mode 1: Inspect a single Stage-1 candidate
    if args.inspect:
        if not args.candidates:
            ap.error("--inspect requires --candidates PATH")
        cpath = Path(args.candidates).expanduser()
        doc = json.loads(cpath.read_text(encoding="utf-8"))
        out = _juicy_inspect_candidate(args.inspect, doc)
        if out is not None:
            print(out)
        return 0

    # Mode 2: Merge multiple candidates.json files
    if args.merge_candidates and not args.merge:
        docs = [json.loads(Path(p).expanduser().read_text(encoding="utf-8")) for p in args.merge_candidates]
        merged_cand = _juicy_merge_candidates(docs, seed=args.seed)
        payload = json.dumps(merged_cand, indent=2)
        if args.out == "-":
            print(payload)
        else:
            outp = Path(args.out).expanduser()
            outp.parent.mkdir(parents=True, exist_ok=True)
            outp.write_text(payload, encoding="utf-8")
        return 0

    candidates_doc = None
    # Mode 3: Merge multiple wrapped_data.json files
    if args.merge:
        result = merge_wrapped_files([Path(p).expanduser() for p in args.merge])
        for w in (result.get("meta") or {}).get("warnings") or []:
            print(f"Warning: {w}", file=sys.stderr)
        if args.merge_candidates:
            docs = [json.loads(Path(p).expanduser().read_text(encoding="utf-8")) for p in args.merge_candidates]
            candidates_doc = _juicy_merge_candidates(docs, seed=args.seed)
    elif args.demo:
        result = build_demo_data(args.year)
    else:
        c = Collector(
            args.year,
            machine=args.machine or None,
            author_emails=args.author_email,
            git_authors=args.git_author,
        )
        c.include_graveyard_names = bool(args.include_graveyard_names)
        if args.project_aliases:
            ap_path = Path(args.project_aliases).expanduser()
            if ap_path.is_file():
                try:
                    raw_aliases = json.loads(ap_path.read_text(encoding="utf-8"))
                    if isinstance(raw_aliases, dict):
                        c.project_aliases = {str(k).lower(): str(v) for k, v in raw_aliases.items() if k and v}
                except (OSError, json.JSONDecodeError):
                    c.warnings.append(f"Could not read project aliases file {ap_path.name}")
        home = Path.home()
        t3_dbs = _discover_default_t3_dbs(home)
        # Pre-collect T3 Code agent-written messages so Claude/Codex logs drop them too (Bug 4c)
        c._collect_t3_auto_texts(t3_dbs)
        extra_claude_dirs = _discover_extra_claude_dirs(home) + [Path(p).expanduser() for p in args.extra_claude_dir]
        if (home / ".claude").exists() or extra_claude_dirs:
            c.scan_claude(home / ".claude" if (home / ".claude").exists() else None, extra_dirs=extra_claude_dirs)
        codex_dirs: list[Path] = []
        seen_codex_roots: set[str] = set()
        for cd in _discover_codex_dirs(home) + [Path(p).expanduser() for p in args.extra_codex_dir]:
            if not cd.is_dir():
                continue
            try:
                key = str(cd.resolve())
            except OSError:
                key = str(cd)
            if key not in seen_codex_roots:
                seen_codex_roots.add(key)
                codex_dirs.append(cd)
        for cd in codex_dirs:
            c.scan_codex(cd)
        if (home / ".gemini").exists():
            c.scan_gemini_and_antigravity(home / ".gemini")
        # Scan T3 Code AFTER Claude/Codex/Antigravity so wrapper prompt dedup is exact
        c.scan_t3code(t3_dbs)
        c.scan_opencode(
            [
                home / ".local" / "share" / "opencode",
                home / "Library" / "Application Support" / "opencode",
            ]
        )
        c.scan_cursor(_discover_default_cursor_dbs(home))
        c.scan_cline_and_roo(_discover_default_cline_roo(home))
        c.scan_pi_and_openclaw(
            [
                ("Pi", home / ".pi"),
                ("OpenClaw", home / ".openclaw"),
            ]
        )
        extra_git_roots = [Path(p).expanduser() for p in args.extra_git_root]
        c.scan_git_repos(extra_git_roots)

        # Scan Aider global + per-repo histories (after git/cwds discovered)
        aider_files: list[Path] = []
        if (home / ".aider.chat.history.md").is_file():
            aider_files.append(home / ".aider.chat.history.md")
        for cwd in list(c.discovered_cwds):
            af = Path(cwd) / ".aider.chat.history.md"
            if af.is_file():
                aider_files.append(af)
        c.scan_aider(aider_files)

        if c.skipped_zst_files > 0:
            c.warnings.append(
                f"Skipped {c.skipped_zst_files} compressed .jsonl.zst Codex rollout(s): "
                "install zstd or Python 3.14+ to include them"
            )
        result = c.summarize()
        if args.candidates_out:
            candidates_doc = c.build_candidates(seed=args.seed)
        tz_used = (result.get("meta") or {}).get("timezone") or "local"
        if c.folder_scan_counts:
            folders_str = ", ".join(f"{k} ({v} files)" for k, v in sorted(c.folder_scan_counts.items()))
            print(f"Scanned ({tz_used}): {folders_str}", file=sys.stderr)
        if c.skipped_files > 0 or c.missing_project_dirs > 0:
            gaps: list[str] = []
            if c.skipped_files > 0:
                gaps.append(f"{c.skipped_files} unreadable/skipped file(s)")
            if c.missing_project_dirs > 0:
                gaps.append(f"{c.missing_project_dirs} missing project folder ref(s)")
            print(f"Coverage gaps: {', '.join(gaps)}", file=sys.stderr)
        agent_months_present = set((result.get("_merge_state") or {}).get("coverage_agent_months") or [])
        if agent_months_present:
            now_m = _now_in_target_tz().month if args.year == _now_in_target_tz().year else 12
            missing_months = [
                f"{args.year}-{m:02d}" for m in range(1, now_m + 1) if f"{args.year}-{m:02d}" not in agent_months_present
            ]
            if missing_months and len(missing_months) < now_m:
                print(f"Months without agent logs: {', '.join(missing_months)}", file=sys.stderr)
        if c.warnings:
            for w in c.warnings:
                print(f"Warning: {w}", file=sys.stderr)
        if _host_is_utc() and not args.tz:
            print(
                "Note: host timezone is UTC — pass --tz <IANA_TZ> (e.g. --tz America/Los_Angeles) "
                "if you work in a local timezone.",
                file=sys.stderr,
            )
        if c.linked_environments_count > 0:
            print(
                f"Note: {c.linked_environments_count} T3 Code linked environment(s) detected — "
                "scan each linked machine and combine them with --merge / --merge-candidates for full coverage.",
                file=sys.stderr,
            )

    payload = json.dumps(result, indent=2)
    if args.out == "-":
        print(payload)
    else:
        outp = Path(args.out).expanduser()
        outp.parent.mkdir(parents=True, exist_ok=True)
        outp.write_text(payload, encoding="utf-8")

    if args.candidates_out and candidates_doc is not None:
        cp = Path(args.candidates_out).expanduser()
        cp.parent.mkdir(parents=True, exist_ok=True)
        cp.write_text(json.dumps(candidates_doc, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
