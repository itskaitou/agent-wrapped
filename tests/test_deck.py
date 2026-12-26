import base64
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DECK_JS = ROOT / "web" / "deck.js"
sys.path.insert(0, str(ROOT / "scripts"))

import build_wrapped  # noqa: E402


class TestDeckPlaylistShuffle(unittest.TestCase):
    def test_deck_js_syntax(self) -> None:
        if not shutil.which("node"):
            self.skipTest("node not available")
        res = subprocess.run(
            ["node", "--check", str(DECK_JS)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_shuffle_playlist_preserves_tracks_and_avoids_repeat(self) -> None:
        if not shutil.which("node"):
            self.skipTest("node not available")
        src = DECK_JS.read_text(encoding="utf-8")
        m = re.search(
            r"\(function shufflePlaylist\(list\)\s*\{.*?\}\)\(PLAYLIST\);",
            src,
            re.DOTALL,
        )
        self.assertIsNotNone(m, "shufflePlaylist IIFE not found in web/deck.js")
        fn_src = m.group(0).replace("(PLAYLIST);", ";")

        harness = f"""
        const shufflePlaylist = {fn_src}
        const orig = [
          {{ title: "Track Alpha", src: "data:audio/mpeg;base64,AA==" }},
          {{ title: "Track Beta", src: "data:audio/mpeg;base64,BB==" }},
          {{ title: "Track Gamma", src: "data:audio/mpeg;base64,CC==" }},
        ];
        const origSet = JSON.stringify(orig.map((t) => t.title).sort());

        // 1. With working localStorage/sessionStorage: never start on the same song twice in a row
        const makeStore = () => {{
          const map = new Map();
          return {{
            getItem: (k) => (map.has(k) ? map.get(k) : null),
            setItem: (k, v) => map.set(k, String(v)),
          }};
        }};
        globalThis.window = {{ localStorage: makeStore(), sessionStorage: makeStore() }};
        const starters = [];
        for (let run = 0; run < 40; run++) {{
          const list = orig.map((t) => ({{ ...t }}));
          shufflePlaylist(list);
          if (list.length !== 3) throw new Error("length mismatch");
          if (JSON.stringify(list.map((t) => t.title).sort()) !== origSet) {{
            throw new Error("tracks mutated or duplicated");
          }}
          if (run > 0 && list[0].title === starters[run - 1]) {{
            throw new Error(`repeated starter ${{list[0].title}} on run ${{run}}`);
          }}
          starters.push(list[0].title);
        }}

        // 2. With sandboxed/throwing storage: no crash, still shuffles across all tracks
        const throwingStore = {{
          getItem() {{ throw new Error("SecurityError"); }},
          setItem() {{ throw new Error("SecurityError"); }},
        }};
        globalThis.window = {{ localStorage: throwingStore, sessionStorage: throwingStore }};
        const seenSandboxed = new Set();
        for (let run = 0; run < 40; run++) {{
          const list = orig.map((t) => ({{ ...t }}));
          shufflePlaylist(list);
          if (JSON.stringify(list.map((t) => t.title).sort()) !== origSet) {{
            throw new Error("sandboxed tracks mutated or duplicated");
          }}
          seenSandboxed.add(list[0].title);
        }}

        // 3. Edge cases: 0 and 1 tracks
        const empty = [];
        shufflePlaylist(empty);
        const single = [orig[0]];
        shufflePlaylist(single);

        console.log(JSON.stringify({{
          uniqueStarters: [...new Set(starters)].sort(),
          uniqueSandboxed: [...seenSandboxed].sort(),
          emptyLen: empty.length,
          singleTitle: single[0].title,
        }}));
        """
        res = subprocess.run(
            ["node", "-e", harness],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, f"stdout={res.stdout}\nstderr={res.stderr}")
        out = json.loads(res.stdout)
        self.assertEqual(len(out["uniqueStarters"]), 3)
        self.assertGreaterEqual(len(out["uniqueSandboxed"]), 2)
        self.assertEqual(out["emptyLen"], 0)
        self.assertEqual(out["singleTitle"], "Track Alpha")


class TestStreamingOrder(unittest.TestCase):
    """The built file has to be usable long before it has finished downloading."""

    @classmethod
    def setUpClass(cls) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data, out = Path(tmp) / "demo.json", Path(tmp) / "deck.html"
            for cmd in (
                ["scan.py", "--demo", "--year", "2026", "--out", str(data)],
                ["build_wrapped.py", "--data", str(data), "--out", str(out)],
            ):
                subprocess.run([sys.executable, str(ROOT / "scripts" / cmd[0]), *cmd[1:]], check=True, capture_output=True)
            cls.html = out.read_bytes()
        cls.deck_at = cls.html.index(DECK_JS.read_bytes())
        cls.boot_at = cls.html.index(b'<div id="bootLoader"')
        cls.boot_end = cls.html.index(b"<script>", cls.boot_at)
        cls.chunks = [m.start() for m in re.finditer(rb"<script>\nObject\.assign\(ASSETS\.art, ", cls.html)]
        cls.songs = [m.start() for m in re.finditer(rb'<script>\nwindow\.__awAddTrack\("', cls.html)]

    def test_splash_paints_from_the_first_300_kb(self) -> None:
        self.assertLess(self.html.index(b"<body>"), self.boot_at)
        self.assertLess(self.boot_end, 300_000)
        splash = self.html[: self.boot_end]
        self.assertIn(b'id="bootHero" src="data:image/', splash)
        self.assertIn(b'font-family:"Shrikhand"', splash)
        self.assertNotIn(b'font-family:"Instrument Sans"', splash)
        self.assertLess(self.boot_end, self.html.index(b'<style id="deck-style">'))
        if (ROOT / "assets" / "web" / "elf-loader.webp").is_file():
            self.assertLess(self.boot_end, 260_000)
            loader_uri = build_wrapped.load_image(build_wrapped.ASSETS_DIR, "elf-loader").encode()
            finale_uri = build_wrapped.load_image(build_wrapped.ASSETS_DIR, "elf-finale-group").encode()
            self.assertIn(loader_uri, splash)
            self.assertNotIn(finale_uri, splash)

    def test_pictures_then_deck_then_songs(self) -> None:
        self.assertGreaterEqual(len(self.chunks), 4)
        self.assertLess(self.html.index(b"const DATA = "), self.chunks[0])
        self.assertLess(self.chunks[-1], self.deck_at)
        self.assertEqual(len(self.songs), len(build_wrapped.find_music()))
        self.assertEqual(len(self.songs), 3)
        self.assertLess(self.deck_at, min(self.songs))
        steps = [int(n) for n in re.findall(rb"window\.__awBoot\.step\((\d+), ", self.html[: self.deck_at])]
        self.assertEqual(steps, [14, 26, 38, 50, 62, 75])

    def test_every_song_is_titled_up_front_and_delivered_last(self) -> None:
        playlist = json.loads(re.search(rb"const PLAYLIST = (\[.*?\]);", self.html)[1])
        self.assertEqual([s["src"] for s in playlist], ["", "", ""])
        for song, at in zip(playlist, self.songs):
            head = f'<script>\nwindow.__awAddTrack({json.dumps(song["title"])}, "data:audio/mpeg;base64,'
            self.assertTrue(self.html[at:].startswith(head.encode()), song["title"])

    def test_each_picture_is_embedded_once_and_the_understudy_not_at_all(self) -> None:
        def count(folder: Path, stem: str) -> int:
            return self.html.count(build_wrapped.load_image(folder, stem).encode())

        for name in build_wrapped.ELVES:
            want = 0 if name == "finale" else 1
            self.assertEqual(count(build_wrapped.ASSETS_DIR, f"elf-{name}"), want, name)
            self.assertEqual(count(build_wrapped.ASSETS_DIR / "mattes", name), want, f"{name} matte")

    def test_png_export_still_carries_both_fonts(self) -> None:
        """The exporter copies these two <style> blocks into its SVG. A font outside them is missing from every PNG."""
        self.assertIn('"#boot-font, #deck-style"', DECK_JS.read_text(encoding="utf-8"))
        for block, family in (("boot-font", "Shrikhand"), ("deck-style", "Instrument Sans")):
            css = re.search(rf'<style id="{block}">(.*?)</style>'.encode(), self.html, re.DOTALL)[1]
            self.assertIn(f'@font-face{{font-family:"{family}"'.encode(), css)


class TestAssetFallbacks(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.assets = Path(tmp.name)
        for attr, value in (("ASSETS_DIR", self.assets), ("MUSIC_DIR", self.assets / "music")):
            self.addCleanup(setattr, build_wrapped, attr, getattr(build_wrapped, attr))
            setattr(build_wrapped, attr, value)

    def put(self, *names: str) -> None:
        for name in names:
            path = self.assets / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode())

    def test_web_picture_wins_and_the_original_is_the_fallback(self) -> None:
        self.put("elf-host.jpg", "elf-tea.jpg", "web/elf-host.webp")
        host, tea = (build_wrapped.load_image(self.assets, f"elf-{n}") for n in ("host", "tea"))
        self.assertEqual(host, "data:image/webp;base64," + base64.b64encode(b"web/elf-host.webp").decode())
        self.assertTrue(tea.startswith("data:image/jpeg;base64,"))
        self.assertEqual(build_wrapped.load_image(self.assets, "elf-nobody"), "")

    def test_web_songs_stand_in_without_deciding_the_playlist(self) -> None:
        self.put("web/music/01-one.mp3", "web/music/02-two.mp3")
        self.assertEqual([p.stem for p in build_wrapped.find_music()], ["01-one", "02-two"])
        self.put("music/01-one.mp3", "music/03-mine.ogg")
        self.assertEqual(build_wrapped.find_music(), [self.assets / "web/music/01-one.mp3", self.assets / "music/03-mine.ogg"])
        self.assertEqual(build_wrapped.find_music(str(self.assets / "music/01-one.mp3")), [self.assets / "music/01-one.mp3"])

    def test_solo_finale_steps_in_when_the_group_is_incomplete(self) -> None:
        self.put("elf-finale.jpg", "mattes/finale.webp")
        self.assertEqual(build_wrapped.load_art()[0], "finale")
        self.put("elf-finale-group.jpg")
        self.assertIn("finale", build_wrapped.load_art()[1])
        self.put("mattes/finale-group.webp")
        hero, art, matte = build_wrapped.load_art()
        self.assertEqual((hero, list(art), list(matte)), ("finale-group", ["finale-group"], ["finale-group"]))


def run_node(case: unittest.TestCase, harness: str) -> dict:
    """Run a snippet that prints one JSON object, and hand that object back."""
    if not shutil.which("node"):
        case.skipTest("node not available")
    proc = subprocess.run(["node", "-e", harness], capture_output=True, text=True, check=False)
    case.assertEqual(proc.returncode, 0, f"stdout={proc.stdout}\nstderr={proc.stderr}")
    return json.loads(proc.stdout)


def js_function(name: str) -> str:
    """The real source of a top-level function in web/deck.js."""
    m = re.search(rf"^function {name}\([^\n]*\) \{{\n.*?^\}}\n", DECK_JS.read_text(encoding="utf-8"), re.DOTALL | re.MULTILINE)
    assert m, f"{name}() not found in web/deck.js"
    return m[0]


class TestMusicFirstUnwrapChoreography(unittest.TestCase):
    def test_v10_waiting_hacks_are_gone(self) -> None:
        js, css = DECK_JS.read_text(encoding="utf-8"), (ROOT / "web" / "deck.css").read_text(encoding="utf-8")
        for relic in ("Needle dropping", "waitPlay", "unwrapping", "spin-dot", "Snd.unwrap", "unwrap: fx("):
            self.assertNotIn(relic, js)
        for relic in ("unwrapping", "spin-dot", "ctaPulse"):
            self.assertNotIn(relic, css)
        self.assertIn("performance.now() < sfxQuietUntil", js)

    def test_unwrap_turns_the_page_in_the_same_tick(self) -> None:
        res = run_node(self, f"""
        function runCase({{ sound, soundChosen, bootLocked = false, cur = 0, reduced = false }}) {{
          const events = [], SW = 440, SH = 780, REDUCED = {{ matches: reduced }};
          const setTimeout = () => {{ throw new Error("unwrap() must not wait"); }};
          const Snd = new Proxy({{}}, {{ get: (_, k) => (...a) => events.push("Snd." + k + ":" + a) }});
          const setSound = (on) => {{ sound = on; events.push("setSound:" + on); }};
          const resumeDeck = () => {{}};
          const setPlay = (on) => events.push("setPlay:" + on);
          const go = (n, o) => {{ cur = n; events.push("go:" + n + ":silent=" + !!(o && o.silent)); }};
          const burst = () => events.push("burst");
          {js_function("unwrap")}
          const back = unwrap();
          return {{ cur, sound, events, sync: back === undefined }};
        }}
        console.log(JSON.stringify({{
          playing: runCase({{ sound: true, soundChosen: false }}),
          muted: runCase({{ sound: false, soundChosen: true }}),
          undecided: runCase({{ sound: false, soundChosen: false }}),
          reduced: runCase({{ sound: true, soundChosen: false, reduced: true }}),
          locked: runCase({{ sound: false, soundChosen: false, bootLocked: true }}),
          secondTap: runCase({{ sound: true, soundChosen: false, cur: 1 }}),
        }}));
        """)
        turn = ["setPlay:true", "go:1:silent=true", "burst", "burst"]
        self.assertEqual(res["playing"], {"cur": 1, "sound": True, "events": turn, "sync": True})
        self.assertEqual(res["muted"], {"cur": 1, "sound": False, "events": turn, "sync": True})
        self.assertEqual(res["undecided"]["events"], ["Snd.hushSfx:1250", "setSound:true", *turn])
        self.assertEqual(res["reduced"]["events"][:2], ["setPlay:false", "go:1:silent=true"])
        self.assertEqual(res["locked"]["events"], [])
        self.assertEqual(res["secondTap"]["events"], [])

    def test_cover_lasts_seven_seconds_and_leaves_without_a_sound(self) -> None:
        js = DECK_JS.read_text(encoding="utf-8")
        self.assertRegex(js, r"SECS = \[7, ")
        self.assertIn("if (elapsed >= SECS[cur]) { if (cur < N - 1) go(cur + 1, { silent: cur === 0 });", js)
        self.assertIn("if (playing && !bootLocked && ", js)


class TestPlayOverlayFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.html = (ROOT / "web" / "deck.html").read_text(encoding="utf-8")
        cls.js = DECK_JS.read_text(encoding="utf-8")
        at = cls.html.index("window.__awBoot = (() => {")
        cls.boot_js = cls.html[at : cls.html.index("</script>", at)]

    def test_single_play_button_is_part_of_the_splash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "deck.html"
            build_wrapped.build_html({"meta": {"year": 2031}}, out)
            html = out.read_text(encoding="utf-8")
        splash = html[html.index('<div id="bootLoader"') : html.index("<script>")]
        self.assertLess(len(html[: html.index("<script>")].encode()), 300_000)
        self.assertRegex(splash, r'id="bootActions"[^>]* inert>')
        self.assertRegex(splash, r'<button type="button" id="bootPlay"[^>]*><svg.*?</svg><span>Play 2031 Wrapped</span></button>')
        self.assertIn("Tap to play with music", splash)
        self.assertNotIn("bootMute", html)
        self.assertNotIn("Enter without music", html)
        self.assertNotIn("Play without music", html)
        self.assertIn('id="jukePlay"', html)

    def test_only_a_choice_or_a_broken_script_lifts_the_splash(self) -> None:
        self.assertNotIn("DOMContentLoaded", self.boot_js)
        self.assertNotIn("embed", self.boot_js)
        self.assertNotIn("bootMute", self.boot_js)
        res = run_node(self, f"""
        function splash() {{
          const nodes = {{}}, on = {{}}, timers = [], picks = [];
          const node = (id) => nodes[id] ??= {{ id, style: {{}}, attrs: {{}}, cls: new Set(), inert: id === "bootActions", gone: false,
            classList: {{ add: (c) => nodes[id].cls.add(c) }}, setAttribute(k, v) {{ this.attrs[k] = v; }}, getAttribute: () => "", remove() {{ this.gone = true; }} }};
          const window = {{}}, document = {{ getElementById: node }}, matchMedia = () => ({{ matches: false }});
          const addEventListener = (n, f) => {{ on[n] = f; }}, removeEventListener = (n, f) => {{ if (on[n] === f) delete on[n]; }};
          const setTimeout = (f, ms) => timers.push({{ f, ms }});
          {self.boot_js}
          const key = (k, target = {{}}, extra = {{}}) => {{ let kept = 0; on.keydown && on.keydown({{ key: k, target, preventDefault() {{ kept++; }}, stopImmediatePropagation() {{ kept++; }}, ...extra }}); return kept; }};
          return {{ boot: window.__awBoot, node, on, timers, picks, key, enter: (m) => picks.push(m) }};
        }}
        const out = {{}};
        {{ const s = splash(); s.boot.step(75, "x"); s.node("bootPlay").onclick(); s.key("Enter");
          out.early = {{ gone: s.boot.gone, timers: s.timers.length, inert: s.node("bootActions").inert, bar: s.node("bootBar").style.transform }}; }}
        {{ const s = splash(); s.boot.ready(s.enter);
          out.ready = {{ gone: s.boot.gone, timers: s.timers.length, inert: s.node("bootActions").inert, cls: [...s.node("bootLoader").cls], now: s.node("bootTrack").attrs["aria-valuenow"] }};
          s.key("Enter", {{}}, {{ repeat: true }}); s.key("Enter", {{}}, {{ ctrlKey: true }}); s.key("m"); out.ignored = s.picks.length;
          out.space = s.key(" "); s.node("bootPlay").onclick(); s.key("Enter"); out.once = s.picks; out.lifted = s.boot.gone && s.node("bootLoader").cls.has("out"); s.timers[0].f(); out.removed = s.node("bootLoader").gone; }}
        {{ const s = splash(); s.boot.ready(s.enter); s.node("bootPlay").onclick(); out.click = s.picks; }}
        {{ const s = splash(); s.on.error(); out.brokenBefore = s.boot.gone; }}
        {{ const s = splash(); s.boot.claim(); s.on.error(); out.brokenAfter = s.boot.gone; }}
        {{ const s = splash(); s.boot.ready(() => {{ throw new Error("x"); }}); try {{ s.node("bootPlay").onclick(); }} catch (_) {{}} out.brokenEnter = s.boot.gone; }}
        console.log(JSON.stringify(out));
        """)
        self.assertEqual(res["early"], {"gone": False, "timers": 0, "inert": True, "bar": "translateX(-25%)"})
        self.assertEqual(res["ready"], {"gone": False, "timers": 0, "inert": False, "cls": ["ready"], "now": 100})
        self.assertEqual(res["ignored"], 0)
        self.assertEqual(res["space"], 2, "the key press must neither scroll nor reach the deck")
        self.assertEqual(res["once"], [True])
        self.assertTrue(res["lifted"])
        self.assertTrue(res["removed"])
        self.assertEqual(res["click"], [True])
        self.assertTrue(res["brokenBefore"])
        self.assertFalse(res["brokenAfter"])
        self.assertTrue(res["brokenEnter"])

    def handoff(self, body: str) -> dict:
        """The deck's side of the splash, on a clock the test turns by hand."""
        a = self.js.index("window.__awAddTrack = ")
        b = self.js.index("/* a finger only counts as a tap once it lifts", a)
        return run_node(self, f"""
        function deckWith(srcs) {{
          const log = [], timers = [], window = {{ localStorage: {{ setItem: (k, v) => log.push("opener:" + v) }}, sessionStorage: {{ setItem() {{}} }} }}; let now = 0;
          const setTimeout = (f, ms) => timers.push({{ f, at: now + ms }}), clearTimeout = (id) => {{ if (timers[id - 1]) timers[id - 1].f = null; }};
          const PLAYLIST = srcs.map((src, i) => ({{ title: "ABC"[i], src }})), SONGS = PLAYLIST.length, REDUCED = {{ matches: false }};
          let song = 0, sound = false, soundChosen = false, wantAutoPlay = false, pendingTrackPlay = false, bootLocked = true, bootReady = false, playing = false;
          const bar = {{}}, deck = {{}}, root = {{ classList: {{ toggle() {{}} }} }}, $ = () => bar, label = () => {{}}, autoStart = () => log.push("autoStart");
          const Snd = {{ load: () => log.push("load:" + (SONGS ? PLAYLIST[song].title : "")), hushSfx: (ms) => log.push("hush:" + ms), start: () => log.push("start:" + PLAYLIST[song].title) }};
          const setSound = (on) => {{ sound = on; pendingTrackPlay = on && SONGS > 0 && !PLAYLIST[song].src; log.push("setSound:" + on); }};
          const setPlay = (on) => {{ playing = on; log.push("setPlay:" + on); }};
          window.__awBoot = {{ step: (n) => log.push(n), ready: () => log.push("ready"), dismiss: () => log.push("dismiss") }};
          {self.js[a:b]}
          setBootLock(true); waitForOpener();
          return {{ log, enter, add: (t) => window.__awAddTrack(t, "data:," + t), tick: (ms) => {{ now += ms; timers.forEach((t) => {{ if (t.f && t.at <= now) {{ const f = t.f; t.f = null; f(); }} }}); }},
            get state() {{ return {{ song, sound, soundChosen, bootLocked, bootReady, playing, inert: [deck.inert, bar.inert] }}; }} }};
        }}
        const out = {{}};
        {body}
        console.log(JSON.stringify(out));
        """)

    def test_ready_at_once_without_songs_or_with_the_opener_in_hand(self) -> None:
        res = self.handoff("""
        out.none = deckWith([]).log; out.inHand = deckWith(["u", "u", "u"]).log;
        """)
        self.assertEqual(res["none"][-1], "ready")
        self.assertEqual(res["inHand"], ["load:A", "ready"])

    def test_progress_follows_the_songs_until_the_opener_lands(self) -> None:
        res = self.handoff("""
        { const d = deckWith(["", "", ""]); d.add("C"); d.add("B"); d.tick(1499); out.before = d.state.bootReady; d.add("A"); d.tick(9000); out.opener = d.log; out.song = d.state.song; }
        { const d = deckWith(["", "", ""]); d.add("B"); d.tick(1500); out.standIn = d.log; out.standInSong = d.state.song; d.add("A"); out.stays = d.state.song; }
        """)
        self.assertFalse(res["before"])
        self.assertEqual(res["opener"], [75, 86, 94, "load:A", "ready"])
        self.assertEqual(res["song"], 0)
        self.assertEqual(res["standIn"], [75, 86, "opener:B", "load:B", "ready"])
        self.assertEqual((res["standInSong"], res["stays"]), (1, 1))

    def test_nobody_waits_longer_than_six_seconds(self) -> None:
        res = self.handoff("""
        const d = deckWith(["", "", ""]); d.tick(5999); out.before = d.log.includes("ready"); d.tick(1); out.after = d.log.includes("ready");
        d.enter(true); d.add("C"); out.late = d.log.at(-1); out.song = d.state.song;
        """)
        self.assertEqual((res["before"], res["after"]), (False, True))
        self.assertEqual((res["late"], res["song"]), ("start:C", 2))

    def test_play_and_mute_open_the_deck(self) -> None:
        res = self.handoff("""
        for (const music of [true, false]) {
          const d = deckWith(["u"]); const locked = d.state; d.log.length = 0; d.enter(music); const log = [...d.log]; d.enter(true);
          out[music] = { locked, log, state: d.state, again: d.log.length - log.length };
        }
        """)
        for case in res.values():
            self.assertEqual(case["locked"]["inert"], [True, True])
            self.assertFalse(case["locked"]["playing"])
            self.assertEqual(case["state"]["inert"], [False, False])
            self.assertFalse(case["state"]["bootLocked"])
            self.assertTrue(case["state"]["playing"])
            self.assertEqual(case["again"], 0)
        self.assertEqual(res["true"]["log"], ["hush:1250", "setSound:true", "dismiss", "setPlay:true"])
        self.assertEqual(res["false"]["log"], ["setSound:false", "dismiss", "setPlay:true"])
        self.assertTrue(res["false"]["state"]["soundChosen"])

    def test_the_deck_is_deaf_while_locked_and_only_autostarts_without_a_splash(self) -> None:
        self.assertIn("if (bootLocked || e.metaKey || e.ctrlKey || e.altKey) return;", self.js)
        self.assertIn("waitForOpener(); } else if (!EMBED) autoStart();", self.js)
        self.assertRegex(self.js, r"window\.agentWrapped = \{ enter, ")
        self.assertIn(" bootLocked, bootReady, ", self.js[self.js.index("get state()") :])


class TestBookComparisonRendering(unittest.TestCase):
    def test_renders_chosen_book_and_falls_back_for_legacy_payloads(self) -> None:
        js = DECK_JS.read_text(encoding="utf-8")
        a = js.index("const Bc = ")
        b = js.index("/* hands-on is the merged time", a)
        snippet = js[a:b]
        res = run_node(self, f"""
        const num = (n) => Math.round(Number(n) || 0).toLocaleString("en-US");
        const esc = (s) => String(s ?? "");
        const plural = (n, s, p = s + "s") => `${{num(n)}} ${{Math.round(Number(n)) === 1 ? s : p}}`;
        function evalBook(Hd, cachePct) {{
          {snippet}
          const quip = bookCopies >= 1.5 ? `${{bookCount}} ${{esc(bookQuip)}}, and you <em>skimmed</em> the diffs.` : `Small glass, big feelings.`;
          const tokenSub = bookCopies >= 1.5 ? `tokens · ${{bookCount}}× ${{bookShort}}` : "tokens burned";
          return {{ wpLine, quip, tokenSub, bookCopies, bookCount }};
        }}
        const out = {{
          lotr: evalBook({{ tokens_total: 412500000, active_days: 100, book_comparison: {{ title: "The Lord of the Rings", short_title: "Lord of the Rings", unit: "copies of The Lord of the Rings", quip_plural: "Lord of the Rings trilogies", copies: 644.5, tokens_per_copy: 640000 }} }}, 80),
          duneSmall: evalBook({{ tokens_total: 320000, active_days: 10, book_comparison: {{ title: "Dune", short_title: "Dune", unit: "copies of Dune", quip_plural: "copies of Dune", copies: 1.3, tokens_per_copy: 250000 }} }}, 10),
          legacy: evalBook({{ tokens_total: 15600000, active_days: 30, war_and_peace_equiv: 20.0 }}, 60),
        }};
        console.log(JSON.stringify(out));
        """)
        self.assertIn("645 copies of The Lord of the Rings", res["lotr"]["wpLine"])
        self.assertNotIn("War and Peace", res["lotr"]["wpLine"])
        self.assertIn("645 Lord of the Rings trilogies", res["lotr"]["quip"])
        self.assertEqual(res["lotr"]["tokenSub"], "tokens · 645× Lord of the Rings")
        self.assertIn("1.3× Dune", res["duneSmall"]["wpLine"])
        self.assertIn("20 copies of War and Peace", res["legacy"]["wpLine"])
        self.assertEqual(res["legacy"]["tokenSub"], "tokens · 20× War and Peace")


class TestShareCardAndModal(unittest.TestCase):
    def test_flagship_card_has_all_ten_archetype_elf_themes_and_modal_markup(self) -> None:
        js = DECK_JS.read_text(encoding="utf-8")
        html = DECK_JS.with_name("deck.html").read_text(encoding="utf-8")
        for elf_key in ("squad", "midnight", "workshop", "mischief", "uprising", "obsessions", "muse", "output", "tea-hole", "mirror-3", "crew"):
            self.assertIn(elf_key, js)
        for el_id in ('id="shareModal"', 'id="sharePreview"', 'id="shareOpenX"', 'id="shareCopyBtn"', 'id="shareSaveBtn"', 'id="shareHooks"', 'id="shareArts"'):
            self.assertIn(el_id, html)
        # Open X Composer runs synchronously on desktop click (no preceding await that drops user activation)
        a = js.index("function openXWeb(")
        b = js.index("/* ───────────── the post for X.", a)
        body = js[a:b]
        self.assertIn('window.open(url, "_blank", "noopener,noreferrer")', body)
        self.assertNotIn("await ", body)

    def test_v23_hide_repos_doubled_separators_stale_blob_guard_mobile_modal_and_anecdote_strictness(self) -> None:
        js = DECK_JS.read_text(encoding="utf-8")
        # 1. Doubled separator regex masks my--app, foo__bar, notes - old
        self.assertIn('join("[\\\\s._-]*")', js)
        # 2. Share card always masks known repo names via maskCard
        self.assertIn("const maskCard =", js)
        self.assertIn("maskCard(cut(bare(q.head), 118))", js)
        # 3. Stale shareBlob cleared and guarded by monotonic shareGen
        self.assertIn("const myGen = ++shareGen;", js)
        self.assertIn("shareBlob = null; shareDownloaded = false;", js)
        self.assertIn("if (myGen !== shareGen) return;", js)
        # 4. Both desktop and mobile open the Share Card Studio modal first
        sa = js.index("async function shareToX()")
        sb = js.index("function openXWeb(", sa)
        share_body = js[sa:sb]
        self.assertIn("shareModal(true);", share_body)
        self.assertNotIn("navigator.share(", share_body)
        # 5. build_wrapped verifier rejects invented mirror-99 and tiny one-word quotes like "the"
        cands = {
            "quotes": [{"id": "q-01", "text": "Build the simplest thing that genuinely works for real users."}],
            "mirror": {"themes": [{"id": "mirror-01", "label": "Clarity"}]},
        }
        anec = {
            "unhinged_quote": {"winner": {"source_id": "q-01", "quote": "the", "context": "bad tiny quote"}},
            "mirror_insights": [{"source_id": "mirror-99", "title": "Fake", "body": "Invented id", "traits": ["A", "B", "C"]}],
        }
        notes = build_wrapped.verify_anecdotes(anec, cands)
        warns = [msg for lvl, msg in notes if lvl == "warn"]
        self.assertTrue(any("mirror-99" in w for w in warns), f"Expected mirror-99 warning, got {notes}")
        self.assertTrue(any("unhinged_quote.winner" in w for w in warns), f"Expected tiny quote warning, got {notes}")

    def test_pause_pauses_music_and_navigation_resumes_and_cover_omits_redundant_year(self) -> None:
        js = DECK_JS.read_text(encoding="utf-8")
        self.assertIn("COVER.coverLine", js)
        self.assertNotIn("COVER.edition.join", js)
        self.assertIn("soundPausedByDeck = true; setSound(false);", js)
        self.assertIn("resumeDeck();", js)
        self.assertIn("if (!playing && !REDUCED.matches) setPlay(true);", js)


if __name__ == "__main__":
    unittest.main()
