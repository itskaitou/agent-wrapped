#!/usr/bin/env python3
"""
Agent Wrapped: self-contained interactive HTML builder.

Takes wrapped_data.json (from scan.py) and inlines the deck in web/, the elf art,
the cut-out mattes, the fonts and the songs in assets/music/ into one offline HTML file. Standard library only,
no network requests at build time or in the page.

The file is ordered so it can be used while it is still downloading: the splash first (under 260 KB),
then the data, the pictures in five chunks, the deck itself, and the songs last.

Open the result at #slide=1..12 to land on a given slide.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import sys
from pathlib import Path
from typing import Any, Sequence


ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
WEB_DIR = ROOT / "web"

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

try:
    from juicy import is_filler_phrase as _is_filler_phrase
except ImportError:
    def _is_filler_phrase(phrase: str) -> bool:
        low = re.sub(r"\s+", " ", (phrase or "").strip().lower())
        return not low or low in {
            "yeah", "so", "um", "uh", "actually", "yeah let's", "okay so",
            "can you", "hey can", "i think", "let's do", "make sure", "looks like",
        }

ELVES = (
    "host", "output", "squad", "midnight", "uprising", "muse",
    "obsessions", "workshop", "tea", "tea-hole", "tea-quote",
    "mirror", "mirror-2", "mirror-3", "mischief", "finale", "finale-group",
    "card-sienna", "card-freya", "card-sable",
    "card-hearth", "card-party", "card-snow",
)
# Every elf has a matte: it splits her from the background for depth parallax and the type behind her.
MATTES = ELVES
MIME = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".png": "image/png", ".woff2": "font/woff2",
    ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".m4a": "audio/mp4", ".opus": "audio/ogg",
}
# Every song in here goes on the jukebox, in filename order: 01-first-song.mp3, 02-second-song.mp3.
MUSIC_DIR = ASSETS_DIR / "music"
MUSIC_TYPES = (".mp3", ".ogg", ".m4a", ".opus")
SMALL_WORDS = {"a", "an", "and", "at", "for", "in", "of", "on", "or", "the", "to"}
FONTS = (
    ("Shrikhand", "shrikhand.woff2", "font-weight:400"),
    ("Instrument Sans", "instrument-sans.woff2", "font-weight:400 700;font-stretch:75% 100%"),
)


def data_uri(path: Path) -> str:
    """Return a file as a base64 data URI, or an empty string when it is missing."""
    if not path.is_file():
        return ""
    return f"data:{MIME[path.suffix.lower()]};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def load_image(folder: Path, stem: str) -> str:
    """A picture as a data URI: the smaller copy in the folder's web/ when there is one, else the original."""
    for place, exts in ((folder / "web", (".webp", ".jpg", ".jpeg", ".png")), (folder, (".jpg", ".jpeg", ".webp", ".png"))):
        for ext in exts:
            uri = data_uri(place / f"{stem}{ext}")
            if uri:
                return uri
    return ""


def font_css(fonts: Sequence[tuple[str, str, str]] = FONTS) -> str:
    rules = []
    for family, filename, axes in fonts:
        uri = data_uri(ASSETS_DIR / "fonts" / filename)
        if uri:
            rules.append(f'@font-face{{font-family:"{family}";src:url({uri}) format("woff2");{axes};font-display:block}}')
    return "\n".join(rules)


def song_title(path: Path) -> str:
    """01-snowfall-at-1159pm.mp3 -> Snowfall at 11:59 PM. A name that already has capitals is kept as written."""
    name = re.sub(r"^\d{1,2}[-_. ]+(?=\S)", "", path.stem)
    name = re.sub(r"[-_ ]+", " ", name).strip()
    if name != name.lower():
        return name
    words = [w if i and w in SMALL_WORDS else w[:1].upper() + w[1:] for i, w in enumerate(name.split(" "))]
    return re.sub(r"\b(1[0-2]|[1-9])([0-5]\d)([ap]m)\b", lambda m: f"{m[1]}:{m[2]} {m[3].upper()}", " ".join(words))


def songs_in(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in MUSIC_TYPES)


def find_music(choice: str | None = None) -> list[Path]:
    """
    The --music file when given, else every song in assets/music/ (none: the built-in lo-fi loop plays).

    A song with a smaller copy under the same name in assets/web/music/ is embedded from there. assets/music/
    still decides what is on the playlist, so adding or removing a song there works as it always has.
    When it is empty or missing, the copies are the playlist.
    """
    if choice:
        path = Path(choice).expanduser()
        if not path.is_file():
            raise SystemExit(f"Music file not found: {path}")
        if path.suffix.lower() not in MUSIC_TYPES:
            raise SystemExit(f"Unsupported music type {path.suffix or '(none)'}: use .mp3, .ogg, .m4a or .opus")
        return [path]
    originals, small = songs_in(MUSIC_DIR), songs_in(ASSETS_DIR / "web" / "music")
    by_stem = {p.stem: p for p in small}
    return [by_stem.get(p.stem, p) for p in originals] or small


def script_json(value: Any) -> str:
    """JSON that is safe inside a <script> tag, whatever a repo or prompt was called."""
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def load_anecdotes(choice: str) -> dict[str, Any]:
    """The stories an agent wrote for slides 9 and 10. Missing keys are fine: the deck fills those cards from the stats."""
    path = Path(choice).expanduser()
    if not path.is_file():
        raise SystemExit(f"Anecdotes file not found: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as err:
        raise SystemExit(f"Anecdotes file is not valid JSON: {path} ({err})")
    if not isinstance(value, dict):
        raise SystemExit(f"Anecdotes file must hold a JSON object: {path}")
    return value


def load_candidates(choice: str) -> dict[str, Any]:
    """Load Stage-1 candidates.json for quote and source_id verification."""
    path = Path(choice).expanduser()
    if not path.is_file():
        raise SystemExit(f"Candidates file not found: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as err:
        raise SystemExit(f"Candidates file is not valid JSON: {path} ({err})")
    if not isinstance(value, dict):
        raise SystemExit(f"Candidates file must hold a JSON object: {path}")
    return value


def _norm_quote(text: str) -> str:
    s = str(text or "")
    s = s.replace("\u2018", "'").replace("\u2019", "'")
    s = s.replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("\u2014", "-").replace("\u2013", "-").replace("\u2026", "...")
    s = re.sub(r"\s+", " ", s).strip()
    s = s.strip("\"'")
    return s.lower()


def _strip_edge_punct(text: str) -> str:
    return text.strip(" \t\n\r.,!?;:\"'()-")


def _quote_matches(needle: str, haystack: str) -> bool:
    n = _norm_quote(needle)
    h = _norm_quote(haystack)
    if not n or not h:
        return False
    ns = _strip_edge_punct(n)
    hs = _strip_edge_punct(h)
    if not ns or not hs:
        return False
    # Exact match always passes; substring match requires a substantive quote (>= 12 chars & >= 3 words)
    if n == h or ns == hs:
        return True
    if len(ns) < 12 or len(ns.split()) < 3:
        return False
    if n in h or ns in hs:
        return True
    # Allow match when candidate text was clipped with trailing "..."
    if h.endswith("...") and len(h) >= 24:
        prefix = _strip_edge_punct(h[:-3])
        if len(prefix) >= 20 and ns.startswith(prefix):
            return True
    return False


def _is_nested_card(obj: Any) -> bool:
    return isinstance(obj, dict) and ("winner" in obj or "runner_ups" in obj)


def _source_id_known(sid: str, known_ids: set[str]) -> bool:
    low = sid.lower()
    if low in known_ids:
        return True
    if low == "mirror" and any(k.startswith("mirror-") for k in known_ids):
        return True
    return False


def verify_anecdotes(
    anecdotes: dict[str, Any],
    candidates: dict[str, Any] | None = None,
) -> list[tuple[str, str]]:
    """
    Validate anecdote lengths gently and, when candidates.json is provided, verify
    unhinged_quote verbatim (both v7 winner + runner_ups and legacy v6 flat format)
    against candidates and check optional source_id pointers.
    Returns a list of (level, message) where level is 'verify' or 'warn'.
    """
    notes: list[tuple[str, str]] = []
    if not isinstance(anecdotes, dict):
        return notes

    # Gentle length checks for dumbest_ask & rabbit_hole (v7 nested or v6 flat)
    for card in ("dumbest_ask", "rabbit_hole"):
        obj = anecdotes.get(card)
        if not isinstance(obj, dict):
            continue
        if _is_nested_card(obj):
            winner = obj.get("winner")
            if isinstance(winner, dict):
                title = str(winner.get("title") or "")
                body = str(winner.get("body") or "")
                if len(title) > 68:
                    notes.append(("warn", f"{card}.winner.title is {len(title)} chars (recommended <= 68)"))
                if len(body) > 360:
                    notes.append(("warn", f"{card}.winner.body is {len(body)} chars (recommended <= 360)"))
            rus = obj.get("runner_ups")
            if rus is not None:
                if not isinstance(rus, list):
                    notes.append(("warn", f"{card}.runner_ups should be a list"))
                else:
                    for idx, ru in enumerate(rus):
                        if not isinstance(ru, dict):
                            continue
                        r_title = str(ru.get("title") or "")
                        r_body = str(ru.get("body") or "")
                        if len(r_title) > 68:
                            notes.append(("warn", f"{card}.runner_ups[{idx}].title is {len(r_title)} chars (recommended <= 68)"))
                        if len(r_body) > 180:
                            notes.append(("warn", f"{card}.runner_ups[{idx}].body is {len(r_body)} chars (recommended <= 180)"))
        else:
            title = str(obj.get("title") or "")
            body = str(obj.get("body") or "")
            if len(title) > 68:
                notes.append(("warn", f"{card}.title is {len(title)} chars (recommended <= 68)"))
            if len(body) > 360:
                notes.append(("warn", f"{card}.body is {len(body)} chars (recommended <= 360)"))

    # Gentle length checks for unhinged_quote (v7 nested or v6 flat)
    uq = anecdotes.get("unhinged_quote")
    if isinstance(uq, dict):
        if _is_nested_card(uq):
            winner = uq.get("winner")
            if isinstance(winner, dict):
                q_text = str(winner.get("quote") or "")
                q_ctx = str(winner.get("context") or "")
                if len(q_text) > 190:
                    notes.append(("warn", f"unhinged_quote.winner.quote is {len(q_text)} chars (recommended <= 190)"))
                if len(q_ctx) > 150:
                    notes.append(("warn", f"unhinged_quote.winner.context is {len(q_ctx)} chars (recommended <= 150)"))
            rus = uq.get("runner_ups")
            if rus is not None:
                if not isinstance(rus, list):
                    notes.append(("warn", "unhinged_quote.runner_ups should be a list"))
                else:
                    for idx, ru in enumerate(rus):
                        if not isinstance(ru, dict):
                            continue
                        r_quote = str(ru.get("quote") or "")
                        r_ctx = str(ru.get("context") or "")
                        if len(r_quote) > 170:
                            notes.append(("warn", f"unhinged_quote.runner_ups[{idx}].quote is {len(r_quote)} chars (recommended <= 170)"))
                        if len(r_ctx) > 150:
                            notes.append(("warn", f"unhinged_quote.runner_ups[{idx}].context is {len(r_ctx)} chars (recommended <= 150)"))
        else:
            q_text = str(uq.get("quote") or "")
            q_ctx = str(uq.get("context") or "")
            if len(q_text) > 190:
                notes.append(("warn", f"unhinged_quote.quote is {len(q_text)} chars (recommended <= 190)"))
            if len(q_ctx) > 150:
                notes.append(("warn", f"unhinged_quote.context is {len(q_ctx)} chars (recommended <= 150)"))

    # Gentle length & trait checks for hidden_superpower (legacy & backwards-compat)
    hs = anecdotes.get("hidden_superpower")
    if isinstance(hs, dict):
        hs_title = str(hs.get("title") or "")
        hs_body = str(hs.get("body") or "")
        if len(hs_title) > 68:
            notes.append(("warn", f"hidden_superpower.title is {len(hs_title)} chars (recommended <= 68)"))
        if len(hs_body) > 240:
            notes.append(("warn", f"hidden_superpower.body is {len(hs_body)} chars (recommended <= 240)"))
        if "traits" in hs:
            traits = hs.get("traits")
            if not isinstance(traits, list) or len(traits) != 3:
                notes.append(("warn", "hidden_superpower.traits should contain exactly 3 short traits"))

    # Gentle checks for v7 3-step mirror_insights array
    mi = anecdotes.get("mirror_insights")
    if mi is not None:
        if not isinstance(mi, list):
            notes.append(("warn", "mirror_insights should be a list of 3 distinct insights"))
        else:
            if len(mi) < 3:
                notes.append(("warn", f"mirror_insights has {len(mi)} item(s) (recommended 3 distinct insights)"))
            for idx, item in enumerate(mi):
                if not isinstance(item, dict):
                    notes.append(("warn", f"mirror_insights[{idx}] should be a JSON object"))
                    continue
                m_kicker = str(item.get("kicker") or "")
                m_title = str(item.get("title") or "")
                m_body = str(item.get("body") or "")
                if len(m_kicker) > 36:
                    notes.append(("warn", f"mirror_insights[{idx}].kicker is {len(m_kicker)} chars (recommended <= 36)"))
                if len(m_title) > 68:
                    notes.append(("warn", f"mirror_insights[{idx}].title is {len(m_title)} chars (recommended <= 68)"))
                if len(m_body) > 340:
                    notes.append(("warn", f"mirror_insights[{idx}].body is {len(m_body)} chars (recommended <= 340)"))
                if "traits" in item:
                    traits = item.get("traits")
                    if not isinstance(traits, list) or len(traits) != 3:
                        notes.append(("warn", f"mirror_insights[{idx}].traits should contain exactly 3 short traits"))
                    else:
                        for ti, tr in enumerate(traits):
                            tr_s = str(tr or "").strip()
                            if not tr_s:
                                notes.append(("warn", f"mirror_insights[{idx}].traits[{ti}] is empty"))
                            elif len(tr_s) > 34:
                                notes.append(("warn", f"mirror_insights[{idx}].traits[{ti}] is {len(tr_s)} chars (recommended 2-3 words, <= 34)"))

    # Gentle checks for optional prompting_dna (Slide 6 Momo upgrade)
    pdna = anecdotes.get("prompting_dna")
    if pdna is not None:
        if not isinstance(pdna, dict):
            notes.append(("warn", "prompting_dna should be a JSON object"))
        else:
            st_title = str(pdna.get("style_title") or "").strip()
            roast = str(pdna.get("roast") or "").strip()
            if len(st_title) > 40:
                notes.append(("warn", f"prompting_dna.style_title is {len(st_title)} chars (recommended <= 40)"))
            if len(roast) > 140:
                notes.append(("warn", f"prompting_dna.roast is {len(roast)} chars (recommended <= 140)"))
            p_list = pdna.get("phrases")
            if p_list is not None:
                if not isinstance(p_list, list):
                    notes.append(("warn", "prompting_dna.phrases should be a list of 4-5 signature phrases"))
                else:
                    if len(p_list) > 5:
                        notes.append(("warn", f"prompting_dna.phrases has {len(p_list)} items (recommended 4-5)"))
                    for idx, item in enumerate(p_list):
                        if not isinstance(item, dict):
                            notes.append(("warn", f"prompting_dna.phrases[{idx}] should be a JSON object"))
                            continue
                        ph = str(item.get("phrase") or "").strip()
                        note = str(item.get("note") or "").strip()
                        if not ph:
                            notes.append(("warn", f"prompting_dna.phrases[{idx}].phrase is empty"))
                        else:
                            if len(ph) > 48:
                                notes.append(("warn", f"prompting_dna.phrases[{idx}].phrase is {len(ph)} chars (recommended <= 48)"))
                            if _is_filler_phrase(ph):
                                notes.append(("warn", f"prompting_dna.phrases[{idx}] '{ph}' looks like conversational filler — pick a real builder directive"))
                        if len(note) > 64:
                            notes.append(("warn", f"prompting_dna.phrases[{idx}].note is {len(note)} chars (recommended <= 64)"))

    if candidates is None:
        return notes

    known_ids: set[str] = set()
    corpus: list[tuple[str, str]] = []

    for q in (candidates.get("quotes") or []):
        if isinstance(q, dict):
            qid = str(q.get("id") or "")
            if qid:
                known_ids.add(qid.lower())
            if q.get("text"):
                corpus.append((qid or "quotes", str(q["text"])))
            if q.get("before"):
                corpus.append((f"{qid or 'quotes'}.before", str(q["before"])))

    for arc in (candidates.get("arcs") or []):
        if isinstance(arc, dict):
            aid = str(arc.get("id") or "")
            if aid:
                known_ids.add(aid.lower())
            for field in ("opening", "finale"):
                if arc.get(field):
                    corpus.append((f"{aid or 'arcs'}.{field}", str(arc[field])))
            for pv in (arc.get("pivots") or []):
                if pv:
                    corpus.append((f"{aid or 'arcs'}.pivot", str(pv)))

    for ask in (candidates.get("asks") or []):
        if isinstance(ask, dict):
            aid = str(ask.get("id") or "")
            if aid:
                known_ids.add(aid.lower())
            for field in ("ask", "followup"):
                if ask.get(field):
                    corpus.append((f"{aid or 'asks'}.{field}", str(ask[field])))

    for tid, beats in (candidates.get("_timelines") or {}).items():
        if tid:
            known_ids.add(str(tid).lower())
        if isinstance(beats, list):
            for beat in beats:
                if isinstance(beat, dict) and beat.get("role") == "user" and beat.get("text"):
                    corpus.append((f"{tid}.timeline", str(beat["text"])))

    mirror = candidates.get("mirror")
    if isinstance(mirror, dict):
        for th in (mirror.get("themes") or []):
            if isinstance(th, dict):
                tname = str(th.get("theme") or "")
                for key_field in ("id", "theme", "label", "dimension"):
                    val = str(th.get(key_field) or "").strip()
                    if val:
                        known_ids.add(val.lower())
                for sq in (th.get("sample_quotes") or []):
                    if sq:
                        corpus.append((f"mirror:{tname or th.get('id') or 'theme'}", str(sq)))

    def _check_source_id(label: str, entry: Any) -> None:
        if not isinstance(entry, dict):
            return
        sid = str(entry.get("source_id") or "").strip()
        if not sid:
            return
        if _source_id_known(sid, known_ids):
            notes.append(("verify", f"{label}.source_id '{sid}' matched in candidates"))
        else:
            notes.append(("warn", f"{label}.source_id '{sid}' was not found in candidates"))

    def _check_quote_verbatim(label: str, entry: Any) -> None:
        if not isinstance(entry, dict):
            return
        quote_str = str(entry.get("quote") or "").strip()
        if not quote_str:
            return
        preferred_id = str(entry.get("source_id") or "").strip().lower()
        matched_source = ""
        if preferred_id:
            for src, text in corpus:
                if src.lower() == preferred_id or src.lower().startswith(preferred_id + "."):
                    if _quote_matches(quote_str, text):
                        matched_source = src
                        break
        if not matched_source:
            for src, text in corpus:
                if _quote_matches(quote_str, text):
                    matched_source = src
                    break
        if matched_source:
            notes.append(("verify", f"{label} verified verbatim against {matched_source}"))
        else:
            notes.append((
                "warn",
                f"{label} was not found verbatim in candidates.json — double-check it was not paraphrased or fabricated",
            ))

    # Verify optional source_id pointers on every winner, runner-up, and legacy card
    for card in ("dumbest_ask", "rabbit_hole", "unhinged_quote"):
        obj = anecdotes.get(card)
        if not isinstance(obj, dict):
            continue
        if _is_nested_card(obj):
            _check_source_id(f"{card}.winner", obj.get("winner"))
            rus = obj.get("runner_ups")
            if isinstance(rus, list):
                for idx, ru in enumerate(rus):
                    _check_source_id(f"{card}.runner_ups[{idx}]", ru)
        else:
            _check_source_id(card, obj)

    _check_source_id("hidden_superpower", hs)
    if isinstance(mi, list):
        for idx, item in enumerate(mi):
            _check_source_id(f"mirror_insights[{idx}]", item)

    # Verify unhinged_quote verbatim against candidates (winner + runner_ups or legacy flat)
    if isinstance(uq, dict):
        if _is_nested_card(uq):
            _check_quote_verbatim("unhinged_quote.winner", uq.get("winner"))
            rus = uq.get("runner_ups")
            if isinstance(rus, list):
                for idx, ru in enumerate(rus):
                    _check_quote_verbatim(f"unhinged_quote.runner_ups[{idx}]", ru)
        else:
            _check_quote_verbatim("unhinged_quote", uq)

    # Verify optional prompting_dna phrases against candidates["voice"] when available
    if isinstance(pdna, dict) and isinstance(pdna.get("phrases"), list):
        voice_obj = candidates.get("voice")
        voice_phrases: set[str] = set()
        if isinstance(voice_obj, dict):
            for vp in (voice_obj.get("phrases") or []):
                if isinstance(vp, dict) and vp.get("phrase"):
                    voice_phrases.add(_norm_quote(str(vp["phrase"])))
        if voice_phrases:
            for idx, item in enumerate(pdna.get("phrases") or []):
                if not isinstance(item, dict):
                    continue
                ph = str(item.get("phrase") or "").strip()
                if not ph:
                    continue
                nph = _norm_quote(ph)
                if nph in voice_phrases or any(nph in text.lower() for _, text in corpus):
                    notes.append(("verify", f"prompting_dna.phrases[{idx}] '{ph}' verified in candidates"))
                else:
                    notes.append(("warn", f"prompting_dna.phrases[{idx}] '{ph}' was not found in candidates.voice"))

    return notes


# How far the splash's bar is after each chunk of pictures, and what it says meanwhile.
# The last quarter belongs to the songs: deck.js moves the bar from 75 to 100 as they arrive.
ASSET_STEPS = (
    (26, "Pouring the champagne…"),
    (38, "Steeping the tea…"),
    (50, "Polishing the mirror…"),
    (62, "Melting the sealing wax…"),
    (75, "Lighting the tree…"),
)


def load_art() -> tuple[str, dict[str, str], dict[str, str]]:
    """The splash picture's name, then every elf and every matte by name. A file that is missing is left out."""
    art = {name: uri for name in ELVES if (uri := load_image(ASSETS_DIR, f"elf-{name}"))}
    matte = {name: uri for name in MATTES if (uri := load_image(ASSETS_DIR / "mattes", name))}
    if "finale-group" in art and "finale-group" in matte:
        # The solo finale is only the group picture's understudy.
        art.pop("finale", None)
        matte.pop("finale", None)
    if loader_uri := load_image(ASSETS_DIR, "elf-loader"):
        art["loader"] = loader_uri
        hero = "loader"
    else:
        hero = "finale-group" if "finale-group" in art or "finale" not in art else "finale"
    return hero, art, matte


def asset_chunks(art: dict[str, str], matte: dict[str, str]) -> str:
    """The pictures as five scripts of about the same size, so the bar moves at the pace of the download."""
    bins: list[dict[str, Any]] = [{"size": 0, "art": {}, "matte": {}} for _ in ASSET_STEPS]
    size = {name: len(art.get(name, "")) + len(matte.get(name, "")) for name in {**art, **matte}}
    for name in sorted(size, key=lambda n: (-size[n], n)):
        lightest = min(bins, key=lambda b: b["size"])
        lightest["size"] += size[name]
        for kind, uris in (("art", art), ("matte", matte)):
            if name in uris:
                lightest[kind][name] = uris[name]
    return "\n".join(
        f"<script>\nObject.assign(ASSETS.art, {script_json(b['art'])});\nObject.assign(ASSETS.matte, {script_json(b['matte'])});\n"
        f"window.__awBoot.step({pct}, {script_json(caption)});\n</script>"
        for b, (pct, caption) in zip(bins, ASSET_STEPS)
    )


def audio_chunks(music: Sequence[Path]) -> str:
    return "\n".join(
        f"<script>\nwindow.__awAddTrack({script_json(song_title(p))}, {script_json(data_uri(p))});\n</script>" for p in music
    )


def build_html(data: dict[str, Any], out_path: Path, letter: str | None = None, music: Sequence[Path] = ()) -> None:
    clean_data = {k: v for k, v in data.items() if k != "_merge_state" and not str(k).startswith("_")}
    if letter:
        clean_data["agent_letter"] = letter
    hero, art, matte = load_art()
    parts = {
        "YEAR": str(int((clean_data.get("meta") or {}).get("year", 2026))),
        "BOOT_FONT_CSS": font_css(FONTS[:1]),
        "HERO_URI": art.pop(hero, ""),
        "HERO_NAME_JSON": script_json(hero),
        "FONT_CSS": font_css(FONTS[1:]),
        "CSS": (WEB_DIR / "deck.css").read_text(encoding="utf-8"),
        "JS": (WEB_DIR / "deck.js").read_text(encoding="utf-8"),
        "DATA_JSON": script_json(clean_data),
        "ASSET_CHUNKS": asset_chunks(art, matte),
        "PLAYLIST_JSON": script_json([{"title": song_title(p), "src": ""} for p in music]),
        "AUDIO_CHUNKS": audio_chunks(music),
    }
    # One pass, so text inside the data can never be mistaken for a placeholder.
    template = (WEB_DIR / "deck.html").read_text(encoding="utf-8")
    html = re.sub(rf"__({'|'.join(parts)})__", lambda m: parts[m.group(1)], template)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="Build self-contained Agent Wrapped HTML deck.")
    ap.add_argument("--data", required=True, help="Path to wrapped_data.json from scan.py")
    ap.add_argument("--out", required=True, help="Output HTML path")
    ap.add_argument("--letter", default="", help="Optional personalized holiday note from the running agent")
    ap.add_argument("--anecdotes", default="", help="Optional JSON file of personal stories for slides 9 and 10 (see SKILL.md)")
    ap.add_argument("--candidates", default="", help="Optional candidates.json from scan.py to verify quotes and source_id references")
    ap.add_argument("--strict", action="store_true", help="Exit non-zero if anecdote verification emits any warning")
    songs = ap.add_mutually_exclusive_group()
    songs.add_argument("--music", default="", help="Embed this one song instead of assets/music/ (.mp3, .ogg, .m4a, .opus)")
    songs.add_argument("--no-music", action="store_true", help="Embed no songs; the built-in lo-fi loop plays instead")
    args = ap.parse_args()

    data = json.loads(Path(args.data).read_text(encoding="utf-8"))
    candidates = load_candidates(args.candidates) if args.candidates else None
    if args.anecdotes:
        anecdotes = load_anecdotes(args.anecdotes)
        warn_count = 0
        for level, msg in verify_anecdotes(anecdotes, candidates):
            print(f"[{level}] {msg}", file=sys.stderr)
            if level == "warn":
                warn_count += 1
        if args.strict and warn_count > 0:
            print(f"[strict] Aborting build due to {warn_count} anecdote verification warning(s).", file=sys.stderr)
            return 1
        data["anecdotes"] = anecdotes
    music = [] if args.no_music else find_music(args.music or None)
    build_html(data, Path(args.out), letter=args.letter or None, music=music)
    for n, path in enumerate(music, 1):
        print(f"Embedded song {n}/{len(music)}: {song_title(path)} ({path.stat().st_size // 1024} KB)")
    print(f"Built {args.out} ({Path(args.out).stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
