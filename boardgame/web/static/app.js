/* The Table: client. No build step, no libraries. */
"use strict";

// ── little helpers ─────────────────────────────────────────────────
function h(tag, attrs, ...kids) {
  const el = tag.includes(":") ? document.createElementNS("http://www.w3.org/2000/svg", tag.split(":")[1])
                               : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "on") for (const [ev, fn] of Object.entries(v)) el.addEventListener(ev, fn);
    else if (k === "class") el.setAttribute("class", v);
    else if (k === "value" && "value" in el) el.value = v;
    else if (k === "checked") el.checked = !!v;
    else if (k === "text") el.textContent = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(9)) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}
const svg = (tag, attrs, ...kids) => h("svg:" + tag, attrs, ...kids);
const $main = document.getElementById("main");

async function api(method, path, body) {
  const r = await fetch(path, {method, headers: body ? {"Content-Type": "application/json"} : {},
                               body: body ? JSON.stringify(body) : undefined});
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(data.error || r.statusText), {status: r.status});
  return data;
}

let toastTimer;
function toast(msg, err = false) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.className = "toast show" + (err ? " err" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.className = "toast" + (err ? " err" : "")), err ? 5000 : 2200);
}
const fail = (e) => toast(e.message || String(e), true);

/** What someone is in the middle of writing, kept in this browser until it is sent, saved or discarded. */
const keep = {
  get(k) { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } },
  set(k, v) { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, JSON.stringify(v)); },
};

/** A button that asks for a second click instead of a native confirm dialog. */
function twoClick(label, armedLabel, fn, cls = "danger") {
  let armed = false, timer;
  const b = h("button", {class: cls, type: "button", text: label});
  b.addEventListener("click", () => {
    if (!armed) {
      armed = true; b.textContent = armedLabel;
      timer = setTimeout(() => { armed = false; b.textContent = label; }, 3000);
      return;
    }
    clearTimeout(timer); fn();
  });
  return b;
}

function head(title, ...extra) {
  return h("div", {class: "head"}, h("h2", {text: title}), h("div", {class: "rule"}), ...extra);
}
/** The working copy behind an editor. The page edits `v` in place and nothing else changes: `watch` notices every edit
    inside its element, keeps it until it is saved or discarded, even over a reload, and can take each one back. */
function working(spot, saved) {
  const flat = (v) => JSON.stringify(v, (_, x) => x === null || x === "" || (Array.isArray(x) && !x.length) ? undefined : x);
  const key = "edit:" + spot, kept = keep.get(key);
  let start = flat(saved), now = kept?.now ?? start, past = kept?.past ?? [], last = null, over = false;
  const D = {v: JSON.parse(now)};
  const note = h("span", {class: "pill unsaved", text: "unsaved"});
  const undoBtn = h("button", {type: "button", class: "ghost", text: "Undo", title: "Undo the last change (Ctrl+Z)", on: {click: () => D.undo()}});
  const dropBtn = h("button", {type: "button", class: "ghost", text: "Discard", title: "Back to what is saved",
                               on: {click: () => { past.push(now); show(start); }}});
  D.bar = h("span", {class: "edits"}, note, undoBtn, dropBtn);
  const store = () => keep.set(key, now === start && !past.length ? null : {now, past: past.slice(-60)});
  const paint = () => {
    const dirty = now !== start;
    note.classList.toggle("hidden", !dirty); dropBtn.classList.toggle("hidden", !dirty); undoBtn.classList.toggle("hidden", !past.length);
  };
  /** Draws the page again from `text`, where it was scrolled to. */
  async function show(text) { over = true; now = text; store(); const y = scrollY; await route(); scrollTo(0, y); }
  D.undo = () => past.length && show(past.pop());
  D.saved = () => { start = now = flat(D.v); past = []; last = null; store(); paint(); };
  D.forget = () => keep.set(key, null);
  D.watch = (el, save) => {
    const look = (e) => {   // runs after the control's own handler, as the event bubbles up
      const text = flat(D.v);
      if (over || text === now) return;   // over: this page is about to be drawn again
      if (e.type !== "input" || e.target !== last) past.push(now);   // typing in one box is one step
      last = e.type === "input" ? e.target : null;
      now = text; store(); paint();
    };
    ["input", "change", "click", "keydown", "pointerup"].forEach((t) => el.addEventListener(t, look));
    const keys = (e) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
      if (e.key === "s") { e.preventDefault(); save.click(); }
      if (e.key === "z" && !e.shiftKey && !document.activeElement.matches("textarea, input:not([type=checkbox])")) { e.preventDefault(); D.undo(); }
    };
    save.title = "Save (Ctrl+S)";
    document.addEventListener("keydown", keys);
    onLeave(() => document.removeEventListener("keydown", keys));
    paint();
  };
  return D;
}
/** Marks what has unsaved changes in the lists. */
const unsaved = (spot) => keep.get("edit:" + spot) ? h("span", {class: "pill unsaved", text: "unsaved"}) : null;

function field(label, input, hint) {
  return h("label", {class: "f"}, label, input, hint ? h("span", {class: "hint", text: hint}) : null);
}
function select(options, value, attrs = {}) {
  return h("select", attrs, options.map(([v, t]) => h("option", {value: v, selected: String(v) === String(value ?? "")}, t)));
}
function seg(value, onChange, max = 5) {
  const wrap = h("div", {class: "seg"});
  const paint = () => [...wrap.children].forEach((b, i) =>
    b.className = i + 1 === value ? "at" : i + 1 < value ? "on" : "");
  for (let i = 1; i <= max; i++) {
    wrap.append(h("button", {type: "button", text: i, on: {click: () => { value = i; paint(); onChange(i); }}}));
  }
  paint();
  return wrap;
}
const lines = (s) => (s || "").split("\n").map((x) => x.trim()).filter(Boolean);
const fmtTime = (t) => new Date(t * 1000).toLocaleString([], {month: "short", day: "numeric", hour: "2-digit", minute: "2-digit"});

let META = null;
async function meta() { return META || (META = await api("GET", "/api/meta")); }

// ── router ─────────────────────────────────────────────────────────
const GUEST = location.pathname.match(/^\/join\/([\w-]+)/)?.[1];
let cleanup = [];
function onLeave(fn) { cleanup.push(fn); }

async function route() {
  cleanup.forEach((f) => f()); cleanup = [];
  if (GUEST) {   // a player who came by a link: their seat, and nothing else of The Table
    document.body.classList.add("guest");
    $main.replaceChildren();
    try { await pageGame(GUEST, undefined, "/api/seat/" + GUEST); }
    catch (e) { $main.replaceChildren(h("div", {class: "empty", text: e.message})); }
    return;
  }
  const parts = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  const page = parts[0] || "games";
  document.querySelectorAll("nav a").forEach((a) =>
    a.setAttribute("aria-current", a.dataset.nav === (page === "game" ? "games" : page) ? "page" : "false"));
  $main.replaceChildren();
  try {
    if (page === "games") await pageGames();
    else if (page === "game") await pageGame(parts[1], parts[2]);
    else if (page === "profiles") await pageProfiles(parts[1]);
    else if (page === "lineups") await pageLineups(parts[1]);
    else if (page === "providers") await pageProviders();
    else $main.append(h("p", {class: "dim", text: "Nothing here."}));
  } catch (e) { fail(e); $main.append(h("p", {class: "dim", text: e.message})); }
}
window.addEventListener("hashchange", route);

// ── games ──────────────────────────────────────────────────────────
const WIN = {good: "Good wins", wolves: "Wolves win", civilian: "Civilians win", undercover: "Undercover wins", blank: "The blank wins", draw: "Draw", stopped: "Stopped", error: "Error"};
const winText = (w) => WIN[w] || (w ? `${w} wins` : "unfinished");   // in some games the winner is a player

async function pageGames() {
  const [lineups, prov, games] = await Promise.all([api("GET", "/api/lineups"), api("GET", "/api/providers"),
                                                    api("GET", "/api/games")]);
  const names = Object.keys(lineups);
  const last = games.find((g) => lineups[g.lineup])?.lineup || names[0];   // most often the next game is another of the last
  const lineupSel = select(names.map((n) => [n, `${n} · ${lineups[n].seats?.length || 0} seats`]), last);
  const desc = h("div", {class: "aidnote"});
  const showDesc = () => desc.textContent = lineups[lineupSel.value]?.description || "";
  lineupSel.addEventListener("change", showDesc); showDesc();
  const provSel = select([["", "as the lineup says"], ...Object.keys(prov.providers).map((p) => [p, p])], "");
  const langSel = select([["", "lineup's"], ["zh", "中文"], ["en", "English"]], "");
  const seed = h("input", {placeholder: "random", inputmode: "numeric"});
  const start = h("button", {class: "primary", type: "button", text: "Start the game"});
  start.addEventListener("click", async () => {
    start.disabled = true;
    try {
      const r = await api("POST", "/api/games", {lineup: lineupSel.value, provider: provSel.value,
                                                 lang: langSel.value, seed: seed.value});
      location.hash = "#/game/" + r.id;
    } catch (e) { fail(e); start.disabled = false; }
  });

  const list = h("div", {class: "list"});
  const paint = (games) => {
    list.replaceChildren(...(games.length ? games.map((g) => h("a", {href: "#/game/" + g.id},
      h("span", {class: "t"}, g.lineup || g.id, h("span", {class: "dim", text: "  ·  " + fmtTime(g.started)})),
      g.running ? h("span", {class: "pill live", text: g.phase || "live"})
                : h("span", {class: "pill " + (g.winner || ""), text: winText(g.winner)}),
      h("span", {class: "s", text: g.seats.map((s) => `${s.seat} ${s.name}`).join(" · ")
                 + (g.seed ? `  ·  seed ${g.seed}` : "")}))) : [h("div", {class: "empty", text: "No games yet."})]));
  };
  paint(games);
  const timer = setInterval(async () => { try { paint(await api("GET", "/api/games")); } catch {} }, 4000);
  onLeave(() => clearInterval(timer));

  $main.append(h("div", {class: "grid2"},
    h("section", {}, head("New game"), h("div", {class: "panel"},
      field("Lineup", lineupSel), desc,
      field("Every AI on", provSel, "mock plays at random, for free"),
      h("div", {class: "row"}, field("Speech", langSel), field("Seed", seed)),
      h("div", {class: "btns"}, start)),
      h("p", {class: "aidnote", style: "margin-top:12px"},
        "A lineup with a human seat hides the others' secrets from you until the game ends. With several human seats, the first is yours and the game page has a link for each of the others.")),
    h("section", {}, head("Games"), list)));
}

// ── profiles ───────────────────────────────────────────────────────
async function pageProfiles(id) {
  const [M, profiles, prov] = await Promise.all([meta(), api("GET", "/api/profiles"), api("GET", "/api/providers")]);
  const list = h("div", {class: "list"}, profiles.map((p) => h("a", {href: "#/profiles/" + p.id, "aria-current": p.id === id ? "true" : "false"},
    h("span", {class: "t"}, p.name, h("span", {class: "dim", text: "  " + (p.title || "")})),
    h("span", {class: "r"}, p.id === id ? "" : unsaved("profiles/" + p.id), p.provider || ""))));
  const left = h("section", {}, head("Profiles", h("button", {type: "button", text: "New", on: {click: () => location.hash = "#/profiles/:new"}})), list);
  const right = h("section", {});
  $main.append(h("div", {class: "grid2"}, left, right));
  if (!id) { right.append(h("div", {class: "empty", text: "Pick a profile, or make a new one."})); return; }

  const isNew = id === ":new";
  const p = isNew ? {name: "", aggression: 3, deception: 3, trust: 3, risk: 3, verbosity: 2} : profiles.find((x) => x.id === id);
  if (!p) { right.append(h("div", {class: "empty", text: "No such profile."})); return; }
  const {intelligence: _i, effort: _e, ...mine} = p;   // seat settings now (lineups)
  const D = working("profiles/" + id, mine), v = D.v;
  const idIn = h("input", {value: v.id || "", disabled: !isNew, placeholder: "lowercase id, e.g. iris"});
  idIn.addEventListener("input", () => v.id = idIn.value);
  const inp = (k, ph) => { const el = h("input", {value: v[k] ?? "", placeholder: ph || ""}); el.addEventListener("input", () => v[k] = el.value); return el; };
  const area = (k, ph, list = false) => {
    const el = h("textarea", {placeholder: ph || "", rows: list ? 3 : 4});
    el.value = list ? (v[k] || []).join("\n") : (v[k] || "");
    el.addEventListener("input", () => v[k] = list ? lines(el.value) : el.value);
    return el;
  };
  const provSel = select([["", "lineup decides"], ...Object.keys(prov.providers).map((n) => [n, n])], v.provider || "");
  provSel.addEventListener("change", () => v.provider = provSel.value || null);
  const temp = h("input", {value: v.temperature ?? "", placeholder: "provider default", inputmode: "decimal"});
  temp.addEventListener("input", () => v.temperature = temp.value === "" ? null : +temp.value);

  const scales = Object.entries(M.scales).map(([k, meaning]) => {
    const words = h("span", {class: "words", text: M.scale_words[k][(v[k] || 3) - 1]});
    return h("div", {class: "scale"}, h("span", {class: "nm", text: k}),
      seg(v[k] || 3, (n) => { v[k] = n; words.textContent = M.scale_words[k][n - 1]; }), words);
  });

  const save = h("button", {class: "primary", type: "button", text: "Save"});
  save.addEventListener("click", async () => {
    const pid = isNew ? idIn.value.trim() : id;
    if (!pid) return toast("Give it an id", true);
    try { await api("PUT", "/api/profiles/" + pid, v); toast("Saved"); D.forget();
          if (isNew) location.hash = "#/profiles/" + pid; else route(); } catch (e) { fail(e); }
  });
  const dup = h("button", {type: "button", text: "Duplicate", on: {click: () => {
    const was = keep.get("edit:profiles/:new");   // a new profile already begun is one Undo away
    keep.set("edit:profiles/:new", {now: JSON.stringify({...v, id: "", name: (v.name || "") + " II"}), past: was ? [...was.past, was.now] : []});
    location.hash = "#/profiles/:new"; }}});
  const del = isNew ? null : twoClick("Delete", "Click again to delete", async () => {
    try { await api("DELETE", "/api/profiles/" + id); D.forget(); location.hash = "#/profiles"; } catch (e) { fail(e); } });

  right.append(head(isNew ? "New profile" : p.name, D.bar), h("div", {class: "panel"},
    h("div", {class: "row"}, field("Id (file name)", idIn), field("Name", inp("name")), field("Title", inp("title", "the Analyst"))),
    field("Persona", area("persona", "Who they are, in a few sentences.")),
    field("Speaking style", inp("style")),
    field("Quirks", area("quirks", "One per line", true)),
    field("Flaws", area("flaws", "One per line: habits that make them reason worse, played in character", true),
          "Flaws limit a player in character, when the model is too smart."),
    h("div", {class: "aidnote", text: "Intelligence is set per seat in a lineup, so a character can play at any strength."}),
    h("h2", {style: "margin-top:18px", text: "Personality"}),
    scales,
    h("h2", {style: "margin-top:18px", text: "Model"}),
    h("div", {class: "row"}, field("Provider", provSel), field("Model", inp("model", "provider default")), field("Temperature", temp)),
    h("div", {class: "btns"}, save, isNew ? null : dup, del)));
  D.watch(right, save);
}

// ── lineups ────────────────────────────────────────────────────────
let seatOpen = {of: null, i: 0};   // the seat being edited stays open when an undo draws the page again

async function pageLineups(name) {
  const [M, lineups, profiles, prov] = await Promise.all([meta(), api("GET", "/api/lineups"), api("GET", "/api/profiles"),
                                                          api("GET", "/api/providers")]);
  const list = h("div", {class: "list"}, Object.entries(lineups).map(([n, l]) => h("a", {href: "#/lineups/" + n, "aria-current": n === name ? "true" : "false"},
    h("span", {class: "t", text: n}), h("span", {class: "r"}, n === name ? "" : unsaved("lineups/" + n), `${l.seats?.length || 0} seats`),
    h("span", {class: "s", text: l.description || ""}))));
  const right = h("section", {});
  $main.append(h("div", {class: "grid2"}, h("section", {},
    head("Lineups", h("button", {type: "button", text: "New", on: {click: () => location.hash = "#/lineups/:new"}})), list), right));
  if (!name) { right.append(h("div", {class: "empty", text: "Pick a lineup, or make a new one."})); return; }

  const isNew = name === ":new";
  const src = isNew ? {game: "werewolf", language: "zh", default_provider: Object.keys(prov.providers)[0], options: {sheriff: true},
                       seats: profiles.map((p) => ({profile: p.id}))} : lineups[name];
  if (!src) { right.append(h("div", {class: "empty", text: "No such lineup."})); return; }
  const D = working("lineups/" + name, {...src, options: src.options || {}}), v = D.v;
  const provOpts = Object.keys(prov.providers).map((n) => [n, n]);
  const profName = Object.fromEntries(profiles.map((p) => [p.id, p.name]));

  const nameIn = h("input", {value: isNew ? v.file || "" : name, disabled: !isNew, placeholder: "lowercase, e.g. friday12"});
  nameIn.addEventListener("input", () => v.file = nameIn.value);
  const descIn = h("input", {value: v.description || ""}); descIn.addEventListener("input", () => v.description = descIn.value);
  const gameSel = select(Object.keys(M.games).map((g) => [g, g]), v.game);
  gameSel.addEventListener("change", () => { v.game = gameSel.value; v.options = {}; paintGame(); paintComp(); });
  const langSel = select([["zh", "中文"], ["en", "English"]], v.language || "zh");
  langSel.addEventListener("change", () => v.language = langSel.value);
  const defSel = select([["", "none"], ...provOpts], v.default_provider || "");
  defSel.addEventListener("change", () => v.default_provider = defSel.value || null);
  const presetSel = h("select");
  presetSel.addEventListener("change", () => { v.options.preset = presetSel.value || null; paintComp(); });
  const auto = () => M.difficulty[v.game];
  const autoText = "auto (follows your results)";
  const intOpts = (none) => [["", none], ["1", "1"], ["2", "2"], ["3", "3"], ["4", "4"], ["5", "5"], ["auto", autoText]];
  const parseInt_ = (x) => x === "" ? null : x === "auto" ? "auto" : +x;
  const intSel = select(intOpts("3"), v.intelligence ?? "");
  const intNote = h("span", {class: "hint"});
  const paintIntNote = () => {
    const a = auto(), lv = v.intelligence === "auto" ? (a?.intelligence ?? 3) : (v.intelligence || 3);
    intNote.textContent = (v.intelligence === "auto"
      ? (a ? `Now level ${+a.level.toFixed(2)}; you won ${a.human_wins} of ${a.games}. ` : "Starts at 3. ")
      : "") + `At ${lv}: ${M.games[v.game].aids[lv]}.`;
  };
  intSel.addEventListener("change", () => { v.intelligence = parseInt_(intSel.value); paintIntNote(); placeSeats(); });
  const optRow = h("div", {class: "row"});
  /** The controls of this game's own options (OPTIONS in its package). A value left at its default isn't written. */
  function paintGame() {
    const g = M.games[v.game];
    optRow.replaceChildren(...(Object.keys(g.presets).length ? [field("Preset", presetSel)] : []), ...g.options.map((o) => {
      const now = v.options[o.key] ?? o.default, set = (x) => { v.options[o.key] = x === o.default ? null : x; };
      if (o.type === "bool") {
        const box = h("input", {type: "checkbox", checked: now});
        box.addEventListener("change", () => set(box.checked));
        return h("label", {class: "f"}, o.label, h("span", {}, box));
      }
      const num = h("input", {value: v.options[o.key] ?? "", placeholder: String(o.default), inputmode: "numeric"});
      num.addEventListener("input", () => set(num.value.trim() === "" ? o.default : +num.value));
      return field(o.label, num, o.hint);
    }));
    paintIntNote();
  }
  const comp = h("div", {class: "comp"});

  function paintComp() {
    const presets = M.games[v.game]?.presets || {};
    presetSel.replaceChildren(...[["", "fits the seat count"], ...Object.entries(presets).map(([k, r]) => [k, `${k} · ${r.length} players`])]
      .map(([k, t]) => h("option", {value: k, selected: (v.options.preset || "") === k}, t)));
    if (!Object.keys(presets).length) {   // a game without roles: only the number of seats matters
      const [lo, hi] = M.games[v.game].seats, k = v.seats.length, ok = k >= lo && k <= hi;
      comp.className = "comp" + (ok ? "" : " bad");
      comp.textContent = `${k} seats` + (ok ? "" : `: ${v.game} is for ${lo} to ${hi} players`);
      paintCamps(k);
      campKey[0].replaceChildren(...[VIEWS[v.game]?.emblem?.()].filter(Boolean));
      return;
    }
    const roles = presets[v.options.preset] || Object.values(presets).find((r) => r.length === v.seats.length);
    const n = v.seats.length;
    if (!roles || roles.length !== n) { comp.className = "comp bad"; comp.textContent = `${n} seats: no preset fits; add or remove seats.`; paintCamps(n); return; }
    const count = {}; roles.forEach((r) => count[r] = (count[r] || 0) + 1);
    comp.className = "comp";
    comp.textContent = `${n} seats · ` + Object.entries(count).map(([r, c]) => `${c} ${ROLE[r]}`).join(", ");
    paintCamps(n, roles);
  }
  /** The middle of the table: the signs of the roles this preset deals, one row per camp. */
  function paintCamps(n, roles) {
    campNo.textContent = `${n} seats`;
    const camp = (f) => (roles || []).filter(f).sort();
    [camp((r) => r === "wolf"), camp((r) => GODS.has(r)), camp((r) => r === "villager")].forEach((rs, k) => {
      campKey[k].setAttribute("class", "camp " + ["wolf", "god", "villager"][k]);
      campKey[k].replaceChildren(...rs.map((r, i) => iconPath(ROLE_ICON[r], 24, TB.c + (i - (rs.length - 1) / 2) * 38, TB.c + 4 + k * 38)));
    });
  }

  // ── the seats, as they will sit: drag to move, click to edit ──
  const T = drawTable();
  const wrap = h("div", {class: "board editor"}, T.svg);
  const campNo = svg("text", {class: "campno", x: TB.c, y: TB.c - 34}), campKey = [0, 1, 2].map((k) => svg("g", {class: "camp"}));
  T.under.append(campNo, ...campKey);
  const seatCard = h("div", {class: "seatcard"});
  const tokens = new Map();   // seat object → token
  if (seatOpen.of !== name) seatOpen = {of: name, i: 0};
  let picked = v.seats[Math.min(seatOpen.i, v.seats.length - 1)] || null;
  const seatName = (s) => s.name || (s.human ? "You" : profName[s.profile] || s.profile || "?");
  const seatInt = (s) => s.human ? (s.intelligence ? `human · int ${s.intelligence}` : "human")
    : `int ${s.intelligence ?? v.intelligence ?? 3}`;

  function placeSeats(except) {
    v.seats.forEach((s, i) => {
      let t = tokens.get(s);
      if (!t) { t = seatToken(s); tokens.set(s, t); T.tokens.append(t.g); }
      t.number(i + 1);
      t.label(seatName(s), seatInt(s));
      t.g.setAttribute("class", "seat" + (s.human ? " human" : "") + (s === picked ? " picked" : "") + (s === except ? " held" : ""));
      if (s !== except) t.moveTo(onRay(i, v.seats.length, TB.seat));
    });
    for (const [s, t] of tokens) if (!v.seats.includes(s)) { t.g.remove(); tokens.delete(s); }
  }
  function seatToken(s) {
    const t = drawToken({name: seatName(s), human: s.human});
    t.g.addEventListener("pointerdown", (e) => {
      if (e.button) return;
      e.preventDefault(); t.g.focus({preventScroll: true});
      const from = tablePoint(T.svg, e), home = onRay(v.seats.indexOf(s), v.seats.length, TB.seat);
      let held = false;
      t.g.setPointerCapture(e.pointerId);
      const move = (m) => {
        const [x, y] = tablePoint(T.svg, m);
        if (!held && Math.hypot(x - from[0], y - from[1]) < 6) return;
        if (!held) { held = true; T.tokens.append(t.g); t.g.setPointerCapture(e.pointerId); }
        t.moveTo([home[0] + x - from[0], home[1] + y - from[1]]);
        const n = v.seats.length, turnOf = (Math.atan2(y - TB.c, x - TB.c) + Math.PI / 2) / (2 * Math.PI);
        const to = ((Math.round(turnOf * n) % n) + n) % n, at = v.seats.indexOf(s);
        if (to !== at) { v.seats.splice(at, 1); v.seats.splice(to, 0, s); }
        placeSeats(s);
      };
      const up = () => {
        t.g.removeEventListener("pointermove", move);
        t.g.removeEventListener("pointerup", up); t.g.removeEventListener("pointercancel", up);
        picked = s; paintSeats(); t.g.focus({preventScroll: true});
      };
      t.g.addEventListener("pointermove", move);
      t.g.addEventListener("pointerup", up); t.g.addEventListener("pointercancel", up);
    });
    t.g.addEventListener("keydown", (e) => {
      const d = {ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1}[e.key];
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); picked = s; paintSeats(); }
      if (!d) return;
      e.preventDefault();
      const at = v.seats.indexOf(s), to = (at + d + v.seats.length) % v.seats.length;
      v.seats.splice(at, 1); v.seats.splice(to, 0, s); picked = s; paintSeats();
    });
    return t;
  }

  function paintSeatCard() {
    const s = picked;
    seatOpen.i = Math.max(0, v.seats.indexOf(s));
    if (!s) return seatCard.replaceChildren(h("p", {class: "dim", text: "Add a seat to begin."}));
    const who = select([["__human", "A human"], ...profiles.map((p) => [p.id, `${p.name} · ${p.title || p.id}`])],
                       s.human ? "__human" : s.profile);
    who.addEventListener("change", () => {
      if (who.value === "__human") { for (const k of Object.keys(s)) delete s[k]; s.human = true;
        const taken = new Set(v.seats.map((x) => x.name));
        s.name = ["You", "Guest", ...Array.from({length: 11}, (_, i) => `Guest ${i + 2}`)].find((n) => !taken.has(n)); }
      else { if (s.human) { delete s.human; delete s.intelligence; if (/^(You|Guest( \d+)?)$/.test(s.name)) delete s.name; } s.profile = who.value; }
      paintSeats();
    });
    const nm = h("input", {value: s.name || "", placeholder: s.human ? "You" : profName[s.profile] || ""});
    nm.addEventListener("input", () => { s.name = nm.value || null; placeSeats(); });
    const pv = select([["", s.human ? "—" : "default"], ...provOpts], s.provider || "", {disabled: s.human});
    pv.addEventListener("change", () => s.provider = pv.value || null);
    const it = select(s.human ? intOpts("no aids").slice(0, 6) : intOpts("lineup's"), s.intelligence ?? "");
    it.addEventListener("change", () => { s.intelligence = parseInt_(it.value); placeSeats(); });
    const about = profiles.find((p) => p.id === s.profile);
    seatCard.replaceChildren(
      h("div", {class: "sct"}, h("b", {text: `${v.seats.indexOf(s) + 1}号 ${seatName(s)}`}), h("span", {class: "spacer"}),
        iconButton("close", "Remove this seat", () => {
          const i = v.seats.indexOf(s); v.seats.splice(i, 1); picked = v.seats[Math.min(i, v.seats.length - 1)] || null; paintSeats(); })),
      field("Player", who), field("Name", nm),
      h("div", {class: "row"}, field("Provider", pv), field("Intelligence", it)),
      !s.human && about?.persona ? h("p", {class: "aidnote", text: about.persona}) : "");
  }

  function paintSeats() { placeSeats(); paintSeatCard(); paintComp(); }
  paintGame(); paintSeats();

  const doSave = async () => {
    const n = isNew ? nameIn.value.trim() : name;
    if (!n) throw new Error("Give the lineup a name");
    await api("PUT", "/api/lineups/" + n, v);
    if (isNew) D.forget(); else D.saved();
    return n;
  };
  const save = h("button", {class: "primary", type: "button", text: "Save"});
  save.addEventListener("click", async () => {
    try { const n = await doSave(); toast("Saved"); if (isNew) location.hash = "#/lineups/" + n; } catch (e) { fail(e); }
  });
  const play = h("button", {type: "button", text: "Save and play"});
  play.addEventListener("click", async () => {
    try { const n = await doSave(); const r = await api("POST", "/api/games", {lineup: n}); location.hash = "#/game/" + r.id; }
    catch (e) { fail(e); }
  });
  const del = isNew ? null : twoClick("Delete", "Click again to delete", async () => {
    try { await api("DELETE", "/api/lineups/" + name); D.forget(); location.hash = "#/lineups"; } catch (e) { fail(e); } });

  const addSeat = h("button", {type: "button", on: {click: () => {
        const free = profiles.find((p) => !v.seats.some((s) => s.profile === p.id)) || profiles[0];
        const s = {profile: free?.id}; v.seats.push(s); picked = s; paintSeats(); }}}, icon("plus", 12), " Seat");
  right.append(head(isNew ? "New lineup" : name, D.bar, addSeat), comp,
    h("div", {class: "seating"}, wrap, seatCard),
    h("div", {style: "height:20px"}), h("div", {class: "panel"},
    h("div", {class: "row"}, field("Name (file name)", nameIn), field("Game", gameSel)),
    field("Description", descIn),
    h("div", {class: "row"}, field("Speech", langSel), field("Default provider", defSel, "for seats and profiles that set none")),
    optRow,
    field("Intelligence", intSel, null), intNote,
    h("div", {class: "btns"}, save, play, del)));
  D.watch(right, save);
}

// ── providers ──────────────────────────────────────────────────────
const kv = (d) => Object.entries(d || {}).map(([k, x]) => `${k}=${x}`).join(", ");
const parseKv = (s) => Object.fromEntries((s || "").split(",").map((x) => x.split("=").map((y) => y.trim())).filter((x) => x[0] && x[1]));

async function pageProviders() {
  const M = await meta();
  let {providers, keys} = await api("GET", "/api/providers");
  const cards = h("div");
  const D = working("providers", {list: Object.entries(providers).map(([name, spec]) => ({name, spec}))});
  const state = D.v.list || (D.v.list = []);

  function card(item) {
    const s = item.spec;
    const nm = h("input", {value: item.name}); nm.addEventListener("input", () => item.name = nm.value.trim());
    const type = select([["openai", "OpenAI-compatible"], ["claude-cli", "Claude (headless CLI)"], ["mock", "Mock (random)"]], s.type);
    type.addEventListener("change", () => { s.type = type.value; paint(); });
    const inp = (k, ph, num) => { const el = h("input", {value: s[k] ?? "", placeholder: ph || ""});
      el.addEventListener("input", () => s[k] = el.value === "" ? null : num ? +el.value : el.value); return el; };
    const kvIn = (k, ph) => { const el = h("input", {value: kv(s[k]), placeholder: ph}); el.addEventListener("input", () => s[k] = parseKv(el.value)); return el; };
    const body = h("div");
    const remove = h("button", {type: "button", class: "ghost", text: "Remove", on: {click: () => { state.splice(state.indexOf(item), 1); paintCards(); }}});
    const wrap = h("div", {class: "panel provider"}, h("div", {class: "ph"}, nm, type, h("span", {style: "flex:1"}), remove), body);

    function keyRow() {
      const env = s.api_key_env;
      if (!env) return null;
      const pw = h("input", {type: "password", placeholder: keys[env] ? "a key is set; type to replace" : "paste the key", autocomplete: "off"});
      const st = h("span", {class: "pill " + (keys[env] ? "good" : ""), text: keys[env] ? "key set" : "no key"});
      const setK = async (value) => {
        try { const r = await api("POST", "/api/keys", {env, value}); keys = r.keys; toast(value ? "Key saved to .env" : "Key removed"); paintCards(); }
        catch (e) { fail(e); }
      };
      return field(`${env} (kept in .env, never shown again)`, h("div", {class: "keyrow"}, pw, st,
        h("button", {type: "button", text: "Save key", on: {click: () => pw.value && setK(pw.value)}}),
        keys[env] ? h("button", {type: "button", class: "ghost", text: "Clear", on: {click: () => setK("")}}) : null));
    }

    function paint() {
      body.replaceChildren();
      if (s.type === "openai") {
        const eff = select([["none", "none"], ["openrouter", "OpenRouter (reasoning.effort)"], ["openai", "OpenAI (reasoning_effort)"]], s.effort_style || "none");
        eff.addEventListener("change", () => s.effort_style = eff.value === "none" ? null : eff.value);
        body.append(
          h("div", {class: "row"}, field("Base URL", inp("base_url", "https://…/v1")), field("Model", inp("model"))),
          h("div", {class: "row"}, field("Key variable", inp("api_key_env", "DEEPSEEK_API_KEY")),
            field("Temperature", inp("temperature", "0.8", true)), field("Max tokens", inp("max_tokens", "800", true))),
          h("div", {class: "row"}, field("Thinking effort", eff),
            field("Model by effort", kvIn("model_by_effort", "low=deepseek-chat, xhigh=deepseek-reasoner"),
                  "every AI thinks at medium; other levels only matter for a seat that pins its effort")),
          field("Extra headers", kvIn("headers", "X-Title=BoardGame")),
          keyRow());
      } else if (s.type === "claude-cli") {
        body.append(h("div", {class: "row"}, field("Model", inp("model", "sonnet")), field("Binary", inp("binary", "claude")),
          field("Timeout (s)", inp("timeout", "300", true))),
          h("div", {class: "aidnote", text: "Uses your Claude login. Every AI plays at medium effort unless its seat pins one."}));
      } else {
        body.append(h("div", {class: "aidnote", text: "Answers at random from the allowed choices. Free; for trying a lineup."}));
      }
    }
    paint();
    return wrap;
  }
  function paintCards() { cards.replaceChildren(...state.map(card)); }
  paintCards();

  const save = h("button", {class: "primary", type: "button", text: "Save providers"});
  save.addEventListener("click", async () => {
    const out = {};
    for (const it of state) { if (!it.name) return toast("Every provider needs a name", true); out[it.name] = it.spec; }
    try { await api("PUT", "/api/providers", out); toast("Saved"); META = null; D.saved(); } catch (e) { fail(e); }
  });
  const add = h("button", {type: "button", text: "+ Provider", on: {click: () => {
    state.push({name: "new-provider", spec: {type: "openai", base_url: "", model: "", api_key_env: ""}}); paintCards(); }}});
  const root = h("div", {}, head("Providers", D.bar, add, save), cards,
    h("p", {class: "aidnote", text: "Keys are written to .env in the repo (git-ignored), not to providers.toml."}));
  $main.append(root);
  D.watch(root, save);
}

route();
