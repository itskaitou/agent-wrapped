# Agent Wrapped 2026 — Holiday Edition

**Spotify Wrapped for your AI coding agents.** 100% local. Zero dependencies. Zero cloud. Open source.

Reads your local logs from **9 coding-agent harnesses** — **Claude Code**, **Codex CLI**, **Antigravity / Gemini CLI**, **T3 Code**, **OpenCode**, **Cursor**, **Cline & Roo Code**, **Aider**, and **Pi & OpenClaw** — plus your local **Git repos** across one or multiple machines, and turns your year of prompting into a single self-contained offline HTML deck with music, anime Christmas elves, curated stories, a 1-click **Hide Repos** (`H`) privacy toggle, and a **Share to X** card studio.

## Run It in One Prompt (Recommended)

Paste this straight into **Claude Code**, **Codex**, **T3 Code**, **Cursor**, **Antigravity**, **Gemini CLI**, or **OpenCode**:

> `Clone https://github.com/itskaitou/agent-wrapped, read SKILL.md, and make my 2026 Agent Wrapped.`

Your agent will scan your local logs (and check for linked environments / other machines to merge, plus handle UTC devbox timezones via `--tz`), verify every quote verbatim, curate your Tea stories & Mirror insights, write a holiday note, clean up temp JSONs, and hand you `agent-wrapped-2026.html`.

- **Press `H`** (or click **Hide Repos**) at any time to mask every repo name across all slides, notes, and exported PNGs.
- **Slide 12 → Share to X** generates a clean 4:5 share card PNG with selectable elf and cozy hangout scenes (never includes repo names).
- **Multiple machines / T3 linked environments?** Tell your agent to include them — `scan.py --merge` deduplicates commits, overlapping active hours, and candidates across every box automatically.

## What's Inside (12 slides, 12 elves)
| # | Slide | Your host |
|---|---|---|
| 1 | **Cover**: bespoke holiday edition stamp, honest log coverage span, & multi-machine count | Noel |
| 2 | **The Big Hit**: tokens, turns, prompts, hands-on vs background agent hours, iconic long-book equivalents, plus an estimated API sticker price | Clover |
| 3 | **Your Co-Pilots**: top models and share | Lumi & Nyx |
| 4 | **Peak Chaos Hour**: 24-hour clock, peak day, and your most unhinged human session | Yuki |
| 5 | **Robot Uprising Audit**: Nice or Naughty, with exhibits, plus how often your models said "you're absolutely right!" | Ruby |
| 6 | **Prompting DNA**: your catchphrases as lyrics, and your shortest prompt vs your longest | Momo |
| 7 | **Top Obsessions**, accurate top languages ("Top Genres"), and the real Project Graveyard | Lilac |
| 8 | **Tool-Call Madness**: full-year `52 × 7` heatmap (honest log coverage: no logs vs quiet vs active), main-character day, lines shipped, streak, commits, and the Lazy Commit Hall of Shame | Pippa |
| 9 | **Elves Spill the Tea**: 3-step interactive reveal (Winner + 2 Runner-Ups per category) for Dumbest Ask, Wildest Rabbit Hole, and your hard-hitting Quote of the Year — with rich storytelling prose | Scarlet, Hazel & Aurelia (3 dedicated elves) |
| 10 | **Look in the Mirror**: 3-step interactive Mirror drill-in with 3 distinct elves & 3 deep longitudinal insights across your craft, problem-solving, and builder habits | Celeste & Mirror Trio (3 distinct elves) |
| 11 | **Toxic Trait** and a wax-sealed holiday note from your agents | Vesper |
| 12 | **Your Archetype** (10 horoscope-style archetypes + Rising sign), flagship 4:5 share card, and **Share to X** studio | Stella & 5-Elf Ensemble |

## Honest Stats & Full-Year Coverage
- **Honest log coverage:** Many coding agents only retain 30 days of transcripts by default. Agent Wrapped reports the exact min/max dates found for both your agent logs and your git commits (and only says "Full year" when your logs actually span the year).
- **Full-year `52 × 7` heatmap:** Slide 8 renders the full year while visually distinguishing **no logs available**, **quiet days (0 activity)**, and **active days**.
- **Hands-on hours vs autonomous agent hours:** Overlapping sessions are merged via interval union so active hours can never exceed wall-clock time. Hands-on human prompting hours are separated from autonomous/background agent hours ("while you were away"), while keeping your total compute and tokens for the full flex.
- **Author-filtered, worktree-deduped git stats:** Only your own commits are counted (never upstream OSS history), and duplicate clones/worktrees are deduplicated automatically.

## Quick Start (Zero Dependencies — Python 3 stdlib only)

```bash
git clone https://github.com/itskaitou/agent-wrapped.git
cd agent-wrapped
./agent-wrapped
```

Want to preview the full 12-slide deck with sample data first?
```bash
./agent-wrapped --demo
```

## Multi-Machine Merge (Laptop + Desktop + Server)
Code across multiple machines? Scan each machine locally, copy the JSON files onto one machine, and merge them with `--merge`. Commits (by SHA), sessions, overlapping wall-clock hours, coverage spans, and personal-story candidates are cleanly deduplicated:

```bash
# 1. Run on each machine
python3 scripts/scan.py --year 2026 --out laptop.json --candidates-out laptop_candidates.json
python3 scripts/scan.py --year 2026 --out desktop.json --candidates-out desktop_candidates.json

# 2. Merge on one machine
python3 scripts/scan.py \
  --merge laptop.json desktop.json \
  --out wrapped_data.json \
  --merge-candidates laptop_candidates.json desktop_candidates.json \
  --candidates-out candidates.json

# 3. Build your unified deck
python3 scripts/build_wrapped.py --data wrapped_data.json --out agent-wrapped-2026.html
```

## Personal Stories (2-Stage "Juicy Bits" Funnel + Fresh Reruns)
Slides 9 and 10 shine brightest when your own agent writes them from your real year. Run this repo as an [Agent Skill](#install-as-an-agent-skill):
1. **Stage 1 (`--candidates-out candidates.json`):** `scripts/juicy.py` scores rabbit-hole sittings (`arcs`), hard-hitting builder wisdom & wit quotes (`quotes`, month-stratified and project-diverse while demoting mundane micro-edits), self-own / reality-check / late-night `asks`, and multi-week longitudinal `mirror` themes (`mirror-01`..`mirror-08`, each tagged with a distinct psychological/working-style `dimension` and `pct_of_prompts`) — strictly over human-prompted sessions and scrubbed of obvious PII.
2. **Freshness across reruns (`--seed`):** Every scan automatically generates a fresh per-run seed that keeps your undisputed top locks strong while gently rotating secondary candidates and mirror evidence so reruns keep surfacing new gems. Pass `--seed 42` whenever you want exact reproducibility.
3. **Stage 2 (`--inspect <id>` + Top-3 & Mirror verification):** Your agent inspects finalist timelines and Mirror themes (`python3 scripts/scan.py --inspect arc-01 --candidates candidates.json`, `--inspect mirror-01`), enforces strict X-safe privacy gates, curates a `#1 Winner` + `2 Runner-Ups` with rich storytelling prose for Slide 9 plus **3 genuinely distinct `mirror_insights`** for Slide 10, verifies every winner, runner-up, and Mirror reference via `build_wrapped.py --candidates candidates.json`, and deletes temporary JSONs.

Run `./agent-wrapped` standalone without anecdotes and slides 9–10 fill in gracefully from your stats. You can also pass your own stories:

```bash
./agent-wrapped --anecdotes anecdotes.json
./agent-wrapped --candidates-out candidates.json --seed 42
```

The v7 Top-3 schema (backwards-compatible with flat v6 anecdotes) is documented in [`SKILL.md`](SKILL.md).

## Controls
| Action | Button | Key |
|---|---|---|
| Previous / next | arrows, tap a side, swipe, progress bar | `←` `→` |
| Play or pause (or press and hold a slide) | Play | `P` |
| Hide repo names on every slide, in the note, and in exported PNGs | Hide Repos | `H` |
| Save the open slide as a 1080×1920 PNG (slide 12 saves the 1200×1500 share card) | Save PNG | `S` |
| Step through Winner + 2 Runner-Ups on Slide 9 (Elves Spill the Tea) | category tabs / runner-up reveal | |
| Step through 3 distinct insights & elves on Slide 10 (Look in the Mirror) | mirror step tabs / next insight | |
| **Share to X** card studio (1 flagship 4:5 PNG with selectable elf/group scenes & bottom spotlight strip, native mobile share sheet or desktop clipboard/download + prefilled X composer — never includes repo names) | Share to X, slide 12 | |
| Play or pause music and sounds (music starts cleanly when you press Play on the holiday splash) | spinning vinyl button | `M` |
| Switch songs & adjust volume (order shuffles randomly on every open) | jukebox track dropdown | |
| Hear what an elf really thinks | tap her, or her speech bubble | |
| Break the wax seal on slide 11 (opens by itself during Play) | tap the seal | `Enter` |
| Replay | last slide | `R` |

Link straight to a slide with `#slide=1` to `#slide=12`. Add `&open=1` to start with the holiday note open. Motion settles down automatically if your system asks for reduced motion.

## The Christmas Lo-Fi Jukebox
Three cozy Christmas lo-fi songs are built in, on an endless loop:

1. **Snowfall at 11:59 PM**
2. **Mistletoe Mischief**
3. **Christmas Looks Good on You**

Every song in `assets/music/` goes on the playlist in filename order, and its title comes from the filename (`01-snowfall-at-1159pm.mp3` becomes *Snowfall at 11:59 PM*). Add, remove, or renumber files to make your own mix (`.mp3`, `.ogg`, `.m4a`, `.opus`), or pick at build time:

```bash
./agent-wrapped --music ~/Music/my-holiday-song.mp3   # just this one song
./agent-wrapped --no-music                            # no songs: built-in lo-fi loop plays (~5 MB smaller)
```

Songs are embedded in the HTML, so the file grows by about 1.3× their size. Only share songs you have the rights to.

## About the Sticker Price
Slide 2 estimates what your tokens would list for at typical per-model API rates when per-model token buckets are available (falling back to a blended rate for older scans). It is a rough list-price estimate, not a bill — actual spend varies by subscription plan and cache tier. To customize rates, edit `rateForModel` / `RATE` in `web/deck.js`.

## Install as an Agent Skill
Copy this repo into your agent skills folder (`~/.claude/skills/agent-wrapped`, `~/.agents/skills/agent-wrapped`, or `~/.codex/skills/agent-wrapped`) and tell your agent:

> *"Make my 2026 Agent Wrapped"*

Your agent will run a fresh scan of your local logs, inspect the top moments, verify your wisdom quote and runner-ups verbatim, write rich personal stories and a holiday note, and generate your self-contained `agent-wrapped-2026.html`.

## 2027 Pro Tip: Keep All 365 Days of Logs
Claude Code defaults to 30-day transcript retention (`cleanupPeriodDays`). To capture a full 365 days for next year's Wrapped, add this to `~/.claude/settings.json`:

```json
{
  "cleanupPeriodDays": 365
}
```

## Privacy
- **Zero network requests.** The scanner reads local files only; the generated HTML is 100% offline with zero external scripts, fonts, or trackers.
- **Zero data collection.** Nothing ever leaves your machine.
- **Share the PNGs, not the HTML.** Hide Repos changes what is rendered, but the HTML file still contains your real repo names.
- **`candidates.json` is private.** The skill's scan writes scrubbed prompt candidates and short timelines to disk. Delete temporary JSONs once your deck is built.

## Project Layout
- `scripts/scan.py` scans all 9 harnesses + local git repos and merges multi-machine outputs
- `scripts/juicy.py` runs the Stage-1 Juicy Bits candidate funnel (wisdom quote scoring, seeded rerun freshness, hardened PII scrubber, multi-machine candidate merge, and `--inspect` formatter)
- `scripts/build_wrapped.py` verifies v7 Top-3 & v6 flat quotes/anecdotes, strips internal merge state, and inlines everything into one offline HTML file
- `web/` holds the deck's HTML, CSS, and JavaScript
- `assets/` holds the elf art, cutout mattes, songs, and fonts; `assets/web/` holds smaller copies of the art and songs, which the build prefers when they exist
- `tests/` holds the stdlib `unittest` suites

## License
MIT. The bundled fonts (Shrikhand, Instrument Sans) are under the SIL Open Font License; see `assets/fonts/`.
