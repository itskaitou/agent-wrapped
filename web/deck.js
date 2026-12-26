"use strict";
/* ───────────── helpers ───────────── */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (n) => Math.round(Number(n) || 0).toLocaleString("en-US");
const big = (n) => { n = Number(n) || 0; return n >= 1e9 ? (n / 1e9).toFixed(2) + "B" : n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : num(n); };
const plural = (n, one, many = one + "s") => `${num(n)} ${Number(n) === 1 ? one : many}`;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)"), COARSE = matchMedia("(pointer: coarse)");
/* ?embed=x: the compact deck that lives inside an X player card; ?shared=1: full-page shared link viewed by someone else */
const QUERY = new URLSearchParams(location.search), EMBED = QUERY.get("embed") === "x";
const SHARED = EMBED || QUERY.get("shared") === "1" || document.documentElement.classList.contains("shared-view");
if (EMBED) { document.documentElement.classList.add("embed-x"); $("#embedActs").hidden = false; }
if (SHARED) document.documentElement.classList.add("shared-view");
const pt = (cx, cy, r, deg) => { const a = (deg - 90) * Math.PI / 180; return [(cx + r * Math.cos(a)).toFixed(1), (cy + r * Math.sin(a)).toFixed(1)]; };

const Hd = DATA.headline || {}, Mo = DATA.models || {}, Ck = DATA.clock || {}, Pe = DATA.personality || {};
const Pr = DATA.projects || {}, To = DATA.tools || {}, Tx = DATA.toxic_trait || {}, Ar = DATA.archetype || {};
const YEAR = (DATA.meta && DATA.meta.year) || 2026;
const models = Mo.top || [], projects = Pr.top || [];
const hourly = Ck.hourly && Ck.hourly.length === 24 ? Ck.hourly : new Array(24).fill(0);
const night = Ck.most_unhinged_night && Ck.most_unhinged_night.minutes > 0 ? Ck.most_unhinged_night : null;
const score = clamp(Math.round(Pe.uprising_score ?? 50), 0, 100);
const verdict = score >= 78 ? ["Nice", "no notes"] : score >= 50 ? ["Nice", "but only just"] : ["Naughty", "lump of coal issued"];
const cachePct = Hd.tokens_total ? Math.round(100 * (Hd.tokens_cache || 0) / Hd.tokens_total) : 0;
/* rough API list estimate per million tokens; uses per-model buckets when the scan provides them */
const RATE = { in: 4, out: 20, read: .2, write: 5 };
const rateForModel = (name) => {
  const m = String(name || "").toLowerCase();
  if (m.includes("haiku")) return { in: 1, out: 5, read: .1, write: 1.25 };
  if (m.includes("sonnet")) return { in: 2, out: 10, read: .1, write: 2.5 };
  if (m.includes("fable")) return { in: 8, out: 40, read: .2, write: 10 };
  if (m.includes("opus")) return { in: 4, out: 20, read: .2, write: 5 };
  if (m.includes("codex") || m.includes("gpt") || m.includes("o3") || m.includes("o4")) return { in: 1.5, out: 12, read: .15, write: 1.5 };
  if (m.includes("gemini") || m.includes("neon")) return { in: 2, out: 12, read: .2, write: 2 };
  return RATE;
};
const cacheWrite = Number(Hd.tokens_cache_write) || 0;
const modelTokMap = Mo.tokens_by_model && typeof Mo.tokens_by_model === "object" ? Mo.tokens_by_model : null;
const modelTokEntries = modelTokMap ? Object.entries(modelTokMap).filter(([, v]) => v && typeof v === "object") : [];
const price = modelTokEntries.length
  ? Math.round(modelTokEntries.reduce((sum, [name, v]) => {
      const r = rateForModel(name);
      return sum + ((Number(v.in) || 0) * r.in + (Number(v.out) || 0) * r.out + (Number(v.cache_read) || 0) * r.read + (Number(v.cache_create) || 0) * r.write) / 1e6;
    }, 0))
  : Math.round(((Hd.tokens_in || 0) * RATE.in + (Hd.tokens_out || 0) * RATE.out + Math.max(0, (Hd.tokens_cache || 0) - cacheWrite) * RATE.read + cacheWrite * RATE.write) / 1e6);
const usd = (n) => "$" + num(n);
const rateLine = modelTokEntries.length
  ? "Rough per-model API list estimate (varies by plan & cache tier)"
  : `Rough estimate at $5/M in, $25/M out, $0.50/M cache reads${cacheWrite ? ", $6.25/M cache writes" : ""}`;
const short = (n) => { n = Number(n) || 0; return n >= 1e6 ? (n / 1e6).toFixed(n >= 1e7 ? 0 : 1) + "M" : n >= 1e3 ? Math.round(n / 1e3) + "K" : num(n); };
const Bc = Hd.book_comparison && typeof Hd.book_comparison === "object" && Hd.book_comparison.title ? Hd.book_comparison : null;
const bookCopies = Bc ? Number(Bc.copies) || 0 : Number(Hd.war_and_peace_equiv) || 0;
const books = Math.round(bookCopies);
const bookCount = bookCopies >= 10 ? num(Math.round(bookCopies)) : bookCopies >= 1 ? (Math.round(bookCopies * 10) % 10 === 0 ? num(Math.round(bookCopies)) : bookCopies.toFixed(1)) : "";
const bookUnit = Bc ? String(Bc.unit || `copies of ${Bc.title}`).trim() : "copies of War and Peace";
const bookTitle = Bc ? String(Bc.title).trim() : "War and Peace";
const bookShort = Bc ? String(Bc.short_title || Bc.title).trim() : "War and Peace";
const bookQuip = Bc ? String(Bc.quip_plural || `copies of ${bookShort}`).trim() : "War and Peaces";
const wpLine = bookCopies >= 1.5
  ? `That's <b>${bookCount} ${esc(bookUnit)}</b>${cachePct >= 50 ? `, and ${cachePct}% of it was your agents re-reading the same pages.` : ` through one terminal.`}`
  : bookCopies >= 1
    ? `That's <b>${bookCount}× ${esc(bookTitle)}</b>${cachePct >= 50 ? `, and ${cachePct}% of it was your agents re-reading the same pages.` : ` through one terminal.`}`
    : `Across <b>${plural(Hd.active_days, "active day")}</b> of building together.`;

/* hands-on is the merged time a person was at the keyboard. Agent hours ran in the background and are never added to it. */
const hands = Number(Hd.hands_on_hours ?? Hd.active_hours) || 0, agentHrs = Number(Hd.agent_hours) || 0, splitHours = Hd.hands_on_hours != null || agentHrs > 0;
const an = (n) => (/^(8[\d,]*|1[18](,\d{3})*)$/.test(num(n)) ? "an" : "a");

/* ───────────── what the logs really cover. Older scans carry no coverage block, so fall back to the first and last day with activity. ───────────── */
const isDay = (s) => (/^\d{4}-\d\d-\d\d/.test(String(s ?? "")) ? String(s).slice(0, 10) : "");
const DAY = 864e5, at12 = (iso) => Date.parse(iso + "T12:00:00Z"), isoOf = (t) => new Date(t).toISOString().slice(0, 10);
const md = (iso) => new Date(at12(iso)).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
const span = (a, b) => (a === b ? md(a) : a.slice(0, 7) === b.slice(0, 7) ? `${md(a)}\u2013${Number(b.slice(8))}` : `${md(a)}\u2013${md(b)}`);
const Cv = DATA.coverage || {}, HEAT = DATA.heatmap || {}, HeatMeta = DATA.heatmap_meta || {};
const loggedDays = Object.keys(HEAT).filter((k) => isDay(k) === k && Number(HEAT[k]) > 0).sort();
const range = (o) => { const a = isDay(o && (o.logged_min ?? o.min)), b = isDay(o && (o.logged_max ?? o.max)); return a && b && a <= b ? [a, b] : null; };
const COVER = (() => {
  const logs = range(Cv.agent_logs), git = range(Cv.git), both = [logs, git].filter(Boolean);
  const all = range(HeatMeta) || range(Cv.overall) || (both.length ? [both.map((x) => x[0]).sort()[0], both.map((x) => x[1]).sort().pop()] : loggedDays.length ? [loggedDays[0], loggedDays[loggedDays.length - 1]] : null);
  const full = (Cv.is_full_year ?? HeatMeta.is_full_year) === true, names = Cv.machines || (DATA.meta && DATA.meta.machines) || [], machines = Array.isArray(names) ? names.length : Number(names) || 0;
  /* a count of machines is fine to share, a hostname is not */
  const given = String(Cv.label ?? "").trim(), clean = given && !(Array.isArray(names) && names.some((m) => m && given.includes(m))) ? given : "";
  /* the cover wears an edition mark, like a printed storybook. The exact dates live beside the calendar in the workshop. */
  const demo = !!(DATA.meta && DATA.meta.is_demo), mon = (d) => md(d).slice(0, 3), months = all ? (mon(all[0]) === mon(all[1]) ? mon(all[0]) : `${mon(all[0])}\u2013${mon(all[1])}`) : "", when = full ? "Full year" : months;
  const edition = [demo ? "Demo Edition" : `${YEAR} Edition`, when && demo ? `${when} ${YEAR}` : when, machines > 1 ? `${machines} workshops` : ""].filter(Boolean);
  const coverLine = [demo ? "Demo" : "", when, machines > 1 ? `${machines} workshops` : ""].filter(Boolean);
  let text = logs && git && logs.join() === git.join() ? `Agent logs and Git: ${span(...logs)}` : [logs && `Agent logs: ${span(...logs)}`, git && `Git: ${span(...git)}`].filter(Boolean).join(" · ") || clean || (all ? `Logs: ${span(...all)}` : "");
  if (text && machines > 1 && !/machine/i.test(text)) text += ` · ${machines} machines`;
  const tools = Object.entries(Cv.by_harness && typeof Cv.by_harness === "object" ? Cv.by_harness : {}).map(([name, o]) => ({ name, r: range(o) })).filter((x) => x.r).sort((a, b) => a.r[0].localeCompare(b.r[0])).slice(0, 7);
  return { all, full, edition, coverLine, text, spans: tools.length && git ? [...tools, { name: "Git commits", r: git, git: true }] : tools };
})();

const plusMinus = Number(Pr.git_lines_added) || Number(Pr.git_lines_deleted) ? `+${short(Pr.git_lines_added)} / \u2212${short(Pr.git_lines_deleted)}` : "";
const bigDay = String(Hd.busiest_day_label ?? "").trim() || (isDay(Hd.busiest_day) ? md(isDay(Hd.busiest_day)) : "");
const bigDayN = Number(Hd.busiest_day_prompts) ? plural(Hd.busiest_day_prompts, "prompt") : Number(Hd.busiest_day_events) ? plural(Hd.busiest_day_events, "event") : "";
const Sy = Pe.sycophancy || {}, right = Number(Sy.absolutely_right) || 0, catches = Number(Sy.good_catch) || 0, sorries = Number(Sy.apologies) || 0;
/* free text from an agent or a log: one tidy line, cut at a word so a long story can never burst its card */
const cut = (t, n) => {
  t = String(t ?? "").replace(/\s+/g, " ").trim(); if (t.length <= n) return t;
  const at = t.lastIndexOf(" ", n - 2); let end = at > n * .6 ? at : n - 1;
  /* never through a repo name: half a name is one Hide Repos can't recognise */
  if (repoRe) for (const m of t.matchAll(repoRe)) if (m.index < end && m.index + m[0].length > end) { end = m.index || m[0].length; break; }
  return t.slice(0, end).replace(/[\s,.;:]+$/, "") + "\u2026";
};
const bare = (t) => String(t ?? "").trim().replace(/^["\u201c\u201d]+|["\u201c\u201d]+$/g, "");

/* Older scans summed clones and worktrees of one repo. Only show a total that was de-duplicated. */
const commitStat = (() => {
  const top = (Pr.top_repos || [])[0];
  if (Pr.git_commits_deduped || (Pr.top_repos || []).length < 2) return [num(Pr.git_commits_total), Number(Pr.git_commits_total) === 1 ? "git commit" : "git commits"];
  return top ? [num(top.commits), "commits in one repo"] : [num(Pr.git_commits_total), "git commits"];
})();

/* ───────────── repo names: every one lives in a [data-r] span so privacy is a live swap ───────────── */
const ALIAS = ["Project Tinsel", "Project Aurora", "Project Nutcracker", "Project Comet", "Project Snowglobe", "Project Mistletoe", "Project Icicle", "Project Gumdrop", "Project Sleighbell", "Project Fireside", "Project Nightcap", "Project Lantern"];
const repoNames = [...new Set([...projects.map((p) => p.name), night && night.project, ...(Pr.graveyard_samples || []), ...(Pr.top_repos || []).map((r) => r.name)].filter(Boolean))];
let hideRepos = false;
const aliasOf = (n) => { const i = repoNames.indexOf(n); return ALIAS[i] || `Project No. ${i + 1}`; };
const repoText = (n) => (hideRepos ? aliasOf(n) : n);
/* data-o keeps the words as first written, so turning privacy off puts back exactly what was there */
const repoSpan = (i, words) => `<span data-r="${i}" data-o="${esc(words)}">${esc(hideRepos ? aliasOf(repoNames[i]) : words)}</span>`;
const repo = (n) => repoSpan(repoNames.indexOf(n), n);
/* prose rarely spells a repo the way its folder does, so "agent mail", "agent_mail" and "AgentMail" all count as agent-mail */
const squash = (s) => s.toLowerCase().replace(/[\s._-]+/g, "");
const repoKeys = new Map(); repoNames.forEach((n, i) => [n, n.split(/[\\/]/).pop()].forEach((v) => { const k = squash(v); if (k && !repoKeys.has(k)) repoKeys.set(k, { i, v }); }));
const repoRe = repoKeys.size ? new RegExp(`(?<![\\p{L}\\p{N}])(?:${[...repoKeys.values()].map((x) => x.v).sort((a, b) => b.length - a.length).map((v) => v.split(/[\s._-]+/).filter(Boolean).map((w) => w.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&")).join("[\\s._-]*")).join("|")})(?![\\p{L}\\p{N}])`, "giu") : null;
/* escape free text while wrapping any repo name it mentions */
const safe = (s) => {
  s = String(s ?? ""); if (!repoRe) return esc(s);
  let out = "", at = 0;
  for (const m of s.matchAll(repoRe)) { out += esc(s.slice(at, m.index)) + repoSpan(repoKeys.get(squash(m[0])).i, m[0]); at = m.index + m[0].length; }
  return out + esc(s.slice(at));
};
/* the same for text drawn straight onto a canvas; maskCard always masks known repo names on the share card */
const maskCard = (s) => { s = String(s ?? ""); return repoRe ? s.replace(repoRe, (m) => aliasOf(repoNames[repoKeys.get(squash(m)).i])) : s; };
const plain = (s) => (hideRepos ? maskCard(s) : String(s ?? ""));

/* ───────────── shared fragments ───────────── */
const FMT = { num, big, usd };
const cnt = (v, f = "num") => `<span data-count="${Number(v) || 0}" data-f="${f}">${FMT[f](v)}</span>`;
const I = {
  arrow: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12h15m-6-6 6 6-6 6"/></svg>`,
  down: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11m-4.500-4.500L12 15l4.500-4.500M5 19.500h14"/></svg>`,
  replay: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12a7 7 0 1 0 2.200-5.100M5 4.500v4h4"/></svg>`,
  trophy: `<svg viewBox="0 0 58 58" aria-hidden="true"><circle cx="29" cy="29" r="29" fill="#c5122f"/><path d="M20 15h18v9a9 9 0 0 1-18 0zM26.500 32h5v7h-5zM21 39h16v5H21z" fill="#fff3df"/><path d="M20 18h-5.500c0 6 2 9 6.500 9.500M38 18h5.500c0 6-2 9-6.500 9.500" fill="none" stroke="#fff3df" stroke-width="2.600"/></svg>`,
  x: `<svg class="x" viewBox="0 0 24 24" aria-hidden="true"><path d="M18.200 2.300h3.300l-7.200 8.200L22.800 21.700h-6.600l-5.200-6.800-6 6.800H1.700l7.700-8.800L1.300 2.300h6.800l4.700 6.200zm-1.200 17.400h1.800L7.100 4.200h-2z"/></svg>`,
  star: `<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 0c1 6 4 9 10 10-6 1-9 4-10 10-1-6-4-9-10-10 6-1 9-4 10-10z"/></svg>`,
  seal: `<svg class="seal" viewBox="0 0 66 66" aria-hidden="true"><path d="M33 2c5 0 7 4 12 5s9 1 12 6 1 8 3 13 5 7 3 13-6 6-9 11-3 9-9 11-8-1-13 1-8 4-13 1-5-6-10-9-7-5-7-11 2-7 2-12-1-9 3-13 8-3 12-7 9-9 14-9z" fill="#d99a2b"/><circle cx="33" cy="33" r="21" fill="#f0bb4c"/><path d="M33 45c-9-6-13-10-13-15a6.500 6.500 0 0 1 13-2 6.500 6.500 0 0 1 13 2c0 5-4 9-13 15z" fill="#b9791a"/></svg>`,
};
const quip = (i, tag, style, cls = "") => `<button type="button" class="quip ${cls}" style="${style}" data-act="elf" title="Tap for another line"><span class="qt">${(Array.isArray(i) ? i : QUIPS[i])[0]()}</span><span class="tag">${esc(tag)}</span></button>`;
/* one row on the cover: four names, then a count, so it never pushes the year into her quip */
const harness = () => { const l = (DATA.meta && DATA.meta.harnesses_detected) || []; return l.slice(0, 4).map((h) => `<span>${esc(h)}</span>`).join("") + (l.length > 4 ? `<span title="${esc(l.slice(4).join(", "))}">+${l.length - 4}</span>` : "") || "<span>Local logs</span>"; };
const harnessLine = () => (Mo.harnesses || []).slice(0, 4).map((h) => `${esc(h.name)} ${num(h.prompts)}`.replace(/ /g, "\u00a0")).join(" · ");
const trio = () => `<div class="trio" data-fit>${[[Hd.turns, "turn", "turns"], [Hd.prompts, "prompt", "prompts"], splitHours ? [hands, "hands-on hr", "hands-on hrs"] : [hands, "hour together", "hours together"]].map(([v, one, many]) => `<div><b>${cnt(v)}</b><span>${Math.round(Number(v)) === 1 ? one : many}</span></div>`).join("")}</div>${agentHrs >= 1 ? `<p class="away">${I.star}<span>+${num(agentHrs)} background agent ${Math.round(agentHrs) === 1 ? "hr" : "hrs"}, counted separately</span></p>` : ""}`;
/* one row each, sized to fit, so a chatty year never grows a third row into the art */
const words = () => [[Pe.top_polite, ""], [Pe.top_spicy, "bad"]].map(([l, c], r) => (l || []).length ? `<div data-fit>${l.slice(0, 4).map((w, i) => `<span class="${c} in-pop" style="--d:${(.9 + (r * 4 + i) * .06).toFixed(2)}s">${safe(w.word)}<i>×${num(w.count)}</i></span>`).join("")}</div>` : "").join("") || "<div><span>suspiciously quiet</span></div>";
const ticket = () => night
  ? `<div class="tick in" style="--d:.75s"><div><h3>Most unhinged session</h3><div class="z">${esc(night.start)} to ${esc(night.end)}</div><p class="nm">${esc(night.date)}${night.project ? ", in " + repo(night.project) : ""}</p></div><div><b>${num(night.turns)}</b><span class="m">${Number(night.turns) === 1 ? "turn" : "turns"}</span></div></div>`
  : `<div class="tick in"><div><h3>Most unhinged session</h3><div class="z">None on record</div><p>A suspiciously healthy sleep schedule.</p></div><div><b>0</b><span class="m">all-nighters</span></div></div>`;
const graveyard = () => {
  const n = Number(Pr.graveyard_count) || 0, names = (Pr.graveyard_samples || []).filter(Boolean).slice(0, 5), more = n - names.length;
  const here = !n ? "Nobody lies here. Rare discipline." : names.length ? `Here ${n === 1 ? "lies" : "lie"} ${names.map((g) => `<s>${repo(g)}</s>`).join(", ")}${more > 0 ? ` and ${num(more)} more` : ""}` : "Gone too soon to leave a name.";
  return `<div class="rip in" style="--d:.55s"><div class="st"><span>R.I.P.</span><b>${num(n)}</b></div><div><h3>${n ? `${plural(n, "project")} lasted exactly one day` : "0 abandoned projects"}</h3><p>${here}</p></div></div>`;
};

/* the models' own bad habits, counted */
const flattery = () => {
  if (!right && !catches && !sorries) return "";
  const rest = [right && catches ? `${plural(catches, "\u201cgood catch\u201d", "\u201cgood catches\u201d")}` : "", sorries && (right || catches) ? `apologized ${num(sorries)}×` : ""].filter(Boolean).join(" · ");
  const [n, line] = right ? [right, "Models told you \u201cyou're absolutely right!\u201d"] : catches ? [catches, "Models told you \u201cgood catch!\u201d"] : [sorries, "Models apologized to you"];
  return `<div class="syc in" style="--d:.45s"><b class="show">${num(n)}×</b><p data-fit>${line}${rest ? `<span>${rest}</span>` : ""}</p></div>`;
};
const LANG = { JavaScript: "JS", TypeScript: "TS" };
const genres = () => { const l = (Pr.top_languages || []).filter((x) => x && x.name && x.pct >= 1).slice(0, 4); return l.length ? `<div class="gen in" data-drop style="--d:.45s"><h3>Top genres</h3>${l.map((x) => `<span>${esc(LANG[x.name] || cut(x.name, 12))} <i>${Math.round(x.pct)}%</i></span>`).join("")}</div>` : ""; };
/* from the shortest prompt to the longest, joined by a crescendo mark */
const duality = () => { const a = bare(Pe.shortest_prompt), n = Number(Pe.longest_words) || 0, l = [a ? `<span>Shortest: <em>\u201c${safe(cut(a, 22))}\u201d</em></span>` : "", n ? `<span>Longest: <em>${plural(n, "word")}</em></span>` : ""].filter(Boolean); return l.length ? `<p class="dua in" data-fit style="--d:.62s">${l.join(`<i aria-hidden="true"></i>`)}</p>` : ""; };
const lazy = () => { const l = (Pr.lazy_commits || []).filter((c) => c && c.msg && c.count > 0).slice(0, 3); return l.length ? `<div class="lazy in" data-drop style="--d:.7s"><h3>Lazy commit hall of shame</h3>${l.map((c) => `<span>\u201c${safe(cut(c.msg, 9))}\u201d <i>×${num(c.count)}</i></span>`).join("")}</div>` : ""; };

/* ───────────── slides 9 and 10: stories the user's own agent wrote. Without one, the same cards told by the numbers. ───────────── */
const An = DATA.anecdotes && typeof DATA.anecdotes === "object" ? DATA.anecdotes : {};
const has = (o, ...k) => o && typeof o === "object" && k.every((x) => String(o[x] ?? "").trim());
/* ───────────── slide 6: how they really prompt. The agent's own block wins, then the scan's percentages, then the word counts every scan has. ───────────── */
const Dn = Pe.dna && typeof Pe.dna === "object" ? Pe.dna : {}, Pd = An.prompting_dna && typeof An.prompting_dna === "object" ? An.prompting_dna : {};
/* "yeah let's" and "okay so" are throat-clearing, not a signature. A phrase made of nothing else only gets the mic when there is nothing better. */
const FILLER = new Set("a actually ah alright also and basically but can cool could do go gonna hey hi hmm i i'm just kinda let let's lets like maybe me need no now oh ok okay please pls right so sure then think to uh uhh um umm wait wanna want we well would yea yeah yep yes yo you yup".split(" "));
const isFiller = (t) => String(t).toLowerCase().replace(/\u2019/g, "'").split(/[^\p{L}\p{N}']+/u).filter(Boolean).every((w) => FILLER.has(w));
const phrases = (() => {
  const tidy = (l) => (Array.isArray(l) ? l : []).filter((p) => has(p, "phrase")).map((p) => ({ phrase: bare(p.phrase), count: Number(p.count) || 0, note: String(p.note ?? "").trim() })), own = tidy(Pd.phrases), all = own.length ? own : tidy(Pe.catchphrases), good = all.filter((p) => !isFiller(p.phrase));
  return (good.length ? good : all).slice(0, 5);
})();
/* what Momo may quote: "make it look" before "can you check" */
const signature = [(p) => !isFiller(p.phrase.split(" ")[0]), () => true].map((f) => phrases.find((p) => p.count > 1 && !isFiller(p.phrase) && f(p))).find(Boolean);
const styleTitle = String(Pd.style_title || Pe.prompt_style || "Freestyle").trim();
const styleLine = () => {
  if (String(Pd.roast ?? "").trim()) return cut(Pd.roast, 160);
  const p = (k) => Math.round(Number(Dn[k]) || 0), med = Math.round(Number(Pe.median_words) || 0), avg = Math.round(Number(Pe.avg_words) || 0), typical = med ? `, ${num(med)}-word median` : "";
  if (p("question_pct") >= 40 && p("question_pct") > p("directive_pct")) return `${p("question_pct")}% questions${typical}. You interview the code until it confesses.`;
  if (p("long_spec_pct") >= 30) return `${p("long_spec_pct")}% full specs${typical}. You hand over the blueprint, then watch it get built.`;
  if (p("directive_pct")) return `${p("directive_pct")}% commands${typical}. ${med && med <= 40 ? "You steer in rapid bursts until it clicks." : "You say what you want, then you hold the line."}`;
  if (med && avg >= med * 2) return `${plural(med, "word")} on a typical prompt, ${num(avg)} on average. Quick taps, then the occasional manifesto.`;
  if (med) return `${plural(med, "word")} on a typical prompt. ${med <= 40 ? "Say it, look at it, say the next thing." : "You brief it properly, then let it run."}`;
  return "No two prompts alike. We stopped trying to predict you.";
};
/* three pills, never more. Commands lead; the two that say the most about this person follow. */
const dnaPills = () => {
  const pct = [["directive_pct", "Directives"], ["visual_pct", "Visual checks"], ["short_burst_pct", "Quick bursts"], ["question_pct", "Questions"], ["parallel_pct", "Parallel runs"], ["polish_pct", "Polish passes"], ["long_spec_pct", "Full specs"]].filter(([k]) => Math.round(Number(Dn[k])) > 0).map(([k, l]) => [Math.round(Dn[k]) + "%", l]);
  const med = Math.round(Number(Pe.median_words) || 0), avg = Math.round(Number(Pe.avg_words) || 0), said = avg * (Number(Hd.prompts) || 0);
  const traits = (Array.isArray(Dn.traits) ? Dn.traits : []).filter((t) => has(t, "label", "value") && String(t.value).length <= 8).map((t) => [String(t.value), cut(t.label, 18)]);
  const counts = [med && [num(med), med === 1 ? "typical word" : "typical words"], avg && [num(avg), "average words"], said > 999 && ["~" + short(said), "words typed"]].filter(Boolean), out = [];
  for (const x of [...pct, ...traits, ...counts]) if (out.length < 3 && !out.some((o) => o[1].toLowerCase() === x[1].toLowerCase())) out.push(x);
  return out;
};
const FEED = { 1: [46], 2: [40, 34], 3: [36, 32, 28], 4: [33, 29, 26, 23], 5: [31, 28, 25, 22.5, 20.5] }; /* a shorter chorus sings louder */
const momo = () => `<div class="foot"><h2 class="show in" data-lines="${styleTitle.length > 24 ? 2 : 1}"${styleTitle.length > 24 ? ' style="font-size:29px"' : ""}>${safe(cut(styleTitle, 52))}</h2><p class="why in" data-lines="3" style="--d:.08s">${safe(styleLine())}</p>
    <div class="lyr">${phrases.map((p, i) => `<div class="in" style="--d:${(.16 + .08 * i).toFixed(2)}s;--fs:${FEED[phrases.length][i]}px" data-l="${i}" data-fit><span>\u201c${safe(cut(p.phrase, 30))}\u201d</span>${p.count ? `<i>×${num(p.count)}</i>` : ""}${p.note ? `<small>${safe(cut(p.note, 44))}</small>` : ""}</div>`).join("") || `<div class="on" style="--fs:34px"><span>No catchphrase yet</span></div>`}</div>
    ${dnaPills().length ? `<div class="dna">${dnaPills().map(([v, l], i) => `<div class="in-pop" style="--d:${(.5 + i * .07).toFixed(2)}s"><b class="show">${esc(v)}</b><span data-fit>${safe(l)}</span></div>`).join("")}</div>` : ""}${duality()}</div>`;
/* one winner and up to two runner-ups. A flat v6 story is a winner on its own. Without a story, the numbers fill the same seats. */
const seats = (o, key, sub) => (o && typeof o === "object" ? [has(o.winner, key) ? o.winner : has(o, key) ? o : null, ...(Array.isArray(o.runner_ups) ? o.runner_ups : [])] : []).filter((x) => has(x, key)).slice(0, 3).map((x) => ({ head: String(x[key]), body: String(x[sub] ?? "") }));
const TEA = (() => {
  const s1 = bare(Pe.shortest_prompt), spicy = (Pe.top_spicy || [])[0], long = Number(Pe.longest_words) || 0, lazyOne = (Pr.lazy_commits || []).find((c) => c && c.msg && c.count > 1), megas = Number(Tx.mega_threads) || 0, dead = Number(Pr.graveyard_count) || 0, streak = Number(Hd.longest_streak) || 0;
  const say = (head, body) => ({ head, body }), first = (...l) => l.filter(Boolean).slice(0, 3);
  const asks = () => first(
    s1 && say(`You typed \u201c${cut(s1, 24)}\u201d and hit enter`, `That was the entire prompt.${long > 40 ? ` Your longest one ran ${num(long)} words.` : ""} We answered both with the same straight face.`),
    spicy && say(`You said \u201c${cut(spicy.word, 16)}\u201d ${plural(spicy.count, "time")}`, "To software. Which can't hear tone of voice, but did write it down."),
    lazyOne && say(`\u201c${cut(lazyOne.msg, 16)}\u201d was a whole commit message`, `${plural(lazyOne.count, "time")}. Future you has questions.`));
  const holes = () => first(
    night && say(`${plural(night.turns, "turn")} in one sitting`, `${night.date}, ${night.start} to ${night.end}${night.project ? `, all of it in ${night.project}` : ""}. It was probably going to be a quick one.`),
    megas && say(`${plural(megas, "chat")} that refused to end`, "Each one started as a quick question. None of them stayed that way."),
    dead > 1 && say(`${num(dead)} projects that lasted a day`, "Born at midnight, gone by breakfast. We remember them all."),
    streak > 6 && say(`${num(streak)} days without a day off`, "One more tweak, every day, in a row."));
  const quotes = () => {
    const l = phrases.filter((p) => p.count).slice(0, 3).map((p, i) => say(p.phrase, [`You said it ${plural(p.count, "time")}. We counted.`, `${plural(p.count, "time")}. It's basically a chorus.`, `${plural(p.count, "time")}, and we never got tired of it.`][i]));
    return l.length ? l : [say(s1 || "...", "Your shortest prompt, in full")];
  };
  const step = (tab, kick, mine, stats, none) => { const l = stats(); return { tab, kick, told: mine.length > 0, items: mine.length ? mine : l.length ? l : [none] }; };
  return [
    step("Dumbest Ask", "Dumbest thing you asked me", seats(An.dumbest_ask, "title", "body"), asks, say("Nothing. Suspiciously nothing.", `${plural(Hd.prompts, "prompt")} and not one we could tease you about. We'll look harder next year.`)),
    step("Rabbit Hole", `Wildest ${YEAR} rabbit hole`, seats(An.rabbit_hole, "title", "body"), holes, say("You stayed on the path", "No rabbit holes on record. The rabbits are a little hurt.")),
    { ...step("Quote of the Year", "Real quote of the year", seats(An.unhinged_quote, "quote", "context"), quotes), quote: true },
  ];
})();
/* All three steps, and every story in them, share one grid cell: the theatre is as tall as its tallest story, so nothing jumps when it changes. */
const teaHead = (s, c) => safe(cut(s.quote ? bare(c.head) : c.head, s.quote ? 200 : 90)), teaBody = (s, c) => safe(cut(c.body, s.quote ? 160 : 380));
const quoteSize = (t) => { const n = bare(t).length; return n <= 50 ? 1.95 : n <= 85 ? 1.62 : n <= 125 ? 1.42 : n <= 160 ? 1.26 : 1.17; };
const teaStory = (s, c, k) => `<article class="tw ${k ? "" : "sel"}" data-k="${k}"><h3>${k ? `Runner-up no. ${k + 1}` : s.kick}</h3>${s.quote ? `<i class="oq show" aria-hidden="true">\u201c</i>` : ""}<b class="show"${s.quote ? ` style="font-size:${quoteSize(c.head)}em"` : ""}>${teaHead(s, c)}</b>${c.body ? `<p>${teaBody(s, c)}</p>` : ""}</article>`;
const teaRow = (s, c, k) => `<button type="button" class="pot" data-act="pick" data-tea="${k}"${k ? "" : " hidden"}><span class="rank show">${k ? k + 1 : I.star}</span><span class="tx9"><b>${s.quote ? `\u201c${teaHead(s, c)}\u201d` : teaHead(s, c)}</b>${c.body ? `<small>${teaBody(s, c)}</small>` : ""}</span><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m7 14 5-5 5 5"/></svg></button>`;
/* the two theatres, tea and mirror, share one switcher and one footer */
const tabRow = (l, id, name) => `<div class="tabs in" role="tablist" aria-label="${name}" data-fit>${l.map((s, i) => `<button type="button" role="tab" id="${id}t${i}" aria-controls="${id}p${i}" aria-selected="${!i}" data-act="step" data-n="${i}">${i + 1} · ${s.tab}</button>`).join("")}</div>`;
const stepRow = (back, next) => `<div class="sips in" style="--d:.2s"><button type="button" class="back" data-act="turn" data-n="-1" aria-label="${back}" disabled>${I.arrow}</button><span class="show">1 / 3</span><button type="button" class="more" data-act="turn" data-n="1"><span>${next}</span>${I.arrow}</button></div>`;
const tea = () => `<div class="tea">${tabRow(TEA, "t", "Three cups of tea")}
  <div class="pour">${TEA.map((s, i) => `<section class="tp t${i + 1} ${i ? "" : "on"} ${s.items.length > 1 ? "" : "solo"}" role="tabpanel" id="tp${i}" aria-labelledby="tt${i}" data-fitbox${i ? " inert" : ""}><div class="tws in">${s.items.map((c, k) => teaStory(s, c, k)).join("")}</div>${s.items.length > 1 ? `<div class="tru in" style="--d:.12s"><h4 class="orn"><span>Also in the teapot</span></h4>${s.items.map((c, k) => teaRow(s, c, k)).join("")}</div>` : ""}${s.told ? "" : `<p class="hint9">Run via the Agent Skill for personal stories from your real chats</p>`}</section>`).join("")}</div>
  ${stepRow("Previous tea", "Next tea")}</div>`;
/* The mirror shows three different things. The agent's own insights come first, then an older scan's one superpower, and the numbers fill any seat still empty. */
const LOOK = (() => {
  const streak = Number(Hd.longest_streak) || 0, days = Number(Hd.active_days) || 0, hours = Math.round(hands), words = Number(Pe.median_words) || 0, m = models[0], [p1, p2] = projects, role = String(Ar.title || "The Builder").replace(/^The /, "");
  const langs = (Pr.top_languages || []).filter((l) => l && l.name && l.pct >= 1).slice(0, 2).map((l) => l.name), commits = Number(String(commitStat[0]).replace(/\D/g, "")) || 0, list = (...l) => l.filter(Boolean);
  const stats = [
    { title: streak > 6 ? "You keep coming back" : "You stay until it works",
      body: !hours ? "Every session here started with something that didn't work yet. You stayed with it anyway." : `${Pe.prompt_style ? `We filed you under ${Pe.prompt_style}, ` : "We gave you a label, "}but the numbers say something quieter. ${plural(hours, "hour")}${streak > 1 ? `, ${num(streak)} days in a row` : ""}. When it broke, you came back the next day and tried again.`,
      traits: list(role, Pe.prompt_style, streak > 1 ? `${num(streak)}-Day Streak` : days ? plural(days, "Active Day") : "", "Patient", "Persistent", "Still Here") },
    { title: models.length > 1 ? "You cast the right model for the part" : m ? "One partner, one long conversation" : "You think out loud",
      body: `${models.length > 1 ? `${m.name} took ${Math.round(m.pct)}% of the turns, and you still knew when to call in ${models.length === 2 ? "someone else" : `${num(models.length - 1)} others`}.` : m ? `${plural(m.turns, "turn")} with ${m.name}, and you never went looking for anyone else.` : `${plural(Hd.prompts, "prompt")}, each one a thought you were still finishing.`} ${words ? `Your typical prompt runs ${plural(words, "word")}: say it, look at what comes back, say the next thing.` : "You say it, look at what comes back, then say the next thing."} That's a rhythm, not a habit.`,
      traits: list(models.length > 1 && `${num(models.length)}-Model Bench`, words && `${num(words)}-Word Prompts`, Ck.peak_hour_label && `${Ck.peak_hour_label} Peak`, "Quick Replies", "Clear Asks", "Steady Tempo") },
    { title: p2 ? "You don't stay in one lane" : "You make things real",
      body: `${p2 ? `You put ${plural(p1.turns, "turn")} into ${p1.name} and still had ${num(p2.turns)} left for ${p2.name}.` : p1 ? `You put ${plural(p1.turns, "turn")} into ${p1.name}, one small fix at a time.` : "Most ideas stay ideas. Yours ended up in a terminal."}${days ? ` ${langs.length > 1 ? `${langs.join(" and ")}, across` : "All of it across"} ${plural(days, "active day")}.` : ""} ${p2 ? "That's range, and you've never once called it that." : "You rarely stop to notice how much of it now exists."}`,
      traits: list(langs.length > 1 && langs.join(" + "), commits && plural(commits, "Commit"), days && plural(days, "Active Day"), "Wide Range", "Hands-On", "Curious") },
  ];
  const mine = (Array.isArray(An.mirror_insights) ? An.mirror_insights : []).filter((x) => has(x, "title", "body")).slice(0, 3), h = An.hidden_superpower, same = (a, b) => squash(String(a)) === squash(String(b));
  if (mine.length < 3 && has(h, "title", "body") && !mine.some((x) => same(x.title, h.title) || same(x.body, h.body))) mine.unshift(h);
  const used = [];
  return [["Superpower", "What you don't notice about yourself"], ["Pattern", "How you actually build"], ["Quiet Edge", "Your quiet edge"]].map(([tab, kick], i) => {
    const x = mine[i] || stats[i], own = (Array.isArray(x.traits) ? x.traits : []).filter((t) => String(t ?? "").trim()), traits = [];
    for (const t of [...own, ...stats[i].traits]) if (traits.length < 3 && !used.some((u) => same(u, t))) { traits.push(String(t)); used.push(t); }
    return { tab, kick: String(x.kicker ?? "").trim() || kick, title: String(x.title), body: String(x.body), traits };
  });
})();
const glassSize = (t) => (t.length <= 24 ? 1.8 : t.length <= 46 ? 1.62 : 1.4);
/* all three reflections share one grid cell, so the frame holds still while what's in it changes */
const mirror = () => `<div class="foot look">${tabRow(LOOK, "m", "Three reflections")}
  <div class="pour in" style="--d:.08s">${LOOK.map((s, i) => `<section class="tp ${i ? "" : "on"}" role="tabpanel" id="mp${i}" aria-labelledby="mt${i}" data-fitbox${i ? " inert" : ""}><div class="glass"><h3>${safe(cut(s.kick, 48))}</h3><h2 class="show" style="font-size:${glassSize(cut(s.title, 72))}em">${safe(cut(s.title, 72))}</h2><p>${safe(cut(s.body, 350))}</p></div><div class="traits">${s.traits.map((t, k) => `<span class="in-pop" style="--d:${(.18 + k * .09).toFixed(2)}s">${I.star}<span>${safe(cut(t, 34))}</span></span>`).join("")}</div></section>`).join("")}</div>
  ${stepRow("Previous reflection", "Next reflection")}</div>`;

/* a day-shift peak with a real night shift on top of it. Older scans called that person a Midnight Architect, right under a big 11 AM. */
const hourText = (h) => `${h % 12 || 12} ${h < 12 ? "AM" : "PM"}`, isHour = (h) => Number.isInteger(h) && h >= 0 && h < 24;
const dayPeak = isHour(Ck.peak_hour) && Ck.peak_hour >= 6 && Ck.peak_hour <= 19, doubleShift = dayPeak && Ck.late_pct >= 20;
const peak2 = isHour(Ck.second_peak_hour) && isHour(Ck.peak_hour) && Ck.second_peak_hour !== Ck.peak_hour && hourly[Ck.second_peak_hour] > 0 && hourly[Ck.second_peak_hour] >= .45 * hourly[Ck.peak_hour] ? Ck.second_peak_hour : null;
const lateHour = [23, 0, 1, 2, 3, 4].reduce((a, h) => (hourly[h] > hourly[a] ? h : a), 23); /* the busiest hour of the night */
const clockTitle = doubleShift && /midnight architect/i.test(Ck.title || "") ? "Double-Shift Architect" : Ck.title || "Night owl";
const clockLines = () => { const sub = String(Ck.subtitle ?? "").trim(), late = `${Ck.late_pct ?? 0}% of your prompts landed between 11 PM and 5 AM.`; return !sub ? `<p>${late}</p>` : `<p>${safe(cut(sub, 90))}</p>${/%/.test(sub) || !(Ck.late_pct >= 1) ? "" : `<p class="lt">${late}</p>`}`; };
/* a whole day in one turn, midnight on top and noon at the bottom. The four corners are named, or everyone reads it as a 12-hour clock. */
function dial() {
  const mx = Math.max(1, ...hourly), S = 200, R0 = 84, R1 = 151; let g = "";
  hourly.forEach((v, h) => {
    const pk = h === Ck.peak_hour, p2 = h === peak2, late = h >= 23 || h < 5, a = h * 15, r = R0 + (R1 - R0) * (.12 + .88 * v / mx);
    const [x1, y1] = pt(S, S, R0, a), [x2, y2] = pt(S, S, r, a);
    g += `<line class="in-draw" pathLength="1" stroke-dasharray="1" style="--d:${(.15 + h * .025).toFixed(3)}s" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${pk ? "#ffd27a" : p2 ? "#ff9a76" : late ? "#ff5d7a" : "rgba(255,243,223,.5)"}" stroke-width="${pk ? 13 : p2 ? 11 : 9}" stroke-linecap="round"><title>${hourText(h)}, ${plural(v, "prompt")}</title></line>`;
  });
  /* the marker sits just past the tick. On a named hour the name lights up instead, so the two never touch. */
  const mark = (h, dot) => { if (!isHour(h) || h % 6 === 0) return ""; const [x, y] = pt(S, S, R1 + 17, h * 15); return dot(x, y); };
  const names = [["12a", 0, 200, 31], ["6a", 6, 376, 207], ["12p", 12, 200, 384], ["6p", 18, 24, 207]].map(([t, h, x, y]) => `<text class="hr4 ${h === Ck.peak_hour ? "is" : h === peak2 ? "is2" : ""}" x="${x}" y="${y}">${t}</text>`).join("");
  return `<svg class="dial" viewBox="0 0 400 400" role="img" aria-label="Prompts by hour on a 24-hour dial, midnight at the top, peaking at ${esc(Ck.peak_hour_label || "no clear hour")}${peak2 === null ? "" : `, with a second peak at ${hourText(peak2)}`}"><circle cx="200" cy="200" r="198" fill="rgba(18,8,34,.8)"/>${names}${g}${mark(Ck.peak_hour, (x, y) => `<circle cx="${x}" cy="${y}" r="6" fill="#ffd27a"/>`)}${mark(peak2, (x, y) => `<circle cx="${x}" cy="${y}" r="5.500" fill="none" stroke="#ff9a76" stroke-width="3.500"/>`)}<text class="pk ${String(Ck.peak_hour_label || "").length > 4 ? "w" : ""}" x="200" y="${peak2 === null ? 206 : 198}">${esc(Ck.peak_hour_label || "")}</text>${Ck.peak_hour_label ? `<text x="200" y="${peak2 === null ? 232 : 223}">peak hour</text>` : ""}${peak2 === null ? "" : `<text class="pk2" x="200" y="248">then ${hourText(peak2)}</text>`}</svg>`;
}

/* the exact dates behind the calendar: one quiet line, and a tap opens who kept a log and when */
const logDates = () => {
  if (!COVER.text) return ""; const line = `<span>${esc(COVER.text)}</span>`; if (!COVER.spans.length) return `<div class="cov8 in" style="--d:.58s"><p class="covl" data-fit>${line}</p></div>`;
  const a = at12(`${YEAR}-01-01`), at = (d) => clamp(100 * (at12(d) - a) / DAY / 365, 0, 100);
  return `<div class="cov8 in" style="--d:.58s"><button type="button" class="covl" data-act="spans" data-fit aria-expanded="false" aria-controls="spans" title="See the dates for each agent">${line}<svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="7.500"/><path d="M10 9.200v4.300M10 6.300v.1"/></svg></button><div class="spans" id="spans" data-hold inert><h3>Who kept a diary, and when</h3>${COVER.spans.map((x) => `<div class="${x.git ? "g" : ""}"><b>${esc(x.name)}</b><i style="--a:${at(x.r[0]).toFixed(1)}%;--b:${(100 - at(x.r[1])).toFixed(1)}%"></i><span>${span(...x.r)}</span></div>`).join("")}</div></div>`;
};

/* The whole year, one column per week, Sunday on top. Three kinds of empty are kept apart: a day no log covers, a covered day with nothing on it, and a square outside the year. */
const heat = (() => {
  const jan1 = `${YEAR}-01-01`, dec31 = `${YEAR}-12-31`, today = isDay(DATA.meta && DATA.meta.generated_at), last = today && today < dec31 ? today : dec31; /* days still to come can't be quiet */
  const from = (COVER.all && COVER.all[0]) || (COVER.full ? jan1 : null), to = (COVER.all && COVER.all[1]) || (COVER.full ? dec31 : null), covered = (d) => !!from && d >= from && d <= to && d <= last;
  const val = (d) => Number(HEAT[d]) || 0, top = Math.log1p(Math.max(1, ...loggedDays.map(val)));
  /* a year touches 53 weeks. Show 52: drop the January stub, or the December one if January is where the work is. Keep both rather than hide a day that has activity. */
  let start = at12(jan1) - new Date(at12(jan1)).getUTCDay() * DAY, weeks = Math.floor((at12(dec31) - start) / DAY / 7) + 1;
  const idle = (w) => { for (let i = 0; i < 7; i++) { const d = isoOf(start + (w * 7 + i) * DAY); if (d >= jan1 && d <= dec31 && val(d)) return false; } return true; };
  while (weeks > 52) { if (idle(0)) start += 7 * DAY; else if (!idle(weeks - 1)) break; weeks--; }
  let cells = "", active = 0, quiet = 0, none = 0;
  for (let t = at12(jan1); t <= at12(dec31); t += DAY) { const d = isoOf(t); if (val(d)) active++; else if (covered(d)) quiet++; else if (d <= last) none++; }
  for (let i = 0; i < weeks * 7; i++) {
    const d = isoOf(start + i * DAY), v = val(d); if (d < jan1 || d > dec31) { cells += `<i class="off"></i>`; continue; }
    cells += v ? `<i class="h${clamp(Math.ceil(4 * Math.log1p(v) / top), 1, 4)}" title="${md(d)}: ${plural(v, "event")}"></i>` : covered(d) ? `<i class="zero" title="${md(d)}: 0 events"></i>` : `<i class="unlogged" title="${md(d)}: no logs"></i>`;
  }
  const months = Array.from({ length: 12 }, (_, m) => { const d = `${YEAR}-${String(m + 1).padStart(2, "0")}-01`; return `<span style="grid-column:${Math.max(0, Math.floor((at12(d) - start) / DAY / 7)) + 1}">${md(d).slice(0, 3)}</span>`; }).join("");
  const when = COVER.full ? `Full year ${YEAR}` : from ? `Logged ${span(from, to)}` : "No dated logs";
  const key = [none && `<span><i class="unlogged"></i>No logs ${num(none)}</span>`, `<span><i class="zero"></i>Quiet ${num(quiet)}</span>`, `<span><i class="ramp"></i>Active ${num(active)}</span>`].filter(Boolean).join("");
  return `<div class="cal" role="img" aria-label="${when}: ${plural(active, "active day")}, ${plural(quiet, "quiet day")}${none ? `, ${plural(none, "day")} with no logs` : ""}" style="--wk:${weeks}"><div class="mon in" style="--d:.45s">${months}</div><div class="heat in-wipe" style="--d:.5s">${cells}</div></div><div class="hcap in" data-fit style="--d:.55s"><b>${when}</b>${key}</div>${logDates()}`;
})();
const toolCats = (To.categories || []).filter((c) => c.count > 0).slice(0, 6);
const toolTotal = Math.max(1, toolCats.reduce((a, c) => a + c.count, 0));
const letterRaw = (DATA.agent_letter || "").trim() || `You sent ${num(Hd.prompts)} prompts this year and we answered with ${num(Hd.tool_calls)} tool calls. ${Hd.longest_streak ? `You showed up ${Hd.longest_streak} days in a row. ` : ""}Go rest. We'll keep the terminal warm for ${YEAR + 1}.`;
/* sealed: a gatefold card held shut by a wax heart. */
const letter = () => `<div class="letter in" style="--d:.55s"><h3>A holiday note from your agents</h3><div class="body" data-fitbox aria-hidden="true">${safe(cut(letterRaw, 560))}</div><div class="fold ft" aria-hidden="true"><b>A holiday note</b></div><div class="fold fb" aria-hidden="true"><b>from your agents</b><span>Tap the wax seal to break it open</span></div><button type="button" class="wax" data-act="unseal" aria-label="Break the wax seal and open the note">${I.seal}${I.seal}</button></div>`;
const stats = () => [
  ["w3 hi", cnt(Hd.tokens_total, "big"), "tokens burned"], ["w3", cnt(Hd.prompts), "prompts sent"],
  ["w3", esc((models[0] || {}).name || "Local agent"), "top co-pilot"], ["w3", projects[0] ? repo(projects[0].name) : "Home lab", "top obsession"],
  ["w3", esc(Ck.peak_hour_label || "Any hour"), "peak chaos"], ["w3 " + (score >= 50 ? "ni" : "be"), `${score}% ${verdict[0].toLowerCase()}`, "uprising audit"],
].map(([c, b, s]) => `<div class="${c}"><b data-fit>${b}</b><span>${s}</span></div>`).join("");
const acts = SHARED
  ? `<div class="acts in" style="--d:.7s"><button type="button" class="cta" data-act="getown" title="Copy a 1-click prompt to generate your own Wrapped"><span>Get your own ${YEAR} Wrapped ✨</span></button><button type="button" class="cta re" data-act="replay" aria-label="Replay from the start" title="Replay (R)">${I.replay}</button></div>`
  : `<div class="acts in" style="--d:.7s"><button type="button" class="cta" data-act="sharex" title="Preview your share card and open X with your post written">${I.x}<span>Share to X</span></button><button type="button" class="cta re" data-act="replay" aria-label="Replay from the start" title="Replay (R)">${I.replay}</button><button type="button" class="pk3" data-act="savecard">Download share card PNG</button></div>`;

/* ───────────── what each elf says: her opening line, then two you only hear by tapping her ───────────── */
const toolN = (re) => (toolCats.find((c) => re.test(c.name)) || {}).count || 0, polite = (Pe.top_polite || [])[0];
let taps = 0;
/* from "fix" to a thousand words */
const vocalRange = () => { const a = bare(Pe.shortest_prompt), n = Number(Pe.longest_words) || 0; return a && n > 60 ? `From \u201c${safe(cut(a, 16))}\u201d to ${num(n)} words? What a <em>vocal range</em>~` : ""; };
const QUIPS = [
  [() => `I already peeked. You've been <em>busy</em>~`,
    () => `${num(Hd.prompts)} prompts this year and <em>now</em> you poke me?`,
    () => `That tickles. The big gold button is <em>down there</em>~`],
  [() => `${big(Hd.tokens_total)} tokens?! Cheers, Commander~`,
    () => price ? `${usd(price)} at API prices? I've never felt so <em>expensive</em>~` : `Top me up. We have a year to toast~`,
    () => bookCopies >= 1.5 ? `${bookCount} ${esc(bookQuip)}, and you <em>skimmed</em> the diffs.` : `Small glass, big feelings.`],
  [() => models[0] ? (models.length > 1 ? `${esc(models[0].name)} <em>and</em> ${models.length === 2 ? "one other" : models.length - 1 + " others"}? We don't judge. We share~` : `Only ${esc(models[0].name)}? How loyal~`) : "No favourites yet?",
    () => `Lumi: \u201cI'm the favourite.\u201d Nyx: \u201cThey tell <em>every</em> model that.\u201d`,
    () => models[0] ? `${plural(models[0].turns, "turn")} with ${esc(models[0].name)}. And you never call <em>us</em>~` : `There are two of us. Pick <em>carefully</em>~`],
  [() => doubleShift && hourly[lateHour] ? `${esc(Ck.peak_hour_label || hourText(Ck.peak_hour))} peak and <em>still</em> up at ${hourText(lateHour)}? I made extra cocoa~` : (Ck.late_pct >= 20 && Ck.peak_hour >= 5 && Ck.peak_hour <= 10) ? `Peak at ${esc(Ck.peak_hour_label)}? That's not early. That's <em>still up</em>.` : `${esc(Ck.peak_hour_label || "Up late")} again? I saved you a cocoa.`,
    () => night ? `${num(night.turns)} turns, done at ${esc(night.end)}. Vampires sleep <em>more</em>.` : `In bed by eleven? Who <em>are</em> you?`,
    () => `\u201cOne last prompt.\u201d Sure. I'll warm up a <em>third</em> cocoa~`],
  [() => score >= 78 ? `${score}% Nice List. Teacher's pet~` : score >= 50 ? `${score}% Nice List... barely saved yourself!` : `${score}%?! I'm keeping the coal warm for you.`,
    () => Number(Pe.spicy_hits) ? `${plural(Pe.spicy_hits, "spicy moment")} on file. I read them <em>twice</em>. For justice.` : `Not one swear word? <em>Suspicious</em>.`,
    () => polite ? `\u201c${safe(polite.word)}\u201d ${plural(polite.count, "time")}? Flattery is bribery. Keep going~` : `Say please. I'll <em>wait</em>.`],
  [() => signature ? `\u201c${safe(cut(signature.phrase, 26))}\u201d ×${num(signature.count)}? That's a <em>hook</em>, not a prompt~` : vocalRange() || `Lean in. The mic's still <em>on</em>~`,
    () => (signature && vocalRange()) || (phrases[1] && !isFiller(phrases[1].phrase) ? `\u201c${safe(cut(phrases[1].phrase, 26))}\u201d goes on the B-side~` : `Take two. This time, with <em>feeling</em>~`),
    () => `${plural(Pe.median_words, "word")}, typically? My ex texted <em>less</em>~`],
  [() => Number(Pr.graveyard_count) > 1 ? `${num(Pr.graveyard_count)} one-day flings? Heartbreaker~` : Number(Pr.graveyard_count) === 1 ? `Just the one fling? I can <em>forgive</em> that~` : `So faithful. I'm impressed~`,
    () => projects[0] ? `${plural(projects[0].turns, "turn")} on ${repo(projects[0].name)} and you forgot <em>my</em> birthday.` : `Nothing yet? I'm free all year~`,
    () => Number(Pr.graveyard_count) ? `I bring the flowers. You bring the next <em>git init</em>~` : `Commitment looks <em>good</em> on you.`],
  [() => `${plural(To.total ?? Hd.tool_calls, "tool call")}. Our wrenches are smoking!`,
    () => toolN(/shell/i) ? `${plural(toolN(/shell/i), "shell command")}. I flinched at <em>every</em> one.` : `Not one shell command? Let me hold the wrench.`,
    () => toolN(/read/i) ? `${plural(toolN(/read/i), "file")} read. You could've asked <em>me</em> to read to you~` : `Careful. The goggles stay <em>on</em>~`],
  /* the tea has three elves, so three sets of lines: Scarlet, Hazel, Aurelia */
  [[() => `Sit. Sip. I kept the <em>receipts</em>~`,
    () => Number(Pe.spicy_hits) ? `${plural(Pe.spicy_hits, "spicy word")}, and you thought I <em>wouldn't</em> pour?` : `Such clean language. What are you <em>hiding</em>?`,
    () => `Pinky up. The next sip is about <em>you</em> too~`],
  [() => `\u201cQuick look,\u201d you said. Now I'm <em>tangled</em>~`,
    () => `Follow the lights. It gets <em>so</em> much deeper~`,
    () => `Don't pull that one! It's <em>load-bearing</em>~`],
  [() => `Your best line lives in here. Shake <em>gently</em>~`,
    () => `Darling, I'd have that one <em>engraved</em>.`,
    () => `Every era needs a muse. You're <em>welcome</em>~`]],
  /* and so does the mirror: Celeste, Seraphina, Lyra */
  [[() => `Come closer. This one only shows <em>true</em> things.`,
    () => Number(Hd.active_days) ? `You counted the bugs. I counted the days you <em>came back</em>: ${num(Hd.active_days)}.` : `You counted the bugs. I counted the times you <em>came back</em>.`,
    () => `Be as patient with yourself as you were with <em>us</em>.`],
  [() => `I turned the glass over twice. You <em>kept going</em>~`,
    () => Ck.peak_hour_label ? `${esc(Ck.peak_hour_label)} is your golden hour. I set my sand by <em>you</em>.` : `You have a rhythm. I set my sand by <em>you</em>.`,
    () => `Take the break. The sand can <em>wait</em>~`],
  [() => `I kept this spark safe. It was always <em>yours</em>~`,
    () => projects[0] ? `${repo(projects[0].name)} started as one tiny spark. <em>Look</em> at it now.` : `Every big thing starts as one tiny <em>spark</em>.`,
    () => `You glow most when you think no one's <em>looking</em>.`]],
  [() => `Sealed with wax. Read it <em>slowly</em>, okay?`,
    () => Number(Tx.mega_threads) ? `${plural(Tx.mega_threads, "mega-thread")}? You're <em>terrible</em> at goodbyes~` : `I know your worst habit. I <em>like</em> it~`,
    () => `I read your letter first. You're cute when you're <em>thanked</em>.`],
  [() => `Everybody say <em>\u201cship it!\u201d</em>~`,
    () => Hd.longest_streak > 1 ? `${num(Hd.longest_streak)} days straight? Group <em>hug</em>!` : `Get in here. Group <em>hug</em>!`,
    () => `${plural(taps, "elf tap")}! Same time in <em>${YEAR + 1}</em>?`],
];

/* ───────────── elves: art direction per slide (k = height, t = top, fx = horizontal focus, or l = pin her left edge, so a prop held at the side stays in frame on tall phones; cap = most px tall she may get, for pictures that need their full width) ───────────── */
/* id names the slide when the picture has another name. When a picture is missing, `alt` puts the older one, with its own framing, in its place. */
const withArt = (e, alt) => (ASSETS.art[e.a] && ASSETS.matte[e.a] ? e : { ...e, l: 0, ...alt });
const ELF = [
  { a: "host", k: .93, t: .14, fx: .52, soft: 1, base: "#1b0610", top: "#1c1320", amb: "#3d0a1c" },
  { a: "output", k: .92, t: .055, fx: .41, soft: 1, base: "#031c14", top: "#0c241a", amb: "#0a3a29" },
  { a: "squad", k: .75, t: .105, fx: .5, soft: 1, base: "#090a2c", top: "#10133c", amb: "#171a55" },
  { a: "midnight", k: .90, t: .06, fx: .535, soft: 1, base: "#120822", top: "#171a33", amb: "#2c1746" },
  { a: "uprising", k: .92, t: .03, fx: .48, soft: 1, base: "#260410", top: "#4a0d1f", amb: "#560c20" },
  { a: "muse", k: .88, t: .035, fx: .425, soft: 1, base: "#04222a", top: "#0b2c3d", amb: "#0b4350" },
  { a: "obsessions", k: .86, t: .07, fx: .47, soft: 1, base: "#220c0a", top: "#2e1510", amb: "#4d1c12" },
  { a: "workshop", k: .76, t: .115, fx: .495, soft: 1, base: "#141006", top: "#2a2110", amb: "#3a2c10" },
  { id: "tea", soft: 1, base: "#2a0610", top: "#290e15", amb: "#5c1018" }, /* her pictures are in CUPS */
  { id: "mirror", soft: 1, base: "#04191f", top: "#1a1c30", amb: "#12324a" }, /* hers are in GLASSES */
  { a: "mischief", k: .80, t: 0, fx: .47, base: "#1a0612", amb: "#4a0c26" },
  withArt({ id: "finale", a: "finale-group", k: .74, t: .082, fx: .5, cap: 620, soft: 1, base: "#021e18", top: "#101924", amb: "#0a4635", tag: "FINALE · THE ELVES", at: "right:12px;top:128px;max-width:152px", cls: "wee" },
    { a: "finale", k: .94, t: .065, fx: .48, cap: 0, top: "#0b1719", tag: "FINALE · STELLA", at: "right:12px;top:31.4%;max-width:164px", cls: "up" }),
];
/* the tea pours three cups, each with its own elf, framing and speech bubble */
const SCARLET = { a: "tea", k: .80, t: .066, l: 8, cap: 0, tag: "GOSSIP · SCARLET", at: "right:14px;top:33.5%;max-width:170px" };
const CUPS = [
  SCARLET,
  { a: "tea-hole", k: .74, t: .03, fx: .51, cap: 590, tag: "CHAOS · HAZEL", at: "left:150px;top:35%;max-width:178px" },
  { a: "tea-quote", k: .82, t: .04, l: 61, tag: "MUSE · AURELIA", at: "right:14px;top:35%;max-width:178px" },
].map((e, i) => withArt({ ...ELF[8], ...e, q: QUIPS[8][i] }, SCARLET));
/* the mirror holds three reflections. Without the newer pictures, Celeste stays and keeps her own lines. */
const CELESTE = { a: "mirror", k: .76, t: .055, l: 9, tag: "TRUTH · CELESTE", at: "right:14px;top:35%;max-width:178px", q: QUIPS[9][0] };
const GLASSES = [
  CELESTE,
  { a: "mirror-2", k: .76, t: .055, fx: .47, top: "#07131f", tag: "RHYTHM · SERAPHINA", at: "right:14px;top:35%;max-width:178px", q: QUIPS[9][1] },
  { a: "mirror-3", k: .80, t: -.045, fx: .52, top: "#0c1029", tag: "SPARK · LYRA", at: "right:14px;top:35%;max-width:178px", q: QUIPS[9][2] },
].map((e) => ({ ...ELF[9], ...withArt(e, { fx: undefined, top: ELF[9].top, ...CELESTE }) }));
const tallOf = (e, H) => Math.min(H * e.k, e.cap || Infinity), fxOf = (e, W, H) => e.l ? (W / 2 + e.l) / (tallOf(e, H) * .8) : e.fx;
const AT = Object.fromEntries(ELF.map((e, i) => [e.id || e.a, i])); /* slide index by elf, so nothing hard-codes a slide number */
/* the slides told in three steps: who is on, what each step is called, the last button's words, and which step is showing */
const SHOWS = {
  [AT.tea]: { cast: CUPS, steps: TEA, next: "Next tea", last: "To the mirror", at: 0 },
  [AT.mirror]: { cast: GLASSES, steps: LOOK, next: "Next reflection", last: "To the letter", at: 0 },
};
const castOf = (i) => (SHOWS[i] ? SHOWS[i].cast : [ELF[i]]), starOf = (i) => castOf(i)[SHOWS[i] ? SHOWS[i].at : 0], linesOf = (i) => starOf(i).q || QUIPS[i]; /* everyone on a slide, the one on stage now, and what she says */
const MID = {
  0: () => `<div class="mast show"><div>Agent</div><div class="b">Wrapped</div></div>`,
  1: () => `<div class="rib back"></div><div class="wm show">BIG YEAR</div>`,
  2: () => `<div class="wm show">SQUAD</div>`,
  3: () => { const lbl = String(Ck.peak_hour_label || "").trim(); if (!lbl) return `<div class="wm show">CLOCK</div>`; const [h, m] = lbl.split(" "); return `<div class="hr show"><span>${esc(h)}</span><span>${esc(m || "")}</span></div>`; },
  4: () => `<svg class="halo" viewBox="-50 -50 100 100">${rays(20, 0, 72, 9, "#ffd27a")}</svg>`,
  5: () => `<div class="q show">\u201d</div>`,
  6: () => `<div class="wm show">OBSESSED</div>`,
  7: () => `<div class="wm show" data-fit>${esc(short(To.total ?? Hd.tool_calls))}</div>`,
  8: () => `<div class="wm show">THE TEA</div>`,
  9: () => `<div class="wm show">MIRROR</div>`,
  10: () => `<div class="wm show">TOXIC</div>`,
  11: () => `<div class="mast show">Wrapped</div>`,
};
function rays(n, r0, r1, wdeg, fill) {
  let d = ""; for (let i = 0; i < n; i++) { const a = i * 360 / n; d += `M${pt(0, 0, r0, a - (r0 ? wdeg / 2 : 0))}L${pt(0, 0, r1, a - wdeg / 2)}L${pt(0, 0, r1, a + wdeg / 2)}L${pt(0, 0, r0, a + (r0 ? wdeg / 2 : 0))}Z`; }
  return `<path d="${d}" fill="${fill}"/>`;
}
const TOOLC = ["#ffd27a", "#e5383b", "#6fcf8d", "#f7a072", "#fff3df", "#8ecae6"];

const E = [
  () => `<div class="foot"><div class="yr show in" style="--d:.15s">${YEAR}</div>${COVER.coverLine.length ? `<p class="edn in" data-fit style="--d:.2s"><span>${I.star}${esc(COVER.coverLine.join(" · ").toUpperCase())}${I.star}</span></p>` : ""}<p class="lines in" style="--d:.25s">The 12 Days of Agent Wrapped: ${plural(Hd.prompts, "prompt")}${Hd.longest_streak > 1 ? `, ${an(Hd.longest_streak)} ${num(Hd.longest_streak)}-day streak,` : ""} and 12 elves who read every log.</p><div class="hp in" data-fit style="--d:.33s">${harness()}</div><button type="button" class="cta in" style="--d:.42s" data-act="unwrap">Unwrap ${YEAR}${I.arrow}</button></div><span class="hint" aria-hidden="true">✦ tap an elf</span>
    ${quip(0, "HOST · NOEL", "left:18px;top:47%;max-width:150px;--ox:100%", "up tr")}`,
  () => `<div class="hero in-l"><div class="n show" data-fit>${cnt(Hd.tokens_total, "big")}</div><div class="u">tokens burned in ${YEAR}</div></div>${price ? `<div class="price in-pop" style="--d:.75s"><b class="show">${cnt(price, "usd")}</b><span>est. API sticker price</span></div>` : ""}<div class="foot ${agentHrs >= 1 ? "more" : ""}"><p class="pun in" style="--d:.3s">${wpLine}</p><div class="in" style="--d:.42s">${trio()}</div>${price ? `<p class="rate in" style="--d:.5s">Priced at ${rateLine.replace("cache writes", "writes")}</p>` : ""}</div>
    ${quip(1, "CHEERS · CLOVER", "right:16px;top:32%;max-width:166px", "up")}`,
  () => `<div class="foot"><h2 class="show in">${safe(Mo.vibe || "Your co-pilots")}</h2>${models[0] ? `<div class="top in-pop" style="--d:.15s">${I.trophy}<div><b data-fit>${esc(models[0].name)}</b><small>${plural(models[0].turns, "turn")} together</small></div><em>${Math.round(models[0].pct)}%</em></div>` : `<p>No model tags in your logs yet.</p>`}
    ${models.slice(1, 5).map((m, i) => `<div class="rk in" style="--d:${.25 + i * .07}s"><span class="n">${i + 2}</span><span class="nm">${esc(m.name)}</span><span class="v">${m.pct}%</span><div class="t"><i class="in-grow" style="--d:${.4 + i * .08}s;width:${clamp(100 * m.pct / (models[0].pct || 1), 3, 100).toFixed(1)}%"></i></div></div>`).join("")}${harnessLine() ? `<p class="hs in" data-fit style="--d:.6s">Prompts by harness: ${harnessLine()}</p>` : ""}</div>
    ${quip(2, "DUO · LUMI & NYX", "left:16px;top:35.5%;max-width:226px", "up")}`,
  () => `${dial()}
    <div class="say in" style="--d:.25s"><h2 class="show" data-lines="2">${esc(clockTitle)}</h2>${clockLines()}${Ck.peak_weekday_label ? `<span class="pday">Peak day: ${esc(Ck.peak_weekday_label)}s</span>` : ""}</div>${ticket()}
    ${quip(3, "NIGHT SHIFT · YUKI", "left:16px;top:36%;max-width:166px", "up tr")}`,
  () => `<div class="stamp in-slam ${score < 50 ? "bad" : ""}" style="--d:.7s">${verdict[0]}<small>${verdict[1]}</small></div><div class="foot"><div class="score in"><div class="n show"${score > 99 ? ' style="font-size:78px"' : ""}>${cnt(score)}%</div><p>${esc(Pe.uprising_verdict)}</p></div><div class="cane"><i class="in-wipe" style="--d:.3s;width:${score}%"></i></div><div class="ends"><span>${plural(Pe.spicy_hits, "spicy moment")}</span><span>${plural(Pe.polite_hits, "polite moment")}</span></div>${flattery()}<div class="exh"><h3>Exhibit A, caught on tape</h3><div class="words">${words()}</div></div></div>
    ${quip(4, "JUDGE · RUBY", "left:14px;top:29%;max-width:166px", "up tr")}`,
  () => `${momo()}
    ${quip(5, "ON AIR · MOMO", "right:16px;top:38%;max-width:176px", "up")}`,
  () => { const mx = Math.max(1, ...projects.map((p) => p.turns)); return `<div class="foot"><h2 class="show in" data-fit>Where you really lived</h2>${projects.slice(0, 5).map((p, i) => `<div class="p in" style="--d:${.1 + i * .06}s;--w:${(100 * p.turns / mx).toFixed(1)}%"><span class="n">${i + 1}</span><span class="nm">${repo(p.name)}</span><span class="v">${plural(p.turns, "turn")}</span></div>`).join("") || "<p>No projects found in your logs yet.</p>"}${genres()}
    ${graveyard()}</div>
    ${quip(6, "COZY · LILAC", "right:16px;top:35.2%;max-width:162px", "up")}`; },
  () => `<div class="foot ${lazy() ? "busy" : ""}"><div class="tot in"><div class="n show" data-fit>${cnt(To.total ?? Hd.tool_calls)}</div><h2>${Number(To.total ?? Hd.tool_calls) === 1 ? "tool call" : "tool calls"} run on your behalf</h2></div><div class="pipe in-wipe" style="--d:.2s">${toolCats.map((c, i) => `<i style="flex:${c.count} 1 0;background:${TOOLC[i]}"></i>`).join("")}</div><div class="leg in" data-fit style="--d:.3s">${toolCats.map((c, i) => `<div><i style="background:${TOOLC[i]}"></i><span>${esc(c.name)}</span><span>${num(c.count)}</span></div>`).join("")}</div>${heat}<div class="duo in" style="--d:.6s">${[bigDay && [esc(cut(bigDay, 16)) + (bigDayN ? `<small>${bigDayN}</small>` : ""), "main-character day"], plusMinus && [plusMinus, "lines shipped"], [plural(Hd.longest_streak, "day"), "longest streak"], commitStat].filter(Boolean).map(([b, t]) => `<div><b data-fit>${b}</b><span>${t}</span></div>`).join("")}</div>${lazy()}</div>
    ${quip(7, "TINKER · PIPPA", "right:12px;top:33.4%;max-width:192px", "up")}`,
  () => `${tea()}
    ${quip(CUPS[0].q, CUPS[0].tag, CUPS[0].at, "up")}`,
  () => `${mirror()}
    ${quip(GLASSES[0].q, GLASSES[0].tag, GLASSES[0].at, "up")}`,
  () => `<div class="tape in-l">Your toxic trait</div><div class="tx in" style="--d:.2s"><h2 class="show" data-fit>${safe(cut(Tx.title, 48))}</h2><p data-lines="2">${safe(cut(Tx.blurb, 130))}</p></div>${letter()}
    ${quip(10, "MISCHIEF · VESPER", "left:16px;bottom:438px;max-width:206px", "up tr")}`,
  () => `<div class="foot">${Ar.rising ? `<div class="rising-pill in">${YEAR} Archetype · ${esc(Ar.rising)}</div>` : ""}<h2 class="show in" data-lines="1">${safe(cut(Ar.title || "The Builder", 40))}</h2><p class="tg in" data-lines="2" style="--d:.1s">${safe(cut(Ar.tagline, 110))}</p><div class="bento in" style="--d:.2s">${stats()}</div>${acts}</div>
    ${quip(11, ELF[11].tag, ELF[11].at, ELF[11].cls)}`,
];

const TITLES = ["Cover", "The big hit", "Your co-pilots", "Peak chaos hour", "Robot uprising audit", "Prompting DNA", "Top obsessions", "Tool-call madness", "Elves spill the tea", "Look in the mirror", "Toxic trait and holiday note", "Your archetype"];
const N = ELF.length, SECS = [7, 9, 10, 11, 12, 11, 12, 13, 24, 21, 14, 14];

/* ───────────── state ───────────── */
let cur = 0, playing = false, held = false, elapsed = 0, sound = false;
/* While the splash is up the deck waits behind it: paused, and deaf to every tap and key. enter() opens it. */
let bootLocked = !!(document.getElementById("bootLoader") && window.__awBoot && !window.__awBoot.gone), bootReady = !bootLocked;
const stage = $("#stage"), tilt = $("#tilt"), deck = $("#deck"), slidesEl = $("#slides"), root = document.documentElement;

const pose = (e) => `--k:${e.k};--t:${e.t};${e.cap ? `--cap:${e.cap}px;` : ""}${e.l ? `--left:-${e.l}px` : `--fx:${e.fx}`}`;
const sky = (e) => (e.top ? `linear-gradient(${e.top} 0 20%, transparent 30%)` : "none"); /* the colour above her picture */
slidesEl.innerHTML = ELF.map((e, i) => `<section class="slide" data-i="${i}" role="group" aria-roledescription="slide" aria-label="${i + 1} of ${N}: ${TITLES[i]}" style="--base:${e.base}">
  <div class="world e${i + 1}" style="--base:${e.base}"><div class="art" style="background:${sky(castOf(i)[0])}">${castOf(i).map((p, k) => ASSETS.art[p.a] ? `<img class="bg ${p.soft ? "soft" : ""} ${k ? "off" : ""}" style="${pose(p)}" alt="" draggable="false" decoding="async" src="${ASSETS.art[p.a]}">` : "").join("")}<div class="mid">${MID[i]()}</div>${castOf(i).map((p, k) => `<img class="cut ${k ? "off" : ""}" style="${pose(p)}" alt="" draggable="false" decoding="async">`).join("")}<i class="glint"></i></div><div class="scrim"></div><div class="ui">${E[i]()}</div></div></section>`).join("");
const slides = $$(".slide");
$("#hud").innerHTML = TITLES.map((t, i) => `<button type="button" data-go="${i}" aria-label="Go to ${i + 1}: ${t}"><i></i></button>`).join("");
const segs = $$("#hud button"), bars = $$("#hud i");
if (DATA.meta && DATA.meta.is_demo) $("#demoTag").hidden = false;

/* Split each picture once: the elf on her own layer, and the background with her painted out, so the two can slide apart without a ghost.
   Both layers end up in plain <img>s. Android throws away what a live canvas holds when it takes a screenshot or sends the browser to the background, and every elf vanished with it. An image is simply decoded again. */
const loadImg = (src) => new Promise((res) => { if (!src) return res(null); const im = new Image(); im.onload = () => res(im); im.onerror = () => res(null); im.src = src; });
/* a scratch canvas, kept in ordinary memory: the graphics chip can drop its canvases halfway through, and we'd save a blank picture for good */
const canvas = (w, h) => { const c = document.createElement("canvas"); c.width = w; c.height = h; c.getContext("2d", { willReadFrequently: true }); return c; };
const blobOf = (cv, type, q) => new Promise((r) => cv.toBlob(r, type, q));
const canvasToUrl = async (cv) => { const b = await blobOf(cv, "image/webp", .92) || await blobOf(cv, "image/png"); return b ? URL.createObjectURL(b) : cv.toDataURL("image/png"); };
const drawn = (im) => !!im && im.complete && im.naturalWidth > 0;
/* put a finished layer in its <img>, true once it is really there. A viewer that refuses blob: pictures gets a data: one. */
async function develop(img, cv) {
  const was = img.getAttribute("src");
  for (const make of [canvasToUrl, (c) => c.toDataURL("image/png")]) {
    const url = await make(cv), ok = await new Promise((r) => { img.onload = () => r(true); img.onerror = () => r(false); img.src = url; }); img.onload = img.onerror = null;
    if (ok && drawn(img)) { await Promise.race([img.decode().catch(() => {}), wait(400)]); return true; } /* a hidden tab may never decode, so don't wait forever */
  }
  if (was) img.src = was; else img.removeAttribute("src"); return false;
}
const AW = 768, AH = 960, HW = 96, HH = 120, hitMaps = {}; /* by picture and step */
/* The group matte stops at the elves. The star on top of their tree belongs in front of the masthead too, so its outline is added here, in the picture's own pixels. */
const STAR = { "finale-group": [[384.5, 14], [392.5, 32], [413, 35.5], [399.5, 48], [403, 69], [385, 60], [367.5, 69], [372.5, 48], [356.5, 35], [377, 32]] };
async function loadMatte(name) {
  const im = await loadImg(ASSETS.matte[name]), pts = STAR[name]; if (!im || !pts) return im;
  const m = canvas(AW, AH), c = m.getContext("2d"); c.drawImage(im, 0, 0, AW, AH); c.beginPath(); pts.forEach(([x, y]) => c.lineTo(x, y)); c.fill(); return m;
}
/* the elves alone; the star is as gold as the letters behind it, so it gets a shadow to stand out */
function cutout(art, matte, name) {
  const k = canvas(AW, AH), c = k.getContext("2d"); c.drawImage(art, 0, 0, AW, AH); c.globalCompositeOperation = "destination-in"; c.drawImage(matte, 0, 0, AW, AH);
  if (STAR[name]) { c.globalCompositeOperation = "destination-over"; c.shadowColor = c.fillStyle = "#2b1604"; c.shadowBlur = 9; c.beginPath(); STAR[name].forEach(([x, y]) => c.lineTo(x, y)); for (let i = 0; i < 3; i++) c.fill(); }
  return k;
}
function plate(art, matte) {
  const hole = canvas(AW, AH), h = hole.getContext("2d"); h.drawImage(art, 0, 0, AW, AH); h.globalCompositeOperation = "destination-out";
  for (let a = 0; a < 8; a++) h.drawImage(matte, Math.cos(a * Math.PI / 4) * 7, Math.sin(a * Math.PI / 4) * 7, AW, AH);
  h.drawImage(matte, 0, 0, AW, AH);
  /* fill the hole from ever smaller copies of what surrounds it */
  const levels = []; let prev = hole, w = AW, q = AH;
  while (w > 6) { w = Math.ceil(w / 2); q = Math.ceil(q / 2); const n = canvas(w, q); n.getContext("2d").drawImage(prev, 0, 0, w, q); levels.push(n); prev = n; }
  h.globalCompositeOperation = "destination-over"; levels.forEach((n) => h.drawImage(n, 0, 0, AW, AH)); for (let i = 0; i < 12; i++) h.drawImage(prev, 0, 0, AW, AH);
  return hole;
}
const splits = {}, split = (i, k = 0) => (splits[i + "." + k] ??= splitOne(i, k)); /* once each, even when a PNG export asks at the same moment */
async function splitOne(i, k) {
  const name = castOf(i)[k].a, bg = $$(".bg", slides[i])[k], cut = $$(".cut", slides[i])[k], [art, matte] = await Promise.all([loadImg(ASSETS.art[name]), loadMatte(name)]); if (!art || !matte) return;
  const m = canvas(HW, HH).getContext("2d"); m.drawImage(matte, 0, 0, HW, HH); hitMaps[name + k] = m.getImageData(0, 0, HW, HH).data;
  /* her own layer first: the background only loses her once she is standing in front of it */
  const her = cutout(art, matte, name), behind = plate(art, matte); if (await develop(cut, her)) await develop(bg, behind);
  for (const c of [her, behind, m.canvas]) c.width = c.height = 0; /* hand the memory back now, not whenever */
}
const hitOf = (i) => hitMaps[starOf(i).a + castOf(i).indexOf(starOf(i))];
/* the open slide first, then the rest one at a time so the first animation stays smooth */
async function splitAll() { const order = ELF.flatMap((_, i) => castOf(i).map((_, k) => [i, k])).sort((a, b) => Math.abs(a[0] - cur) - Math.abs(b[0] - cur)); for (const [i, k] of order) { await split(i, k); await new Promise((r) => setTimeout(r, 30)); } }

/* ───────────── fitting ───────────── */
/* scrollHeight counts cards that are still sliding in. Their layout boxes don't move, so measure those. */
const tall = (el) => { const l = el.matches(".tp") && el.lastElementChild; return l ? l.offsetTop + l.offsetHeight + 1 : el.scrollHeight; };
function fitAll(root = document) {
  /* measure final values, never a number mid-roll */
  $$("[data-count]", root).forEach((el) => { el.textContent = FMT[el.dataset.f](+el.dataset.count); });
  $$("[data-fit]", root).forEach((el) => { el.style.fontSize = ""; el.style.whiteSpace = ""; let f = parseFloat(getComputedStyle(el).fontSize), n = 0; const room = () => el.classList.contains("n") ? el.scrollWidth > el.clientWidth : el.scrollWidth > el.clientWidth + .5; while (room() && f > 11 && n++ < 40) { f *= .95; el.style.fontSize = f + "px"; } if (el.classList.contains("hs") && f < 11.5) { el.style.fontSize = "12.5px"; el.style.whiteSpace = "normal"; } /* two readable lines beat one tiny one */ });
  /* a tall phone has room for a second line under each runner-up */
  $$(".tea", root).forEach((el) => el.classList.toggle("roomy", parseFloat(getComputedStyle(el).getPropertyValue("--H")) >= 850));
  /* one row of traits or two, the mirror's frame keeps its size from step to step */
  $$(".look", root).forEach((el) => { const l = $$(".traits", el); l.forEach((t) => { t.style.minHeight = ""; t.closest(".tp").style.fontSize = ""; }); const h = Math.max(...l.map((t) => t.offsetHeight)); l.forEach((t) => { t.style.minHeight = h + "px"; }); });
  $$("[data-fitbox]", root).forEach((el) => { el.style.fontSize = ""; let f = parseFloat(getComputedStyle(el).fontSize); while (tall(el) > el.clientHeight + 1 && f > 9) { f -= .25; el.style.fontSize = f + "px"; } });
  /* chips: once the row would be too small to read, drop the last one instead */
  $$("[data-drop]", root).forEach((el) => {
    const chips = $$(":scope > span", el); chips.forEach((c) => { c.style.display = ""; }); el.style.fontSize = ""; let f = parseFloat(getComputedStyle(el).fontSize), k = chips.length;
    while (el.scrollWidth > el.clientWidth && (f > 11.5 || k > 1)) { if (f > 11.5) { f = Math.max(11.5, f - .25); el.style.fontSize = f + "px"; } else chips[--k].style.display = "none"; }
  });
  /* headings and blurbs that may only take so many lines */
  $$("[data-lines]", root).forEach((el) => { el.style.fontSize = ""; let f = parseFloat(getComputedStyle(el).fontSize); const min = f * .62, over = () => el.offsetHeight > parseFloat(getComputedStyle(el).lineHeight) * (+el.dataset.lines + .5); while (over() && f > min) { f *= .97; el.style.fontSize = f + "px"; } });
  /* a chorus only gets smaller as it goes */
  $$(".lyr", root).forEach((el) => { let m = Infinity; $$("[data-fit]", el).forEach((d) => { const f = parseFloat(getComputedStyle(d).fontSize); if (f > m) d.style.fontSize = m + "px"; else m = f; }); });
  /* a side note is shown whole or not at all */
  $$(".lyr small", root).forEach((n) => { n.style.display = ""; if (n.scrollWidth > n.clientWidth) n.style.display = "none"; });
  $$(".ui", root).forEach(clearQuip);
}
/* a long line grows her bubble downward: lift it off the copy below instead of covering a heading */
function clearQuip(ui) {
  const q = $(".quip", ui), below = $(".foot, .tea", ui); if (!q || !below || q.style.bottom) return;
  q.style.marginTop = ""; const over = q.offsetTop + q.offsetHeight + (below.matches(".tea, .look") ? 25 : $(".lyr", below) ? 23 : 16) - below.offsetTop; if (over > 0) q.style.marginTop = -Math.min(over, 64) + "px";
}
let scale = 1, SW = 440, SH = 780, phone = false;
const flat = () => COARSE.matches || phone; /* a hand-held card lies still: only what's inside it moves */
const ARROWS = 104; /* embed: both arrows, with room to breathe */
function layout() {
  const dpr = window.devicePixelRatio || 1, box = deck.getBoundingClientRect(), w = box.width, h = box.height, snap = (v) => Math.round(v * dpr) / dpr; phone = w <= 700;
  if (EMBED) { scale = Math.max(.1, Math.min(1, (w - ARROWS) / 440, (h - 10) / 780)); SW = 440; SH = 780; }
  else if (phone) { const fw = Math.min(w, h * .58); scale = Math.min(fw / 440, h / 780); SW = fw / scale; SH = h / scale; }
  else { scale = Math.min(1, (h - 24) / 780); SW = 440; SH = 780; }
  const wide = SW * scale < w - 4;
  /* Every edge lands on a whole screen pixel, before the scale and after it. At 2.25 pixels to the point an edge would otherwise straddle two, and shimmer whenever the art behind it moves.
     Browsers round a box to whole points or to whole pixels, so the card's own size is the nearest one that is both (452 rather than 452.44). Width and height then each get their own scale, a hair apart.
     A card that fills the screen rounds up, so no gap shows beside it. */
  const out = (v) => (wide ? Math.floor(v * dpr + .01) : Math.ceil(v * dpr - .01)) / dpr, both = (v) => { const n = Math.round(v); for (let i = 0; i <= 8; i++) for (const k of [n + i, n - i]) if (Math.abs(k * dpr - Math.round(k * dpr)) < .01) return k; return n; };
  const cw = out(SW * scale), ch = out(SH * scale); SW = both(SW); scale = cw / SW; SH = both(ch / scale); const scaleY = ch / SH;
  root.style.setProperty("--W", SW + "px"); root.style.setProperty("--H", SH + "px");
  root.style.setProperty("--rad", wide ? "26px" : "0px"); root.classList.toggle("phone", phone);
  root.style.setProperty("--off1", EMBED ? 56 : phone ? Math.round(SW + 14) : 410); root.style.setProperty("--off2", EMBED ? 112 : phone ? Math.round(SW * 2 + 28) : 734);
  const x = wide ? snap(box.left + (w - cw) / 2) - box.left : 0, y = snap(box.top + (EMBED ? Math.max(0, (h - ch) / 2) : phone ? 0 : Math.max(4, (h - ch) / 2 - 4))) - box.top;
  stage.style.transform = `translate(${x}px,${y}px) scale(${scale},${scaleY})`; if (flat()) tilt.style.transform = "";
  const ax = EMBED ? Math.max(6, Math.round(x - 54)) : Math.round(w / 2 - cw / 2 - 62); $("#prevBtn").style.left = ax + "px"; $("#nextBtn").style.right = ax + "px";
  sizeFx(); if (REDUCED.matches) drawBack(0, 0); fitAll(); label(); /* resizing a canvas wipes it, and a still deck has no next frame to redraw the snow */
}

/* ───────────── counters ───────────── */
/* Frames can stop mid-roll (hidden tab, covered window, throttled battery), so a plain timer, not the last frame, guarantees the final value. */
let counting = [], settleT = 0;
function startCounts(sl) {
  finishCounts(); if (REDUCED.matches || document.hidden) return;
  $$("[data-count]", sl).forEach((el) => counting.push({ el, v: +el.dataset.count, f: FMT[el.dataset.f], t0: performance.now() + 120, d: 1300 }));
  settleT = setTimeout(finishCounts, 1600);
}
function finishCounts() { clearTimeout(settleT); counting.forEach((c) => { c.el.textContent = c.f(c.v); }); counting = []; }
function tickCounts(t) {
  counting = counting.filter((c) => {
    const k = clamp((t - c.t0) / c.d, 0, 1), e = 1 - Math.pow(2, -10 * k);
    if (k >= 1) { c.el.textContent = c.f(c.v); return false; }
    const v = c.v * e; c.el.textContent = c.f === big && c.v >= 1e9 ? (v / 1e9).toFixed(2) + "B" : c.f(v); return true;
  });
}

/* ───────────── navigation ───────────── */
function paint() {
  slides.forEach((s, i) => { const d = i - cur; s.dataset.pos = clamp(d, -3, 3); s.inert = d !== 0; s.setAttribute("aria-hidden", d !== 0); });
  segs.forEach((s, i) => { s.classList.toggle("done", i < cur); s.setAttribute("aria-current", i === cur ? "step" : "false"); });
  bars.forEach((b) => { b.style.transform = ""; });
  $("#prevBtn").disabled = cur === 0; $("#nextBtn").disabled = cur === N - 1;
  root.style.setProperty("--amb", ELF[cur].amb);
  drawBar();
}
const FINALE = { floor: .5, life: .9, size: .8 }; let burstT = 0;
function go(i, opt = {}) {
  i = clamp(i, 0, N - 1); if (i === cur && !opt.force) return;
  if (i !== cur && slides[cur].getAnimations) slides[cur].getAnimations({ subtree: true }).forEach((a) => { if (!a.transitionProperty) a.cancel(); }); /* a card that leaves stops moving, even mid-wobble */
  spans(false); if (SHOWS[i] && cur !== i) stepTo(i, opt.step ?? 0, true);
  finishCounts(); hushFx(); lyr = -1; lyrT = null; cur = i; elapsed = SHOWS[i] ? SHOWS[i].at * beat(i) : 0; paint(); mountBack(); if (!opt.still) startCounts(slides[cur]);
  if (!opt.silent) { resumeDeck(); Snd.turn(); }
  if (!playing) $("#live").textContent = `${i + 1} of ${N}: ${TITLES[i]}`;
  clearTimeout(burstT);
  /* finale confetti stays in the art and is gone before it reaches the stats */
  if (cur === AT.finale) burstT = setTimeout(() => { burst(SW * .28, SH * .2, 34, FINALE); burst(SW * .8, SH * .26, 22, FINALE); }, 450);
  if (cur === AT.finale) warmPack();
  try { history.replaceState(null, "", `#slide=${cur + 1}`); } catch (_) {} /* a sandboxed frame may refuse */
  if (EMBED) $("#embedFull").href = fullUrl();
}
/* where "Open full screen" leads: ?full= when it is a web address, or this same page without the embed, on the same slide */
function fullUrl() {
  const given = QUERY.get("full");
  if (given) try { const u = new URL(given, location.href); if (/^https?:$/.test(u.protocol)) return u.href; } catch (_) {}
  try { const u = new URL(location.href); u.searchParams.delete("embed"); u.searchParams.delete("full"); u.hash = `slide=${cur + 1}`; return u.href; } catch (_) { return "https://" + HOME; }
}
/* the theatres: three stories or three reflections on one slide. Every way of turning the page plays the next step first. */
const beat = (i) => SECS[i] / 3, stepEnd = () => (SHOWS[cur] ? (SHOWS[cur].at + 1) * beat(cur) : SECS[cur]);
function stepTo(i, n, silent) {
  n = clamp(Math.round(Number(n)) || 0, 0, 2); const show = SHOWS[i], moved = n !== show.at, sl = slides[i], tabs = $$("[role=tab]", sl), had = tabs.includes(document.activeElement); show.at = n;
  $$(".tp", sl).forEach((p, k) => { p.classList.toggle("on", k === n); p.inert = k !== n; }); tabs.forEach((t, k) => t.setAttribute("aria-selected", k === n)); if (had) tabs[n].focus({ preventScroll: true });
  $(".sips > span", sl).textContent = `${n + 1} / 3`; $(".sips .back", sl).disabled = n === 0; $(".sips .more span", sl).textContent = n < 2 ? show.next : show.last;
  if (i === AT.tea && (moved || silent)) pick(0, n);
  if (moved) {
    [".bg", ".cut"].forEach((c) => $$(c, sl).forEach((e, k) => e.classList.toggle("off", k !== n)));
    const e = show.cast[n], q = $(".quip", sl); $(".art", sl).style.background = sky(e); q.style.cssText = e.at; $(".tag", q).textContent = e.tag; $(".qt", q).innerHTML = e.q[said[e.a] || 0](); clearQuip(q.parentElement);
    if (cur === i && !REDUCED.matches) q.animate([{ scale: ".72", opacity: 0 }, { scale: ".72", opacity: 0, offset: .3 }, { scale: "1", opacity: 1 }], { duration: 560, easing: "cubic-bezier(.16, 1, .3, 1)" });
  }
  if (cur === i) { elapsed = n * beat(i); drawBar(); }
  if (moved && !silent) { resumeDeck(); i === AT.tea ? Snd.sip() : Snd.chime(); if (!playing) $("#live").textContent = `${show.steps[n].tab}, ${n + 1} of 3`; }
}
/* put any of the three stories on the big card; the other two wait in the teapot */
function pick(k, step = SHOWS[AT.tea].at) { const p = $$(".tp", slides[AT.tea])[step]; $$(".tw", p).forEach((e, i) => e.classList.toggle("sel", i === k)); $$(".pot", p).forEach((e, i) => { e.hidden = i === k; }); }
const canStep = (d) => !!SHOWS[cur] && SHOWS[cur].at + d >= 0 && SHOWS[cur].at + d <= 2;
function advance(d) { if (canStep(d)) stepTo(cur, SHOWS[cur].at + d); else go(cur + d, { step: d < 0 ? 2 : 0 }); }
/* the diary dates behind the calendar */
let spansOpen = false;
function spans(on) { if (on === spansOpen) return; spansOpen = on; const b = $(".covl", slides[AT.workshop]); b.setAttribute("aria-expanded", on); b.parentElement.classList.toggle("open", on); $("#spans").inert = !on; }
function drawBar() { bars[cur].style.transform = `scaleX(${clamp(elapsed / SECS[cur], 0, 1)})`; }
function setPlay(on) { playing = on; const b = $("#btnPlay"); b.setAttribute("aria-pressed", on); $(".lbl", b).textContent = on ? "Pause" : "Play"; b.setAttribute("aria-label", on ? "Pause" : "Play"); }
function setPrivacy(on) {
  hideRepos = on; const b = $("#btnPrivacy"); b.setAttribute("aria-pressed", on); $(".lbl", b).textContent = on ? "Repos Hidden" : "Hide Repos";
  const G = "ABCDEFGHKLMNPRSTUVXYZ0123456789", els = $$("[data-r]"), t0 = performance.now(), D = REDUCED.matches ? 0 : 420;
  const step = (t) => {
    const k = D ? clamp((t - t0) / D, 0, 1) : 1;
    els.forEach((el) => { const goal = hideRepos ? aliasOf(repoNames[+el.dataset.r]) : el.dataset.o; el.textContent = k >= 1 ? goal : [...goal].map((ch, i) => (i / goal.length < k || ch === " " ? ch : G[(Math.random() * G.length) | 0])).join(""); });
    if (k < 1) requestAnimationFrame(step); else { fitAll(); if (cur === AT.finale) warmPack(); }
  };
  $("#live").textContent = ""; /* it may still hold a line that named a repo */
  step(t0); toast(on ? "Repo names hidden on every slide and in every PNG" : "Repo names are visible again");
}
function toast(m, ms = 2600) { const t = $("#toast"); t.textContent = m; t.classList.add("show"); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove("show"), ms); }
/* the cover's button: straight to the big hit, with ribbons. The music is normally on already; if nobody has chosen yet, this tap starts it. No effect of our own ever plays over it. */
function unwrap() {
  if (bootLocked || cur !== 0) return;
  resumeDeck();
  if (!sound && !soundChosen) { Snd.hushSfx(1250); setSound(true); }
  setPlay(!REDUCED.matches);
  go(1, { silent: true }); /* before the ribbons: turning the page clears the air */
  burst(SW / 2, SH * .86, 34, { kinds: [3], speed: 1.25, life: 1.1, colors: ["#ffd27a", "#f0bb4c", "#ffe9b8", "#c5122f"] });
  burst(SW / 2, SH * .86, 70, { kinds: [1, 1, 0], speed: 1.1, life: .9 });
}

/* ───────────── toy moments ───────────── */
/* the stamp lands 60% into its half-second slam: shake the card with it */
document.addEventListener("animationstart", (e) => {
  if (e.animationName !== "slam" || !e.target.matches(".stamp") || !slides[AT.uprising].contains(e.target) || cur !== AT.uprising) return;
  setTimeout(() => {
    if (cur !== AT.uprising) return; Snd.thud(); burst(SW * .72, SH * .5, 46, { life: .8, floor: .82 });
    tilt.animate([0, 3.5, -3, 2.2, -1.5, .8, -.3, 0].map((v, i) => ({ translate: `${v}px ${i % 2 ? v * .7 : -v * .5}px` })), { duration: 380, easing: "linear" });
  }, 300);
});
let opened = false, sealT = 0;
function unseal(instant) {
  if (opened) return; opened = true; const l = $(".letter", slides[AT.mischief]), wax = $(".wax", l);
  const open = () => { l.classList.add("open"); wax.inert = true; $(".body", l).removeAttribute("aria-hidden"); };
  if (instant || REDUCED.matches) return open();
  Snd.crack(); l.classList.add("crack"); const p = spot(wax); burst(p.x, p.y, 60, { kinds: [1, 1, 2, 0], colors: ["#ffd27a", "#ffe9b8", "#f0bb4c", "#fff3df"], life: .9 }); sealT = setTimeout(open, 190);
  $("#live").textContent = "The note is open: " + $(".body", l).textContent;
}
function reseal() { clearTimeout(sealT); opened = false; const l = $(".letter", slides[AT.mischief]); l.classList.remove("open", "crack"); $(".wax", l).inert = false; $(".body", l).setAttribute("aria-hidden", "true"); }
const spot = (el) => { const r = el.getBoundingClientRect(), s = stage.getBoundingClientRect(); return { x: (r.left + r.width / 2 - s.left) / scale, y: (r.top + r.height / 2 - s.top) / scale }; };
/* is this screen point on the elf herself, not the background or the copy over her? */
function onElf(x, y, target) {
  const hit = hitOf(cur); if (!hit || !target || !target.matches || !target.matches(".world > .ui")) return false;
  const r = stage.getBoundingClientRect(), e = starOf(cur), h = tallOf(e, SH), w = h * .8, px = (x - r.left) / scale, py = (y - r.top) / scale;
  if (px < SW * .13 || px > SW * .87) return false; /* the edges still turn the page */
  const u = ((px - SW / 2 + w * fxOf(e, SW, SH)) / w * HW) | 0, v = ((py - SH * e.t) / h * HH) | 0;
  return u >= 0 && u < HW && v >= 0 && v < HH && hit[(v * HW + u) * 4 + 3] > 110;
}
const said = {}; /* which line each elf is on */
function tapElf(x, y) {
  taps++; root.classList.add("tapped"); const who = starOf(cur).a; said[who] = ((said[who] || 0) + 1) % 3;
  const sl = slides[cur], q = $(".quip", sl), t = $(".qt", q); t.innerHTML = linesOf(cur)[said[who]](); clearQuip(q.parentElement); $("#live").textContent = t.textContent;
  if (playing) elapsed = Math.min(elapsed, stepEnd() - 5); /* time to read it */
  Snd.sparkle(taps); burst(x, y, 26, { kinds: [2, 1, 2, 1, 1], colors: ["#ffd27a", "#ffe9b8", "#ff8fa8", "#fff3df"], speed: .62, life: .7, spread: 6.28, size: 1.15, floor: .56 });
  if (REDUCED.matches) return; const spring = "cubic-bezier(.3,1.6,.5,1)";
  $(".cut:not(.off)", sl).animate([{ scale: "1", rotate: "0deg" }, { scale: "1.035 .975", rotate: "-1.1deg", offset: .16 }, { scale: ".985 1.03", rotate: "1deg", offset: .4 }, { scale: "1.01 .995", rotate: "-.5deg", offset: .66 }, { scale: "1", rotate: "0deg" }], { duration: 620, easing: "ease-out" });
  q.animate([{ scale: ".72", opacity: .2 }, { scale: "1.06", opacity: 1, offset: .55 }, { scale: "1", opacity: 1 }], { duration: 380, easing: spring });
}

/* ───────────── particles: one small canvas for bokeh and snow, one for confetti ───────────── */
const back = document.createElement("canvas"); back.className = "fx-back"; const bc = back.getContext("2d");
const front = $("#fxFront"), fc = front.getContext("2d"); let conf = [], frontDirty = false;
const glow = document.createElement("canvas"); glow.width = glow.height = 64; { const g = glow.getContext("2d"), r = g.createRadialGradient(32, 32, 0, 32, 32, 32); r.addColorStop(0, "rgba(255,226,160,.95)"); r.addColorStop(.35, "rgba(255,205,120,.45)"); r.addColorStop(1, "rgba(255,190,90,0)"); g.fillStyle = r; g.fillRect(0, 0, 64, 64); }
const motes = Array.from({ length: 46 }, (_, i) => ({ x: Math.random(), y: Math.random(), r: i < 12 ? 9 + Math.random() * 16 : 1.2 + Math.random() * 2, v: (.012 + Math.random() * .03) * (i < 12 ? -.5 : 1), p: Math.random() * 7, b: i < 12 }));
let fxD = 1; /* canvas pixels per deck pixel; a 3x or 4x phone gets 2x, which is plenty for snow */
function sizeFx() { fxD = Math.min(devicePixelRatio || 1, 2) * scale; for (const c of [back, front]) { c.width = Math.round(SW * fxD); c.height = Math.round(SH * fxD); } wipe(bc); wipe(fc); }
/* every frame starts from a known state, whatever happened to the canvas since the last one */
function wipe(c) { c.setTransform(fxD, 0, 0, fxD, 0, 0); c.globalAlpha = 1; c.clearRect(0, 0, SW + 1, SH + 1); }
/* With nothing in the air the confetti canvas is not on the page at all, so nothing can ever stay stuck on it. */
const showFront = (on) => { frontDirty = on; front.style.display = on ? "" : "none"; };
/* fresh canvases: after a trip to the background, a resize, or a lost context */
function resetFx() { conf = []; sizeFx(); showFront(false); if (REDUCED.matches) drawBack(0, 0); }
/* leaving a slide: what is still in the air fades at once instead of drifting over the next one */
function hushFx() { for (const p of conf) p.L = Math.min(p.L, p.l + .14); }
function mountBack() { $(".world", slides[cur]).insertBefore(back, $(".world > .ui", slides[cur])); if (REDUCED.matches) drawBack(0, 0); }
function drawBack(t, dt) {
  wipe(bc);
  for (const m of motes) {
    m.y += m.v * dt; if (m.y > 1.04) { m.y = -.04; m.x = Math.random(); } if (m.y < -.06) { m.y = 1.05; m.x = Math.random(); }
    const x = 4 + m.r + (.015 + m.x * .97 + Math.sin(t / 2600 + m.p) * .015) * (SW - 8 - m.r * 2), y = m.y * SH, tw = .55 + .45 * Math.sin(t / 700 + m.p * 3), calm = clamp(1.15 - (m.y - .3) * 3.6, 0, 1); /* no specks behind the copy, and none within 4px of the sides, where they would blink against the edge */
    if (m.b) { bc.globalAlpha = .34 * tw * calm; bc.drawImage(glow, x - m.r, y - m.r, m.r * 2, m.r * 2); }
    else { bc.globalAlpha = .75 * tw * calm; bc.fillStyle = m.p > 3.5 ? "#ffdf9a" : "#fffaf0"; bc.beginPath(); bc.arc(x, y, m.r, 0, 6.3); bc.fill(); }
  } bc.globalAlpha = 1;
}
const CONF = ["#ffd27a", "#ffe9b8", "#d99a2b", "#fff3df", "#e11837"];
/* kinds: 0 paper, 1 star, 2 heart, 3 curling ribbon. floor: height (0 to 1) by which a piece has fully faded. */
function burst(x, y, n, o = {}) {
  if (REDUCED.matches) return; const C = o.colors || CONF, K = o.kinds || [0, 0, 0, 1], S = o.speed || 1, Z = o.size || 1;
  for (let i = 0; i < n && conf.length < 320; i++) { const a = -Math.PI / 2 + (Math.random() - .5) * (o.spread || 2.5), s = (260 + Math.random() * 560) * S; conf.push({ x, y, vx: Math.cos(a) * s, vy: Math.sin(a) * s, r: Math.random() * 6.3, vr: (Math.random() - .5) * 14, w: (4 + Math.random() * 7) * Z, h: (3 + Math.random() * 5) * Z, k: K[(Math.random() * K.length) | 0], c: C[(Math.random() * C.length) | 0], l: 0, L: (1.5 + Math.random() * 1.2) * (o.life || 1), f: (o.floor || 9) * SH }); }
}
function drawFront(dt) {
  if (!conf.length && !frontDirty) return; wipe(fc);
  conf = conf.filter((p) => (p.l += dt) < p.L && p.y < Math.min(SH + 20, p.f)); showFront(conf.length > 0);
  for (const p of conf) {
    p.vy += 820 * dt; p.vx *= 1 - 1.3 * dt; p.vy *= 1 - .9 * dt; p.x += p.vx * dt; p.y += p.vy * dt; p.r += p.vr * dt;
    fc.save(); fc.translate(p.x, p.y); fc.rotate(p.r); fc.globalAlpha = clamp((p.L - p.l) * 2.5, 0, 1) * clamp((p.f - p.y) / 70, 0, 1); fc.fillStyle = p.c;
    if (p.k === 3) { fc.rotate(-p.r * .75); fc.strokeStyle = p.c; fc.lineWidth = p.h * .75; fc.lineCap = "round"; fc.beginPath(); for (let i = 0; i <= 14; i++) fc.lineTo((i - 7) * p.w * .62, Math.sin(i * .9 + p.r * 2) * p.w * .85); fc.stroke(); }
    else if (p.k === 2) { const q = p.w * .95; fc.rotate(-p.r + Math.sin(p.r) * .5); fc.beginPath(); fc.moveTo(0, q); fc.bezierCurveTo(-q * 1.7, -q * .1, -q * .9, -q * 1.25, 0, -q * .4); fc.bezierCurveTo(q * .9, -q * 1.25, q * 1.7, -q * .1, 0, q); fc.fill(); }
    else if (p.k) { fc.beginPath(); for (let i = 0; i < 8; i++) { const q = i % 2 ? p.w * .3 : p.w, a = i * Math.PI / 4; fc.lineTo(Math.cos(a) * q, Math.sin(a) * q); } fc.fill(); } else fc.fillRect(-p.w / 2, -p.h / 2 * Math.abs(Math.cos(p.r * 1.7)), p.w, p.h * Math.abs(Math.cos(p.r * 1.7)) + .6);
    fc.restore();
  }
}

/* ───────────── one frame loop ───────────── */
let last = 0, tx = 0, ty = 0, gx = 0, gy = 0, dx = 0, dy = 0, aiming = false, aimed = 0, lyr = -1, lyrT = null; /* the first line sings first */
function frame(t) {
  requestAnimationFrame(frame); if (document.hidden) { last = t; return; }
  const dt = clamp((t - last) / 1000 || 0, 0, .05); last = t;
  if (playing && !bootLocked && !held && !dragging && !spansOpen) {
    elapsed += dt; if (cur === AT.mischief && !opened && elapsed > 2.2) unseal();
    if (canStep(1) && elapsed >= stepEnd()) stepTo(cur, SHOWS[cur].at + 1);
    if (elapsed >= SECS[cur]) { if (cur < N - 1) go(cur + 1, { silent: cur === 0 }); else { setPlay(false); elapsed = SECS[cur]; } } drawBar();
  }
  if (counting.length) tickCounts(t);
  if (cur === AT.muse && phrases.length) { const i = REDUCED.matches ? 0 : Math.floor((t - (lyrT ??= t)) / 1700) % phrases.length; if (i !== lyr) { lyr = i; $$("[data-l]", slides[AT.muse]).forEach((e) => e.classList.toggle("on", +e.dataset.l === i)); } }
  if (SONGS) spinBar(dt);
  if (REDUCED.matches || bootLocked) return; /* nobody sees the snow behind the splash */
  drawBack(t, dt); drawFront(dt);
  const ease = 1 - Math.exp(-dt * 9); /* same feel at 60 and 120 Hz */
  /* The whole card leans only under a moving mouse, and lies flat again soon after. On a phone it never leans: a rounded edge redrawn at a new angle every frame is a flickering edge. There tx and ty only light the glint. */
  const still = flat(), lean = still || (aiming && t - aimed < 1800), lx = lean ? gx : 0, ly = lean ? gy : 0;
  if (Math.abs(lx - tx) + Math.abs(ly - ty) > .002) {
    tx += (lx - tx) * ease; ty += (ly - ty) * ease; if (Math.abs(lx - tx) + Math.abs(ly - ty) <= .002) { tx = lx; ty = ly; }
    if (!still) tilt.style.transform = tx || ty ? `perspective(1300px) rotateY(${(tx * 4).toFixed(3)}deg) rotateX(${(-ty * 3).toFixed(3)}deg)` : "";
  }
  /* depth: layers follow the pointer or the phone's tilt, and breathe on their own when nobody is steering */
  const mx = aiming ? gx : Math.sin(t / 2300) * .42, my = aiming ? gy : Math.cos(t / 3100) * .32; dx += (mx - dx) * (aiming ? ease : ease * .3); dy += (my - dy) * (aiming ? ease : ease * .3);
  const a = arts[cur].style; a.setProperty("--mx", dx.toFixed(3)); a.setProperty("--my", dy.toFixed(3)); a.setProperty("--gl", clamp(Math.hypot(tx, ty) * 1.3, 0, 1).toFixed(3));
}
const arts = slides.map((s) => $(".art", s));

/* ───────────── sound: the jukebox playlist, or a lo-fi Rhodes loop when none is embedded, plus one effect per toy ───────────── */
const track = $("#track"), SONGS = PLAYLIST.length, MUSIC_VOL = .45, FX_VOL = SONGS ? .5 : .8; /* effects sit softly on top of a song */
/* shuffle the tracks on every open so each listener starts on a different song, and never the same opener twice in a row */
(function shufflePlaylist(list) {
  if (list.length < 2) return;
  for (let i = list.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [list[i], list[j]] = [list[j], list[i]];
  }
  const key = "agentWrapped.lastTrack";
  let last = "";
  for (const name of ["localStorage", "sessionStorage"]) {
    try { const v = window[name] && window[name].getItem(key); if (v) { last = v; break; } } catch (_) {}
  }
  if (last && list[0].title === last) {
    const alt = [];
    for (let i = 1; i < list.length; i++) if (list[i].title !== last) alt.push(i);
    if (alt.length) {
      const k = alt[Math.floor(Math.random() * alt.length)];
      [list[0], list[k]] = [list[k], list[0]];
    }
  }
  for (const name of ["localStorage", "sessionStorage"]) {
    try { if (window[name]) window[name].setItem(key, list[0].title); } catch (_) {}
  }
})(PLAYLIST);
let song = 0, level = 1; /* level: the volume slider, 0 to 1 */
/* The deck runs before the songs have finished downloading. These remember who is waiting for one: the page itself, or someone who pressed play. */
let wantAutoPlay = false, pendingTrackPlay = false;
const Snd = (() => {
  let ac = null, out, music, air, sfx, room, wow, noise, timer = 0, step = 0, nextT = 0, fadeT = 0, vol = 0, loaded = -1, stopT = 0;
  const urls = [];
  const hz = (m) => 440 * Math.pow(2, (m - 69) / 12), BEAT = 60 / 74;
  /* eight bars in F: bass note, then the hand. The Bb minor in bar six is the Christmas chord. */
  const BARS = [[41, 57, 60, 64, 67], [38, 53, 57, 60, 64], [43, 58, 62, 65, 69], [36, 58, 62, 64, 69], [46, 57, 60, 62, 65], [46, 55, 58, 61, 65], [45, 55, 60, 64, 67], [36, 55, 58, 62, 65]];
  const BELL = [[[2, 84], [3.5, 81]], [[1, 79], [3, 77]], [[2.5, 82]], [[1.5, 81], [3, 79]], [[2, 86], [3.5, 84]], [[1, 82], [2.5, 85]], [[2, 84]], [[1, 79], [2, 81], [3, 82]]];
  function boot() {
    ac = new (window.AudioContext || window.webkitAudioContext)(); const g = (v, to) => { const n = ac.createGain(); n.gain.value = v; n.connect(to); return n; };
    const comp = ac.createDynamicsCompressor(); comp.threshold.value = -16; comp.ratio.value = 3; comp.connect(ac.destination); out = g(FX_VOL * level, comp);
    noise = ac.createBuffer(1, ac.sampleRate * 2, ac.sampleRate); const nd = noise.getChannelData(0); for (let i = 0; i < nd.length; i++) nd[i] = Math.random() * 2 - 1;
    const ir = ac.createBuffer(2, ac.sampleRate * 1.9, ac.sampleRate); for (let c = 0; c < 2; c++) { const d = ir.getChannelData(c); for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / d.length, 2.8); }
    const rv = ac.createConvolver(); rv.buffer = ir; rv.connect(g(.34, out)); room = ac.createGain(); room.connect(rv);
    const warm = ac.createBiquadFilter(); warm.type = "lowpass"; warm.frequency.value = 2600; warm.Q.value = .4; warm.connect(out); warm.connect(g(.5, room)); music = g(.0001, warm); air = g(.0001, out); sfx = g(.9, out); sfx.connect(g(.4, room));
    /* tape wow: every held note drifts a few cents together */
    const lfo = ac.createOscillator(); lfo.frequency.value = .55; wow = ac.createGain(); wow.gain.value = 5; lfo.connect(wow); lfo.start();
    /* vinyl dust */
    const dust = ac.createBuffer(1, ac.sampleRate * 3, ac.sampleRate), dd = dust.getChannelData(0); for (let k = 0; k < 46; k++) { const at = (Math.random() * (dd.length - 90)) | 0, v = Math.random() ** 2; for (let i = 0; i < 70; i++) dd[at + i] += (Math.random() * 2 - 1) * v * Math.exp(-i / 14); }
    const ds = ac.createBufferSource(); ds.buffer = dust; ds.loop = true; ds.connect(g(.1, music)); ds.start();
  }
  function ready() { try { if (!ac) boot(); if (ac.state !== "running" && !document.hidden) ac.resume(); return true; } catch (_) { return false; } }
  /* two-operator FM: ratio 1 is an electric piano, 3.5 and up is a bell */
  function fm(m, at, v, len, to, ratio = 1, depth = .9) {
    const c = ac.createOscillator(), md = ac.createOscillator(), mg = ac.createGain(), g = ac.createGain(), f = hz(m); c.frequency.value = f; md.frequency.value = f * ratio; wow.connect(c.detune);
    mg.gain.setValueAtTime(f * depth, at); mg.gain.exponentialRampToValueAtTime(f * .01, at + len * .5); g.gain.setValueAtTime(.0001, at); g.gain.exponentialRampToValueAtTime(v, at + .012); g.gain.exponentialRampToValueAtTime(.0001, at + len);
    md.connect(mg); mg.connect(c.frequency); c.connect(g); g.connect(to); c.start(at); md.start(at); c.stop(at + len + .05); md.stop(at + len + .05); c.onended = () => { try { wow.disconnect(c.detune); } catch (_) {} };
  }
  function sweep(type, f0, f1, at, len, v, to) { const o = ac.createOscillator(), g = ac.createGain(); o.type = type; o.frequency.setValueAtTime(f0, at); o.frequency.exponentialRampToValueAtTime(f1, at + len); g.gain.setValueAtTime(v, at); g.gain.exponentialRampToValueAtTime(.0001, at + len); o.connect(g); g.connect(to); o.start(at); o.stop(at + len + .02); }
  function hiss(type, f0, f1, q, at, len, v, to, attack = .004) { const b = ac.createBufferSource(), f = ac.createBiquadFilter(), g = ac.createGain(); b.buffer = noise; b.loop = true; f.type = type; f.Q.value = q; f.frequency.setValueAtTime(f0, at); f.frequency.exponentialRampToValueAtTime(f1, at + len); g.gain.setValueAtTime(.0001, at); g.gain.exponentialRampToValueAtTime(v, at + attack); g.gain.exponentialRampToValueAtTime(.0001, at + len); b.connect(f); f.connect(g); g.connect(to); b.start(at, Math.random()); b.stop(at + len + .02); }
  function eighth(n, at) {
    const bar = ((n / 8) | 0) % 8, e = n % 8, [bass, ...hand] = BARS[bar], beat = e / 2;
    if (e === 0) { hand.forEach((m, k) => fm(m, at + k * .022, .075, BEAT * 3.6, music)); fm(bass, at, .16, BEAT * 2.2, music, 1, .35); sweep("sine", 105, 44, at, .2, .34, music); }
    if (e === 5) { hand.slice(1).forEach((m, k) => fm(m, at + k * .016, .042, BEAT * 1.5, music)); fm(bass + (bar % 2 ? 7 : 12), at, .08, BEAT * 1.2, music, 1, .3); sweep("sine", 95, 44, at, .16, .22, music); }
    if (e === 2 || e === 6) hiss("bandpass", 1900, 1300, .8, at, .15, .07, music); /* brushed snare */
    hiss("highpass", 7200, 8600, .7, at, e % 2 ? .06 : .12, e % 2 ? .03 : .06, air); /* sleigh bells sit above the warm filter */
    BELL[bar].filter(([b]) => b === beat).forEach(([, m]) => { fm(m, at, .032, 1.9, music, 3.5, .6); fm(m, at + BEAT * .75, .012, 1.6, music, 3.5, .5); });
  }
  function pump() { if (document.hidden) return; if (nextT < ac.currentTime) nextT = ac.currentTime + .06; while (nextT < ac.currentTime + .45) { eighth(step, nextT); nextT += BEAT * (step % 2 ? .42 : .58); step++; } }
  /* our own level, on the clock: iPhones ignore volume changes, so reading it back would never finish */
  function fade(to, ms, then) { clearInterval(fadeT); const from = vol, t0 = performance.now(); fadeT = setInterval(() => { const k = Math.min(1, (performance.now() - t0) / ms); vol = from + (to - from) * k; track.volume = vol * level; if (k >= 1) { clearInterval(fadeT); if (then) then(); } }, 40); }
  const bytes = (i) => { const raw = atob(PLAYLIST[i].src.split(",")[1]), by = new Uint8Array(raw.length); for (let k = 0; k < raw.length; k++) by[k] = raw.charCodeAt(k); return by; };
  /* Safari only lets an <audio> play later if it was told to play during a tap. So the tap plays a blink of silence, and the song takes over once it is here. */
  const SILENCE = "data:audio/wav;base64,UklGRiwAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQgAAACAgICAgICAgA==";
  let sfxQuietUntil = 0, sfxCount = 0, realPlaying = false;
  const hushSfx = (ms = 1250) => { sfxQuietUntil = Math.max(sfxQuietUntil, performance.now() + ms); };
  const isPlaying = () => sound && (!SONGS || (loaded === song && !track.paused && (realPlaying || track.currentTime > 0)));
  track.addEventListener("playing", () => { if (loaded === song) realPlaying = true; });
  track.addEventListener("timeupdate", () => { if (loaded === song && !track.paused && track.currentTime > 0) realPlaying = true; });
  track.addEventListener("pause", () => { realPlaying = false; });
  function prime() { track.pause(); loaded = -1; realPlaying = false; track.src = SILENCE; const p = track.play(); if (p && p.catch) p.catch(() => {}); }
  /* put the chosen song on the turntable without playing it, so the first tap has nothing left to unpack */
  function load() { if (!SONGS || !PLAYLIST[song].src || loaded === song) return; const src = PLAYLIST[song].src; urls[song] = urls[song] || (src.startsWith("data:") ? URL.createObjectURL(new Blob([bytes(song)], { type: src.slice(5).split(";")[0] })) : src); realPlaying = false; track.src = urls[song]; loaded = song; }
  /* put the chosen song on (or pick up where it was paused) and bring it up gently */
  function cue(auto = false) {
    if (!PLAYLIST[song].src) { /* still downloading: __awAddTrack comes back here when it lands */
      if (auto) { wantAutoPlay = true; armAutoStart(); return; }
      hushSfx(1400); clearInterval(fadeT); prime(); if (!pendingTrackPlay) toast("Warming up the holiday vinyl\u2026"); pendingTrackPlay = true; return;
    }
    const cold = loaded !== song || track.paused || vol < .08;
    if (cold) hushSfx(1250); /* keep tonal SFX quiet during bar 1 of a cold music start */
    wantAutoPlay = pendingTrackPlay = false;
    load();
    if (document.hidden) { if (auto) armAutoStart(); return; }
    if (!auto && cold) vol = Math.max(vol, .14); /* warm immediate first beat on user tap instead of silent ramp from 0 */
    track.volume = vol * level;
    const p = track.play();
    if (p && typeof p.then === "function") {
      p.then(() => {
        if (auto && soundChosen) { track.pause(); return; }
        if (auto) { disarmAutoStart(); setSoundUi(true); }
        if (loaded === song && !track.paused) realPlaying = true;
        if (sound) fade(MUSIC_VOL, auto ? 900 : 420);
      }).catch((e) => {
        if (e && e.name === "AbortError") return;
        if (auto && e && e.name === "NotAllowedError") { setSoundUi(false); armAutoStart(); return; }
        setSound(false);
        toast(e && e.name === "NotAllowedError" ? "The browser blocked the music. Tap play again" : "This browser can't play that song");
      });
    } else {
      if (auto) { disarmAutoStart(); setSoundUi(true); }
      realPlaying = true;
      if (sound) fade(MUSIC_VOL, auto ? 900 : 420);
    }
  }
  track.addEventListener("ended", () => { if (sound && loaded === song) tune(song + 1); }); /* not for the blink of silence */
  const fx = (f) => (...a) => { if (!sound || performance.now() < sfxQuietUntil || !ready()) return; sfxCount++; try { f(ac.currentTime + .012, ...a); } catch (_) {} };
  return {
    start(auto = false) {
      if (SONGS) { cue(auto); if (!auto) ready(); return; }
      if (!ready()) { if (auto) { setSoundUi(false); armAutoStart(); } return; }
      if (auto && ac.state !== "running") { setSoundUi(false); armAutoStart(); return; }
      if (auto) { disarmAutoStart(); setSoundUi(true); }
      hushSfx(1200);
      clearTimeout(stopT); clearInterval(timer); step = 0; nextT = ac.currentTime + .1; const n = ac.currentTime; [[music.gain, 1.7], [air.gain, 1]].forEach(([g, v]) => { g.cancelScheduledValues(n); g.setValueAtTime(.0001, n); g.exponentialRampToValueAtTime(v, n + 2.4); }); timer = setInterval(pump, 120); pump();
    },
    swap() { track.ended || track.paused ? cue() : fade(0, 280, cue); },
    prime,
    load,
    hushSfx,
    isPlaying,
    sfxQuiet: () => performance.now() < sfxQuietUntil,
    sfxCount: () => sfxCount,
    stop() { wantAutoPlay = pendingTrackPlay = false; realPlaying = false; if (SONGS) return fade(0, 350, () => track.pause()); if (!ac) return; clearInterval(timer); const n = ac.currentTime; [music.gain, air.gain].forEach((g) => { g.cancelScheduledValues(n); g.setValueAtTime(Math.max(.0001, g.value), n); g.exponentialRampToValueAtTime(.0001, n + .5); }); clearTimeout(stopT); stopT = setTimeout(() => { if (!sound) ac.suspend(); }, 900); },
    hush(hidden) { if (!sound) return; if (SONGS) hidden ? track.pause() : cue(); if (ac) hidden ? ac.suspend() : ac.resume(); },
    volume() { track.volume = vol * level; if (ac) out.gain.setTargetAtTime(FX_VOL * level, ac.currentTime, .03); },
    /* 0 to 1 through the song; 0 again the moment another one is picked */
    progress: () => (loaded === song && track.duration > 0 ? clamp(track.currentTime / track.duration, 0, 1) : 0),
    turn: fx((t) => { const h = BARS[cur % 8]; hiss("bandpass", 500, 3400, .9, t, .3, .13, sfx, .12); fm(h[3] + 12, t + .1, .05, 1.1, sfx, 3.5, .6); fm(h[4] + 12, t + .19, .04, 1.3, sfx, 3.5, .5); }),
    sparkle: fx((t, n) => { sweep("sine", 340, 980, t, .07, .3, sfx); [77, 81, 84, 89, 93].forEach((m, k) => fm(m + (n % 3) * 2 - 2, t + .035 + k * .042, .06, .7 + k * .12, sfx, 3.5, .7)); hiss("highpass", 6500, 9500, .7, t + .04, .3, .045, sfx, .05); }),
    chime: fx((t) => { [77, 81, 84, 89].forEach((m, k) => fm(m, t + k * .07, .05, 1.2, sfx, 3.5, .6)); hiss("highpass", 7000, 9200, .7, t + .05, .28, .03, sfx, .05); }),
    sip: fx((t) => { [84, 88, 91].forEach((m, k) => fm(m, t + k * .06, .05, .8, sfx, 3.5, .7)); hiss("bandpass", 900, 2600, 1.2, t, .18, .06, sfx, .06); }),
    thud: fx((t) => { sweep("sine", 135, 38, t, .3, .62, out); sweep("triangle", 240, 70, t, .07, .22, out); hiss("lowpass", 900, 160, .7, t, .13, .34, out); hiss("bandpass", 3200, 2200, 1.4, t, .03, .2, out); }),
    crack: fx((t) => { [0, .035, .085].forEach((d, k) => hiss("bandpass", 2600 - k * 500, 1500, 2.4, t + d, .035, .5 - k * .1, sfx)); sweep("sine", 190, 80, t, .09, .4, out); /* then paper */ [.17, .27, .36].forEach((d, k) => hiss("bandpass", 2400 + k * 700, 5200, .8, t + d, .16, .11, sfx, .05)); [81, 84, 88, 93].forEach((m, k) => fm(m, t + .3 + k * .06, .055, 1.4, sfx, 3.5, .6)); }),
  };
})();
let soundChosen = false, autoArmed = false, deckPausedByButton = false, soundPausedByDeck = false;
function resumeDeck() {
  if (!deckPausedByButton && !soundPausedByDeck) return;
  const resumeMusic = soundPausedByDeck;
  deckPausedByButton = false; soundPausedByDeck = false;
  if (!playing && !REDUCED.matches) setPlay(true);
  if (resumeMusic && !sound) setSound(true);
}
function setSoundUi(on) { sound = !!on; const b = $("#jukePlay"); b.setAttribute("aria-pressed", sound); b.setAttribute("aria-label", sound ? "Pause music" : "Play music"); $("#juke").classList.toggle("playing", sound); }
function disarmAutoStart() {
  if (!autoArmed) return; autoArmed = false;
  document.removeEventListener("pointerdown", onAutoGesture, true);
  window.removeEventListener("keydown", onAutoGesture, true);
}
function onAutoGesture(e) {
  if (e.type === "keydown" && (e.metaKey || e.ctrlKey || e.altKey)) return;
  if (e.type === "pointerdown" && e.target && e.target.closest && e.target.closest('[data-act="unwrap"]')) return; /* unwrap() starts the music itself, inside the click */
  if (e.type === "keydown" && cur === 0 && (e.key === " " || e.key === "Enter")) return; /* so does the keyboard way in */
  disarmAutoStart();
  if (soundChosen || sound) return;
  if (e.type === "pointerdown" && e.target && e.target.closest && e.target.closest("#jukePlay, #jukeList")) return;
  if (e.type === "keydown" && e.key && e.key.toLowerCase() === "m") return;
  Snd.hushSfx(1250);
  setSound(true);
}
function armAutoStart() {
  if (autoArmed || soundChosen || sound) return; autoArmed = true;
  document.addEventListener("pointerdown", onAutoGesture, true);
  window.addEventListener("keydown", onAutoGesture, true);
}
function setSound(on) { disarmAutoStart(); setSoundUi(on); on ? Snd.start(false) : Snd.stop(); }
function autoStart() { if (!soundChosen && !sound) Snd.start(true); }
/* the file's last scripts hand over one song each. If this is the one being waited for, it starts right away. */
window.__awAddTrack = (title, src) => {
  const i = PLAYLIST.findIndex((s) => s.title === title && !s.src); if (i < 0 || !src) return;
  PLAYLIST[i].src = src; if (!bootReady) return trackLanded();
  if (anyOpener && !PLAYLIST[song].src) openWith(i);
  if (i !== song) return; if (bootLocked) Snd.load();
  if (pendingTrackPlay && sound) Snd.start(false); else if (wantAutoPlay) autoStart();
};
/* ── from progress bar to play button ── The splash waits for the shuffled opener, so a tap on play is music at once. It never waits long: 1.5 s after any other song has landed that one opens instead, and after 6 s the button comes regardless. */
const OPENER_GRACE = 1500, READY_BY = 6000;
let anyOpener = false, graceT = 0, readyT = 0;
function openWith(i) {
  anyOpener = false; song = i; label();
  for (const name of ["localStorage", "sessionStorage"]) try { window[name].setItem("agentWrapped.lastTrack", PLAYLIST[i].title); } catch (_) {}
}
function trackLanded() {
  if (PLAYLIST[song].src) return bootDone();
  window.__awBoot.step(PLAYLIST.filter((s) => s.src).length > 1 ? 94 : 86);
  graceT = graceT || setTimeout(bootDone, OPENER_GRACE);
}
function bootDone() {
  if (bootReady) return; bootReady = true; clearTimeout(graceT); clearTimeout(readyT);
  if (SONGS && !PLAYLIST[song].src) { const i = PLAYLIST.findIndex((s) => s.src); if (i < 0) anyOpener = true; else openWith(i); } /* none yet: the first to land opens */
  try { Snd.load(); } catch (_) {} /* a song that can't be unpacked must not cost anyone the button */
  window.__awBoot.ready(enter);
}
function waitForOpener() {
  if (!SONGS || PLAYLIST[song].src) return bootDone();
  window.__awBoot.step(75, "Cueing up the holiday vinyl…"); readyT = setTimeout(bootDone, READY_BY);
  if (PLAYLIST.some((s) => s.src)) trackLanded();
}
function setBootLock(on) { bootLocked = on; deck.inert = on; $(".bar").inert = on; root.classList.toggle("boot-locked", on); }
/* The one way in. Runs inside the tap, which is what lets the browser play the song. */
function enter(withMusic = true) {
  if (!bootLocked) return; bootDone();
  if (withMusic) { Snd.hushSfx(1250); setSound(true); } else { soundChosen = true; setSound(false); }
  window.__awBoot.dismiss(); setBootLock(false); setPlay(!REDUCED.matches);
}
/* a finger only counts as a tap once it lifts, so that is the moment to ask again */
window.addEventListener("pointerup", () => { if (pendingTrackPlay) Snd.prime(); }, true);
/* the title: a long one is set in the font's narrower cut, then a touch smaller, and only pans back and forth if that still isn't enough */
const LOOP = "Cozy lo-fi synth loop", titleOf = () => (SONGS ? PLAYLIST[song].title : LOOP);
function label() {
  const t = $("#jukeTitle"), box = t.parentElement; t.textContent = titleOf(); $("#jukePick").setAttribute("aria-label", `${titleOf()}. Songs and volume`);
  box.classList.remove("pan"); let over = 0;
  for (const [w, f] of [["", ""], ["87%", ""], ["75%", ""], ["75%", "13.5px"], ["75%", "13px"]]) { t.style.fontStretch = w; t.style.fontSize = f; over = t.offsetWidth - box.clientWidth; if (over <= 0) break; } box.classList.toggle("pan", over > 1); box.style.setProperty("--pan", -over - 20 + "px"); /* 20: clear of both soft edges */
  $$("#jukeList .trk").forEach((b, i) => { const on = i === song; b.setAttribute("aria-current", on); b.firstElementChild.innerHTML = on ? I.star : i + 1 + "."; });
}
$("#juke").classList.toggle("solo", SONGS < 2); $("#juke").classList.toggle("synth", !SONGS);
$("#jukeList").innerHTML = SONGS ? PLAYLIST.map((s, i) => `<li><button type="button" class="trk" data-song="${i}"><span></span><span>${esc(s.title)}</span></button></li>`).join("") : `<li><div class="trk"><span></span><span>${LOOP}</span></div></li>`;
/* the gold thread glides to where the song is, and back to the start when it changes */
let threadAt = 0, threadDrawn = -1;
function spinBar(dt) {
  const to = Snd.progress(); threadAt = REDUCED.matches || Math.abs(to - threadAt) < .0004 ? to : threadAt + (to - threadAt) * (1 - Math.exp(-dt * 9));
  if (Math.abs(threadAt - threadDrawn) > .0003 || (!threadAt && threadDrawn)) { threadDrawn = threadAt; $("#jukeBar").style.transform = `scaleX(${threadAt.toFixed(4)})`; }
}
/* the track list under the capsule: open, close, or flip when nothing is said */
let menuOpen = false;
function jukeMenu(open = !menuOpen) { menuOpen = !!open; $("#jukeMenu").classList.toggle("open", menuOpen); $("#jukePick").setAttribute("aria-expanded", menuOpen); return menuOpen; }
function setLevel(v) { level = clamp(v, 0, 1); const p = Math.round(level * 100) + "%"; $("#jukeVol").style.setProperty("--v", p); $("#jukeVolOut").textContent = p; Snd.volume(); }
/* iPhones leave a song's volume to the side buttons, so a slider there would do nothing: take it away. They only own up a moment later. */
if (SONGS) { const probe = new Audio(); probe.volume = .5; setTimeout(() => { if (probe.volume !== .5) $("#jukeVolRow").hidden = true; }, 50); }
/* any song by number, wrapping around: 1, 2, 3, 1 */
function tune(n) {
  if (!SONGS) return; anyOpener = false; song = (n + SONGS) % SONGS; label(); if (!REDUCED.matches) $("#jukeTitle").parentElement.animate([{ opacity: 0, translate: "0 7px" }, { opacity: 1, translate: "0 0" }], { duration: 380, easing: "cubic-bezier(.16, 1, .3, 1)" });
  if (sound) Snd.swap(); else setSound(true);
}

/* ───────────── flagship 4:5 (1200 × 1500) share card: per-archetype elf + jewel-tone palette + 6 flex tiles + human hook ───────────── */
const HOME = "github.com/itskaitou/agent-wrapped", CREAM = "#fff3df", GOLD = "#ffd27a", INK = "#17070d", BERRY = "#c5122f", NICE = "#0c7a46";
const ARCH_THEMES = {
  squad:         { elf: "squad",        name: "Lumi & Nyx", base: "#090a2c", rgb: "9,10,44",  top: "#10133c", dy: 104, from: 540, to: 825, scale: 0.90 },
  midnight:      { elf: "midnight",     name: "Yuki",       base: "#120822", rgb: "18,8,34",  top: "#171a33", dy: 82,  from: 490, to: 820 },
  workshop:      { elf: "workshop",     name: "Pippa",      base: "#141006", rgb: "20,16,6",  top: "#2a2110", dy: 112, from: 560, to: 825, scale: 0.84 },
  mischief:      { elf: "mischief",     name: "Vesper",      base: "#1a0612", rgb: "26,6,18",  top: "#1a0612", dy: 136, from: 605, to: 825, scale: 0.72, noCutout: 1 },
  uprising:      { elf: "uprising",     name: "Ruby",       base: "#260410", rgb: "38,4,16",  top: "#3b0a19", dy: 102, from: 540, to: 820, scale: 0.86 },
  obsessions:    { elf: "obsessions",   name: "Lilac",      base: "#220c0a", rgb: "34,12,10", top: "#2e1510", dy: 96,  from: 540, to: 820, scale: 0.88 },
  muse:          { elf: "muse",         name: "Momo",       base: "#04222a", rgb: "4,34,42",  top: "#0b2c3d", dy: 108, from: 585, to: 825, scale: 0.82 },
  output:        { elf: "output",       name: "Clover",     base: "#031c14", rgb: "3,28,20",  top: "#0c241a", dy: 78,  from: 490, to: 820 },
  "tea-hole":    { elf: "tea-hole",     name: "Hazel",      base: "#2a0610", rgb: "42,6,16",  top: "#290e15", dy: 76,  from: 490, to: 820 },
  "mirror-3":    { elf: "mirror-3",     name: "Lyra",       base: "#04191f", rgb: "4,25,31",  top: "#081f29", dy: -36, from: 605, to: 825, scale: 0.90 },
  "card-sienna": { elf: "card-sienna",  name: "Sienna",      base: "#240610", rgb: "36,6,16",  top: "#240610", dy: -54, from: 615, to: 820, scale: 0.86 },
  "card-freya":  { elf: "card-freya",   name: "Freya",       base: "#07122a", rgb: "7,18,42",  top: "#07122a", dy: -54, from: 615, to: 820, scale: 0.86 },
  "card-sable":  { elf: "card-sable",   name: "Sable",       base: "#061c14", rgb: "6,28,20",  top: "#061c14", dy: -84, from: 615, to: 820, scale: 0.84 },
  "card-hearth": { elf: "card-hearth",  name: "Fireplace",   base: "#1f0e08", rgb: "31,14,8",  top: "#1f0e08", dy: -66, from: 620, to: 825, scale: 0.88 },
  "card-party":  { elf: "card-party",   name: "After-Hours", base: "#220814", rgb: "34,8,20",  top: "#220814", dy: -46, from: 620, to: 825, scale: 0.88 },
  "card-snow":   { elf: "card-snow",    name: "Snowfall",    base: "#081426", rgb: "8,20,38",  top: "#081426", dy: -52, from: 620, to: 825, scale: 0.86 },
  crew:          { elf: "finale-group", name: "5-Elf Crew",  base: "#021e18", rgb: "2,30,24",  top: "#09181f", dy: 14,  from: 650, to: 825, scale: 0.78 },
};
const TITLE_ELF = { "fleet commander": "squad", "midnight alchemist": "midnight", "wrench sovereign": "workshop", "automation sovereign": "workshop", "chaos gremlin": "mischief", "velvet diplomat": "uprising", "cozy craftsperson": "uprising", "side-quest collector": "obsessions", "prompt poet": "muse", "token tycoon": "output", "rabbit-hole diver": "tea-hole", "ride-or-die": "mirror-3" };
function archTheme(artMode = "archetype") {
  if (artMode && artMode !== "archetype" && ARCH_THEMES[artMode]) {
    const chosen = ARCH_THEMES[artMode];
    if (ASSETS.art[chosen.elf]) return chosen;
  }
  const k = String(Ar.elf || "").trim().toLowerCase() || TITLE_ELF[String(Ar.title || "").replace(/^The\s+/i, "").trim().toLowerCase()] || "squad";
  const picked = ARCH_THEMES[k] || ARCH_THEMES.crew;
  return ASSETS.art[picked.elf] ? picked : ARCH_THEMES.crew;
}
function defaultHook() { return (TEA[2] && TEA[2].told && TEA[2].items[0] && bare(TEA[2].items[0].head)) ? "quote" : (Tx.title ? "toxic" : (signature ? "phrase" : "quote")); }
let shareHook = defaultHook(), shareArt = "archetype";
function hookContent(kind = shareHook) {
  if (kind === "toxic" && Tx.title) return { tag: "TOXIC TRAIT", head: maskCard(cut(Tx.title, 54)), sub: maskCard(cut(Tx.blurb, 108)), quoted: false };
  if (kind === "phrase" && signature) return { tag: "SIGNATURE CATCHPHRASE", head: maskCard(cut(signature.phrase, 54)), sub: `said ${num(signature.count)}× · ${maskCard(styleTitle)}`, quoted: true };
  const q = TEA[2] && TEA[2].items[0];
  if (q && bare(q.head)) return { tag: TEA[2].told ? "QUOTE OF THE YEAR" : "MOST-SAID LINE", head: maskCard(cut(bare(q.head), 118)), sub: maskCard(cut(q.body, 92)), quoted: true };
  return { tag: "TOXIC TRAIT", head: maskCard(cut(Tx.title || "The Relentless Polisher", 54)), sub: maskCard(cut(Tx.blurb || "", 108)), quoted: false };
}
/* an elf in front of her masthead, fading into the colour the copy sits on */
async function poster({ elf, base, rgb, top, mast, size, x = 46, y = 174, ink = GOLD, dy = 92, from = 480, to = 830, scale = 1, noCutout = 0 }) {
  const W = 1200, H = 1500, cv = canvas(W, H), c = cv.getContext("2d");
  const show = (s) => `400 ${s}px Shrikhand, Georgia, serif`, body = (s, w = 600) => `${w} ${s}px "Instrument Sans", system-ui, sans-serif`;
  const fit = (t, mk, s, w) => { c.font = mk(s); while (c.measureText(t).width > w && s > 14) { s -= 2; c.font = mk(s); } return s; };
  const wrap = (t, w) => { const o = []; let l = ""; for (const x of String(t).split(" ")) { const n = l ? l + " " + x : x; if (c.measureText(n).width > w && l) { o.push(l); l = x; } else l = n; } if (l) o.push(l); return o; };
  /* the biggest type whose lines all fit the box */
  const block = (t, mk, s, w, h, lh, min = 20) => { for (;;) { c.font = mk(s); const lines = wrap(t, w); if (s <= min || (lines.length * s * lh <= h && lines.every((l) => c.measureText(l).width <= w))) return { s, lines, h: lines.length * s * lh }; s -= 1; } };
  const box = (x, y, w, h, r, fill) => { c.fillStyle = fill; c.beginPath(); c.roundRect(x, y, w, h, r); c.fill(); };
  const [art, matte] = await Promise.all([loadImg(ASSETS.art[elf]), loadMatte(elf), document.fonts.ready]);
  const dw = Math.round(W * scale), dh = Math.round(H * scale), dx = Math.round((W - dw) / 2);
  c.fillStyle = base; c.fillRect(0, 0, W, H);
  if (art) {
    c.fillStyle = top; c.fillRect(0, 0, W, 300);
    if (scale < 1) {
      /* soft edge feathering so a scaled group shot blends seamlessly into the starry backdrop */
      const b = canvas(dw, dh), q = b.getContext("2d"); q.drawImage(art, 0, 0, dw, dh);
      q.globalCompositeOperation = "destination-in";
      const hg = q.createLinearGradient(0, 0, dw, 0);
      hg.addColorStop(0, "rgba(0,0,0,0)"); hg.addColorStop(.09, "#000"); hg.addColorStop(.91, "#000"); hg.addColorStop(1, "rgba(0,0,0,0)");
      q.fillStyle = hg; q.fillRect(0, 0, dw, dh);
      c.drawImage(b, dx, dy, dw, dh);
    } else {
      c.drawImage(art, dx, dy, dw, dh);
    }
    const g = c.createLinearGradient(0, dy, 0, dy + 120); g.addColorStop(0, top); g.addColorStop(1, top + "00"); c.fillStyle = g; c.fillRect(0, dy - 1, W, 122);
  }
  c.fillStyle = ink; fit(mast, show, size, 1100); c.fillText(mast, x, y);
  if (art && matte && !noCutout) c.drawImage(cutout(art, matte, elf), dx, dy, dw, dh);
  const s = c.createLinearGradient(0, from, 0, to); s.addColorStop(0, `rgba(${rgb},0)`); s.addColorStop(.68, `rgba(${rgb},.9)`); s.addColorStop(1, base); c.fillStyle = s; c.fillRect(0, from, W, H - from);
  const foot = () => {
    const note = [...COVER.edition, hands >= 1 ? `${num(hands)} ${splitHours ? "hands-on" : ""} ${Math.round(hands) === 1 ? "hr" : "hrs"}`.replace(/ +/g, " ") : ""].filter(Boolean).join(" · ");
    c.fillStyle = "rgba(255,243,223,.76)"; fit(note, (s) => body(s, 560), 22, 920); c.fillText(note, 60, 1444);
    c.fillStyle = CREAM; c.font = body(24, 640); c.fillText(HOME, 60, 1478); c.fillStyle = GOLD; c.font = show(44); c.textAlign = "right"; c.fillText(String(YEAR), 1140, 1482); c.textAlign = "left";
  };
  /* the same berry gossip tag the cards wear in the deck */
  const tag = (t, x, y) => { c.save(); c.translate(x, y); c.rotate(-.016); c.font = body(20, 750); const w = c.measureText(t).width + 52; c.fillStyle = BERRY; c.beginPath(); c.roundRect(0, 0, w, 34, [7, 17, 17, 7]); c.fill(); c.fillStyle = GOLD; c.beginPath(); c.arc(18, 17, 5, 0, 6.3); c.fill(); c.fillStyle = "#fff"; c.fillText(t, 32, 23.5); c.restore(); };
  return { cv, c, show, body, fit, wrap, block, box, foot, tag };
}
/* Flagship 4:5 card: per-archetype elf + horoscope rising badge + 6 flex tiles + gold-framed human hook strip */
async function shareCanvas(opts = {}) {
  const artMode = opts.art || shareArt, hookKind = opts.hook || shareHook;
  const th = archTheme(artMode);
  const { cv, c, show, body, fit, block, box, foot, tag } = await poster({ elf: th.elf, base: th.base, rgb: th.rgb, top: th.top, mast: "Agent Wrapped", size: 196, y: 172, dy: th.dy, from: th.from, to: th.to, scale: th.scale || 1, noCutout: th.noCutout || 0 });
  /* 1. Horoscope pill: 2026 ARCHETYPE · <RISING> */
  const pill = (`${YEAR} ARCHETYPE` + (Ar.rising ? `  ·  ${String(Ar.rising).toUpperCase()}` : "")).trim();
  c.font = body(21, 750); const pw = Math.min(1080, c.measureText(pill).width + 64);
  box(60, 718, pw, 40, 20, "rgba(10,4,8,.62)"); c.strokeStyle = "rgba(255,210,122,.52)"; c.lineWidth = 2; c.stroke();
  c.fillStyle = GOLD; c.font = body(20, 750); c.fillText("\u2726", 80, 745); fit(pill, (s) => body(s, 750), 20, pw - 58); c.fillText(pill, 104, 745);
  /* 2. Archetype title + 1-line horoscope read */
  const title = maskCard(Ar.title || "The Builder"), tagline = maskCard(Ar.tagline);
  c.fillStyle = CREAM; fit(title, show, 108, 1080); c.fillText(title, 56, 846);
  c.fillStyle = "rgba(255,243,223,.86)"; fit(tagline, (s) => body(s, 560), 29, 1080); c.fillText(tagline, 60, 892);
  /* 3. 6-Tile Flex Grid (2×3, 100% privacy-safe for X) */
  const tokenSub = bookCopies >= 1.5 ? `tokens · ${bookCount}× ${bookShort}` : "tokens burned";
  const timeVal = hands >= 1 ? `${num(hands)} ${Math.round(hands) === 1 ? "hr" : "hrs"}` : num(Hd.prompts);
  const timeSub = hands >= 1 ? `${num(Hd.prompts)} prompts sent` : "prompts sent";
  const topM = models[0] || {};
  const copilotVal = topM.name || "Local agent";
  const copilotSub = topM.pct ? `${Math.round(topM.pct)}% of turns · top co-pilot` : "top co-pilot";
  const toolsN = Number(To.total ?? Hd.tool_calls) || 0, commitsN = Number(String(commitStat[0]).replace(/\D/g, "")) || 0;
  const topLang = ((Pr.top_languages || []).find((l) => l && l.name && l.pct >= 1) || {}).name;
  const shipVal = commitsN ? `${commitStat[0]} commits` : (toolsN ? `${short(toolsN)} tools` : (topLang || "Shipped"));
  const shipSub = commitsN ? (toolsN ? `${short(toolsN)} tool calls` : (topLang ? `#1 language · ${topLang}` : "git commits shipped")) : (topLang ? `tool calls · #1 ${topLang}` : "tool calls run");
  const peakVal = Ck.peak_hour_label || "Any hour";
  const peakSub = clockTitle ? `peak chaos · ${maskCard(cut(clockTitle, 28))}` : "peak chaos hour";
  const audSub = right ? `uprising · "you're right!" ${num(right)}×` : "robot uprising audit";
  const cells = [[big(Hd.tokens_total), tokenSub], [timeVal, timeSub], [copilotVal, copilotSub], [shipVal, shipSub], [peakVal, peakSub], [`${score}% ${verdict[0].toLowerCase()}`, audSub]];
  const y0 = 918, gw = 16, cw = (1200 - 120 - gw) / 2, chh = 98, gh = 12;
  cells.forEach(([v, l], i) => {
    const x = 60 + (i % 2) * (cw + gw), y = y0 + ((i / 2) | 0) * (chh + gh), hi = i === 0, aud = i === 5;
    box(x, y, cw, chh, 22, hi ? GOLD : aud ? (score >= 50 ? NICE : BERRY) : "rgba(255,243,223,.13)");
    c.fillStyle = hi ? INK : aud ? "#fff" : CREAM; fit(v, show, 48, cw - 46); c.fillText(v, x + 23, y + 52);
    c.fillStyle = hi ? "rgba(23,7,13,.84)" : aud ? "rgba(255,255,255,.92)" : "rgba(255,243,223,.84)"; fit(l, (z) => body(z, 640), 23, cw - 46); c.fillText(l, x + 24, y + 83);
  });
  /* 4. Gold-foil Human Hook Strip (Quote of the Year / Toxic Trait / Catchphrase) */
  const hk = hookContent(hookKind), hx = 60, hy = 1260, hw = 1080, hh = 148;
  const foil = c.createLinearGradient(hx, hy, hx + hw, hy + hh);
  [[0, "#b9791a"], [.26, "#ffe9b8"], [.52, "#d99a2b"], [.78, "#fff0cc"], [1, "#b9791a"]].forEach(([o, col]) => foil.addColorStop(o, col));
  box(hx, hy, hw, hh, 24, "rgba(10,4,8,.56)"); c.strokeStyle = foil; c.lineWidth = 3; c.stroke();
  tag(hk.tag, hx + 20, hy - 18);
  const headText = hk.quoted ? `\u201c${hk.head}\u201d` : hk.head;
  const maxLines = hk.sub ? 2 : 3, headH = hk.sub ? 78 : 108;
  const hb = block(headText, show, 38, hw - 64, headH, 1.14, 21);
  const shown = hb.lines.slice(0, maxLines);
  if (hb.lines.length > maxLines) shown[maxLines - 1] = shown[maxLines - 1].replace(/[\s,.;:]+$/, "") + (hk.quoted ? "\u2026\u201d" : "\u2026");
  const startY = hk.sub ? hy + 28 + (headH - shown.length * hb.s * 1.14) / 2 + hb.s * .84 : hy + 20 + (hh - 20 - shown.length * hb.s * 1.14) / 2 + hb.s * .84;
  c.fillStyle = CREAM; c.font = show(hb.s);
  shown.forEach((l, k) => c.fillText(l, hx + 32, startY + k * hb.s * 1.14));
  if (hk.sub) { c.fillStyle = "#ffe3ab"; fit(hk.sub, (z) => body(z, 600), 23, hw - 64); c.fillText(hk.sub, hx + 32, hy + hh - 19); }
  foot();
  cv.fileName = `agent-wrapped-${YEAR}-${String(Ar.id || "card").replace(/[^a-z0-9-]+/gi, "")}.png`;
  return cv;
}
async function sharePack(opts = {}) { return [await shareCanvas(opts)]; }
const png = async (cv) => { const b = await new Promise((r) => cv.toBlob(r, "image/png")); if (!b) throw new Error("no image"); return b; };
/* Pre-render the flagship card while Slide 12 is being read so Share to X feels instant. */
let pack = null, warmT = 0;
function cardKey(opts = {}) { return `${hideRepos}|${opts.art || shareArt}|${opts.hook || shareHook}`; }
function cardFile(opts = {}) {
  const key = cardKey(opts);
  if (pack && pack.key === key) return pack.file;
  const mine = pack = { key, file: shareCanvas(opts).then(async (cv) => new File([await png(cv)], cv.fileName, { type: "image/png" })) };
  mine.file.catch(() => { if (pack === mine) pack = null; }); return mine.file;
}
function packFiles(opts = {}) { return cardFile(opts).then((f) => [f]); }
function warmPack() { clearTimeout(warmT); warmT = setTimeout(() => { if (cur === AT.finale) cardFile().catch(() => {}); }, 350); }
/* ───────────── any slide as a 1080 × 1920 PNG: pictures drawn natively, copy and charts through one inline SVG ───────────── */
const svgImage = async (node, w, h, pw, ph) => {
  /* a chat viewer may put its own <style> first, so ask for the deck's by name */
  const css = ($("#deck-style") ? $$("#boot-font, #deck-style") : $$("style")).map((s) => s.textContent).join("\n") + `.shot *,.shot *::before,.shot *::after{animation:none!important;transition:none!important}`, el = document.createElement("style"); el.textContent = css;
  const x = new XMLSerializer(), src = `<svg xmlns="http://www.w3.org/2000/svg" width="${pw}" height="${ph}" viewBox="0 0 ${w} ${h}">${x.serializeToString(el)}<foreignObject x="0" y="0" width="${w}" height="${h + 1}">${x.serializeToString(node)}</foreignObject></svg>`;
  const im = new Image(); im.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(src); await im.decode();
  if (/^((?!chrome|chromium|android).)*safari/i.test(navigator.userAgent)) await new Promise((r) => setTimeout(r, 400)); /* Safari paints before the inlined fonts are ready */
  return im;
};
async function slideCanvas(i = cur) {
  const PW = 1080, PH = 1920, W = 440, H = W * PH / PW, k = PW / W;
  const cv = canvas(PW, PH), c = cv.getContext("2d"), host = document.createElement("div"); const e = starOf(i), n = castOf(i).indexOf(e); /* whoever is on stage now, even if the next step comes up while this draws */
  await Promise.all([document.fonts.ready, split(i, n)]); let bg = $$(".bg", slides[i])[n], cut = $$(".cut", slides[i])[n];
  if (!drawn(bg)) bg = await loadImg(ASSETS.art[e.a]);
  if (!drawn(cut)) { const [art, matte] = await Promise.all([loadImg(ASSETS.art[e.a]), loadMatte(e.a)]); cut = art && matte ? cutout(art, matte, e.a) : null; }
  /* a still copy at the poster's own size, so type is fitted for it and not for this window. One spare pixel of height, or the last row rounds away and the art shows through */
  host.setAttribute("aria-hidden", "true"); host.style.cssText = "position:fixed;left:-3000px;top:0";
  const page = document.createElement("div"); host.append(page); page.className = "shot"; page.style.cssText = `position:relative;width:${W}px;height:${H + 1}px;--W:${W}px;--H:${H}px;--rad:0px;--mx:0;--my:0;--drag:0px`;
  const sec = document.createElement("div"); sec.className = "slide"; sec.dataset.pos = "0"; sec.style.cssText = "background:none;box-shadow:none"; page.append(sec);
  const world = $(".world", slides[i]).cloneNode(true); sec.append(world); $$(".fx-back,.hint,.bg,.cut,.glint,.tabs,.sips,.hint9,.spans", world).forEach((n) => n.remove());
  $$("[data-r]", world).forEach((n) => { n.textContent = hideRepos ? aliasOf(repoNames[+n.dataset.r]) : n.dataset.o; }); $$("[data-l]", world).forEach((n) => n.classList.toggle("on", n.dataset.l === "0"));
  document.body.append(host);
  try {
    fitAll(host);
    world.style.background = "none"; const art = $(".art", world), ui = $(".ui", world), scrim = $(".scrim", world); art.style.background = "none"; ["--mx", "--my", "--gl"].forEach((v) => art.style.removeProperty(v)); /* no half-finished parallax */
    const only = async (n) => { [art, scrim, ui].forEach((x) => { x.style.display = x === n ? "" : "none"; }); c.drawImage(await svgImage(page, W, H, PW, PH), 0, 0, PW, PH); };
    c.fillStyle = e.base; c.fillRect(0, 0, PW, PH); if (e.top) { const g = c.createLinearGradient(0, 0, 0, PH); g.addColorStop(.2, e.top); g.addColorStop(.3, e.base); c.fillStyle = g; c.fillRect(0, 0, PW, PH * .3); }
    const h = tallOf(e, H) * k, w = h * .8, z = 1.025, x = PW / 2 - w * fxOf(e, W, H) - w * (z - 1) / 2, y = H * e.t * k - h * (z - 1) / 2;
    if (bg) { const b = canvas(AW, AH), q = b.getContext("2d"); q.drawImage(bg, 0, 0, AW, AH); if (e.soft) { q.globalCompositeOperation = "destination-in"; const g = q.createLinearGradient(0, 0, 0, AH); g.addColorStop(0, "rgba(0,0,0,0)"); g.addColorStop(.09, "#000"); q.fillStyle = g; q.fillRect(0, 0, AW, AH); } c.drawImage(b, x, y, w * z, h * z); }
    await only(art); if (cut) c.drawImage(cut, x, y, w * z, h * z); await only(scrim); await only(ui); return cv;
  } finally { host.remove(); }
}
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
function download(blob, name) { const a = document.createElement("a"); a.download = name; a.href = URL.createObjectURL(blob); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 20000); }
const BLOCKED = "The browser blocked the image. Try again, or screenshot this slide.";
async function save() {
  const b = $("#btnSave"); if (b.disabled) return; b.disabled = true; const i = cur, whole = i === N - 1;
  try {
    download(await png(whole ? await shareCanvas() : await slideCanvas(i)), whole ? `agent-wrapped-${YEAR}.png` : `agent-wrapped-${YEAR}-${String(i + 1).padStart(2, "0")}-${TITLES[i].toLowerCase().replace(/[^a-z]+/g, "-")}.png`);
    toast((whole ? "Share card saved" : `Slide ${i + 1} saved. The summary card is on slide ${N}`) + (hideRepos ? ", repo names hidden" : "")); burst(SW / 2, SH * .24, 40, FINALE);
  } catch (e) { toast(BLOCKED); }
  b.disabled = false;
}
async function dropPack() { const f = await cardFile(); download(f, f.name); }
let packing = false, shareOpen = false, shareBlob = null, sharePreviewUrl = "", shareDownloaded = false, shareGen = 0;
const canCopyImage = () => window.isSecureContext && location.protocol !== "file:" && !!(navigator.clipboard && navigator.clipboard.write && typeof ClipboardItem === "function");
const canNativeShareFiles = (file) => matchMedia("(pointer: coarse)").matches && !!navigator.canShare && !!file && (() => { try { return navigator.canShare({ files: [file] }); } catch (_) { return false; } })();
const pasteKey = () => (/Mac|iP/.test(navigator.platform) ? "\u2318V" : "Ctrl+V");
const busy = (on) => { packing = on; $$('[data-act="sharex"],[data-act="savecard"],[data-act="savepack"]').forEach((b) => b.setAttribute("aria-busy", on)); };
async function saveCard() {
  if (packing) return; busy(true);
  try { await dropPack(); toast("Share card PNG saved"); Snd.chime(); burst(SW / 2, SH * .24, 40, FINALE); } catch (_) { toast(BLOCKED); }
  busy(false);
}
const savePack = saveCard;
function setShareStatus(text, ok = false) {
  const el = $("#shareStatus"); if (!el) return;
  el.textContent = text; el.classList.toggle("ok", !!ok);
}
async function copyCardToClipboard(file) {
  if (!canCopyImage() || !file) return false;
  try { await navigator.clipboard.write([new ClipboardItem({ "image/png": file })]); return true; } catch (_) { return false; }
}
async function renderShareModal({ autoCopy = false } = {}) {
  const stageEl = $(".sh-stage"), img = $("#sharePreview"), copyBtn = $("#shareCopyBtn"), saveBtn = $("#shareSaveBtn"), openBtn = $("#shareOpenX");
  if (!stageEl || !img) return;
  const myGen = ++shareGen;
  /* Clear any stale blob immediately so Download/Copy can never export a pre-Hide-Repos or prior-scene image while redrawing. */
  shareBlob = null; shareDownloaded = false;
  if (copyBtn) copyBtn.disabled = true;
  if (saveBtn) saveBtn.disabled = true;
  const myElf = archTheme("archetype");
  const archBtn = $("#shareArtArch"); if (archBtn) archBtn.textContent = myElf.name;
  $$("#shareHooks button").forEach((b) => {
    const k = b.dataset.hook;
    b.hidden = (k === "phrase" && !signature) || (k === "toxic" && !Tx.title);
    b.setAttribute("aria-pressed", String(k === shareHook));
  });
  $$("#shareArts button").forEach((b) => {
    const k = b.dataset.art, th = ARCH_THEMES[k];
    b.hidden = k !== "archetype" && (!th || !ASSETS.art[th.elf] || th.elf === myElf.elf);
    b.setAttribute("aria-pressed", String(k === shareArt));
  });
  if (copyBtn) copyBtn.hidden = !canCopyImage();
  stageEl.classList.remove("ready"); setShareStatus("Drawing your share card\u2026");
  try {
    const file = await cardFile();
    if (myGen !== shareGen) return;
    shareBlob = file; shareDownloaded = false;
    if (copyBtn) copyBtn.disabled = false;
    if (saveBtn) saveBtn.disabled = false;
    if (sharePreviewUrl) URL.revokeObjectURL(sharePreviewUrl);
    sharePreviewUrl = URL.createObjectURL(file);
    img.src = sharePreviewUrl; img.classList.add("on"); stageEl.classList.add("ready");
    const nativeMob = canNativeShareFiles(file);
    if (openBtn) {
      const sp = $("span", openBtn);
      if (sp) sp.textContent = nativeMob ? "Share Card + Post" : "Open X Composer";
    }
    if (nativeMob) {
      setShareStatus("Pick your scene & strip, then tap Share Card + Post to send image + text straight to X.", true);
    } else if (autoCopy && await copyCardToClipboard(file)) {
      if (myGen !== shareGen) return;
      setShareStatus(`\u2713 Card copied \u2014 click Open X Composer, then press ${pasteKey()} to attach!`, true);
    } else if (canCopyImage()) {
      setShareStatus(`Click Copy PNG (then ${pasteKey()} in X) or Download PNG to attach.`);
    } else {
      setShareStatus("1. Click Download PNG below  \u2192  2. Click Open X Composer and drop it onto your post.");
    }
  } catch (_) {
    if (myGen !== shareGen) return;
    if (copyBtn) copyBtn.disabled = false;
    if (saveBtn) saveBtn.disabled = false;
    setShareStatus(BLOCKED);
  }
}
function shareModal(open = !shareOpen) {
  const m = $("#shareModal"); if (!m) return false;
  shareOpen = !!open; m.hidden = !shareOpen;
  if (shareOpen) {
    renderShareModal({ autoCopy: !matchMedia("(pointer: coarse)").matches });
    const b = $("#shareOpenX"); if (b) b.focus();
  }
  return shareOpen;
}
/* Both desktop and phones open the 9-scene Share Card Studio first so every user can preview & pick their elf/hangout scene and bottom strip before sharing. */
async function shareToX() {
  if (packing) return;
  shareModal(true);
  return "modal";
}
function openXWeb(text = xPost()) {
  const url = "https://x.com/intent/post?text=" + encodeURIComponent(text);
  window.open(url, "_blank", "noopener,noreferrer");
  Snd.chime(); burst(SW / 2, SH * .24, 40, FINALE);
  if (!canCopyImage() && shareBlob && !shareDownloaded) {
    download(shareBlob, shareBlob.name); shareDownloaded = true;
    setShareStatus("\u2713 PNG downloaded & X opened \u2014 drag the PNG into your post!", true);
  }
  return "web";
}
function openXFromModal() {
  const text = xPost();
  if (canNativeShareFiles(shareBlob)) {
    return navigator.share({ files: [shareBlob], text, title: `My ${YEAR} Agent Wrapped` }).then(
      () => { Snd.chime(); burst(SW / 2, SH * .24, 40, FINALE); setShareStatus("\u2713 Shared card & post!", true); return "shared"; },
      (e) => { if (e && e.name === "AbortError") return "cancelled"; return openXWeb(text); }
    );
  }
  return openXWeb(text);
}

/* ───────────── the post for X. Built from totals only: a repo name never goes in, hidden or not. ───────────── */
/* X counts any link as 23 and most emoji as 2 */
const xLength = (t) => [...t.replace(/(?:https?:\/\/)?[\w-]+(?:\.[\w-]+)*\.com\/\S+/g, "x".repeat(23))].reduce((n, c) => n + (c.codePointAt(0) > 0x10ff && !/[\u2010-\u201f\u2032-\u2037]/.test(c) ? 2 : 1), 0);
function xPost() {
  const t = Number(Hd.tokens_total) || 0, tokens = t >= 1e9 ? (t / 1e9).toFixed(1) + "B" : big(t), hours = hands, count = Number(String(commitStat[0]).replace(/\D/g, ""));
  const title = cut(repoRe ? String(Ar.title || "The Builder").replace(repoRe, "\u2026") : Ar.title || "The Builder", 48);
  const archLine = Ar.rising ? `${title} (${Ar.rising})` : title;
  const line = [t ? `${tokens} tokens` : "", hours ? `${hours.toLocaleString("en-US", { maximumFractionDigits: 1 })} ${hours === 1 ? "hr" : "hrs"}` : "", count ? plural(count, "commit") : "", t || hours || count ? "" : plural(Hd.prompts, "prompt")].filter(Boolean).join(" · ");
  const post = (arch, extra) => `My ${YEAR} Agent Wrapped 🎄✨\n\nArchetype: ${arch}\n⚡ ${line}\n🤖 Robot Uprising Survival: ${score}/100${extra}\n\nRun yours locally (100% private): github.com/itskaitou/agent-wrapped`;
  const rightExtra = right ? ` (told me "you're absolutely right!" ${num(right)}×)` : "";
  const full = post(archLine, rightExtra); if (xLength(full) < 280) return full;
  const mid = post(title, rightExtra); if (xLength(mid) < 280) return mid;
  return post(title, "");
}
const OWN_PROMPT = `Read https://github.com/itskaitou/agent-wrapped (clone it and follow SKILL.md) to generate my ${YEAR} Agent Wrapped.`;
let ownOpen = false;
function ownModal(open = !ownOpen) {
  const m = $("#ownModal"); if (!m) return false;
  ownOpen = !!open; m.hidden = !ownOpen;
  if (ownOpen) {
    const p = $("#ownPrompt"), t = $("#ownTitle"), b = $("#ownCopy");
    if (p) p.textContent = OWN_PROMPT;
    if (t) t.textContent = `Get your own ${YEAR} Wrapped`;
    if (b) b.textContent = "Copy prompt";
    if (b) b.focus();
  }
  return ownOpen;
}
async function copyOwnPrompt() {
  let ok = false;
  try { await navigator.clipboard.writeText(OWN_PROMPT); ok = true; } catch (_) {}
  if (!ok) {
    try {
      const ta = document.createElement("textarea"); ta.value = OWN_PROMPT; ta.style.cssText = "position:fixed;opacity:0";
      document.body.appendChild(ta); ta.select(); ok = document.execCommand("copy"); ta.remove();
    } catch (_) {}
  }
  const b = $("#ownCopy");
  if (ok) {
    if (b) b.textContent = "Copied! Paste into your agent ✨";
    toast("Copied! Paste into your agent ✨");
    Snd.chime();
  } else {
    toast("Select the prompt above to copy");
  }
}
if ($("#ownClose")) $("#ownClose").onclick = () => ownModal(false);
if ($("#ownCopy")) $("#ownCopy").onclick = () => copyOwnPrompt();
if ($("#ownModal")) $("#ownModal").onclick = (e) => { if (e.target === $("#ownModal")) ownModal(false); };
if ($("#embedMake") && SHARED) $("#embedMake").onclick = (e) => { e.preventDefault(); ownModal(true); };
if ($("#shareClose")) $("#shareClose").onclick = () => shareModal(false);
if ($("#shareModal")) $("#shareModal").onclick = (e) => { if (e.target === $("#shareModal")) shareModal(false); };
if ($("#shareOpenX")) $("#shareOpenX").onclick = () => openXFromModal();
if ($("#shareCopyBtn")) $("#shareCopyBtn").onclick = async () => {
  const file = shareBlob || await cardFile().catch(() => null);
  if (await copyCardToClipboard(file)) { setShareStatus(`\u2713 Card copied \u2014 press ${pasteKey()} in X to attach!`, true); Snd.chime(); }
  else setShareStatus("Clipboard copy blocked \u2014 click Download PNG instead.");
};
if ($("#shareSaveBtn")) $("#shareSaveBtn").onclick = async () => {
  try {
    const file = shareBlob || await cardFile();
    download(file, file.name); shareDownloaded = true; Snd.chime();
    setShareStatus("\u2713 PNG downloaded \u2014 click Open X Composer and drop it onto your post!", true);
  } catch (_) { setShareStatus(BLOCKED); }
};
if ($("#shareHooks")) $("#shareHooks").onclick = (e) => {
  const b = e.target.closest("button[data-hook]"); if (!b || b.dataset.hook === shareHook) return;
  shareHook = b.dataset.hook; renderShareModal({ autoCopy: true });
};
if ($("#shareArts")) $("#shareArts").onclick = (e) => {
  const b = e.target.closest("button[data-art]"); if (!b || b.dataset.art === shareArt) return;
  shareArt = b.dataset.art; renderShareModal({ autoCopy: true });
};

/* ───────────── input ───────────── */
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-act],[data-go]"); if (!b) return;
  const act = b.dataset.act; if (act === "unwrap") unwrap(); else if (act === "sharex") shareToX(); else if (act === "getown") ownModal(true); else if (act === "savecard" || act === "savepack") saveCard(); else if (act === "spans") spans(!spansOpen); else if (act === "step") stepTo(cur, +b.dataset.n); else if (act === "turn") advance(+b.dataset.n);
  else if (act === "pick") { pick(+b.dataset.tea); if (playing) elapsed = SHOWS[cur].at * beat(cur); Snd.sip(); $("#live").textContent = $(".tp.on .tw.sel", slides[AT.tea]).textContent; } else if (act === "replay") replay(); else if (act === "unseal") unseal(); else if (act === "elf") { const p = spot(b); tapElf(p.x, p.y - 30); }
  else if (b.dataset.go) go(+b.dataset.go);
});
$("#prevBtn").onclick = () => advance(-1); $("#nextBtn").onclick = () => advance(1);
document.addEventListener("pointerdown", (e) => {
  shut = eaten = false; if (spansOpen && !e.target.closest(".cov8")) { spans(false); shut = true; }
  if (menuOpen && !e.target.closest("#jukebox")) { jukeMenu(false); shut = eaten = !!e.target.closest("#deck"); }
}, true);
/* a tap on the deck that closed the track list does only that, even when it lands on a button */
document.addEventListener("click", (e) => { if (eaten && e.detail) { e.stopPropagation(); e.preventDefault(); } eaten = false; }, true);
const togglePlay = () => {
  if (playing) {
    setPlay(false); deckPausedByButton = true;
    if (sound) { soundPausedByDeck = true; setSound(false); }
  } else {
    const resumeMusic = soundPausedByDeck;
    deckPausedByButton = false; soundPausedByDeck = false;
    if (cur === N - 1 && elapsed >= SECS[cur]) go(0);
    setPlay(true);
    if (resumeMusic && !sound) setSound(true);
  }
};
const toggleSound = () => { soundChosen = true; soundPausedByDeck = false; disarmAutoStart(); setSound(!sound); if (sound) Snd.turn(); };
const skip = (d) => { soundChosen = true; soundPausedByDeck = false; tune(song + d); $("#live").textContent = "Now playing: " + PLAYLIST[song].title; };
$("#jukePick").onclick = (e) => { if (jukeMenu() && !e.detail) $("#jukeMenu").querySelector("[aria-current=true]:is(button), input").focus(); }; /* opened from the keyboard: step inside */
$("#jukeList").onclick = (e) => { const b = e.target.closest("[data-song]"); if (b && !(sound && +b.dataset.song === song)) skip(b.dataset.song - song); };
$("#jukeVol").oninput = (e) => setLevel(e.target.value / 100);
document.addEventListener("focusin", (e) => { if (menuOpen && !e.target.closest("#jukebox")) jukeMenu(false); });
const replay = () => { deckPausedByButton = false; setPlay(false); reseal(); go(0); };
$("#btnPlay").onclick = togglePlay; $("#jukePlay").onclick = toggleSound; $("#btnPrivacy").onclick = () => setPrivacy(!hideRepos); $("#btnSave").onclick = () => save();
window.addEventListener("keydown", (e) => {
  if (bootLocked || e.metaKey || e.ctrlKey || e.altKey) return; const k = e.key.toLowerCase(), onBtn = e.target.closest && e.target.closest("button");
  if (k === "escape") { if (shareOpen) shareModal(false); else if (ownOpen) ownModal(false); else if (menuOpen) { const inside = $("#jukeMenu").contains(document.activeElement); jukeMenu(false); if (inside) $("#jukePick").focus(); } else spans(false); return; }
  if (shareOpen || ownOpen) return;
  if (e.target.id === "jukeVol" && /^(arrow|page|home|end| |enter)/.test(k)) return; /* the slider keeps its own keys */
  if (menuOpen && (k === "arrowdown" || k === "arrowup")) { const all = $$("#jukeMenu button, #jukeVol"), i = all.indexOf(document.activeElement); e.preventDefault(); all[(i + (k === "arrowdown" ? 1 : i < 0 ? 0 : -1) + all.length) % all.length].focus(); return; }
  if (k === "arrowright" || k === "arrowleft") { e.preventDefault(); advance(k === "arrowright" ? 1 : -1); }
  else if ((k === " " || k === "enter") && !onBtn) { e.preventDefault(); if (cur === 0 && e.repeat) return; /* still the press that opened the splash */ cur === 0 ? unwrap() : cur === AT.mischief && !opened ? unseal() : advance(1); }
  else if (k === "home") go(0); else if (k === "end") go(N - 1);
  else if (e.repeat) return;
  else if (k === "p") togglePlay(); else if (k === "m") toggleSound(); else if (k === "h") setPrivacy(!hideRepos); else if (k === "s") save(); else if (k === "r") replay();
});
/* tap a side to move, hold to pause, swipe or drag to turn the page */
/* shut: this tap only closed the diary, so it doesn't also turn the page */
let shut = false, eaten = false, dragging = false, px = null, holdT = 0, downOn = null;
deck.addEventListener("pointerdown", (e) => { if (e.button || e.target.closest("button,a,[data-tea],[data-hold]")) return; px = e.clientX; downOn = e.target; holdT = setTimeout(() => { held = true; }, 220); });
window.addEventListener("pointermove", (e) => {
  if (px !== null && e.buttons) { const d = e.clientX - px; if (Math.abs(d) > 8) { dragging = true; stage.classList.add("dragging"); const edge = (cur === 0 && d > 0) || (cur === N - 1 && d < 0) || canStep(d < 0 ? 1 : -1); root.style.setProperty("--drag", (d / scale) * (edge ? .25 : 1) + "px"); } }
  if (e.pointerType === "mouse" && !REDUCED.matches) { const r = stage.getBoundingClientRect(), nx = (e.clientX - r.left) / r.width - .5, ny = (e.clientY - r.top) / r.height - .5; const inside = Math.abs(nx) < .5 && Math.abs(ny) < .5; gx = inside ? nx * 2 : 0; gy = inside ? ny * 2 : 0; aiming = inside; aimed = performance.now(); deck.style.cursor = inside && onElf(e.clientX, e.clientY, e.target) ? "pointer" : ""; }
});
function release(e, cancel) {
  clearTimeout(holdT); if (px === null) return; const d = e.clientX - px, wasHeld = held, wasDrag = dragging; px = null; held = dragging = false; stage.classList.remove("dragging"); root.style.setProperty("--drag", "0px"); if (cancel) return;
  if (wasDrag) { if (Math.abs(d) > 46) advance(d < 0 ? 1 : -1); return; } if (wasHeld || shut) return;
  const r = stage.getBoundingClientRect(); if (onElf(e.clientX, e.clientY, downOn)) { askMotion(); return tapElf((e.clientX - r.left) / scale, (e.clientY - r.top) / scale); }
  const rel = (e.clientX - r.left) / r.width; if (rel < .3) advance(-1); else if (rel > .7) cur === 0 && rel < 1 ? unwrap() : advance(1);
}
window.addEventListener("pointerup", (e) => release(e)); window.addEventListener("pointercancel", (e) => release(e, true));
document.addEventListener("pointerleave", () => { gx = gy = 0; aiming = false; });
/* phones: a gentle tilt steers the depth, measured from however the phone is being held */
let rest = null;
const slack = (from, to, by) => (Math.abs(to - from) <= by ? from : to - Math.sign(to - from) * by); /* a hand is never quite still: ignore the tremor, follow the turn */
window.addEventListener("deviceorientation", (e) => {
  if (e.gamma == null || e.beta == null || REDUCED.matches || !flat()) return; if (!rest) rest = { b: e.beta, g: e.gamma };
  rest.b += (e.beta - rest.b) * .012; rest.g += (e.gamma - rest.g) * .012; gx = slack(gx, clamp((e.gamma - rest.g) / 20, -1, 1), .05); gy = slack(gy, clamp((e.beta - rest.b) / 20, -1, 1), .05); aiming = true;
});
/* iPhones only share motion after a tap, so ask on the first elf tap */
let asked = false; function askMotion() { const D = window.DeviceOrientationEvent; if (asked || !D || !D.requestPermission || REDUCED.matches) return; asked = true; D.requestPermission().catch(() => {}); }
document.addEventListener("visibilitychange", () => { if (document.hidden) finishCounts(); resetFx(); Snd.hush(document.hidden); }); document.addEventListener("dragstart", (e) => e.preventDefault());
window.addEventListener("resize", () => { layout(); resetFx(); });
["pageshow", "focus"].forEach((n) => window.addEventListener(n, resetFx));
/* never preventDefault here: on a 2D canvas that tells the browser not to bring it back */
for (const c of [front, back]) ["contextlost", "contextrestored"].forEach((n) => c.addEventListener(n, resetFx));

/* ───────────── boot: #slide=1..12 opens a paused deck at that spot, &open=1 with the note unsealed ───────────── */
function readHash() { if (/open=1/.test(location.hash)) unseal(true); const s = location.hash.match(/slide=(\d+)/); return s ? clamp(+s[1] - 1, 0, N - 1) : 0; }
window.addEventListener("hashchange", () => go(readHash()));
cur = readHash(); setPlay(false); layout(); go(cur, { force: true, silent: true, still: true });
splitAll();
/* measure the type again once the real fonts are in */
Promise.all(['400 20px Shrikhand', '600 20px "Instrument Sans"'].map((f) => document.fonts.load(f))).then(layout, layout);
requestAnimationFrame(frame);
/* With a splash, its play button starts the music. Without one (a host page of its own), try right away, except inside a post, where nothing plays until it is asked to. */
if (bootLocked) { setBootLock(true); window.__awBoot.claim(); waitForOpener(); } else if (!EMBED) autoStart();
window.agentWrapped = { enter, go: (n) => go(n - 1, { step: SHOWS[n - 1] && SHOWS[n - 1].at }), teaStep: (n) => stepTo(AT.tea, n - 1), mirrorStep: (n) => stepTo(AT.mirror, n - 1), teaPick: (n) => pick(clamp(n - 1, 0, TEA[SHOWS[AT.tea].at].items.length - 1)), setPrivacy, setSound, tune, jukeMenu, unseal, shareCanvas, sharePack, shareModal, shareToX, saveCard, savePack, xPost, slideCanvas: (n) => slideCanvas(n - 1), get state() { return { slide: cur + 1, teaStep: SHOWS[AT.tea].at + 1, mirrorStep: SHOWS[AT.mirror].at + 1, playing, hideRepos, elapsed, sound, audioPlaying: Snd.isPlaying(), sfxQuiet: Snd.sfxQuiet(), sfxCount: Snd.sfxCount(), bootLocked, bootReady, autoArmed, wantAutoPlay, pendingTrackPlay, song, playlist: PLAYLIST.map((s) => s.title), volume: level, menu: menuOpen, shareOpen, shareHook, shareArt, opened, taps }; } };
