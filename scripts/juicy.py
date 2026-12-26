#!/usr/bin/env python3
"""
Agent Wrapped 2026 — Stage-1 "Juicy Bits" Candidate Funnel, Hardened PII Scrubber,
Multi-Machine Candidate Merge, and Offline Candidate Inspector.

100% Python 3 standard library, zero external dependencies, 100% local.
Imported by scripts/scan.py to produce a compact, strictly PII-scrubbed
candidates.json (~12–22 KB) over human-prompted, non-subagent sessions only.
"""
from __future__ import annotations

import collections
import datetime as dt
import math
import os
import posixpath
import random
import re
import time
from typing import Any


def _resolve_seed(seed: int | None) -> int:
    """Return an explicit int seed or generate a fresh per-run seed."""
    if seed is not None:
        return int(seed)
    return (int(time.time() * 1000) ^ os.getpid()) & 0x7FFFFFFF


# ---------------------------------------------------------------------------
# Hardened PII Scrubber & Safety Filters
# ---------------------------------------------------------------------------

_URL_RE = re.compile(r"(?:https?|wss?)://[^\s<>\"'`]+(?<![.,;:!?)])", re.I)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_BEARER_RE = re.compile(r"\b(Bearer)\s+[A-Za-z0-9._~+/=-]{12,}\b", re.I)
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}(?:\.[A-Za-z0-9_-]{4,})?\b")
_API_KEY_RE = re.compile(
    r"\b(?:sk-(?:proj-|ant-|live-|test-)?|pk_(?:live|test)_|ghp_|gho_|ghu_|ghs_|github_pat_|"
    r"xoxb-|xoxp-|xoxa-|xoxr-|AIza|AKIA|ASIA|glpat-|hf_|npm_|pypi-|sq0[a-z]{3}-)"
    r"[A-Za-z0-9_\-]{10,}\b"
)
_UNIX_HOME_RE = re.compile(r"/(?:Users|home)/[^/\s\"'`]+")
_WIN_HOME_RE = re.compile(r"\b[A-Za-z]:\\+Users\\+[^\\\s\"'`]+", re.I)
_IPV4_RE = re.compile(
    r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?::\d{1,5})?\b"
)
_TAILNET_HOST_RE = re.compile(
    r"\b(?:[a-z0-9-]+(?:\.[a-z0-9-]+)*\.ts\.net|"
    r"(?:ip|ec2|node|host)-\d{1,3}(?:-\d{1,3}){3}(?:\.[a-z0-9.-]+)?)"
    r"(?::\d{1,5})?\b",
    re.I,
)
_IPV6_RE = re.compile(
    r"(?<![:\w])(?:"
    r"(?:[0-9a-fA-F]{1,4}:){3,7}[0-9a-fA-F]{1,4}"
    r"|(?:[0-9a-fA-F]{1,4}:){1,6}:(?:[0-9a-fA-F]{1,4}:?){1,6}"
    r"|::(?:[0-9a-fA-F]{1,4}:){0,5}[0-9a-fA-F]{1,4}"
    r")(?![:\w])"
)
_CC_RE = re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_PHONE_RE = re.compile(
    r"(?<!\d)(?:"
    r"(?:\+\d{1,3}[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]\d{3}[-.\s]\d{4}"
    r"|\+\d{1,3}[-.\s]\d{2,4}[-.\s]\d{3,4}[-.\s]\d{3,4}"
    r")(?!\d)"
)
_ADDRESS_RE = re.compile(
    r"\b\d{1,5}\s+[A-Za-z][A-Za-z0-9 .'-]{1,28}\s+"
    r"(?:Ave|Avenue|St|Street|Rd|Road|Blvd|Boulevard|Dr|Drive|Ln|Lane|Ct|Court|"
    r"Way|Pl|Place|Pkwy|Parkway|Cir|Circle|Ter|Terrace|Hwy|Highway)\b\.?",
    re.I,
)
_CURRENCY_RE = re.compile(
    r"(?:"
    r"(?:USD|EUR|GBP|CAD|AUD|JPY)\s*\d[\d,]*(?:\.\d+)?(?:\s*[kKmMbB])?\b"
    r"|[$€£¥]\s*\d[\d,]*(?:\.\d+)?(?:\s*[kKmMbB])?\b"
    r"|\b\d[\d,]*(?:\.\d+)?\s*(?:USD|EUR|GBP|dollars|bucks)\b"
    r")",
    re.I,
)
_HEX_ID_RE = re.compile(r"\b[0-9a-f]{32,}\b", re.I)

SENSITIVE_HIGHLIGHT_RE = re.compile(
    r"(?:"
    # Personal finances
    r"\b(?:mortgage|loan|loans|escrow|down payment|bank account|routing number|credit score|"
    r"tax return|taxes|salary|net worth|income|paycheck|rent|wire transfer|brokerage|"
    r"401k|roth ira|ira|debt|credit card|realtor|appraisal|refinance|closing costs|"
    r"renovation|renovations|w-2|1099|irs)\b"
    r"|\b401\(k\)"
    # Medical / health
    r"|\b(?:diagnosis|prescription|doctor|therapist|psychiatrist|hospital|surgery|"
    r"medication|symptoms|medical|clinic|blood test|insurance claim)\b"
    # Legal
    r"|\b(?:lawyer|attorney|lawsuit|court|divorce|custody|subpoena|settlement|eviction)\b"
    # Personal identity / address / family / relationships
    r"|\b(?:my address|the address|home address|mailing address|social security|ssn|"
    r"passport|driver'?s license|birth certificate|my wife|my husband|my girlfriend|"
    r"my boyfriend|my ex|breakup|broke up|my mom|my dad|my parents|my sister|my brother|"
    r"wife|husband|girlfriend|boyfriend)\b"
    # Credentials / secrets
    r"|\b(?:password|passphrase|seed phrase|private key|secret key|api key|access token|"
    r"otp|2fa|two-factor|recovery code|backup code|mnemonic|keychain)\b"
    # Automation / agent-mail / system-test boilerplate
    r"|incoming agent mail|--- begin agent mail ---|system-reminder|<task-notification>|"
    r"terminal:\s*\w+ pressed|context handoff|continue where you left off\.\s+your last turn was cut short|"
    r"this is a fresh context|reply with only ok|task notification|"
    r"read these attached images|what words and number are in the attached"
    r")",
    re.I,
)

CLI_OPENER_RE = re.compile(
    r"^(?:"
    r"(?:curl|ssh|scp|git|cd|ls|cat|rm|mv|cp|mkdir|chmod|sudo|npm|npx|bun|yarn|pnpm|"
    r"python|python3|node|brew|mise|docker|kubectl|systemctl|rg|grep|awk|sed|jq|"
    r"pytest|cargo|rustc|cmake|gradle|ffmpeg|adb|gh|tmux|ps|kill|lsof|\./)\b"
    r"|watch\s+-"
    r"|find\s+[./~-]"
    r"|make\s+(?:-|clean\b|install\b|build\b|test\b|all\b|check\b|dist\b)"
    r")",
    re.I,
)

_HARD_REDACTION_TOKENS = (
    "[secret]",
    "[address]",
    "[phone]",
    "[redacted]",
    "[email]",
)

_CODE_DUMP_MARKERS = (
    "traceback (most recent call last):",
    "exception in thread",
    "syntaxerror:",
    "typeerror:",
    "referenceerror:",
    "segmentation fault",
)


def scrub_pii(text: str) -> str:
    """Scrub URLs, emails, IPs, tokens, JWTs, paths, SSNs, cards, phones, addresses, amounts, and hex IDs."""
    if not text:
        return ""
    s = str(text)
    s = _URL_RE.sub("[url]", s)
    s = _EMAIL_RE.sub("[email]", s)
    s = _BEARER_RE.sub(r"\1 [secret]", s)
    s = _JWT_RE.sub("[secret]", s)
    s = _API_KEY_RE.sub("[secret]", s)
    s = _WIN_HOME_RE.sub("~", s)
    s = _UNIX_HOME_RE.sub("~", s)
    s = _TAILNET_HOST_RE.sub("[ip]", s)
    s = _IPV4_RE.sub("[ip]", s)
    s = _IPV6_RE.sub(lambda m: "[ip]" if any(c.isdigit() for c in m.group(0)) else m.group(0), s)
    s = _CC_RE.sub("[redacted]", s)
    s = _SSN_RE.sub("[redacted]", s)
    s = _PHONE_RE.sub("[phone]", s)
    s = _ADDRESS_RE.sub("[address]", s)
    s = _CURRENCY_RE.sub("[amount]", s)
    s = _HEX_ID_RE.sub("[id]", s)
    return re.sub(r"\s+", " ", s).strip()


def is_safe_human_prompt(text: str) -> bool:
    """Return True if text looks like a real, X-safe human prompt free of sensitive PII or automation boilerplate."""
    if not text:
        return False
    raw = str(text).strip()
    if len(raw) < 6:
        return False
    low_raw = raw.lower()
    if low_raw.startswith(("/", "<", "[", "{", "```", "# ", "http://", "https://")):
        return False
    if any(m in low_raw for m in _CODE_DUMP_MARKERS):
        return False
    if SENSITIVE_HIGHLIGHT_RE.search(raw):
        return False
    scrubbed = scrub_pii(raw)
    if len(scrubbed) < 6:
        return False
    low = scrubbed.lower()
    if SENSITIVE_HIGHLIGHT_RE.search(scrubbed):
        return False
    if any(tok in scrubbed for tok in _HARD_REDACTION_TOKENS):
        return False
    if "[amount]" in scrubbed:
        return False
    if not re.search(r"[a-z]{3,}", low):
        return False
    return True


# ---------------------------------------------------------------------------
# Internal Helpers: Timestamps, Tokenization, Similarity, Truncation
# ---------------------------------------------------------------------------

STOPWORDS = {
    "about", "after", "again", "against", "almost", "also", "always", "another",
    "around", "because", "been", "before", "being", "between", "both", "build",
    "check", "code", "could", "does", "doing", "done", "dont", "down", "each",
    "else", "even", "file", "files", "first", "from", "good", "have", "here",
    "into", "just", "keep", "know", "like", "line", "lines", "little", "look",
    "make", "maybe", "more", "most", "much", "need", "next", "nice", "only",
    "other", "over", "please", "really", "right", "same", "should", "show",
    "some", "something", "still", "sure", "take", "test", "than", "thank",
    "thanks", "that", "their", "them", "then", "there", "these", "they",
    "thing", "things", "think", "this", "those", "time", "update", "using",
    "very", "want", "well", "were", "what", "when", "where", "which", "while",
    "will", "with", "work", "working", "would", "yeah", "your",
}

TECH_ACRONYMS = {
    "API", "SQL", "CSS", "HTML", "JSON", "HTTP", "HTTPS", "URL", "URI", "CLI",
    "SSH", "GPU", "CPU", "RAM", "DOM", "PNG", "SVG", "PDF", "USB", "MCP", "LLM",
    "UTF", "EOF", "TTY", "PID", "ENV", "TMP", "VAR", "SRC", "WIP", "TBD", "ETA",
    "FYI", "SDK", "IDE", "JWT", "TLS", "SSL", "DNS", "TCP", "UDP", "RGB", "HEX",
    "YAML", "TOML", "XML", "CSV", "TSV", "REST", "GRPC", "CRUD", "CORS", "CDN",
    "OOM", "AST", "JSX", "TSX", "WASM", "NPM", "PNPM", "YARN", "GIT", "VIM",
    "BASH", "ZSH", "AWK", "SED", "SSH", "SCP", "SFTP", "NFS", "SMB", "VPN",
    "LAN", "WAN", "MAC", "IOS", "APK", "JAR", "WAR", "EAR", "DLL", "EXE", "DMG",
    "ISO", "IMG", "MP3", "MP4", "WAV", "OGG", "GIF", "JPG", "JPEG", "WEBP",
    "LUFS", "FPS", "DPI", "HDR", "SDR", "OLED", "LCD", "HDMI", "NVME", "SSD",
    "HDD", "PCI", "PCIE", "ARM", "X86", "OSS", "MIT", "GPL", "BSD", "SLA",
    "PII", "MFA", "SSO", "RBAC", "ACL", "UUID", "ULID", "SHA", "MD5", "AES",
    "RSA", "HMAC", "ECDSA", "X509", "ASCII", "REGEX", "EOF", "STDOUT", "STDERR",
}

_WORD_RE = re.compile(r"[a-zA-Z]{3,}")


def _as_dt(val: Any) -> dt.datetime | None:
    if isinstance(val, dt.datetime):
        return val
    if isinstance(val, (int, float)):
        if val > 1e12:
            val = val / 1000.0
        try:
            return dt.datetime.fromtimestamp(val).astimezone()
        except (OSError, OverflowError, ValueError):
            return None
    if isinstance(val, str):
        s = val.strip()
        if not s:
            return None
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        try:
            d = dt.datetime.fromisoformat(s)
            if d.tzinfo is None:
                d = d.replace(tzinfo=dt.timezone.utc)
            return d.astimezone()
        except ValueError:
            # Handle "YYYY-MM-DD HH:MM"
            for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
                try:
                    return dt.datetime.strptime(s, fmt)
                except ValueError:
                    continue
    return None


def _fmt_12h(ts: dt.datetime) -> str:
    h = ts.hour % 12 or 12
    ampm = "AM" if ts.hour < 12 else "PM"
    return f"{h}:{ts.minute:02d} {ampm}"


def _fmt_date_label(ts: dt.datetime | None) -> str:
    if not ts:
        return ""
    return f"{ts.strftime('%b')} {ts.day} {_fmt_12h(ts)}"


def _fmt_ts(ts: dt.datetime | None) -> str:
    if not ts:
        return ""
    return ts.strftime("%Y-%m-%d %H:%M")


def _fmt_hhmm(ts: dt.datetime | None) -> str:
    if not ts:
        return "--:--"
    return ts.strftime("%H:%M")


def _clip(text: str, limit: int) -> str:
    s = re.sub(r"\s+", " ", text or "").strip()
    if len(s) <= limit:
        return s
    cut = s[: max(1, limit - 1)].rsplit(" ", 1)[0]
    if len(cut) < limit * 0.6:
        cut = s[: max(1, limit - 1)]
    return cut.rstrip(" ,;:-") + "…"


def _content_words(text: str) -> set[str]:
    return {
        w.lower()
        for w in _WORD_RE.findall(text or "")
        if len(w) >= 4 and w.lower() not in STOPWORDS
    }


def _token_set(text: str) -> set[str]:
    return {w.lower() for w in re.findall(r"[a-zA-Z0-9']+", text or "") if len(w) >= 2}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def _norm_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _is_late_hour(ts: dt.datetime | None) -> bool:
    return bool(ts and (ts.hour >= 23 or ts.hour < 5))


def _is_code_or_path_heavy(text: str) -> bool:
    if not text:
        return True
    if CLI_OPENER_RE.match(text):
        return True
    # Reject multiple path segments like /a/b/c or ~/a/b/c
    if len(re.findall(r"(?:~|/)[A-Za-z0-9._-]+/[A-Za-z0-9._/-]+", text)) >= 2:
        return True
    # Reject explicit code constructs
    code_hits = len(re.findall(r"(?:=>|::|!=|==|&&|\|\||\bdef\s+\w+|\bconst\s+\w+|\bfunction\s+\w+|\bimport\s+\w+|\bSELECT\s+)", text))
    if code_hits >= 2:
        return True
    symbols = sum(1 for ch in text if ch in "{}[]();=<>|\\/$`~")
    if len(text) > 0 and (symbols / len(text)) > 0.10:
        return True
    return False


# ---------------------------------------------------------------------------
# 1. Wildest Rabbit Holes ("arcs")
# ---------------------------------------------------------------------------

CASUAL_OPENING_RE = re.compile(
    r"\b(?:quick|tiny|just|one small|real quick|nudge|tweak|minor|simple|little|"
    r"real fast|small|quickly|one thing|quick question)\b",
    re.I,
)

SITTING_GAP_SECS = 45 * 60
SITTING_MAX_SECS = 600 * 60


def _split_sittings(events: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Split chronological session events into contiguous sittings (gap > 45m or duration > 600m)."""
    if not events:
        return []
    indexed = []
    for idx, ev in enumerate(events):
        ts = _as_dt(ev.get("ts"))
        indexed.append((idx, ts, ev))
    # Sort only if timestamps exist and are out of order, preserving tie order.
    if any(ts is not None for _, ts, _ in indexed):
        last_seen = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
        sortable = []
        for idx, ts, ev in indexed:
            eff = ts if ts is not None else last_seen
            if ts is not None:
                last_seen = ts
            sortable.append((eff, idx, ts, ev))
        sortable.sort(key=lambda item: (item[0], item[1]))
        ordered = [(ts, ev) for _, _, ts, ev in sortable]
    else:
        ordered = [(ts, ev) for _, ts, ev in indexed]

    sittings: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []
    sit_start: dt.datetime | None = None
    prev_ts: dt.datetime | None = None

    for ts, ev in ordered:
        if cur and ts is not None and prev_ts is not None:
            gap = (ts - prev_ts).total_seconds()
            span = (ts - sit_start).total_seconds() if sit_start is not None else 0.0
            if gap > SITTING_GAP_SECS or span > SITTING_MAX_SECS:
                sittings.append(cur)
                cur = []
                sit_start = None
        if sit_start is None and ts is not None:
            sit_start = ts
        if ts is not None:
            prev_ts = ts
        cur.append(ev)

    if cur:
        sittings.append(cur)
    return sittings


def _build_arc_timeline(
    sitting: list[dict[str, Any]],
    pivot_indices: set[int],
    first_user_idx: int,
    last_user_idx: int,
) -> list[dict[str, Any]]:
    """Build a compact, scrubbed <=12-beat timeline for offline --inspect."""
    key_indices: set[int] = {first_user_idx, last_user_idx}
    key_indices.update(pivot_indices)

    # Add biggest assistant tool-burst events
    asst_bursts: list[tuple[int, int]] = []
    for i, ev in enumerate(sitting):
        if ev.get("role") == "assistant":
            tcnt = len(ev.get("tools") or [])
            if tcnt > 0 or (ev.get("text") and i == first_user_idx + 1):
                asst_bursts.append((tcnt, i))
    asst_bursts.sort(key=lambda x: (-x[0], x[1]))
    for _, idx in asst_bursts[:4]:
        key_indices.add(idx)

    # Backfill evenly from remaining safe user events if under 10 beats
    if len(key_indices) < 10:
        user_idxs = [
            i for i, ev in enumerate(sitting)
            if ev.get("role") == "user" and is_safe_human_prompt(ev.get("text", ""))
            and i not in key_indices
        ]
        if user_idxs:
            need = min(len(user_idxs), 10 - len(key_indices))
            step = len(user_idxs) / need
            for k in range(need):
                key_indices.add(user_idxs[int(k * step)])

    # Add final assistant turn if room
    if len(key_indices) < 12 and sitting[-1].get("role") == "assistant":
        key_indices.add(len(sitting) - 1)

    ordered = sorted(key_indices)[:12]
    beats: list[dict[str, Any]] = []
    for i in ordered:
        ev = sitting[i]
        role = ev.get("role", "user")
        ts = _as_dt(ev.get("ts"))
        raw_txt = ev.get("text") or ""
        tcnt = len(ev.get("tools") or [])
        if role == "user":
            if not is_safe_human_prompt(raw_txt):
                txt = "[redacted prompt]"
            else:
                txt = _clip(scrub_pii(raw_txt), 120)
        else:
            scrubbed = scrub_pii(raw_txt)
            if SENSITIVE_HIGHLIGHT_RE.search(raw_txt) or any(tok in scrubbed for tok in _HARD_REDACTION_TOKENS):
                txt = f"[{tcnt} tool calls]" if tcnt else "[redacted reply]"
            else:
                txt = _clip(scrubbed, 120) if scrubbed else (f"[{tcnt} tool calls]" if tcnt else "")
        if not txt and not tcnt:
            continue
        beats.append({
            "ts": _fmt_hhmm(ts),
            "role": role,
            "text": txt,
            "tools_count": tcnt,
        })
    return beats[:12]


def _extract_arcs(
    human_sessions: dict[str, dict[str, Any]],
    default_machine: str,
    rng: random.Random | None = None,
) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    raw_arcs: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []

    for sk, sess in human_sessions.items():
        events = sess.get("events") or []
        if not events:
            continue
        sittings = _split_sittings(events)
        sole_sitting = len(sittings) == 1
        sess_machine = sess.get("machine") or default_machine
        sess_project = sess.get("project") or ""
        sess_harness = sess.get("harness") or ""

        for sitting in sittings:
            user_indices = [
                i for i, ev in enumerate(sitting)
                if ev.get("role") == "user" and (ev.get("text") or "").strip()
            ]
            human_prompts = len(user_indices)
            if human_prompts < 4:
                continue

            safe_users: list[tuple[int, str, dt.datetime | None]] = []
            for i in user_indices:
                raw_t = sitting[i].get("text") or ""
                if is_safe_human_prompt(raw_t):
                    safe_users.append((i, scrub_pii(raw_t), _as_dt(sitting[i].get("ts"))))
            if len(safe_users) < 2:
                continue

            first_idx, opening_full, _ = safe_users[0]
            last_idx, finale_full, _ = safe_users[-1]
            opening = _clip(opening_full, 180)
            finale = _clip(finale_full, 180)

            ts_list = [t for t in (_as_dt(ev.get("ts")) for ev in sitting) if t is not None]
            if ts_list:
                start_dt = min(ts_list)
                end_dt = max(ts_list)
                minutes = min(600, max(1, int(round((end_dt - start_dt).total_seconds() / 60.0))))
                date_str = start_dt.strftime("%Y-%m-%d")
                start_str = _fmt_hhmm(start_dt)
                end_str = _fmt_hhmm(end_dt)
            else:
                start_dt = end_dt = None
                minutes = 0
                date_str = ""
                start_str = ""
                end_str = ""

            total_turns = max(len(sitting), human_prompts)
            tool_calls = sum(len(ev.get("tools") or []) for ev in sitting)
            if tool_calls == 0 and sole_sitting:
                tool_calls = int(sess.get("tool_calls") or 0)

            # Collect files touched in sitting
            sitting_files: list[str] = []
            for ev in sitting:
                for fp in (ev.get("files") or []):
                    if fp:
                        sitting_files.append(str(fp).strip("`\"' "))
            if not sitting_files and sole_sitting:
                for fp in (sess.get("files") or []):
                    if fp:
                        sitting_files.append(str(fp).strip("`\"' "))

            exts: set[str] = set()
            dirs: set[str] = set()
            basenames: list[str] = []
            seen_bn: set[str] = set()
            for fp in sitting_files:
                norm_fp = fp.replace("\\", "/")
                bn = posixpath.basename(norm_fp)
                dn = posixpath.dirname(norm_fp)
                _, ext = posixpath.splitext(bn)
                if ext and len(ext) <= 10:
                    exts.add(ext.lower())
                if dn and dn not in (".", "/"):
                    dirs.add(dn)
                if bn and bn not in seen_bn and not SENSITIVE_HIGHLIGHT_RE.search(bn):
                    seen_bn.add(bn)
                    basenames.append(scrub_pii(bn))

            # Casual opening bonus
            open_words = len(opening_full.split())
            has_casual_cue = bool(CASUAL_OPENING_RE.search(opening_full))
            if open_words <= 18 and has_casual_cue:
                casual_bonus = 2.0
            elif has_casual_cue or open_words <= 12:
                casual_bonus = 1.6
            elif open_words <= 18:
                casual_bonus = 1.3
            else:
                casual_bonus = 1.0

            # Topic drift: 1.0 - Jaccard(first 2 user prompts, last 2 user prompts)
            open_cw = _content_words(" ".join(t for _, t, _ in safe_users[:2]))
            close_cw = _content_words(" ".join(t for _, t, _ in safe_users[-2:]))
            if open_cw and close_cw:
                drift = 1.0 - _jaccard(open_cw, close_cw)
            else:
                drift = 0.5

            sprawl = 1.0 + 0.15 * len(exts) + 0.08 * min(len(dirs), 15)

            # Late-night multiplier: crosses past 11 PM or runs between 11 PM and 4 AM
            is_late = False
            if start_dt and end_dt:
                if _is_late_hour(start_dt) or _is_late_hour(end_dt) or start_dt.date() != end_dt.date():
                    is_late = True
            late_bonus = 1.45 if is_late else 1.0

            score = round(
                casual_bonus
                * math.log1p(human_prompts * max(total_turns, human_prompts))
                * (0.5 + drift)
                * sprawl
                * late_bonus,
                2,
            )

            # Pick 2-3 turning-point interior user prompts
            interior = safe_users[1:-1]
            pivot_scored: list[tuple[float, int, str]] = []
            seen_cw = set(open_cw)
            for idx_ev, txt, _ in interior:
                cw = _content_words(txt)
                novelty = len(cw - seen_cw) / max(len(cw), 1) if cw else 0.0
                seen_cw.update(cw)
                wlen = len(txt.split())
                p_score = novelty * 2.0 + (0.6 if 5 <= wlen <= 28 else 0.2) + (0.5 if ("?" in txt or "!" in txt) else 0.0)
                pivot_scored.append((p_score, idx_ev, txt))
            pivot_scored.sort(key=lambda x: (-x[0], x[1]))
            chosen_pivots = sorted(pivot_scored[:3], key=lambda x: x[1])
            pivots = [_clip(t, 140) for _, _, t in chosen_pivots]
            pivot_indices = {idx_ev for _, idx_ev, _ in chosen_pivots}

            timeline = _build_arc_timeline(sitting, pivot_indices, first_idx, last_idx)

            arc_obj = {
                "id": "",
                "machine": sess_machine,
                "date": date_str,
                "start": start_str,
                "end": end_str,
                "minutes": minutes,
                "project": sess_project,
                "harness": sess_harness,
                "human_prompts": human_prompts,
                "total_turns": total_turns,
                "tool_calls": tool_calls,
                "files": basenames[:8],
                "drift": round(drift, 2),
                "score": score,
                "opening": opening,
                "pivots": pivots,
                "finale": finale,
            }
            raw_arcs.append((arc_obj, timeline))

    return _select_top_arcs(raw_arcs, cap=14, rng=rng)


def _select_top_arcs(
    pairs: list[tuple[dict[str, Any], list[dict[str, Any]]]],
    cap: int = 14,
    rng: random.Random | None = None,
) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    pairs.sort(
        key=lambda pair: (
            -float(pair[0].get("score", 0.0)),
            pair[0].get("date", ""),
            pair[0].get("start", ""),
            pair[0].get("project", ""),
        )
    )
    deduped: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    seen_keys: set[tuple[str, str, str]] = set()
    for arc, tl in pairs:
        k = (arc.get("date", ""), arc.get("project", ""), _norm_key(arc.get("opening", "")[:60]))
        if k in seen_keys:
            continue
        seen_keys.add(k)
        deduped.append((arc, tl))

    # Top 4 deterministic locks (with max-2 per (project, date) diversity)
    lock_count = min(4, cap)
    locks: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    rest: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    per_pd: collections.Counter[tuple[str, str]] = collections.Counter()
    seen_projects: set[str] = set()
    seen_dates: set[str] = set()

    for pair in deduped:
        arc = pair[0]
        pd = (arc.get("project", ""), arc.get("date", ""))
        if len(locks) < lock_count and per_pd[pd] < 2:
            per_pd[pd] += 1
            if arc.get("project"):
                seen_projects.add(arc["project"])
            if arc.get("date"):
                seen_dates.add(arc["date"])
            locks.append(pair)
        else:
            rest.append(pair)

    # Ranks 5+: gentle seeded tie-break jitter (+-12%) + stratify across distinct projects/dates
    scored_rest: list[tuple[float, tuple[dict[str, Any], list[dict[str, Any]]]]] = []
    for pair in rest:
        arc = pair[0]
        base = float(arc.get("score", 0.0))
        jitter = rng.uniform(0.88, 1.12) if rng is not None else 1.0
        div = 1.0
        if arc.get("project") and arc["project"] not in seen_projects:
            div *= 1.06
        if arc.get("date") and arc["date"] not in seen_dates:
            div *= 1.04
        scored_rest.append((base * jitter * div, pair))
    scored_rest.sort(key=lambda x: (-x[0], x[1][0].get("date", "")))

    picked_rest: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    overflow: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    need = max(0, cap - len(locks))
    for _, pair in scored_rest:
        arc = pair[0]
        pd = (arc.get("project", ""), arc.get("date", ""))
        if len(picked_rest) < need and per_pd[pd] < 2:
            per_pd[pd] += 1
            picked_rest.append(pair)
        else:
            overflow.append(pair)
    if len(picked_rest) < need:
        picked_rest.extend(overflow[: need - len(picked_rest)])

    final_pairs = locks + picked_rest[:need]
    arcs: list[dict[str, Any]] = []
    timelines: dict[str, list[dict[str, Any]]] = {}
    for i, (arc, tl) in enumerate(final_pairs[:cap], 1):
        arc_id = f"arc-{i:02d}"
        item = dict(arc)
        item["id"] = arc_id
        arcs.append(item)
        timelines[arc_id] = tl
    return arcs, timelines


# ---------------------------------------------------------------------------
# 2. Real Quote of the Year ("quotes") — Hard-Hitting Wisdom + Wit
# ---------------------------------------------------------------------------

WISDOM_CUES_RE = re.compile(
    r"(?:"
    r"\b(?:never|always|don'?t|realize|realized|realizes|ironically|everyone|"
    r"human|humans|taste|craft|simple|simplicity|honest|honestly|magic|soul|truth|"
    r"build|building|ship|shipping|design|architecture|tradeoff|tradeoffs|"
    r"principle|principles|general|philosophy|future|memory|thinking|perspective|"
    r"proud|over-?engineering|complexity|trust|experience)\b"
    r"|\b(?:the whole point|what matters|actually matters|the real|at the end of the day|"
    r"should feel|feels like|feel like|instead of|rather than|not about|isn'?t about|"
    r"the difference between|people don'?t|users don'?t|nobody likes|nobody wants|"
    r"first principles|root cause|good software|great software|the trick is|the secret)\b"
    r")",
    re.I,
)

CONTRAST_APHORISM_RE = re.compile(
    r"(?:"
    r"\b(?:instead of|rather than|not about|isn'?t about|"
    r"less like\b.{2,35}\bmore like|the difference between\b.{2,45}\band\b)"
    r"|\bnot\s+[a-z][a-z0-9'\- ]{1,30},\s+(?:but\s+|it'?s\s+|just\s+)?"
    r"|\b[a-z]{3,}\s+because\s+[a-z]{3,}"
    r")",
    re.I,
)

DEEP_QUESTION_RE = re.compile(
    r"\b(?:do you think|why do we|what if|how come|isn'?t it|wouldn'?t it|"
    r"have you noticed|ever notice|why is it that)\b",
    re.I,
)

NITPICK_PENALTY_RE = re.compile(
    r"(?:"
    r"\b\d+\s*px\b"
    r"|\b(?:px|padding|margin|border|icon|icons|button|buttons|"
    r"pixel|pixels|font\s+size|color|colors|hex|store|buy|buying|price|"
    r"sale|install|download|login|ping|screenshot|screenshots|resize|nudge|navbar|"
    r"sidebar|tooltip|checkbox|dropdown|modal|z-index|opacity|width|height|"
    r"reboot|restart|commit|merge|branch|ticket)\b"
    r"|\b(?:plugging in|pull up|send it to|check my|let'?s do it|can you fix|"
    r"make sure|file a bug)\b"
    r")",
    re.I,
)

MUNDANE_OPENER_RE = re.compile(
    r"^(?:(?:ok|okay|hey|yo|so|um|uh|now|please|just)[,\s]+)*"
    r"(?:can you|could you|please|go ahead and|let'?s|help me|make sure|"
    r"fix|update|change|move|add|remove|delete|check|run|open|close|"
    r"pull up|send|ping|install|download|restart|reboot|buy|file a bug)\b",
    re.I,
)

WIT_CUES_RE = re.compile(
    r"\b(?:like a|feels like|more like|vibe|vibes|cursed|unhinged|hear me out|plot twist|"
    r"honestly|bro|bruh|lmao|lmfao|literally|actually|wait|imagine|energy|soul|chaos|"
    r"gremlin|magic|velvet|crispy|cooked|insane|peak|goblin|fever dream|banger|slaps|"
    r"unironically|lowkey|highkey|ngl|tbh|wild|chef'?s kiss)\b",
    re.I,
)
SIMILE_RE = re.compile(r"\b(?:like a|feels like|feel like|more like|as if|fever dream)\b", re.I)
CAPS_EMPHASIS_RE = re.compile(r"\b([A-Z]{3,12})\b")


def _extract_quotes(
    prompts: list[dict[str, Any]],
    human_sessions: dict[str, dict[str, Any]],
    default_machine: str,
    rng: random.Random | None = None,
) -> list[dict[str, Any]]:
    # Build previous-prompt lookup per session_key
    prev_by_key: dict[tuple[str, str], str] = {}
    last_in_sess: dict[str, str] = {}
    for p in prompts:
        sk = p.get("session_key") or ""
        raw_t = p.get("text") or ""
        scrubbed = scrub_pii(raw_t)
        if sk and scrubbed:
            if sk in last_in_sess:
                prev_by_key[(sk, scrubbed)] = last_in_sess[sk]
            if is_safe_human_prompt(raw_t):
                last_in_sess[sk] = _clip(scrubbed, 80)

    # Also build corpus DF for Self-IDF across all human prompts
    corpus_texts: list[str] = []
    for p in prompts:
        t = p.get("text") or ""
        if t:
            corpus_texts.append(t)
    if not corpus_texts:
        for s in human_sessions.values():
            for ev in (s.get("events") or []):
                if ev.get("role") == "user" and ev.get("text"):
                    corpus_texts.append(ev["text"])

    df: collections.Counter[str] = collections.Counter()
    for t in corpus_texts:
        for w in _content_words(t):
            df[w] += 1
    n_docs = max(len(corpus_texts), 1)

    # Fallback: if prompts list was empty, derive prompt items from human_sessions
    source_prompts = prompts
    if not source_prompts and human_sessions:
        derived: list[dict[str, Any]] = []
        for sk, s in human_sessions.items():
            prev_safe = ""
            for ev in (s.get("events") or []):
                if ev.get("role") != "user":
                    continue
                t = ev.get("text") or ""
                if not t.strip():
                    continue
                sc = scrub_pii(t)
                if prev_safe:
                    prev_by_key[(sk, sc)] = prev_safe
                if is_safe_human_prompt(t):
                    prev_safe = _clip(sc, 80)
                derived.append({
                    "text": t,
                    "words": len(t.split()),
                    "ts": ev.get("ts"),
                    "harness": s.get("harness", ""),
                    "project": s.get("project", ""),
                    "session_key": sk,
                    "machine": s.get("machine") or default_machine,
                })
        source_prompts = derived

    candidates: list[dict[str, Any]] = []
    seen_exact: set[str] = set()

    for p in source_prompts:
        raw_t = p.get("text") or ""
        if not is_safe_human_prompt(raw_t):
            continue
        txt = scrub_pii(raw_t)
        if "[id]" in txt or txt.count("[") >= 2:
            continue
        words = txt.split()
        wcount = len(words)
        if not (6 <= wcount <= 36) or not (40 <= len(txt) <= 210):
            continue
        if _is_code_or_path_heavy(txt):
            continue

        norm = _norm_key(txt)
        if norm in seen_exact:
            continue
        seen_exact.add(norm)

        # Moderate capped Self-IDF rarity (prevents obscure proper nouns from hijacking #1)
        cwords = sorted(
            _content_words(txt),
            key=lambda w: math.log((n_docs + 1.0) / (df.get(w, 0) + 1.0)),
            reverse=True,
        )
        top_idfs = [math.log((n_docs + 1.0) / (df.get(w, 0) + 1.0)) for w in cwords[:3]]
        idf_raw = (sum(top_idfs) / len(top_idfs)) if top_idfs else 0.0
        idf_contrib = min(2.4, idf_raw * 0.45)

        # Wisdom / engineering philosophy / product-taste conviction signals
        wisdom_hits = {m.group(0).lower() for m in WISDOM_CUES_RE.finditer(txt)}
        wisdom_score = min(6.5, len(wisdom_hits) * 1.4)
        contrast_hits = len(CONTRAST_APHORISM_RE.findall(txt))
        if contrast_hits:
            wisdom_score += min(2.4, contrast_hits * 1.3)
        if "?" in txt and DEEP_QUESTION_RE.search(txt):
            wisdom_score += 1.3
        if SIMILE_RE.search(txt):
            wisdom_score += 0.6
        is_mundane_opener = bool(MUNDANE_OPENER_RE.match(txt))
        if wcount >= 8 and not is_mundane_opener and (txt.endswith((".", "!")) or "—" in txt or "--" in txt):
            wisdom_score += 0.6

        # Wit / vividness / metaphor cues
        wit_hits = {m.group(0).lower() for m in WIT_CUES_RE.finditer(txt)}
        wit_score = min(3.4, len(wit_hits) * 0.9)
        if SIMILE_RE.search(txt):
            wit_score += 0.8

        # Expressive punctuation & emphasis
        punct_bonus = 0.0
        if "?!" in txt or "!?" in txt:
            punct_bonus += 0.8
        elif "!" in txt:
            punct_bonus += 0.3
        if "—" in txt or "--" in txt:
            punct_bonus += 0.8
        if re.search(r'"[^"]{3,50}"', txt):
            punct_bonus += 0.6
        caps_words = [m.group(1) for m in CAPS_EMPHASIS_RE.finditer(txt) if m.group(1) not in TECH_ACRONYMS]
        if caps_words:
            punct_bonus += 0.4

        # Penalize mundane micro-edits, shopping/errands, & pedantic pixel/sprite nitpicks
        nitpick_hits = {m.group(0).lower() for m in NITPICK_PENALTY_RE.finditer(txt)}
        nitpick_penalty = min(8.0, len(nitpick_hits) * 1.6)
        if is_mundane_opener:
            nitpick_penalty += 0.6 if wisdom_score >= 3.2 else 2.0

        sweet_spot = 0.7 if 10 <= wcount <= 30 else (0.3 if 7 <= wcount <= 34 else 0.0)

        kind = (
            "wisdom"
            if (wisdom_score >= 2.2 and nitpick_penalty < 2.0 and wisdom_score >= wit_score * 0.75)
            else "wit"
        )
        wisdom_lift = 1.0 if kind == "wisdom" else 0.0
        total = idf_contrib + wisdom_score + (wit_score * 0.85) + punct_bonus + sweet_spot + wisdom_lift - nitpick_penalty
        score = round(max(0.0, total), 2)

        ts = _as_dt(p.get("ts"))
        sk = p.get("session_key") or ""
        before = prev_by_key.get((sk, txt), "")
        candidates.append({
            "id": "",
            "kind": kind,
            "ts": _fmt_ts(ts),
            "date_label": _fmt_date_label(ts),
            "month": ts.strftime("%Y-%m") if ts else "",
            "machine": p.get("machine") or default_machine,
            "project": p.get("project") or "",
            "score": score,
            "text": txt,
            "before": before,
        })

    return _stratify_and_dedup_quotes(candidates, cap=36, rng=rng)


def _stratify_and_dedup_quotes(
    quotes: list[dict[str, Any]],
    cap: int = 36,
    rng: random.Random | None = None,
) -> list[dict[str, Any]]:
    """Month-stratified + project-diverse selection, top-5 wisdom locks, +-12% seeded jitter on rest, Jaccard >= 0.65 dedup."""
    normalized: list[dict[str, Any]] = []
    for q in quotes:
        item = dict(q)
        if item.get("kind") not in ("wisdom", "wit"):
            item["kind"] = "wit"
        normalized.append(item)

    # Sort deterministically with wisdom gems prioritized first
    ordered = sorted(
        normalized,
        key=lambda q: (0 if q.get("kind") == "wisdom" else 1, -float(q.get("score", 0.0)), q.get("ts", "")),
    )

    locks: list[dict[str, Any]] = []
    selected_tokens: list[set[str]] = []
    proj_counts: collections.Counter[str] = collections.Counter()
    lock_cap = min(5, cap)
    soft_proj_cap = max(5, cap // 3)

    def _is_dup(q: dict[str, Any]) -> bool:
        toks = _token_set(q.get("text", ""))
        return any(_jaccard(toks, prev) >= 0.65 for prev in selected_tokens)

    def _commit(q: dict[str, Any], enforce_proj: bool = False) -> bool:
        if _is_dup(q):
            return False
        proj = q.get("project") or ""
        if enforce_proj and proj and proj_counts[proj] >= soft_proj_cap:
            return False
        selected_tokens.append(_token_set(q.get("text", "")))
        if proj:
            proj_counts[proj] += 1
        return True

    # Lock top 5 wisdom gems (falling back to top overall if fewer than 5 wisdom gems exist)
    remaining_pool: list[dict[str, Any]] = []
    for q in ordered:
        if len(locks) < lock_cap and _commit(q, enforce_proj=False):
            locks.append(q)
            continue
        remaining_pool.append(q)

    # Apply gentle +-12% seeded jitter across the remaining pool for rerun freshness
    jittered: list[tuple[float, dict[str, Any]]] = []
    for q in remaining_pool:
        base = float(q.get("score", 0.0))
        mult = rng.uniform(0.88, 1.12) if rng is not None else 1.0
        # Preserve mild wisdom advantage in secondary pool too
        eff = (base + (0.6 if q.get("kind") == "wisdom" else 0.0)) * mult
        jittered.append((eff, q))
    jittered.sort(key=lambda x: (-x[0], x[1].get("ts", "")))

    rest_selected: list[tuple[float, dict[str, Any]]] = []
    rest_need = max(0, cap - len(locks))

    by_month: dict[str, list[tuple[float, dict[str, Any]]]] = collections.defaultdict(list)
    for eff, q in jittered:
        m = q.get("month") or "unknown"
        by_month[m].append((eff, q))

    active_months = sorted(m for m in by_month if m != "unknown")
    if active_months and rest_need > 0:
        per_month = max(2, min(5, max(20, rest_need) // len(active_months)))
        for m in active_months:
            taken = 0
            for eff, q in by_month[m]:
                if len(rest_selected) >= rest_need:
                    break
                if _commit(q, enforce_proj=True):
                    rest_selected.append((eff, q))
                    taken += 1
                    if taken >= per_month:
                        break

    # Fill remaining slots from global jittered pool (first respecting soft project cap, then unconstrained)
    if len(rest_selected) < rest_need:
        for eff, q in jittered:
            if len(rest_selected) >= rest_need:
                break
            if _commit(q, enforce_proj=True):
                rest_selected.append((eff, q))
    if len(rest_selected) < rest_need:
        for eff, q in jittered:
            if len(rest_selected) >= rest_need:
                break
            if _commit(q, enforce_proj=False):
                rest_selected.append((eff, q))

    rest_selected.sort(
        key=lambda x: (0 if x[1].get("kind") == "wisdom" else 1, -x[0], x[1].get("ts", ""))
    )

    final_quotes = locks + [q for _, q in rest_selected[:rest_need]]
    out: list[dict[str, Any]] = []
    for i, q in enumerate(final_quotes[:cap], 1):
        item = dict(q)
        item["id"] = f"q-{i:02d}"
        out.append(item)
    return out


# ---------------------------------------------------------------------------
# 3. Dumbest Thing You Asked Me ("asks")
# ---------------------------------------------------------------------------

DEBUG_ASK_RE = re.compile(
    r"\b(?:why isn'?t|why is|why does|why did|why won'?t|not working|broken|"
    r"can'?t connect|won'?t|failing|doesn'?t work|what happened|where is|"
    r"stuck|blank|404|500|refused|unreachable|timed out|not loading|not showing|"
    r"nothing happens|won'?t load|won'?t start)\b",
    re.I,
)

SELF_OWN_RE = re.compile(
    r"\b(?:oh+|nvm|nevermind|never mind|my bad|i forgot|forgot to|wrong port|"
    r"wrong file|wrong dir|wrong directory|wrong branch|wrong folder|wrong tab|"
    r"wrong window|wrong machine|hadn'?t started|didn'?t start|wasn'?t running|"
    r"not running|it was off|typo|oops|lmao|haha|lol|wait i|i didn'?t|"
    r"didn'?t save|never started|turned off|unplugged|muted|i was looking at)\b",
    re.I,
)

STRONG_SELF_OWN_RE = re.compile(
    r"\b(?:wrong port|wrong file|wrong dir|wrong branch|hadn'?t started|didn'?t start|"
    r"wasn'?t running|it was off|forgot to|i forgot|my bad|typo|nvm|nevermind|oops)\b",
    re.I,
)

REALITY_CHECK_RE = re.compile(
    r"(?:"
    r"\bactually,"
    r"|\balready\s+(?:is|exists|running|installed|enabled|configured|set|done|there|has|have|listening)\b"
    r"|\b(?:isn'?t|is not|wasn'?t|was not)\s+(?:running|started|installed|enabled|listening)\b"
    r"|\bnot running\b"
    r"|\b(?:typo|wrong directory|wrong file|wrong port|wrong branch|you don'?t need|"
    r"that'?s already|you haven'?t|is empty|doesn'?t exist|does not exist|"
    r"nothing is listening|server isn'?t)\b"
    r")",
    re.I,
)


def _build_ask_timeline(events: list[dict[str, Any]], center_idx: int) -> list[dict[str, Any]]:
    """Build a compact scrubbed 6-10 beat timeline slice around an ask."""
    start = max(0, center_idx - 2)
    end = min(len(events), center_idx + 6)
    beats: list[dict[str, Any]] = []
    for ev in events[start:end]:
        role = ev.get("role", "user")
        ts = _as_dt(ev.get("ts"))
        raw_t = ev.get("text") or ""
        tcnt = len(ev.get("tools") or [])
        if role == "user":
            txt = _clip(scrub_pii(raw_t), 120) if is_safe_human_prompt(raw_t) else "[redacted prompt]"
        else:
            sc = scrub_pii(raw_t)
            if SENSITIVE_HIGHLIGHT_RE.search(raw_t) or any(tok in sc for tok in _HARD_REDACTION_TOKENS):
                txt = f"[{tcnt} tool calls]" if tcnt else "[redacted reply]"
            else:
                txt = _clip(sc, 120) if sc else (f"[{tcnt} tool calls]" if tcnt else "")
        if not txt and not tcnt:
            continue
        beats.append({
            "ts": _fmt_hhmm(ts),
            "role": role,
            "text": txt,
            "tools_count": tcnt,
        })
    return beats[:10]


def _safe_reply_gist(events: list[dict[str, Any]], after_idx: int) -> str:
    for ev in events[after_idx + 1 : after_idx + 4]:
        if ev.get("role") == "user":
            break
        if ev.get("role") == "assistant" and (ev.get("text") or "").strip():
            raw = ev["text"]
            if SENSITIVE_HIGHLIGHT_RE.search(raw):
                return ""
            sc = scrub_pii(raw)
            if any(tok in sc for tok in _HARD_REDACTION_TOKENS):
                return ""
            return _clip(sc, 160)
    return ""


def _extract_asks(
    human_sessions: dict[str, dict[str, Any]],
    default_machine: str,
    rng: random.Random | None = None,
) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    raw_asks: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []

    for sk, sess in human_sessions.items():
        events = sess.get("events") or []
        if not events:
            continue
        sess_machine = sess.get("machine") or default_machine
        sess_project = sess.get("project") or ""

        user_positions = [i for i, ev in enumerate(events) if ev.get("role") == "user"]

        for u_pos, ev_idx in enumerate(user_positions):
            ev = events[ev_idx]
            raw_ask = ev.get("text") or ""
            if not is_safe_human_prompt(raw_ask):
                continue
            ask_txt = scrub_pii(raw_ask)
            wcount = len(ask_txt.split())
            if wcount < 3 or wcount > 45:
                continue
            if _is_code_or_path_heavy(ask_txt):
                continue

            ask_ts = _as_dt(ev.get("ts"))
            reply_gist = _safe_reply_gist(events, ev_idx)
            matched = False

            # Pattern 1: self_own (user[t] -> user[t+1..t+3] within 20 min)
            if DEBUG_ASK_RE.search(ask_txt) or ("?" in ask_txt and wcount <= 35):
                for look_pos in range(u_pos + 1, min(len(user_positions), u_pos + 4)):
                    fu_idx = user_positions[look_pos]
                    fu_ev = events[fu_idx]
                    raw_fu = fu_ev.get("text") or ""
                    if not is_safe_human_prompt(raw_fu):
                        continue
                    fu_txt = scrub_pii(raw_fu)
                    if not SELF_OWN_RE.search(fu_txt):
                        continue
                    fu_ts = _as_dt(fu_ev.get("ts"))
                    gap_min = 0.0
                    if ask_ts and fu_ts:
                        delta_min = (fu_ts - ask_ts).total_seconds() / 60.0
                        if delta_min < 0 or delta_min > 20.0:
                            continue
                        gap_min = round(delta_min, 1)
                    score = 9.0
                    if _is_late_hour(ask_ts):
                        score += 1.5
                    if wcount <= 20:
                        score += 1.0
                    if STRONG_SELF_OWN_RE.search(fu_txt):
                        score += 1.2
                    if 0 < gap_min <= 5.0:
                        score += 0.8
                    item = {
                        "id": "",
                        "ts": _fmt_ts(ask_ts),
                        "date_label": _fmt_date_label(ask_ts),
                        "machine": sess_machine,
                        "project": sess_project,
                        "kind": "self_own",
                        "ask": _clip(ask_txt, 180),
                        "reply_gist": reply_gist,
                        "followup": _clip(fu_txt, 180),
                        "gap_min": gap_min,
                        "score": round(score, 2),
                    }
                    raw_asks.append((item, _build_ask_timeline(events, ev_idx)))
                    matched = True
                    break

            if matched:
                continue

            # Pattern 2: reality_check (short user question -> assistant gentle premise correction)
            if wcount <= 35 and ("?" in ask_txt or DEBUG_ASK_RE.search(ask_txt)):
                asst_opening = ""
                for nxt in events[ev_idx + 1 : ev_idx + 4]:
                    if nxt.get("role") == "user":
                        break
                    if nxt.get("role") == "assistant" and (nxt.get("text") or "").strip():
                        asst_opening = (nxt["text"] or "")[:400]
                        break
                if asst_opening and REALITY_CHECK_RE.search(asst_opening) and reply_gist:
                    fu_txt = ""
                    gap_min = 0.0
                    if u_pos + 1 < len(user_positions):
                        fu_ev = events[user_positions[u_pos + 1]]
                        fu_ts = _as_dt(fu_ev.get("ts"))
                        if ask_ts and fu_ts:
                            dmin = (fu_ts - ask_ts).total_seconds() / 60.0
                            if 0 <= dmin <= 10.0 and is_safe_human_prompt(fu_ev.get("text") or ""):
                                fu_txt = _clip(scrub_pii(fu_ev["text"]), 180)
                                gap_min = round(dmin, 1)
                    score = 6.5
                    if _is_late_hour(ask_ts):
                        score += 1.2
                    if wcount <= 18:
                        score += 0.8
                    item = {
                        "id": "",
                        "ts": _fmt_ts(ask_ts),
                        "date_label": _fmt_date_label(ask_ts),
                        "machine": sess_machine,
                        "project": sess_project,
                        "kind": "reality_check",
                        "ask": _clip(ask_txt, 180),
                        "reply_gist": reply_gist,
                        "followup": fu_txt,
                        "gap_min": gap_min,
                        "score": round(score, 2),
                    }
                    raw_asks.append((item, _build_ask_timeline(events, ev_idx)))
                    continue

            # Pattern 3: late_naive (standalone 11 PM - 5 AM short conversational ? prompt)
            if "?" in ask_txt and 4 <= wcount <= 22 and _is_late_hour(ask_ts):
                score = 4.0
                if ask_ts and 1 <= ask_ts.hour < 5:
                    score += 1.0
                if WIT_CUES_RE.search(ask_txt) or re.search(r"\b(wait|how do|what is|can you|is it|why do)\b", ask_txt, re.I):
                    score += 0.8
                item = {
                    "id": "",
                    "ts": _fmt_ts(ask_ts),
                    "date_label": _fmt_date_label(ask_ts),
                    "machine": sess_machine,
                    "project": sess_project,
                    "kind": "late_naive",
                    "ask": _clip(ask_txt, 180),
                    "reply_gist": reply_gist,
                    "followup": "",
                    "gap_min": 0.0,
                    "score": round(score, 2),
                }
                raw_asks.append((item, _build_ask_timeline(events, ev_idx)))

    return _select_top_asks(raw_asks, cap=30, rng=rng)


_KIND_PRIORITY = {"self_own": 3, "reality_check": 2, "late_naive": 1}
_KIND_QUOTAS = (("self_own", 14), ("reality_check", 10), ("late_naive", 6))


def _select_top_asks(
    pairs: list[tuple[dict[str, Any], list[dict[str, Any]]]],
    cap: int = 30,
    rng: random.Random | None = None,
) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    pairs.sort(
        key=lambda p: (
            -_KIND_PRIORITY.get(p[0].get("kind", ""), 0),
            -float(p[0].get("score", 0.0)),
            p[0].get("ts", ""),
        )
    )

    # Dedup near-identical asks across the full pool first
    deduped_by_kind: dict[str, list[tuple[dict[str, Any], list[dict[str, Any]]]]] = collections.defaultdict(list)
    seen_toks: list[set[str]] = []
    for ask, tl in pairs:
        toks = _token_set(ask.get("ask", ""))
        if any(_jaccard(toks, prev) >= 0.70 for prev in seen_toks):
            continue
        seen_toks.append(toks)
        deduped_by_kind[ask.get("kind") or "late_naive"].append((ask, tl))

    # Within each kind: keep top 2 deterministic locks, apply +-12% seeded jitter & date/project diversity to rank 3+
    ordered_by_kind: dict[str, list[tuple[dict[str, Any], list[dict[str, Any]]]]] = {}
    for kind_name in ("self_own", "reality_check", "late_naive"):
        bucket = deduped_by_kind.get(kind_name, [])
        locks = bucket[:2]
        secondary = bucket[2:]
        seen_pd = {((a.get("project", ""), (a.get("ts", "") or "")[:10])) for a, _ in locks}
        scored_sec: list[tuple[float, tuple[dict[str, Any], list[dict[str, Any]]]]] = []
        for pair in secondary:
            ask = pair[0]
            base = float(ask.get("score", 0.0))
            jitter = rng.uniform(0.88, 1.12) if rng is not None else 1.0
            pd = (ask.get("project", ""), (ask.get("ts", "") or "")[:10])
            div = 1.06 if pd not in seen_pd else 1.0
            scored_sec.append((base * jitter * div, pair))
        scored_sec.sort(key=lambda x: (-x[0], x[1][0].get("ts", "")))
        ordered_by_kind[kind_name] = locks + [pair for _, pair in scored_sec]

    # Stratified pass across self_own, reality_check, late_naive (with soft project/date diversity)
    selected_by_kind: dict[str, list[tuple[dict[str, Any], list[dict[str, Any]]]]] = {
        k: [] for k, _ in _KIND_QUOTAS
    }
    overflow_by_kind: dict[str, list[tuple[dict[str, Any], list[dict[str, Any]]]]] = {
        k: [] for k, _ in _KIND_QUOTAS
    }
    per_pd: collections.Counter[tuple[str, str]] = collections.Counter()

    for kind_name, quota in _KIND_QUOTAS:
        for idx_k, pair in enumerate(ordered_by_kind.get(kind_name, [])):
            ask = pair[0]
            pd = (ask.get("project", ""), (ask.get("ts", "") or "")[:10])
            if len(selected_by_kind[kind_name]) < quota and (idx_k < 2 or per_pd[pd] < 2):
                per_pd[pd] += 1
                selected_by_kind[kind_name].append(pair)
            else:
                overflow_by_kind[kind_name].append(pair)

    total_selected = sum(len(v) for v in selected_by_kind.values())
    if total_selected < cap:
        for kind_name, _ in _KIND_QUOTAS:
            for pair in overflow_by_kind[kind_name]:
                if total_selected >= cap:
                    break
                selected_by_kind[kind_name].append(pair)
                total_selected += 1

    # Emit in kind-priority order (self_own -> reality_check -> late_naive)
    selected: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    for kind_name, _ in _KIND_QUOTAS:
        selected.extend(selected_by_kind[kind_name])

    asks: list[dict[str, Any]] = []
    timelines: dict[str, list[dict[str, Any]]] = {}
    for i, (ask, tl) in enumerate(selected[:cap], 1):
        ask_id = f"ask-{i:02d}"
        item = dict(ask)
        item["id"] = ask_id
        asks.append(item)
        timelines[ask_id] = tl
    return asks, timelines


# ---------------------------------------------------------------------------
# 4. Longitudinal Mirror Themes + Monthly Chapters ("mirror")
# ---------------------------------------------------------------------------

MIRROR_THEMES: list[tuple[str, str, str, re.Pattern[str] | None]] = [
    (
        "craft_polish",
        "craft_taste",
        "Relentless Craft & Polish Loop",
        re.compile(r"\b(?:make it look|polish|cleaner|feel|vibe|padding|spacing|contrast|crisp|smooth|tighten|pixel|sleek|gorgeous|prettier)\b", re.I),
    ),
    (
        "persistence_comeback",
        "persistence_recovery",
        "Comeback Persistence",
        re.compile(r"\b(?:try again|still|let'?s fix|keep going|verify|test it|one more time|almost there|not quite|let'?s check|double check|re-run)\b", re.I),
    ),
    (
        "multi_model_orchestration",
        "orchestration_leverage",
        "Multi-Model Orchestration",
        re.compile(r"\b(?:opus|sonnet|gemini|codex|claude|subagents?|sub-agents?|parallel agents?|in parallel|second opinion|swarm|delegate|other model|another model)\b", re.I),
    ),
    (
        "shipping_oss",
        "shipping_empathy",
        "Shipping & Building for Others",
        re.compile(
            r"\b(?:open[- ]sourc(?:e|ed|ing)|oss|readme|changelog|release notes|publish(?:ed|ing)?|ship (?:it|this|to)|"
            r"public (?:release|repo|launch|beta)|cut a release|for (?:our|other|real|new|the) (?:users|people|devs|developers|customers|team)|"
            r"(?:our|real|new|other) users|users (?:can|will|should|need|want|expect)|onboarding|getting started guide|contributors?)\b",
            re.I,
        ),
    ),
    (
        "late_night_builder",
        "midnight_rhythm",
        "Midnight Momentum",
        None,  # Detected by timestamp (23:00-04:59)
    ),
    (
        "visual_taste",
        "visual_verification",
        "Visual Verification & Taste Calibration",
        re.compile(
            r"\b(?:screenshots?|look at (?:my|the) (?:screen|page|ui|app|design|mockup)|visual(?:ly|s)?|mockups?|check how it looks|"
            r"palette|fonts?|animations?|dark mode|(?<!memory )(?<!struct )(?<!data )(?<!disk )(?<!table )layout|"
            r"(?<!schema )(?<!api )(?<!system )(?<!systems )(?<!database )(?<!protocol )(?<!by )design)\b",
            re.I,
        ),
    ),
    (
        "simplicity_empathy",
        "product_simplicity",
        "Simplicity & User Empathy",
        re.compile(
            r"\b(?:simple|simplicity|(?:1|one)-click|frictionless|intuitive|easy to use|easier to use|user[- ]friendly|approachable|"
            r"(?:zero|no)[- ](?:config|setup|friction)|fewer (?:clicks|steps|options|settings)|less confusing|confus(?:es|ing) (?:people|users)|"
            r"respect(?:s|ing)? (?:their|user|people'?s?) (?:privacy|time))\b",
            re.I,
        ),
    ),
    (
        "direct_honesty",
        "scope_clarity",
        "Direct Honesty & Cutting Scope",
        re.compile(
            r"\b(?:over-?complicat(?:e|ed|ing)|over-?engineer(?:ed|ing)?|keep it (?:simple|small|minimal|short)|strip (?:it|this) (?:down|back)|"
            r"simpler|no fluff|cut (?:the )?scope|out of scope|scope creep|just keep|yagni|rip (?:it|this|that) out)\b",
            re.I,
        ),
    ),
    (
        "systems_performance",
        "systems_engineering",
        "Systems & Performance Engineering",
        re.compile(
            r"\b(?:latency|throughput|p9[059]|benchmarks?|profil(?:er|ing)|flamegraph|allocations?|allocator|memory (?:leak|usage|layout)|"
            r"(?:release|debug|static) binary|binary size|compile times?|build times?|concurren(?:t|cy)|async|await|tokio|threads? ?(?:pool|safe|safety)|mutex|deadlocks?|"
            r"race conditions?|lock[- ]free|cache (?:hit|miss|misses|invalidation)|simd|syscalls?|kernel|zero[- ]copy|garbage collect(?:or|ion)|"
            r"hot (?:path|loop)|cpu|oom|out of memory)\b",
            re.I,
        ),
    ),
    (
        "backend_data",
        "backend_architecture",
        "Backend & Data Plumbing",
        re.compile(
            r"\b(?:sqlx?|postgres(?:ql)?|sqlite|mysql|redis|kafka|rabbitmq|mongo(?:db)?|databases?|schemas?|migrations?|"
            r"(?:api|rest|http) (?:endpoints?|routes?|handlers?|design)|endpoints?|grpc|protobuf|graphql|webhooks?|middleware|"
            r"docker|dockerfile|kubernetes|k8s|helm|terraform|nginx|message queue|job queue|cron ?jobs?|"
            r"transactions?|connection pool|foreign keys?|quer(?:y|ies)|n\+1|orm|serde|backend|microservices?|rate limit(?:s|er|ing)?)\b",
            re.I,
        ),
    ),
    (
        "debugging_rigor",
        "debugging_rigor",
        "Root-Cause Debugging & Test Rigor",
        re.compile(
            r"\b(?:root cause|stack ?traces?|backtraces?|regressions?|repro(?:duce|duces|ducible)?|(?:failing|flaky|unit|integration|property) tests?|"
            r"tests? (?:fail|fails|failing|pass|passes|coverage)|(?:in|on) ci|ci (?:is|fails|run|pipeline|job)|panic(?:s|ked|king)?|segfaults?|"
            r"core dumps?|git bisect|bisect|clippy|borrow checker|lifetimes?|type ?checker|type errors?|lint(?:er|ing)?|edge cases?|off[- ]by[- ]one|"
            r"breakpoints?|debugger|null pointer|undefined behaviou?r)\b",
            re.I,
        ),
    ),
]

_MIRROR_DIMENSIONS: dict[str, str] = {tid: dim for tid, dim, _, _ in MIRROR_THEMES}


def _extract_mirror(
    prompts: list[dict[str, Any]],
    human_sessions: dict[str, dict[str, Any]],
    rng: random.Random | None = None,
) -> dict[str, Any]:
    source_prompts = prompts
    if not source_prompts and human_sessions:
        derived: list[dict[str, Any]] = []
        for sk, s in human_sessions.items():
            for ev in (s.get("events") or []):
                if ev.get("role") == "user" and (ev.get("text") or "").strip():
                    derived.append({
                        "text": ev["text"],
                        "words": len(ev["text"].split()),
                        "ts": ev.get("ts"),
                        "project": s.get("project", ""),
                        "session_key": sk,
                    })
        source_prompts = derived

    theme_counts: dict[str, int] = collections.Counter()
    theme_weeks: dict[str, set[str]] = collections.defaultdict(set)
    theme_samples: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)
    theme_labels = {tid: lbl for tid, _, lbl, _ in MIRROR_THEMES}

    month_counts: collections.Counter[str] = collections.Counter()
    month_projects: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    month_themes: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    total_prompts = 0

    for p in source_prompts:
        raw_t = p.get("text") or ""
        if not is_safe_human_prompt(raw_t):
            continue
        total_prompts += 1
        txt = scrub_pii(raw_t)
        ts = _as_dt(p.get("ts"))
        week_key = f"{ts.isocalendar()[0]}-W{ts.isocalendar()[1]:02d}" if ts else "unknown"
        date_str = ts.strftime("%b %d") if ts else ""
        month_key = ts.strftime("%Y-%m") if ts else ""
        proj = p.get("project") or ""

        if month_key:
            month_counts[month_key] += 1
            if proj:
                month_projects[month_key][proj] += 1

        is_good_sample = (25 <= len(txt) <= 140) and not _is_code_or_path_heavy(txt)

        for tid, _, _, pattern in MIRROR_THEMES:
            hit = False
            if tid == "late_night_builder":
                hit = _is_late_hour(ts)
            elif pattern is not None:
                hit = bool(pattern.search(txt))
            if not hit:
                continue
            theme_counts[tid] += 1
            if week_key != "unknown":
                theme_weeks[tid].add(week_key)
            if month_key:
                month_themes[month_key][tid] += 1
            if is_good_sample:
                theme_samples[tid].append((date_str, _clip(txt, 110)))

    themes_out: list[dict[str, Any]] = []
    for tid, dim, label, _ in MIRROR_THEMES:
        cnt = theme_counts.get(tid, 0)
        if cnt == 0:
            continue
        weeks_sorted = sorted(theme_weeks.get(tid, set()))
        weeks_seen = len(weeks_sorted) if weeks_sorted else (1 if cnt > 0 else 0)
        pct_of_prompts = round(100.0 * cnt / max(total_prompts, 1), 1)

        # Pick 2-3 sample quotes from distinct dates (rotate with rng when pool > 3 for fresh evidence)
        sample_pool = list(theme_samples.get(tid, []))
        if rng is not None and len(sample_pool) > 3:
            rng.shuffle(sample_pool)
        picked_samples: list[str] = []
        used_dates: set[str] = set()
        used_norms: set[str] = set()
        for d_str, q_txt in sample_pool:
            nk = _norm_key(q_txt)
            if nk in used_norms:
                continue
            if d_str and d_str in used_dates and len(sample_pool) > 3:
                continue
            used_norms.add(nk)
            if d_str:
                used_dates.add(d_str)
            picked_samples.append(f"{d_str}: {q_txt}" if d_str else q_txt)
            if len(picked_samples) >= 3:
                break
        if len(picked_samples) < 2:
            for d_str, q_txt in sample_pool:
                nk = _norm_key(q_txt)
                if nk in used_norms:
                    continue
                used_norms.add(nk)
                picked_samples.append(f"{d_str}: {q_txt}" if d_str else q_txt)
                if len(picked_samples) >= 3:
                    break

        w_word = "week" if weeks_seen == 1 else "weeks"
        p_word = "prompt" if cnt == 1 else "prompts"
        themes_out.append({
            "id": "",
            "theme": tid,
            "dimension": dim,
            "label": label,
            "weeks_seen": weeks_seen,
            "weeks": weeks_sorted,
            "prompt_count": cnt,
            "pct_of_prompts": pct_of_prompts,
            "sample_quotes": picked_samples,
            "evidence": f"{cnt} {p_word} ({pct_of_prompts}%) across {weeks_seen} distinct {w_word}.",
        })

    themes_out.sort(
        key=lambda t: (
            t["weeks_seen"] >= 3,
            t["weeks_seen"],
            t["prompt_count"],
        ),
        reverse=True,
    )

    final_themes: list[dict[str, Any]] = []
    for idx, th in enumerate(themes_out[:8], 1):
        item = dict(th)
        item["id"] = f"mirror-{idx:02d}"
        final_themes.append(item)

    chapters: list[dict[str, Any]] = []
    for m in sorted(month_counts.keys()):
        top_projs = [name for name, _ in month_projects[m].most_common(3)]
        top_t = [theme_labels[tid] for tid, _ in month_themes[m].most_common(2)]
        dominant = " + ".join(top_t) if top_t else "Steady Building"
        chapters.append({
            "month": m,
            "prompts": month_counts[m],
            "top_projects": top_projs,
            "dominant_vibe": dominant,
        })

    return {
        "total_prompts": total_prompts,
        "themes": final_themes,
        "monthly_chapters": chapters,
    }


# ---------------------------------------------------------------------------
# 5. Prompting DNA & Signature Builder Phrases ("voice")
# ---------------------------------------------------------------------------

FILLER_WORDS: set[str] = {
    "yeah", "yea", "yep", "yup", "yes", "no", "nah", "nope", "ok", "okay", "alright", "all",
    "right", "so", "um", "uh", "uhh", "hm", "hmm", "mhm", "hey", "hi", "hello", "oh", "ah",
    "well", "like", "just", "actually", "basically", "literally", "really", "very", "please",
    "pls", "plz", "thanks", "thank", "thx", "ty", "cool", "nice", "great", "good", "awesome",
    "sweet", "sure", "can", "could", "would", "should", "will", "do", "does", "did", "is",
    "are", "was", "were", "be", "been", "being", "have", "has", "had", "i", "me", "my", "we",
    "us", "our", "you", "your", "it", "its", "this", "that", "these", "those", "there", "here",
    "the", "a", "an", "and", "or", "but", "if", "then", "for", "to", "of", "in", "on", "at",
    "by", "with", "from", "as", "about", "into", "let", "let's", "lets", "go", "going",
    "gonna", "wanna", "gotta", "want", "need", "think", "know", "see", "get", "got", "still",
    "also", "too", "now", "what", "why", "how", "when", "where", "who", "which", "not",
    "don't", "dont", "didn't", "didnt", "cant", "can't", "won't", "wont", "doesn't", "doesnt",
    "isn't", "isnt", "wasn't", "wasnt", "aren't", "arent", "i'm", "im", "i've", "ive", "i'd",
    "id", "i'll", "ill", "it's", "we're", "you're", "that's", "here's", "there's", "what's",
    "some", "any", "more", "much", "one", "two", "make", "thing", "things", "something",
    "anything", "way", "time", "back", "out", "up", "down", "over", "again", "maybe",
    "probably", "kind", "sort", "bit", "little", "pretty", "super", "even", "only", "other",
    "same", "both", "each", "them", "they", "their", "him", "her", "his", "she", "he",
    "look", "looks", "looking", "try", "trying", "use", "using", "used", "work", "working",
    "works", "done", "doing", "put", "take", "give", "keep", "say", "said", "tell", "ask",
    "wait", "hold", "next", "first", "last", "new", "old", "big", "small", "left", "able",
    "because", "before", "after", "while", "until", "than", "quite", "else",
    "line", "lines", "need", "needs", "needed", "detail", "details", "genuinely",
    "currently", "already", "instead", "whether", "without", "within", "across",
    "through", "around", "between", "everything", "nothing", "someone", "everyone",
}

BANNED_CATCHPHRASES: set[str] = {
    "yeah let's", "yeah lets", "okay so", "ok so", "can you", "could you", "hey can",
    "i think", "let's do", "lets do", "make sure", "looks like", "look like", "all right",
    "oh yeah", "yeah go", "go ahead", "sounds good", "that works", "let me", "i want",
    "i need", "we need", "we should", "you can", "do you", "are you", "is it", "is there",
    "right now", "as well", "kind of", "sort of", "a bit", "a lot", "a little", "um actually",
    "so basically", "actually wait", "wait so", "okay cool", "yeah sure", "no worries",
}

CRAFT_ACTION_WORDS: set[str] = {
    "verify", "verified", "test", "tests", "testing", "audit", "polish", "refactor", "debug",
    "debugging", "benchmark", "deploy", "workflow", "fallback", "layout", "contrast",
    "animation", "animations", "typography", "mobile", "desktop", "latency", "memory",
    "commit", "commits", "branch", "worktree", "screenshot", "screenshots", "visually",
    "visual", "screen", "parallel", "subagent", "subagents", "swarm", "worker", "workers",
    "scratch", "ship", "shipping", "clean", "cleaner", "crisp", "crisper", "smooth",
    "smoother", "tighter", "nudge", "tweak", "padding", "spacing", "margin", "border",
    "shader", "render", "renderer", "canvas", "palette", "theme", "font", "fonts",
    "scroll", "scrolling", "responsive", "accessibility", "performance", "cache", "caching",
    "streaming", "pipeline", "schema", "migration", "endpoint", "socket", "server",
    "daemon", "service", "config", "template", "component", "widget", "modal", "sidebar",
    "header", "footer", "button", "card", "grid", "dock", "tray", "panel", "overlay",
    "toast", "tooltip", "preview", "mockup", "prototype", "architecture", "design",
    "blueprint", "spec", "regression", "unit", "integration", "e2e", "lint", "typecheck",
    "compile", "build", "bundle", "package", "release", "publish", "diff", "patch", "merge",
    "rebase", "stash", "hook", "hooks", "cron", "telemetry", "metrics", "profile",
    "profiling", "trace", "logs", "logging", "crash", "segfault", "deadlock", "race",
    "flaky", "timeout", "retry", "backoff", "auth", "oauth", "token", "sandbox", "isolation",
    "offline", "local", "sync", "audio", "video", "voice", "dictation", "gesture", "haptic",
    "spring", "physics", "blur", "glow", "shadow", "gradient", "glass", "vibe", "feel",
    "taste", "craft", "soul", "minimal", "strip", "simplify", "simpler", "scope", "root",
    "cause", "edge", "case", "cases", "parity", "mirror", "dark", "light", "mode",
    "opus", "sonnet", "gemini", "codex", "claude", "model", "models", "prompt", "prompts",
}

CURATED_BUILDER_PATTERNS: list[tuple[str, re.Pattern[str], float]] = [
    ("look at my screen", re.compile(r"\blook at (?:my|the) screen\b", re.I), 3.00),
    ("make it feel", re.compile(r"\bmake (?:it|this) feel\b", re.I), 2.90),
    ("in parallel", re.compile(r"\bin parallel\b", re.I), 2.85),
    ("from scratch", re.compile(r"\bfrom scratch\b", re.I), 2.75),
    ("side by side", re.compile(r"\bside[- ]by[- ]side\b", re.I), 2.75),
    ("end to end", re.compile(r"\bend[- ]to[- ]end\b", re.I), 2.70),
    ("root cause", re.compile(r"\broot cause\b", re.I), 2.80),
    ("build our own", re.compile(r"\bbuild (?:our|my) own\b", re.I), 2.85),
    ("strip it down", re.compile(r"\bstrip (?:it|this) down\b", re.I), 2.85),
    ("ship it", re.compile(r"\bship it\b", re.I), 2.65),
    ("let's ship", re.compile(r"\blet'?s ship(?!\s+it)\b", re.I), 2.55),
    ("clean up", re.compile(r"\bclean (?:this |it )?up\b", re.I), 2.25),
    ("test it", re.compile(r"\btest (?:it|this)\b", re.I), 2.30),
    ("verify it", re.compile(r"\bverify (?:it|this|that|everything)\b", re.I), 2.40),
    ("double check", re.compile(r"\bdouble[- ]check\b", re.I), 2.35),
    ("sanity check", re.compile(r"\bsanity[- ]check\b", re.I), 2.60),
    ("second opinion", re.compile(r"\bsecond opinion\b", re.I), 2.70),
    ("one more pass", re.compile(r"\bone more (?:pass|tweak|round|polish)\b", re.I), 2.70),
    ("real quick", re.compile(r"\breal quick\b", re.I), 2.00),
    ("hard wall", re.compile(r"\bhard wall\b", re.I), 2.60),
    ("polish pass", re.compile(r"\bpolish pass\b", re.I), 2.70),
    ("visual check", re.compile(r"\bvisual(?:ly)? (?:check|verify|inspect|test|audit)\b", re.I), 2.85),
    ("take a screenshot", re.compile(r"\b(?:take|grab|check) a screenshot\b", re.I), 2.70),
    ("spin up", re.compile(r"\bspin up\b", re.I), 2.45),
    ("lock it in", re.compile(r"\block (?:it|this) in\b", re.I), 2.60),
    ("cut scope", re.compile(r"\bcut scope\b", re.I), 2.70),
    ("first principles", re.compile(r"\bfirst principles\b", re.I), 2.85),
    ("zero dependencies", re.compile(r"\bzero[- ]dependenc(?:y|ies)\b", re.I), 2.70),
    ("keep it simple", re.compile(r"\bkeep it simple\b", re.I), 2.65),
    ("keep it clean", re.compile(r"\bkeep it clean\b", re.I), 2.50),
    ("don't overcomplicate", re.compile(r"\bdon'?t overcomplicate\b", re.I), 2.80),
    ("run the tests", re.compile(r"\brun (?:the |all )?(?:unit )?tests?\b", re.I), 2.50),
    ("check the logs", re.compile(r"\bcheck (?:the )?logs?\b", re.I), 2.35),
    ("full audit", re.compile(r"\bfull audit\b", re.I), 2.60),
    ("security audit", re.compile(r"\bsecurity audit\b", re.I), 2.70),
    ("commit and push", re.compile(r"\bcommit (?:and|&) push\b", re.I), 2.55),
    ("edge cases", re.compile(r"\bedge cases?\b", re.I), 2.45),
    ("check how it looks", re.compile(r"\bcheck how (?:it|this) looks\b", re.I), 2.75),
    ("in the background", re.compile(r"\bin (?:the )?background\b", re.I), 2.40),
    ("benchmark it", re.compile(r"\bbenchmark (?:it|this)\b", re.I), 2.60),
]

_CURATED_WEIGHTS: dict[str, float] = {p: w for p, _, w in CURATED_BUILDER_PATTERNS}
_CLAUSE_SPLIT_RE = re.compile(r"[.!?,;:\n()\[\]{}\"/]+")
_PHRASE_TOK_RE = re.compile(r"[a-z][a-z0-9'-]*")
_PLACEHOLDER_RE = re.compile(r"\[(?:url|email|ip|secret|id|redacted|phone|address|amount)\]", re.I)

DNA_QUESTION_START_RE = re.compile(
    r"^\s*(?:(?:hey|ok|okay|so|wait|actually|quick question)[,\s]+)*"
    r"(?:what|why|how|when|where|who|which|can|could|would|should|do|does|did|"
    r"is|are|was|were|am|will|has|have|any idea|wondering)\b",
    re.I,
)
# Questions typed without a "?": only openers that read as questions, so "when the build finishes, deploy it"
# and "what I want is..." stay directives.
DNA_BARE_QUESTION_RE = re.compile(
    r"^\s*(?:(?:hey|hi|ok|okay|so|wait|and|but|also|actually|hmm|um|quick question)[,:\s]+)*"
    r"(?:"
    r"(?:how|why|who|which)(?:'s|'re)?\b(?!\s+(?:i|it|this|that|we)\s+(?:want|need|should)\b)"
    r"|what(?:'s|'re)?\b(?!\s+(?:i|we)\s+(?:want|need|mean|meant|would like)\b)"
    r"|(?:where|when)(?:'s\b|'re\b|\s+(?:is|are|was|were|do|does|did|will|would|should|can|could|has|have|had|am|exactly|else)\b)"
    r"|(?:can|could|should|do|are|would|will|did|have) (?:you|we|i|they)\b(?!\s+(?:love|like|prefer|rather)\b)"
    r"|(?:would|does|is|are|did|will|should|can|could) (?:it|this|that|there|the|these|those|my|our|your|any|anyone)\b"
    r"|does\b"
    r")",
    re.I,
)
DNA_VISUAL_RE = re.compile(
    r"\b(?:screen|screenshot|screenshots|look at|looks|ui|layout|design|pixel|pixels|"
    r"feel|style|color|colors|font|fonts|animation|animations|visual|visually|preview|"
    r"mockup|spacing|contrast)\b",
    re.I,
)
DNA_POLISH_RE = re.compile(
    r"\b(?:polish|cleaner|tighter|better|tweak|tweaks|feel|vibe|vibes|crisp|crisper|"
    r"smooth|smoother|nudge|fix|refine|sharper|snappier)\b",
    re.I,
)
DNA_PARALLEL_RE = re.compile(
    r"\b(?:parallel|subagent|subagents|swarm|opus|gemini|codex|background|worker|workers|"
    r"multi-model|second opinion|delegate)\b",
    re.I,
)


def is_filler_phrase(phrase: str) -> bool:
    """Return True if phrase is conversational filler or lacks real builder substance."""
    norm = re.sub(r"\s+", " ", (phrase or "").strip().lower())
    if not norm or norm in BANNED_CATCHPHRASES:
        return True
    if norm in _CURATED_WEIGHTS:
        return False
    toks = _PHRASE_TOK_RE.findall(norm)
    if len(toks) < 2:
        return True
    if toks[0] in FILLER_WORDS or toks[-1] in FILLER_WORDS:
        return True
    non_filler = [t for t in toks if t not in FILLER_WORDS]
    if not non_filler:
        return True
    if len(toks) >= 3 and len(non_filler) < 2:
        return True
    return False


def extract_builder_phrases(text: str) -> set[str]:
    """Extract curated high-signal builder directives + substantive non-filler 2-3 word phrases."""
    if not text or not isinstance(text, str):
        return set()
    raw = text.strip()
    if len(raw) < 4 or CLI_OPENER_RE.match(raw) or SENSITIVE_HIGHLIGHT_RE.search(raw):
        return set()
    scrubbed = _PLACEHOLDER_RE.sub(" ", scrub_pii(raw))
    if SENSITIVE_HIGHLIGHT_RE.search(scrubbed):
        return set()

    found: set[str] = set()
    # 1. Curated high-signal builder/craft directives
    for canonical, pat, _ in CURATED_BUILDER_PATTERNS:
        if pat.search(scrubbed):
            found.add(canonical)

    # 2. Dynamic substantive 2-3 word n-grams (focus on natural human speech, skip huge pasted blobs)
    if len(scrubbed) <= 450 and not _is_code_or_path_heavy(scrubbed):
        for clause in _CLAUSE_SPLIT_RE.split(scrubbed[:320].lower()):
            toks = [t.strip("'-") for t in _PHRASE_TOK_RE.findall(clause)]
            toks = [t for t in toks if 2 <= len(t) <= 20 and any(ch.isalpha() for ch in t)]
            n_toks = len(toks)
            if n_toks < 2:
                continue
            for win in (2, 3):
                if n_toks < win:
                    continue
                for i in range(n_toks - win + 1):
                    gram = toks[i : i + win]
                    if gram[0] in FILLER_WORDS or gram[-1] in FILLER_WORDS:
                        continue
                    if len(set(gram)) < win:
                        continue
                    non_filler = [t for t in gram if t not in FILLER_WORDS]
                    if len(non_filler) < 2:
                        continue
                    has_craft = any(t in CRAFT_ACTION_WORDS for t in non_filler)
                    if not has_craft:
                        continue
                    phrase = " ".join(gram)
                    if phrase in BANNED_CATCHPHRASES or SENSITIVE_HIGHLIGHT_RE.search(phrase):
                        continue
                    found.add(phrase)
    return found


def _phrase_specificity_weight(phrase: str) -> float:
    if phrase in _CURATED_WEIGHTS:
        return _CURATED_WEIGHTS[phrase]
    toks = _PHRASE_TOK_RE.findall(phrase.lower())
    craft_hits = sum(1 for t in toks if t in CRAFT_ACTION_WORDS)
    return 0.85 + 0.18 * min(craft_hits, 2) + (0.15 if len(toks) >= 3 else 0.0)


def rank_builder_phrases(
    phrase_counts: dict[str, int] | collections.Counter[str],
    top_n: int = 5,
    min_count: int = 2,
) -> list[dict[str, Any]]:
    """Deduplicate overlapping phrases and rank by count * specificity_weight."""
    scored: list[tuple[float, int, str]] = []
    for raw_phrase, raw_cnt in (phrase_counts or {}).items():
        cnt = int(raw_cnt or 0)
        if cnt < min_count:
            continue
        phrase = re.sub(r"\s+", " ", str(raw_phrase or "").strip().lower())
        if not phrase or is_filler_phrase(phrase):
            continue
        if SENSITIVE_HIGHLIGHT_RE.search(phrase):
            continue
        weight = _phrase_specificity_weight(phrase)
        scored.append((cnt * weight, cnt, phrase))

    scored.sort(key=lambda item: (-item[0], -item[1], -len(item[2]), item[2]))

    picked: list[dict[str, Any]] = []
    picked_core: list[set[str]] = []
    for _, cnt, phrase in scored:
        if any(phrase in ex["phrase"] or ex["phrase"] in phrase for ex in picked):
            continue
        toks = set(_PHRASE_TOK_RE.findall(phrase))
        core = {t for t in toks if t not in FILLER_WORDS} or toks
        overlap = False
        for ex_core in picked_core:
            if _jaccard(core, ex_core) >= 0.50:
                overlap = True
                break
            if len(core) == 1 and len(ex_core) == 1 and core == ex_core:
                overlap = True
                break
        if overlap:
            continue
        picked.append({"phrase": phrase, "count": cnt})
        picked_core.append(core)
        if len(picked) >= top_n:
            break
    return picked


def empty_dna_counts() -> dict[str, int]:
    return {
        "total": 0,
        "directives": 0,
        "questions": 0,
        "visual": 0,
        "short_burst": 0,
        "long_spec": 0,
        "polish": 0,
        "parallel": 0,
    }


def accumulate_dna_counts(counts: dict[str, int], text: str, word_count: int | None = None) -> None:
    """Update raw Prompting DNA integer counters from a single human prompt."""
    t = (text or "").strip()
    if not t:
        return
    wc = int(word_count) if word_count is not None else len(t.split())
    counts["total"] = int(counts.get("total", 0)) + 1
    is_q = (
        t.rstrip().endswith("?")
        or ("?" in t and bool(DNA_QUESTION_START_RE.match(t)))
        or bool(DNA_BARE_QUESTION_RE.match(t.replace("\u2019", "'")))
    )
    if is_q:
        counts["questions"] = int(counts.get("questions", 0)) + 1
    else:
        counts["directives"] = int(counts.get("directives", 0)) + 1
    if DNA_VISUAL_RE.search(t):
        counts["visual"] = int(counts.get("visual", 0)) + 1
    if 1 <= wc <= 12:
        counts["short_burst"] = int(counts.get("short_burst", 0)) + 1
    if wc >= 80:
        counts["long_spec"] = int(counts.get("long_spec", 0)) + 1
    if DNA_POLISH_RE.search(t):
        counts["polish"] = int(counts.get("polish", 0)) + 1
    if DNA_PARALLEL_RE.search(t):
        counts["parallel"] = int(counts.get("parallel", 0)) + 1


def synthesize_dna(counts: dict[str, Any] | None) -> dict[str, Any]:
    """Compute Prompting DNA percentages and top 3 stat-backed trait chips."""
    c = counts or {}
    total = int(c.get("total") or 0)
    if total <= 0:
        return {
            "directive_pct": 0.0,
            "question_pct": 0.0,
            "visual_pct": 0.0,
            "short_burst_pct": 0.0,
            "long_spec_pct": 0.0,
            "polish_pct": 0.0,
            "parallel_pct": 0.0,
            "traits": [],
        }

    directives = int(c.get("directives") or 0)
    questions = int(c.get("questions") or 0)
    if directives + questions == 0:
        directives = total
    directive_pct = round(100.0 * directives / total, 1)
    question_pct = round(max(0.0, 100.0 - directive_pct), 1)
    visual_pct = round(100.0 * int(c.get("visual") or 0) / total, 1)
    short_burst_pct = round(100.0 * int(c.get("short_burst") or 0) / total, 1)
    long_spec_pct = round(100.0 * int(c.get("long_spec") or 0) / total, 1)
    polish_pct = round(100.0 * int(c.get("polish") or 0) / total, 1)
    parallel_pct = round(100.0 * int(c.get("parallel") or 0) / total, 1)

    candidates: list[tuple[float, str, str]] = []
    if directive_pct >= 55.0:
        candidates.append((directive_pct / 75.0, "Directives", f"{round(directive_pct)}%"))
    elif question_pct >= 45.0:
        candidates.append((question_pct / 65.0, "Questions", f"{round(question_pct)}%"))
    if visual_pct >= 5.0:
        candidates.append((visual_pct / 16.0, "Visual checks", f"{round(visual_pct)}%"))
    if short_burst_pct >= 20.0:
        candidates.append((short_burst_pct / 38.0, "Quick bursts", f"{round(short_burst_pct)}%"))
    if long_spec_pct >= 8.0:
        candidates.append((long_spec_pct / 16.0, "Deep specs", f"{round(long_spec_pct)}%"))
    if polish_pct >= 10.0:
        candidates.append((polish_pct / 26.0, "Polish passes", f"{round(polish_pct)}%"))
    if parallel_pct >= 4.0:
        candidates.append((parallel_pct / 12.0, "Parallel ops", f"{round(parallel_pct)}%"))

    candidates.sort(key=lambda item: (-item[0], item[1]))
    traits = [{"label": lbl, "value": val} for _, lbl, val in candidates[:3]]

    if len(traits) < 3:
        used = {t["label"] for t in traits}
        fallback_pool = [
            ("Directives", directive_pct),
            ("Questions", question_pct),
            ("Quick bursts", short_burst_pct),
            ("Visual checks", visual_pct),
            ("Polish passes", polish_pct),
            ("Parallel ops", parallel_pct),
            ("Deep specs", long_spec_pct),
        ]
        fallback_pool.sort(key=lambda item: (-item[1], item[0]))
        for lbl, pct in fallback_pool:
            if lbl in used or pct <= 0.0:
                continue
            traits.append({"label": lbl, "value": f"{round(pct)}%"})
            used.add(lbl)
            if len(traits) >= 3:
                break

    return {
        "directive_pct": directive_pct,
        "question_pct": question_pct,
        "visual_pct": visual_pct,
        "short_burst_pct": short_burst_pct,
        "long_spec_pct": long_spec_pct,
        "polish_pct": polish_pct,
        "parallel_pct": parallel_pct,
        "traits": traits,
    }


def _extract_voice(
    prompts: list[dict[str, Any]],
    human_sessions: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    source_prompts = prompts
    if not source_prompts and human_sessions:
        derived: list[dict[str, Any]] = []
        for sk, s in human_sessions.items():
            for ev in (s.get("events") or []):
                if ev.get("role") == "user" and (ev.get("text") or "").strip():
                    derived.append({
                        "text": ev["text"],
                        "words": len(ev["text"].split()),
                        "ts": ev.get("ts"),
                        "project": s.get("project", ""),
                        "session_key": sk,
                    })
        source_prompts = derived

    phrase_counts: collections.Counter[str] = collections.Counter()
    dna_counts = empty_dna_counts()
    word_counts: list[int] = []
    seen_prompt_norms: collections.Counter[str] = collections.Counter()

    for p in source_prompts:
        raw_t = p.get("text") or ""
        if not is_safe_human_prompt(raw_t):
            continue
        txt = scrub_pii(raw_t)
        wc = int(p.get("words") or len(txt.split()))
        word_counts.append(wc)
        accumulate_dna_counts(dna_counts, txt, wc)
        norm_p = _norm_key(txt)[:160]
        seen_prompt_norms[norm_p] += 1
        # Cap identical repeated prompts (e.g. test pings or pasted boilerplate) at 2 occurrences for phrase extraction
        if seen_prompt_norms[norm_p] <= 2:
            for ph in extract_builder_phrases(txt):
                phrase_counts[ph] += 1

    top_phrases = rank_builder_phrases(phrase_counts, top_n=12, min_count=2)
    dna = synthesize_dna(dna_counts)
    avg_words = round(sum(word_counts) / len(word_counts), 1) if word_counts else 0.0
    if word_counts:
        sw = sorted(word_counts)
        med_words = sw[len(sw) // 2]
    else:
        med_words = 0

    return {
        "total_prompts": dna_counts["total"],
        "avg_words": avg_words,
        "median_words": med_words,
        "phrases": top_phrases,
        "dna": dna,
        "_counts": dna_counts,
        "_phrase_counts": dict(phrase_counts.most_common(60)),
    }


# ---------------------------------------------------------------------------
# Public Entry Point: build_candidates
# ---------------------------------------------------------------------------

def build_candidates(
    sessions: dict[str, dict[str, Any]],
    prompts: list[dict[str, Any]],
    year: int,
    machine: str = "",
    seed: int | None = None,
) -> dict[str, Any]:
    """
    Build Stage-1 PII-scrubbed candidates.json from human-prompted, non-subagent sessions.
    """
    used_seed = _resolve_seed(seed)
    rng_arcs = random.Random(used_seed ^ 0xA1C0)
    rng_quotes = random.Random(used_seed ^ 0x070E)
    rng_asks = random.Random(used_seed ^ 0xA5C0)
    rng_mirror = random.Random(used_seed ^ 0x3170)

    all_sessions = sessions or {}
    human_sessions = {
        sk: s
        for sk, s in all_sessions.items()
        if s.get("has_human_prompt") and not s.get("is_subagent")
    }

    # Filter prompts belonging to known non-human or subagent sessions
    human_prompts: list[dict[str, Any]] = []
    for p in (prompts or []):
        sk = p.get("session_key") or ""
        if sk and sk in all_sessions and sk not in human_sessions:
            continue
        human_prompts.append(p)

    machines_list: list[str] = []
    if machine:
        machines_list.append(machine)
    for s in human_sessions.values():
        m = s.get("machine") or ""
        if m and m not in machines_list:
            machines_list.append(m)
    for p in human_prompts:
        m = p.get("machine") or ""
        if m and m not in machines_list:
            machines_list.append(m)

    arcs, arc_timelines = _extract_arcs(human_sessions, machine, rng=rng_arcs)
    quotes = _extract_quotes(human_prompts, human_sessions, machine, rng=rng_quotes)
    asks, ask_timelines = _extract_asks(human_sessions, machine, rng=rng_asks)
    mirror = _extract_mirror(human_prompts, human_sessions, rng=rng_mirror)
    voice = _extract_voice(human_prompts, human_sessions)

    timelines: dict[str, list[dict[str, Any]]] = {}
    timelines.update(arc_timelines)
    timelines.update(ask_timelines)

    return {
        "version": 7,
        "year": year,
        "seed": used_seed,
        "machines": machines_list,
        "arcs": arcs,
        "quotes": quotes,
        "asks": asks,
        "mirror": mirror,
        "voice": voice,
        "_timelines": timelines,
    }


# ---------------------------------------------------------------------------
# Multi-Machine Merge: merge_candidates
# ---------------------------------------------------------------------------

def merge_candidates(
    docs: list[dict[str, Any]],
    seed: int | None = None,
) -> dict[str, Any]:
    """Merge multiple per-machine candidates.json dicts cleanly, preserving _timelines."""
    used_seed = _resolve_seed(seed)
    rng_arcs = random.Random(used_seed ^ 0xA1C0)
    rng_quotes = random.Random(used_seed ^ 0x070E)
    rng_asks = random.Random(used_seed ^ 0xA5C0)
    rng_mirror = random.Random(used_seed ^ 0x3170)

    valid_docs = [d for d in (docs or []) if isinstance(d, dict)]
    if not valid_docs:
        return {
            "version": 7,
            "year": 2026,
            "seed": used_seed,
            "machines": [],
            "arcs": [],
            "quotes": [],
            "asks": [],
            "mirror": {"total_prompts": 0, "themes": [], "monthly_chapters": []},
            "voice": {
                "total_prompts": 0,
                "avg_words": 0.0,
                "median_words": 0,
                "phrases": [],
                "dna": synthesize_dna(empty_dna_counts()),
                "_counts": empty_dna_counts(),
            },
            "_timelines": {},
        }

    year = max(int(d.get("year") or 2026) for d in valid_docs)
    machines: list[str] = []
    for d in valid_docs:
        for m in (d.get("machines") or []):
            if m and m not in machines:
                machines.append(m)

    # Merge arcs + timelines
    arc_pairs: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    for d in valid_docs:
        tls = d.get("_timelines") or {}
        for arc in (d.get("arcs") or []):
            tl = tls.get(arc.get("id", ""), [])
            arc_pairs.append((arc, tl))
    arcs, arc_timelines = _select_top_arcs(arc_pairs, cap=14, rng=rng_arcs)

    # Merge quotes with re-applied month stratification
    all_quotes: list[dict[str, Any]] = []
    for d in valid_docs:
        all_quotes.extend(d.get("quotes") or [])
    quotes = _stratify_and_dedup_quotes(all_quotes, cap=36, rng=rng_quotes)

    # Merge asks + timelines
    ask_pairs: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    for d in valid_docs:
        tls = d.get("_timelines") or {}
        for ask in (d.get("asks") or []):
            tl = tls.get(ask.get("id", ""), [])
            ask_pairs.append((ask, tl))
    asks, ask_timelines = _select_top_asks(ask_pairs, cap=30, rng=rng_asks)

    # Merge mirror themes
    theme_acc: dict[str, dict[str, Any]] = {}
    merged_total_prompts = 0
    for d in valid_docs:
        m_obj = d.get("mirror") or {}
        doc_tp = int(m_obj.get("total_prompts") or 0)
        if doc_tp <= 0:
            doc_tp = sum(int(ch.get("prompts") or 0) for ch in (m_obj.get("monthly_chapters") or []))
        merged_total_prompts += doc_tp
        for t in (m_obj.get("themes") or []):
            tid = t.get("theme")
            if not tid:
                continue
            if tid not in theme_acc:
                theme_acc[tid] = {
                    "theme": tid,
                    "dimension": t.get("dimension") or _MIRROR_DIMENSIONS.get(tid, tid),
                    "label": t.get("label") or tid,
                    "weeks": set(t.get("weeks") or []),
                    "fallback_weeks_seen": int(t.get("weeks_seen") or 0),
                    "prompt_count": int(t.get("prompt_count") or 0),
                    "sample_quotes": list(t.get("sample_quotes") or []),
                }
            else:
                acc = theme_acc[tid]
                acc["prompt_count"] += int(t.get("prompt_count") or 0)
                if t.get("weeks"):
                    acc["weeks"].update(t["weeks"])
                else:
                    acc["fallback_weeks_seen"] = max(acc["fallback_weeks_seen"], int(t.get("weeks_seen") or 0))
                acc["sample_quotes"].extend(t.get("sample_quotes") or [])

    if merged_total_prompts <= 0 and theme_acc:
        merged_total_prompts = max(acc["prompt_count"] for acc in theme_acc.values())

    merged_themes: list[dict[str, Any]] = []
    for tid, acc in theme_acc.items():
        weeks_sorted = sorted(acc["weeks"])
        weeks_seen = len(weeks_sorted) if weeks_sorted else acc["fallback_weeks_seen"]
        # Dedup sample quotes preferring distinct dates (rotate with rng when > 3)
        sample_pool = list(acc["sample_quotes"])
        if len(sample_pool) > 3:
            rng_mirror.shuffle(sample_pool)
        dedup_samples: list[str] = []
        seen_norms: set[str] = set()
        seen_dates: set[str] = set()
        for sq in sample_pool:
            nk = _norm_key(sq)
            if nk in seen_norms:
                continue
            date_prefix = sq.split(":", 1)[0].strip() if ":" in sq else ""
            if date_prefix and date_prefix in seen_dates and len(sample_pool) > 3:
                continue
            seen_norms.add(nk)
            if date_prefix:
                seen_dates.add(date_prefix)
            dedup_samples.append(sq)
            if len(dedup_samples) >= 3:
                break
        if len(dedup_samples) < 3:
            for sq in sample_pool:
                nk = _norm_key(sq)
                if nk in seen_norms:
                    continue
                seen_norms.add(nk)
                dedup_samples.append(sq)
                if len(dedup_samples) >= 3:
                    break
        cnt = acc["prompt_count"]
        pct_of_prompts = round(100.0 * cnt / max(merged_total_prompts, 1), 1)
        w_word = "week" if weeks_seen == 1 else "weeks"
        p_word = "prompt" if cnt == 1 else "prompts"
        merged_themes.append({
            "id": "",
            "theme": tid,
            "dimension": acc["dimension"],
            "label": acc["label"],
            "weeks_seen": weeks_seen,
            "weeks": weeks_sorted,
            "prompt_count": cnt,
            "pct_of_prompts": pct_of_prompts,
            "sample_quotes": dedup_samples,
            "evidence": f"{cnt} {p_word} ({pct_of_prompts}%) across {weeks_seen} distinct {w_word}.",
        })
    merged_themes.sort(
        key=lambda t: (t["weeks_seen"] >= 3, t["weeks_seen"], t["prompt_count"]),
        reverse=True,
    )
    final_merged_themes: list[dict[str, Any]] = []
    for idx, th in enumerate(merged_themes[:8], 1):
        item = dict(th)
        item["id"] = f"mirror-{idx:02d}"
        final_merged_themes.append(item)

    # Merge monthly chapters
    ch_acc: dict[str, dict[str, Any]] = {}
    for d in valid_docs:
        m_obj = d.get("mirror") or {}
        for ch in (m_obj.get("monthly_chapters") or []):
            mo = ch.get("month")
            if not mo:
                continue
            p_cnt = int(ch.get("prompts") or 0)
            if mo not in ch_acc:
                ch_acc[mo] = {
                    "prompts": p_cnt,
                    "proj_scores": collections.Counter(),
                    "best_vibe": ch.get("dominant_vibe") or "Steady Building",
                    "best_vibe_weight": p_cnt,
                }
            else:
                ch_acc[mo]["prompts"] += p_cnt
                if p_cnt > ch_acc[mo]["best_vibe_weight"]:
                    ch_acc[mo]["best_vibe"] = ch.get("dominant_vibe") or ch_acc[mo]["best_vibe"]
                    ch_acc[mo]["best_vibe_weight"] = p_cnt
            for rank, proj in enumerate(ch.get("top_projects") or []):
                if proj:
                    ch_acc[mo]["proj_scores"][proj] += max(1, 3 - rank) * max(1, p_cnt)

    merged_chapters = [
        {
            "month": mo,
            "prompts": info["prompts"],
            "top_projects": [name for name, _ in info["proj_scores"].most_common(3)],
            "dominant_vibe": info["best_vibe"],
        }
        for mo, info in sorted(ch_acc.items())
    ]

    # Merge voice (top non-filler builder phrases + DNA percentages)
    merged_voice_phrases: collections.Counter[str] = collections.Counter()
    merged_dna_counts = empty_dna_counts()
    voice_word_weighted_sum = 0.0
    voice_word_total = 0
    voice_med_weighted = 0.0
    for d in valid_docs:
        v_obj = d.get("voice") or {}
        if not isinstance(v_obj, dict):
            continue
        raw_pc = v_obj.get("_phrase_counts")
        if isinstance(raw_pc, dict) and raw_pc:
            for ph, cnt in raw_pc.items():
                if ph:
                    merged_voice_phrases[str(ph).strip().lower()] += int(cnt or 0)
        else:
            for item in (v_obj.get("phrases") or []):
                if isinstance(item, dict) and item.get("phrase"):
                    merged_voice_phrases[str(item["phrase"]).strip().lower()] += int(item.get("count") or 0)
        vc = v_obj.get("_counts")
        if isinstance(vc, dict) and int(vc.get("total") or 0) > 0:
            for k in merged_dna_counts:
                merged_dna_counts[k] += int(vc.get(k) or 0)
            v_tot = int(vc.get("total") or 0)
        else:
            v_tot = int(v_obj.get("total_prompts") or 0)
            v_dna = v_obj.get("dna") or {}
            if v_tot > 0 and isinstance(v_dna, dict):
                merged_dna_counts["total"] += v_tot
                d_cnt = int(round(v_tot * float(v_dna.get("directive_pct") or 0.0) / 100.0))
                merged_dna_counts["directives"] += d_cnt
                merged_dna_counts["questions"] += max(0, v_tot - d_cnt)
                for ck, pk in (
                    ("visual", "visual_pct"),
                    ("short_burst", "short_burst_pct"),
                    ("long_spec", "long_spec_pct"),
                    ("polish", "polish_pct"),
                    ("parallel", "parallel_pct"),
                ):
                    merged_dna_counts[ck] += int(round(v_tot * float(v_dna.get(pk) or 0.0) / 100.0))
        if v_tot > 0:
            voice_word_total += v_tot
            voice_word_weighted_sum += float(v_obj.get("avg_words") or 0.0) * v_tot
            voice_med_weighted += float(v_obj.get("median_words") or 0.0) * v_tot

    merged_voice = {
        "total_prompts": merged_dna_counts["total"],
        "avg_words": round(voice_word_weighted_sum / voice_word_total, 1) if voice_word_total else 0.0,
        "median_words": int(round(voice_med_weighted / voice_word_total)) if voice_word_total else 0,
        "phrases": rank_builder_phrases(merged_voice_phrases, top_n=12, min_count=2),
        "dna": synthesize_dna(merged_dna_counts),
        "_counts": merged_dna_counts,
        "_phrase_counts": dict(merged_voice_phrases.most_common(60)),
    }

    merged_timelines: dict[str, list[dict[str, Any]]] = {}
    merged_timelines.update(arc_timelines)
    merged_timelines.update(ask_timelines)

    return {
        "version": 7,
        "year": year,
        "seed": used_seed,
        "machines": machines,
        "arcs": arcs,
        "quotes": quotes,
        "asks": asks,
        "mirror": {
            "total_prompts": merged_total_prompts,
            "themes": final_merged_themes,
            "monthly_chapters": merged_chapters,
        },
        "voice": merged_voice,
        "_timelines": merged_timelines,
    }


# ---------------------------------------------------------------------------
# Stage-2 Offline Inspector: inspect_candidate
# ---------------------------------------------------------------------------

def inspect_candidate(target_id: str, candidates_doc: dict[str, Any]) -> str:
    """
    Format a clean, 100% PII-scrubbed ~12-line timestamped report for any arc, ask, or quote ID.
    Works 100% offline using candidates.json (including merged multi-machine candidates).
    """
    needle = (target_id or "").strip().lower()
    doc = candidates_doc or {}
    timelines = doc.get("_timelines") or {}

    # 1. Search arcs
    for arc in (doc.get("arcs") or []):
        aid = str(arc.get("id") or "")
        if aid.lower() == needle:
            tl = timelines.get(aid) or []
            lines = [
                f"=== {aid} (Wildest Rabbit Hole) ===",
                f"Machine: {arc.get('machine') or 'local'} | Project: {arc.get('project') or '(none)'} | Harness: {arc.get('harness') or '(unknown)'}",
                f"Date: {arc.get('date') or '?'} | Window: {arc.get('start') or '?'} - {arc.get('end') or '?'} ({arc.get('minutes', 0)} min)",
                (
                    f"Stats: {arc.get('human_prompts', 0)} human prompts | "
                    f"{arc.get('total_turns', 0)} total turns | "
                    f"{arc.get('tool_calls', 0)} tool calls | "
                    f"drift={arc.get('drift', 0)} | score={arc.get('score', 0)}"
                ),
            ]
            files = arc.get("files") or []
            if files:
                lines.append("Files: " + ", ".join(scrub_pii(str(f)) for f in files[:8]))
            lines.append(f'Opening: "{scrub_pii(arc.get("opening", ""))}"')
            lines.append(f'Finale:  "{scrub_pii(arc.get("finale", ""))}"')
            if tl:
                lines.append(f"--- Timeline ({len(tl)} beats) ---")
                for beat in tl[:12]:
                    role_tag = "USER" if beat.get("role") == "user" else "ASST"
                    tcnt = int(beat.get("tools_count") or 0)
                    t_suffix = f" ({tcnt} tools)" if tcnt else ""
                    txt = scrub_pii(beat.get("text", ""))
                    lines.append(f"[{beat.get('ts', '--:--')}] {role_tag}{t_suffix}: {txt}")
            else:
                pivots = arc.get("pivots") or []
                if pivots:
                    lines.append("--- Pivots ---")
                    for pv in pivots:
                        lines.append(f"  - {scrub_pii(pv)}")
            return "\n".join(lines)

    # 2. Search asks
    for ask in (doc.get("asks") or []):
        aid = str(ask.get("id") or "")
        if aid.lower() == needle:
            tl = timelines.get(aid) or []
            lines = [
                f"=== {aid} (Dumbest Ask — {ask.get('kind') or 'unknown'}) ===",
                f"Machine: {ask.get('machine') or 'local'} | Project: {ask.get('project') or '(none)'} | Date: {ask.get('date_label') or ask.get('ts') or '?'}",
                f"Gap: {ask.get('gap_min', 0)} min | Score: {ask.get('score', 0)}",
                f'Ask:        "{scrub_pii(ask.get("ask", ""))}"',
            ]
            if ask.get("reply_gist"):
                lines.append(f'Reply gist: "{scrub_pii(ask.get("reply_gist", ""))}"')
            if ask.get("followup"):
                lines.append(f'Follow-up:  "{scrub_pii(ask.get("followup", ""))}"')
            if tl:
                lines.append(f"--- Timeline ({len(tl)} beats) ---")
                for beat in tl[:12]:
                    role_tag = "USER" if beat.get("role") == "user" else "ASST"
                    tcnt = int(beat.get("tools_count") or 0)
                    t_suffix = f" ({tcnt} tools)" if tcnt else ""
                    txt = scrub_pii(beat.get("text", ""))
                    lines.append(f"[{beat.get('ts', '--:--')}] {role_tag}{t_suffix}: {txt}")
            return "\n".join(lines)

    # 3. Search quotes
    for q in (doc.get("quotes") or []):
        qid = str(q.get("id") or "")
        if qid.lower() == needle:
            q_kind = q.get("kind") or "wit"
            lines = [
                f"=== {qid} (Real Quote Candidate — {q_kind}) ===",
                f"Machine: {q.get('machine') or 'local'} | Project: {q.get('project') or '(none)'} | Date: {q.get('date_label') or q.get('ts') or '?'} | Score: {q.get('score', 0)}",
            ]
            if q.get("before"):
                lines.append(f'Before: "{scrub_pii(q.get("before", ""))}"')
            lines.append(f'Quote:  "{scrub_pii(q.get("text", ""))}"')
            return "\n".join(lines)

    # 4. Search mirror themes (by mirror-01..08, theme key, or dimension)
    mirror_obj = doc.get("mirror") or {}
    mirror_themes = mirror_obj.get("themes") or []
    for idx, th in enumerate(mirror_themes, 1):
        if not isinstance(th, dict):
            continue
        mid = str(th.get("id") or f"mirror-{idx:02d}")
        tkey = str(th.get("theme") or "")
        tdim = str(th.get("dimension") or _MIRROR_DIMENSIONS.get(tkey, tkey))
        if needle in {mid.lower(), tkey.lower(), tdim.lower()}:
            pct = th.get("pct_of_prompts")
            pct_str = f" ({pct}% of prompts)" if pct is not None else ""
            lines = [
                f"=== {mid} (Mirror Theme — {tdim or 'pattern'}) ===",
                f"Label: {th.get('label') or tkey or mid} | Theme: {tkey or '(unknown)'}",
                f"Stats: {th.get('prompt_count', 0)} prompts{pct_str} across {th.get('weeks_seen', 0)} distinct weeks",
            ]
            weeks = th.get("weeks") or []
            if weeks:
                wk_preview = ", ".join(str(w) for w in weeks[:8])
                if len(weeks) > 8:
                    wk_preview += f" (+{len(weeks) - 8} more)"
                lines.append(f"Weeks: {wk_preview}")
            if th.get("evidence"):
                lines.append(f"Evidence: {scrub_pii(str(th['evidence']))}")
            samples = th.get("sample_quotes") or []
            if samples:
                lines.append(f"--- Sample Quotes ({len(samples)}) ---")
                for sq in samples[:5]:
                    lines.append(f"  - {scrub_pii(str(sq))}")
            return "\n".join(lines)

    # 5. Inspect voice / prompting DNA summary
    if needle in {"voice", "dna", "prompting_dna"}:
        voice_obj = doc.get("voice") or {}
        if isinstance(voice_obj, dict) and voice_obj:
            dna = voice_obj.get("dna") or {}
            lines = [
                "=== voice (Prompting DNA & Signature Directives) ===",
                (
                    f"Prompts: {voice_obj.get('total_prompts', 0)} | "
                    f"Avg words: {voice_obj.get('avg_words', 0)} | "
                    f"Median words: {voice_obj.get('median_words', 0)}"
                ),
                (
                    f"DNA: {dna.get('directive_pct', 0)}% directives | "
                    f"{dna.get('question_pct', 0)}% questions | "
                    f"{dna.get('visual_pct', 0)}% visual | "
                    f"{dna.get('short_burst_pct', 0)}% short bursts | "
                    f"{dna.get('polish_pct', 0)}% polish | "
                    f"{dna.get('parallel_pct', 0)}% parallel"
                ),
            ]
            phrases = voice_obj.get("phrases") or []
            if phrases:
                lines.append(f"--- Top Builder Phrases ({len(phrases)}) ---")
                for item in phrases[:12]:
                    lines.append(f'  - "{scrub_pii(str(item.get("phrase", "")))}" (x{item.get("count", 0)})')
            return "\n".join(lines)

    # Not found — list available IDs cleanly
    arc_ids = [str(a.get("id", "")) for a in (doc.get("arcs") or []) if a.get("id")]
    ask_ids = [str(a.get("id", "")) for a in (doc.get("asks") or []) if a.get("id")]
    q_ids = [str(q.get("id", "")) for q in (doc.get("quotes") or []) if q.get("id")]
    m_ids = [
        str(th.get("id") or f"mirror-{i:02d}")
        for i, th in enumerate(mirror_themes, 1)
        if isinstance(th, dict)
    ]
    return (
        f"Candidate '{target_id}' not found.\n"
        f"Available arcs ({len(arc_ids)}): {', '.join(arc_ids) or '(none)'}\n"
        f"Available asks ({len(ask_ids)}): {', '.join(ask_ids) or '(none)'}\n"
        f"Available quotes ({len(q_ids)}): {', '.join(q_ids[:15])}{'…' if len(q_ids) > 15 else ''}\n"
        f"Available mirror ({len(m_ids)}): {', '.join(m_ids) or '(none)'}"
    )
