---
name: agent-wrapped
description: >
  Generate a 100% local, zero-dependency Spotify Wrapped ("Agent Wrapped 2026 — Holiday Edition")
  from the user's own coding-agent logs (Claude Code, Codex CLI, Antigravity / Gemini CLI, T3 Code,
  OpenCode, Cursor, Cline & Roo Code, Aider, Pi & OpenClaw) and local git repos. Never uploads or
  sends data anywhere. Use whenever the user asks for "my agent wrapped", "coding wrapped",
  "2026 wrapped", "recap my AI usage", or "unwrap my year".
---

# Agent Wrapped 2026 — Holiday Edition

Generate an interactive, 100% local **Spotify Wrapped** story deck summarizing the user's year with their AI coding agents — told over 12 slides by 12 anime Christmas elves ("12 Days of Agent Wrapped"), featuring:
- A bespoke holiday cover stamp and honest log coverage reporting
- Verified personal stories from the user's real chats (**Slide 9: 3-step interactive Tea reveal** with a `#1 Winner` + `2 Runner-Ups` for Dumbest Ask, Wildest Rabbit Hole, and Hard-Hitting Quote of the Year)
- A **3-step interactive Look in the Mirror** drill-in with 3 distinct builder insights (Slide 10) and a wax-sealed holiday note (Slide 11)
- A full-year `52 × 7` heatmap (no logs vs quiet vs active days) and hands-on vs background agent hours
- A 1-click **Hide Repos** (`H`) privacy switch, built-in 3-song Christmas lo-fi jukebox (`M`), 1-click **Save PNG** (`S`), and the **Share to X** 4:5 Share Card Studio with selectable elf & hangout scenes (Slide 12).

## Supported Harnesses (9 + Local Git)
1. **Claude Code**
2. **Codex CLI**
3. **Antigravity / Gemini CLI**
4. **T3 Code**
5. **OpenCode**
6. **Cursor**
7. **Cline & Roo Code**
8. **Aider**
9. **Pi & OpenClaw**

## Privacy Guarantee
- Everything runs **100% locally** via Python 3 standard library (`scripts/scan.py`, `scripts/juicy.py`, `scripts/build_wrapped.py`).
- Never upload logs, prompts, or repo names anywhere. Never print secrets, tokens, or raw `.env`/credential files.
- `candidates.json`, `wrapped_data.json`, and `anecdotes.json` are temporary working files containing scrubbed prompt samples and local stats. Read them locally, never paste raw dumps externally, and **delete all three temporary JSON files** as soon as the HTML deck is built.

---

## End-to-End Workflow (Execute Autonomously)

Run all commands from this skill's directory. Do not pause to ask the user routine questions — scan, inspect, curate, verify, build, clean up, and present the finished deck directly.

### Step 1: Check Environments, Timezone & Scan Logs (Always Fresh, Never Cached)

Always run a fresh scan — **never** reuse an old `wrapped_data.json`, `candidates.json`, or `anecdotes.json` from a prior run. Every scan automatically generates a fresh per-run seed so reruns surface new variety across secondary candidates and mirror evidence.

Before running `scan.py`, do three quick local checks:

1. **Multi-machine & linked environments (T3 Code, SSH, etc.):**
   - If you are running inside **T3 Code** with linked/peer environments (or have T3 linked-environment tools available, or `scan.py` reports `linked_environments_count > 0` on stderr), **scan every reachable linked environment** instead of only the current box!
   - If the user has other dev machines reachable from here (e.g. via T3 linked environments or configured SSH hosts) and you have access to run commands on them, run `scripts/scan.py` on each reachable machine (using the same `--tz` flag), copy their `*.json` + `*_candidates.json` files back to one machine, and merge them with `--merge` and `--merge-candidates` below. Delete the remote and local temp JSONs when finished.
   - If other linked environments are offline or unreachable from here, continue with what is reachable and clearly tell the user in the final recap which machines were included vs unreachable.

2. **Host timezone check (especially on UTC cloud devboxes/servers):**
   - Check `date +%Z` (or `meta.host_is_utc` in `wrapped_data.json`). If this machine runs on **UTC**, infer the user's real local timezone (e.g. from recent git commit offsets `git log -1 --format=%ai`, shell profile/env, or prior chat context) and pass `--tz <IANA_TZ>` (e.g. `--tz America/Los_Angeles`) so peak hours and late-night stats reflect their actual clock instead of UTC.

3. **Custom folders & secondary accounts:**
   - Numbered/named multi-account dirs (`~/.codex2`, `~/.codex-work`, `~/.claude2`, etc.) are **auto-discovered** and deduplicated automatically.
   - Quickly check `ls ~` for any custom top-level project, archive, backup, or synced folders outside the defaults (`~/Projects`, `~/code`, `~/dev`, `~/src`, `~/workspace`, `~/repos`, `~/git` — such as `~/Documents` or a custom sync folder) and inspect them for:
     - nested `.git` repos -> pass each folder via `--extra-git-root /path/to/folder`
     - mirrored or archived Claude Code `.jsonl` session trees -> pass each folder via `--extra-claude-dir /path/to/claude-mirror` (sessions are deduplicated by session ID and message UUID, so overlapping mirrors never double-count)
     - additional Codex session dirs outside `~/.codex*` -> pass via `--extra-codex-dir /path/to/codex-dir`.

Never touch external/unmounted drives or system directories.

**Single machine:**
```bash
python3 scripts/scan.py \
  --year 2026 \
  --out wrapped_data.json \
  --candidates-out candidates.json
```

Optional flags:
- `--tz America/Los_Angeles` (or `Pacific`, `Eastern`, `-08:00`) when running on a UTC server/devbox so hourly and late-night stats match the user's local clock. When merging multiple machines, use the same `--tz` everywhere.
- `--extra-git-root /path/to/code` (repeatable) if the user's repos live outside `~/Projects`, `~/code`, `~/dev`, `~/src`, `~/workspace`, or `~/repos`.
- `--extra-claude-dir /path/to/claude-mirror` (repeatable) if the user has synced/archived Claude Code `.jsonl` session mirrors outside `~/.claude*`.
- `--extra-codex-dir /path/to/codex-mirror` (repeatable) if the user has additional Codex session folders outside `~/.codex*` and `~/.codex-t3/*`.
- `--project-aliases aliases.json` (optional JSON `{"alt-folder": "CanonicalName"}`) to merge turns from differently named clones alongside automatic git root-commit grouping.
- `--include-graveyard-names` to include raw 1-day project folder names in Slide 7's graveyard (omitted by default so private/client folder names never slip onto a slide without opt-in).
- `--author-email you@example.com` (repeatable) if the user committed under additional git author emails.
- `--seed N` only when you need an exact reproducible candidate ordering.

**Multi-machine / linked environments (laptop + desktop + dev server):**
Run the scan on each reachable machine (passing the same `--tz` on UTC servers), copy the JSONs onto one machine, and merge them so commits, sessions, overlapping active hours, coverage spans, and candidates are cleanly deduplicated:
```bash
# On each reachable machine / linked environment:
python3 scripts/scan.py --year 2026 --tz America/Los_Angeles --out machine1.json --candidates-out machine1_candidates.json
python3 scripts/scan.py --year 2026 --tz America/Los_Angeles --out machine2.json --candidates-out machine2_candidates.json

# Merge stats + candidates on one machine:
python3 scripts/scan.py \
  --merge machine1.json machine2.json \
  --out wrapped_data.json \
  --merge-candidates machine1_candidates.json machine2_candidates.json \
  --candidates-out candidates.json
```

---

### Step 2: Curate Top-3 Tea + Wisdom Quote + Mirror (`anecdotes.json`)

Read `candidates.json` locally (~20–35 KB, strictly PII-scrubbed, human-prompted non-subagent sessions only). It gives you five pre-scored pools:
- **`arcs`** (`arc-01`..`arc-14`): wildest rabbit-hole sittings scored by casual opening × turn depth × topic drift × file sprawl × late-night finish.
- **`quotes`** (`q-01`..`q-36`): month-stratified, project-diverse verbatim prompts tagged `"kind": "wisdom" | "wit"`, prioritizing hard-hitting builder wisdom, philosophy, and taste conviction over micro-edits.
- **`asks`** (`ask-01`..`ask-30`): micro-arcs stratified across `self_own`, `reality_check`, and `late_naive` 2 AM questions.
- **`mirror`**: top `8` longitudinal multi-week themes (`id`: `mirror-01`..`mirror-08`, distinct psychological/working-style `dimension`, `weeks_seen`, `prompt_count`, `pct_of_prompts`, dated `sample_quotes`) plus `monthly_chapters`.
- **`voice`**: top `12` non-filler recurring builder phrases (with exact prompt counts) plus Prompting DNA percentages (`directive_pct`, `visual_pct`, `short_burst_pct`, `polish_pct`, `parallel_pct`, `traits`) for Slide 6.

Follow these rules strictly:

1. **Shortlist & Mandatory `--inspect` Verification:**
   Shortlist the **top 4–5 candidates per category** from `candidates.json`, and run `--inspect` on **every finalist you plan to cite** (both winners and runner-ups, plus your 3 chosen Mirror themes!) before writing a single word:
   ```bash
   python3 scripts/scan.py --inspect arc-01 --candidates candidates.json
   python3 scripts/scan.py --inspect ask-01 --candidates candidates.json
   python3 scripts/scan.py --inspect q-01 --candidates candidates.json
   python3 scripts/scan.py --inspect mirror-01 --candidates candidates.json
   ```
   Every timestamp, duration, turn count, file, and twist you write MUST come directly from `--inspect` output. Never invent or guess details.

2. **Hard-Hitting Quote of the Year Rule (`unhinged_quote.winner`):**
   - `unhinged_quote.winner` MUST be a **hard-hitting, share-worthy builder wisdom / engineering philosophy / product-taste / perspective quote** — copied **word-for-word verbatim** from `candidates.json`!
   - Look at `"kind": "wisdom"` candidates first. Ask yourself: *"Would the user be genuinely proud to post this quote on X as their signature 2026 line?"*
   - **NEVER** pick a pedantic micro-edit, bug nitpick, pixel/sprite/padding tweak, hardware cable errand, or routine task instruction as the Quote of the Year! Funny/quirky asks belong in `dumbest_ask` or `runner_ups`, not as the headline wisdom quote.
   - Both `winner.quote` AND both `runner_ups[].quote` MUST be **word-for-word verbatim** from `candidates.json` (zero paraphrasing, zero fabricated wording).

3. **Richer Storytelling Prose Rule:**
   - **Each `#1 winner` (`dumbest_ask.winner.body`, `rabbit_hole.winner.body`):** Write vivid, witty, specific **2–4 sentence storytelling prose** (`180–320 chars`, max `360 chars`). Include exact timestamps, turn counts, the twist, and the human reaction — **NEVER** write a terse 1-line consultant blurb!
   - **Each `runner_up` (`runner_ups[].body`):** Write **1–2 crisp, punchy sentences** (`80–150 chars`, max `180 chars`) that still land the joke or arc cleanly on its own.
   - **Titles (`winner.title`, `runner_ups[].title`, `mirror_insights[].title`, `hidden_superpower.title`):** Punchy, specific, `<= 68 chars`.
   - **Quotes & Context:** `winner.quote` `<= 190 chars`, `runner_ups[].quote` `<= 170 chars`, `context` `<= 150 chars`.

4. **3 Distinct Mirror Insights Rule (`mirror_insights` for Slide 10):**
   - Write an array of **3 genuinely distinct insights** for Slide 10's 3-step Mirror drill-in — **NEVER 3 paraphrases of the same observation!**
   - Pick **3 different `dimension` axes** from `candidates.json`'s `mirror.themes` (inspecting `mirror-01`..`mirror-08` via `--inspect`) combined with `wrapped_data.json`:
     1. **Insight 1 — Your hidden superpower / craft instinct** (e.g., taste calibration, last-5% polish, visual verification)
     2. **Insight 2 — How you actually solve hard problems or leverage agents** (e.g., multi-model orchestration, parallel delegation, ruthless scope clarity)
     3. **Insight 3 — A quiet personal pattern / creative habit you probably don't notice** (e.g., comeback persistence, midnight rhythm, building/shipping for others)
   - Each insight gets rich, warm, observant **2–4 sentence storytelling prose (`170–310 chars`, max `340 chars`)** grounded in real dates, week counts, prompt percentages, or habits from `mirror.themes` + `wrapped_data.json`, plus an optional short `kicker` (`<= 36 chars`), punchy `title` (`<= 68 chars`), and **exactly 3** crisp 2–3 word `traits`.
   - Keep `hidden_superpower` optional or matching `mirror_insights[0]` (body `<= 240 chars` if included) for backwards compatibility.

5. **Optional Prompting DNA Upgrade (`prompting_dna` for Slide 6):**
   - Inspect `candidates.json["voice"]` (or run `--inspect voice --candidates candidates.json`) alongside `wrapped_data.json["personality"]`.
   - Pick **4–5 genuinely insightful signature commands/directives** with real counts (e.g., `"look at my screen"`, `"make it feel"`, `"in parallel"`, `"strip it down"`, `"ship it"`) plus a crisp 2–5 word `note` on what each reveals — **NEVER** conversational filler like `"yeah"`, `"so"`, `"um"`, `"actually"`, `"can you"`, `"okay so"`, or `"i think"`.
   - Add an optional sharp 2–4 word `style_title` (`<= 40 chars`) and a punchy 1-sentence `roast` (`<= 140 chars`) capturing how they steer agents. (If omitted, Slide 6 renders cleanly from `personality.catchphrases` + `personality.dna`.)

6. **Freshness on Reruns (Never Hardcode!):**
   - **NEVER** reuse a previous `anecdotes.json` or hardcode canned winners/runner-ups.
   - If a previous `agent-wrapped-*.html` already exists in the folder, deliberately inspect fresh candidate IDs and vary the runner-ups and storytelling framing so every rerun feels alive and surfaces new gems from the user's year.

7. **3 Strict Privacy & Quality Gates (100% X-Safe):**
   - **Gate 1 — 100% True:** Every timestamp, duration, turn count, and plot twist matches `--inspect`, and every quote (winner + both runner-ups) is word-for-word verbatim from `candidates.json`.
   - **Gate 2 — Lands Without Context:** A stranger scrolling X gets the wit, the chaos, or the wisdom immediately with zero private backstory.
   - **Gate 3 — 100% X-Safe / Zero PII:** Even though `scripts/juicy.py` scrubs obvious PII, **you** manually veto every single word:
     - Zero secrets, tokens, API keys, emails, phone numbers, IP addresses, or private URLs.
     - Zero street addresses, mortgages, loans, salaries, net worth, investments, or personal finances.
     - Zero real names, family/relationship details, health/medical, legal, employer/client names, or private internal handles / private infrastructure hostnames.
     - Stick strictly to fun, screenshot-safe moments about coding, AI, design, hardware, craft, and building things. If unsure about any candidate, skip it and pick the next clean one.

8. **Write `anecdotes.json` using the exact v7 Top-3 + 3-Step Mirror Schema:**
   Include `"source_id"` on every winner, every runner-up, and every `mirror_insights` entry so `build_wrapped.py` verifies every single pointer and verbatim quote:
   ```json
   {
     "dumbest_ask": {
       "winner": {
         "source_id": "ask-01",
         "title": "Punchy headline (<= 68 chars)",
         "body": "Vivid 2–4 sentence story (180–320 chars) with real timestamp, what went wrong, and the exact human punchline."
       },
       "runner_ups": [
         {
           "source_id": "ask-02",
           "title": "Runner-up #1 headline (<= 68 chars)",
           "body": "Crisp 1–2 sentence mini-story (80–150 chars)."
         },
         {
           "source_id": "ask-03",
           "title": "Runner-up #2 headline (<= 68 chars)",
           "body": "Crisp 1–2 sentence mini-story (80–150 chars)."
         }
       ]
     },
     "rabbit_hole": {
       "winner": {
         "source_id": "arc-01",
         "title": "Punchy arc headline (<= 68 chars)",
         "body": "Vivid 2–4 sentence story (180–320 chars) tracing the innocent opening, turn count/hours, wild pivots, and finale."
       },
       "runner_ups": [
         {
           "source_id": "arc-02",
           "title": "Runner-up #1 arc headline (<= 68 chars)",
           "body": "Crisp 1–2 sentence mini-arc (80–150 chars)."
         },
         {
           "source_id": "arc-03",
           "title": "Runner-up #2 arc headline (<= 68 chars)",
           "body": "Crisp 1–2 sentence mini-arc (80–150 chars)."
         }
       ]
     },
     "unhinged_quote": {
       "winner": {
         "source_id": "q-01",
         "quote": "Word-for-word hard-hitting builder wisdom quote from candidates.json (<= 190 chars).",
         "context": "Specific timestamp & moment when they dropped this line (<= 150 chars)."
       },
       "runner_ups": [
         {
           "source_id": "q-02",
           "quote": "Word-for-word runner-up quote #1 from candidates.json (<= 170 chars).",
           "context": "Brief moment/timestamp (<= 150 chars)."
         },
         {
           "source_id": "q-03",
           "quote": "Word-for-word runner-up quote #2 from candidates.json (<= 170 chars).",
           "context": "Brief moment/timestamp (<= 150 chars)."
         }
       ]
     },
     "mirror_insights": [
       {
         "source_id": "mirror-01",
         "kicker": "What you don't notice",
         "title": "Hidden superpower / craft instinct (<= 68 chars)",
         "body": "Warm, observant 2–4 sentence insight (170–310 chars, max 340) grounded in real dates, week counts, or habits from mirror.themes + wrapped_data.json.",
         "traits": ["Trait One", "Trait Two", "Trait Three"]
       },
       {
         "source_id": "mirror-02",
         "kicker": "How you solve hard problems",
         "title": "Distinct problem-solving or agent-leverage insight (<= 68 chars)",
         "body": "Distinct 2–4 sentence insight (170–310 chars, max 340) from a different mirror dimension showing how they orchestrate models, cut scope, or debug.",
         "traits": ["Trait One", "Trait Two", "Trait Three"]
       },
       {
         "source_id": "mirror-03",
         "kicker": "Your quiet builder rhythm",
         "title": "Distinct personal pattern or creative habit (<= 68 chars)",
         "body": "Distinct 2–4 sentence insight (170–310 chars, max 340) from a third mirror dimension capturing a quiet rhythm or comeback habit they probably overlook.",
         "traits": ["Trait One", "Trait Two", "Trait Three"]
       }
     ],
     "hidden_superpower": {
       "source_id": "mirror-01",
       "title": "Optional backwards-compat copy matching mirror_insights[0] (<= 68 chars)",
       "body": "Optional concise summary matching mirror_insights[0] (<= 240 chars).",
       "traits": ["Trait One", "Trait Two", "Trait Three"]
     },
     "prompting_dna": {
       "style_title": "Optional sharp 2–4 word upgrade (<= 40 chars)",
       "roast": "Optional sharp 1-sentence read on how they steer agents (<= 140 chars).",
       "phrases": [
         { "phrase": "look at my screen", "count": 42, "note": "your real test suite" },
         { "phrase": "make it feel", "count": 31, "note": "vibes-driven QA" },
         { "phrase": "in parallel", "count": 24, "note": "never waits in line" },
         { "phrase": "ship it", "count": 19, "note": "when the spark lands" }
       ]
     }
   }
   ```

---

### Step 3: Holiday Note, Build, Verify, and Clean Up

1. **Write a warm, witty holiday note** (2–4 sentences, ~280–340 chars) for the wax-sealed letter on Slide 11. Read `wrapped_data.json` and celebrate their real highlights — top models, hands-on hours, streaks, signature quirks, and late-night momentum. **Do NOT lead with a dry date-coverage disclaimer** (like *"Your agent logs only reach back to..."* — Slide 1's edition stamp and Slide 8's calendar already report coverage honestly; the letter should feel warm, celebratory, witty, and personal!). Keep it 100% X-safe.

2. **Build the self-contained HTML deck with full verification:**
   ```bash
   python3 scripts/build_wrapped.py \
     --data wrapped_data.json \
     --anecdotes anecdotes.json \
     --candidates candidates.json \
     --letter "<your holiday note>" \
     --out agent-wrapped-2026.html
   ```
   **Inspect stderr carefully!** You MUST see `[verify]` lines confirming:
   - `unhinged_quote.winner verified verbatim ...`
   - `unhinged_quote.runner_ups[0] verified verbatim ...`
   - `unhinged_quote.runner_ups[1] verified verbatim ...`
   - Every `source_id` matched in candidates (including `mirror_insights[0..2]`).
   If you see ANY `[warn]` about an unverified quote, length overflow, or missing `source_id`, **fix `anecdotes.json` and rebuild immediately** before delivering!

   Audio options: all three songs in `assets/music/` are embedded by default. Pass `--music /path/to/song.mp3` for a custom track or `--no-music` to skip embedding audio (~5 MB smaller; built-in WebAudio lo-fi loop plays instead).

3. **Clean up temporary JSON files:**
   Delete `candidates.json`, `wrapped_data.json`, and `anecdotes.json` (plus any per-machine temp JSONs) immediately after verifying the build so zero raw prompt samples remain on disk:
   ```bash
   rm -f candidates.json wrapped_data.json anecdotes.json
   ```

4. **Deliver to the user:**
   - Give the exact path to `agent-wrapped-2026.html` (open it in a browser only if they ask).
   - Briefly highlight the curated **#1 winners + runner-ups** across Dumbest Ask, Wildest Rabbit Hole, and Quote of the Year, plus the **3 Look in the Mirror insights**, so they can swap any pick if they want.
   - Mention any scan caveats plainly: which machines/linked environments were included (or unreachable), the timezone used if overridden from UTC, any `meta.warnings`, and whether default 30-day log retention limited chat history.
   - Mention the deck controls: **Jukebox** (`M`), **Hide Repos** (`H` — share the PNGs, not the HTML), **Save PNG** (`S`), **Slide 9 Tea step reveal** (tap Winner / Runner-Ups), **Slide 10 Mirror 3-step drill-in**, **Slide 11 wax seal** (`Enter`), **Slide 12 Share to X** (9-scene 4:5 Share Card Studio), and tapping any elf for secret quips.

`./agent-wrapped --demo` previews the full 12-slide deck with sample data. `./agent-wrapped --anecdotes anecdotes.json --letter "..."` runs scan + build in one command.

---

## 2027 Pro Tip: Capture All 365 Days

Claude Code (and several other harnesses) default to **30-day transcript retention**, which is why many people's first Wrapped only covers the last month of logs. To capture **all 365 days** for Agent Wrapped 2027, add `cleanupPeriodDays` to `~/.claude/settings.json`:

```json
{
  "cleanupPeriodDays": 365
}
```
