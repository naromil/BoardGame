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
  if (!r.ok) throw new Error(data.error || r.statusText);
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
let cleanup = [];
function onLeave(fn) { cleanup.push(fn); }

async function route() {
  cleanup.forEach((f) => f()); cleanup = [];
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
const WIN = {good: "Good wins", wolves: "Wolves win", draw: "Draw", stopped: "Stopped", error: "Error"};

async function pageGames() {
  const [lineups, prov, games] = await Promise.all([api("GET", "/api/lineups"), api("GET", "/api/providers"),
                                                    api("GET", "/api/games")]);
  const names = Object.keys(lineups);
  const lineupSel = select(names.map((n) => [n, `${n} · ${lineups[n].seats?.length || 0} seats`]), names[0]);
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
                : h("span", {class: "pill " + (g.winner || ""), text: WIN[g.winner] || "unfinished"}),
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
        "A lineup with a human seat hides roles and thoughts from you until the game ends.")),
    h("section", {}, head("Games"), list)));
}

// ── one game: the round table, the feed, the scrubber ─────────────
const ROLE = {wolf: "Werewolf", villager: "Villager", seer: "Seer", witch: "Witch", hunter: "Hunter", guard: "Guard"};
const GODS = new Set(["seer", "witch", "hunter", "guard"]);
const roleClass = (r) => r === "wolf" ? "wolf" : GODS.has(r) ? "god" : "villager";

async function pageGame(id, startAt) {
  const G = {events: [], nodes: [], idx: -1, follow: true, running: true, pending: null, playing: null,
             god: true, thoughts: true, seats: [], board: null, turnKey: null};
  const feed = h("div", {class: "feed"});
  const boardWrap = h("div", {class: "board"});
  const range = h("input", {type: "range", min: 0, max: 0, value: 0});
  const pos = h("span", {class: "pos"});
  const playBtn = h("button", {class: "ghost", type: "button", text: "▶"});
  const turn = h("div");
  const godBox = h("input", {type: "checkbox", checked: true});
  const thBox = h("input", {type: "checkbox", checked: true});
  const stopBtn = twoClick("Stop game", "Click again to stop", async () => {
    try { await api("POST", `/api/games/${id}/stop`); toast("Stopping after the current answer"); } catch (e) { fail(e); }
  });
  const delBtn = twoClick("Delete", "Click again to delete", async () => {
    try { await api("DELETE", `/api/games/${id}`); location.hash = "#/"; } catch (e) { fail(e); }
  });
  const title = h("div", {class: "head"}, h("h2", {text: "Game"}), h("div", {class: "rule"}),
                  h("span", {class: "dim", text: id}));
  const root = h("div", {});
  root.append(title, h("div", {class: "gamegrid"},
    h("section", {}, boardWrap,
      h("div", {class: "scrub"}, playBtn, range, pos),
      h("div", {class: "toggles"},
        h("label", {}, godBox, "God view"), h("label", {}, thBox, "Thoughts"),
        h("span", {class: "spacer"}), stopBtn, delBtn)),
    h("section", {}, feed, turn)));
  $main.append(root);

  godBox.addEventListener("change", () => { G.god = godBox.checked; paintAll(); });
  thBox.addEventListener("change", () => { root.classList.toggle("nothoughts", !thBox.checked); });
  range.addEventListener("input", () => { stopPlay(); setIdx(+range.value, true); });
  playBtn.addEventListener("click", () => G.playing ? stopPlay() : startPlay());
  const keys = (e) => {
    if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) return;
    if (e.key === "ArrowRight") { stopPlay(); setIdx(nextShown(G.idx, 1), true); }
    if (e.key === "ArrowLeft") { stopPlay(); setIdx(nextShown(G.idx, -1), true); }
  };
  document.addEventListener("keydown", keys);
  onLeave(() => document.removeEventListener("keydown", keys));

  function nextShown(i, dir) {
    let j = i + dir;
    while (j >= 0 && j < G.events.length && !G.nodes[j]) j += dir;
    return Math.max(0, Math.min(G.events.length - 1, j));
  }
  function startPlay() {
    if (G.idx >= G.events.length - 1) setIdx(0, true);
    playBtn.textContent = "❚❚";
    G.playing = setInterval(() => {
      if (G.idx >= G.events.length - 1) return stopPlay();
      setIdx(nextShown(G.idx, 1), true);
    }, 900);
  }
  function stopPlay() { clearInterval(G.playing); G.playing = null; playBtn.textContent = "▶"; }
  onLeave(stopPlay);

  // state of the table after event i
  function stateAt(i) {
    const st = {names: {}, titles: {}, human: {}, roles: null, dead: new Set(), sheriff: null, phase: "",
                night: false, speaking: null, ballots: null, end: null};
    for (let k = 0; k <= i && k < G.events.length; k++) {
      const e = G.events[k];
      if (e.kind === "start") e.seats.forEach((s) => { st.names[s.seat] = s.name; st.titles[s.seat] = s.title;
                                                         st.human[s.seat] = s.human; });
      if (e.kind === "setup") st.roles = e.roles;
      const tag = e.kind === "phase" ? e.text : ((e.text || "").match(/^\[((?:Night|Day) \d+)\]/) || [])[1];
      if (tag && tag !== st.phase && tag !== "Game over" || e.kind === "phase") {
        if (tag !== st.phase) { st.ballots = null; st.speaking = null; }
        st.phase = tag; st.night = tag.startsWith("Night");
      }
      if (e.dead) e.dead.forEach((d) => st.dead.add(d));
      if ("sheriff" in e) st.sheriff = e.sheriff;
      if (e.kind === "speech") st.speaking = e.seat;
      if (e.ballots) { st.ballots = e.ballots; st.speaking = null; }
      if (e.kind === "end") st.end = e;
    }
    return st;
  }
  const showRoles = () => G.god;

  function buildBoard(seats) {
    const n = seats.length, C = 300, R = 200;
    const pos = {};
    const s = svg("svg", {viewBox: "0 0 600 600"});
    s.append(svg("defs", {},
      svg("marker", {id: "arr", viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto-start-reverse"},
        svg("path", {d: "M0 1 L9 5 L0 9 Z", fill: "#8b7f78"})),
      svg("marker", {id: "arrTop", viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto-start-reverse"},
        svg("path", {d: "M0 1 L9 5 L0 9 Z", fill: "#d9b25f"})),
      svg("mask", {id: "moonMask"}, svg("rect", {width: 600, height: 600, fill: "#fff"}),
        svg("circle", {cx: 309, cy: 226, r: 16, fill: "#000"}))));
    s.append(svg("circle", {cx: C, cy: C, r: R, fill: "none", stroke: "#312a2d", "stroke-width": 1.2}));
    s.append(svg("circle", {cx: C, cy: C, r: R - 70, fill: "none", stroke: "#2b2528", "stroke-width": 1}));
    const center = svg("g", {class: "center"});
    const moon = svg("circle", {class: "moon", cx: C, cy: 236, r: 20, mask: "url(#moonMask)"});
    const sun = svg("circle", {class: "sun", cx: C, cy: 236, r: 14});
    const phase = svg("text", {class: "phase", x: C, y: 300});
    const sub = svg("text", {class: "sub", x: C, y: 326});
    center.append(moon, sun, phase, sub);
    const votes = svg("g", {});
    s.append(votes, center);
    const groups = {};
    seats.forEach((st, i) => {
      const a = -Math.PI / 2 + (i * 2 * Math.PI) / n;
      const x = C + R * Math.cos(a), y = C + R * Math.sin(a);
      pos[st.seat] = [x, y];
      const g = svg("g", {class: "seat"},
        svg("circle", {class: "ring", cx: x, cy: y, r: 42}),
        svg("circle", {class: "disc", cx: x, cy: y, r: 33}),
        svg("text", {class: "num", x, y}, st.seat),
        svg("line", {class: "slash", x1: x - 22, y1: y + 22, x2: x + 22, y2: y - 22}),
        svg("text", {class: "nm", x, y: y + 52}, st.name),
        svg("text", {class: "role", x, y: y + 67}, ""),
        svg("g", {class: "badge"}, svg("rect", {x: x + 18, y: y - 38, width: 18, height: 18}),
            svg("text", {x: x + 27, y: y - 29}, "警")));
      groups[st.seat] = g;
      s.append(g);
    });
    boardWrap.replaceChildren(s);
    return {s, pos, groups, moon, sun, phase, sub, votes, C};
  }

  function paintBoard() {
    if (!G.board) return;
    const st = stateAt(G.idx), B = G.board;
    boardWrap.classList.toggle("night", st.night);
    B.moon.style.display = st.night ? "" : "none";
    B.sun.style.display = st.night || !st.phase || st.end ? "none" : "";
    B.phase.textContent = st.end ? (WIN[st.end.winner] || "Over") : (st.phase || "Dealing");
    B.sub.textContent = st.end ? "" : st.speaking ? `${st.speaking}号 ${st.names[st.speaking]} speaking`
                                    : st.ballots ? "the vote" : "";
    for (const [seat, g] of Object.entries(B.groups)) {
      const r = st.roles && showRoles() ? st.roles[seat] : null;
      g.setAttribute("class", ["seat", r ? roleClass(r) : "", st.dead.has(+seat) ? "dead" : "",
        st.sheriff === +seat ? "sheriff" : "", st.speaking === +seat ? "speaking" : "",
        st.human[seat] ? "human" : ""].join(" "));
      g.querySelector(".role").textContent = r ? ROLE[r] : st.human[seat] ? "you" : "";
    }
    B.votes.replaceChildren();
    if (st.ballots) {
      const tally = {};
      for (const [v, t] of Object.entries(st.ballots)) if (t !== null) tally[t] = (tally[t] || 0) + 1;
      const top = Math.max(0, ...Object.values(tally));
      for (const [v, t] of Object.entries(st.ballots)) {
        if (t === null || !B.pos[v] || !B.pos[t]) continue;
        const [x1, y1] = B.pos[v], [x2, y2] = B.pos[t];
        const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
        const cx = mx + (B.C - mx) * 0.35, cy = my + (B.C - my) * 0.35;
        const sh = (px, py, qx, qy, d) => { const L = Math.hypot(qx - px, qy - py) || 1; return [px + (qx - px) * d / L, py + (qy - py) * d / L]; };
        const [ax, ay] = sh(x1, y1, cx, cy, 38), [bx, by] = sh(x2, y2, cx, cy, 40);
        const isTop = tally[t] === top;
        B.votes.append(svg("path", {class: "vote" + (isTop ? " top" : ""), d: `M${ax} ${ay} Q${cx} ${cy} ${bx} ${by}`,
                                    "marker-end": isTop ? "url(#arrTop)" : "url(#arr)"}));
      }
    }
  }

  function nodeFor(e) {
    const st0 = stateAt(0);
    const strip = (t) => (t || "").replace(/^\[(Day|Night|Setup) \d*\]\s*/, "");
    if (e.kind === "start" || e.kind === "decision") return null;
    if (e.kind === "phase") return h("div", {class: "phase" + (e.text.startsWith("Night") ? " night" : ""), text: e.text});
    if (e.kind === "setup") return h("div", {class: "line secret", text: "Roles dealt: " +
      Object.entries(e.roles).map(([s, r]) => `${s} ${ROLE[r]}`).join(" · ")});
    if (e.kind === "speech") {
      const name = G.seatMap[e.seat]?.name || "";
      const node = h("div", {class: "speech"},
        h("div", {class: "who"}, h("span", {class: "n", text: e.seat + "号"}), name,
          e.label ? h("span", {class: "lb", text: e.label}) : null, h("span", {class: "rl", "data-seat": e.seat})),
        h("div", {class: "tx", text: e.speech}),
        e.claim ? h("div", {class: "claim", text: "claims " + e.claim}) : null,
        e.thought ? h("div", {class: "th", text: "⟨" + e.thought + "⟩"}) : null);
      return node;
    }
    if (e.kind === "end") return h("div", {class: "end", text: `${WIN[e.winner] || e.winner}: ${e.reason}`});
    if (!e.text) return null;
    const cls = ["line", e.kind === "death" ? "death" : "", e.secret ? "secret" : "", e.kind === "wolf" ? "wolf" : ""];
    const node = h("div", {class: cls.join(" ")}, strip(e.text).replace(/ votes: .*$/, e.ballots ? " votes" : ""));
    if (e.ballots) node.append(h("div", {class: "ballots"},
      Object.entries(e.ballots).map(([v, t]) => h("span", {text: `${v}→${t === null ? "弃" : t}`}))));
    return node;
  }

  function paintRolePills() {
    const st = stateAt(G.events.length - 1);
    feed.querySelectorAll(".rl").forEach((el) => {
      const r = st.roles && G.god ? st.roles[el.dataset.seat] : null;
      el.replaceChildren(r ? h("span", {class: "pill " + (r === "wolf" ? "wolves" : ""), text: ROLE[r]}) : "");
    });
    feed.querySelectorAll(".line.secret").forEach((el) => el.classList.toggle("hidden", !G.god));
  }

  function setIdx(i, scroll) {
    G.idx = i;
    G.follow = i >= G.events.length - 1;
    range.max = Math.max(0, G.events.length - 1); range.value = i;
    pos.textContent = `${i + 1} / ${G.events.length}`;
    let cur = null;
    G.nodes.forEach((n, k) => {
      if (!n) return;
      n.classList.toggle("later", k > i);
      n.classList.remove("cur");
      if (k <= i) cur = n;
    });
    if (cur && !G.follow) cur.classList.add("cur");
    if (scroll && cur) cur.scrollIntoView({block: "nearest", behavior: "smooth"});
    paintBoard();
  }

  function paintAll() { paintRolePills(); paintBoard(); }

  function addEvents(evs) {
    for (const e of evs) {
      G.events.push(e);
      if (e.kind === "start") {
        G.seats = e.seats; G.seatMap = Object.fromEntries(e.seats.map((s) => [s.seat, s]));
        G.hasHuman = e.seats.some((s) => s.human);
        G.board = buildBoard(e.seats);
        title.querySelector("h2").textContent = `${e.game || "werewolf"} · ${e.lineup}`;
      }
      const n = nodeFor(e);
      G.nodes.push(n);
      if (n) feed.append(n);
    }
  }

  function paintTurn(p) {
    const key = p ? p.asked + p.task : null;
    if (key === G.turnKey) return;
    G.turnKey = key;
    turn.replaceChildren();
    if (!p) return;
    const [log, status] = p.view.split("\n\n# Current state\n");
    let choice;
    const choiceBtns = p.choices ? h("div", {class: "choices"}, p.choices.map((c) => {
      const label = c === null ? (/vote/i.test(p.task) ? "Abstain" : "No one")
        : typeof c === "number" ? `${c}号 ${G.seatMap[c]?.name || ""}`
        : {run: "Run", stay: "Stay out", save: "Save them", no: "Don't save", speak: "Just speak",
           explode: "Speak, then 自爆", up: "Up from my seat", down: "Down from my seat"}[c] || c;
      const b = h("button", {type: "button", text: label});
      b.addEventListener("click", () => { choice = c; [...b.parentNode.children].forEach((x) => x.classList.toggle("on", x === b)); });
      return b;
    })) : null;
    const speech = p.fields.includes("speech") ? h("textarea", {placeholder: "What you say to the table", rows: 4}) : null;
    const claim = p.fields.includes("claim") ? h("input", {placeholder: "Claim, if this speech claims a role: seer 5:wolf 2:good · witch saved 3 · hunter (blank = none)"}) : null;
    const send = h("button", {class: "primary", type: "button", text: "Send"});
    send.addEventListener("click", async () => {
      if (p.choices && choice === undefined) return toast("Pick one first", true);
      send.disabled = true;
      try { await api("POST", `/api/games/${id}/answer`, {speech: speech?.value || "", choice: choice ?? null,
                                                                claim: claim?.value.trim() || null}); turn.replaceChildren(); }
      catch (e) { fail(e); send.disabled = false; }
    });
    turn.append(h("div", {class: "turn"},
      h("div", {class: "task", text: p.task}),
      h("details", {}, h("summary", {text: "What you know"}), h("pre", {text: (status || "").trim()}),
        h("pre", {text: (log || "").trim()})),
      speech, claim, choiceBtns, h("div", {class: "btns"}, send)));
    turn.scrollIntoView({block: "nearest", behavior: "smooth"});
    speech?.focus({preventScroll: true});
  }

  async function poll() {
    try {
      const r = await api("GET", `/api/games/${id}?since=${G.events.length}`);
      const follow = G.follow;
      addEvents(r.events);
      G.running = r.running;
      stopBtn.classList.toggle("hidden", !r.running);
      delBtn.classList.toggle("hidden", r.running);
      const canGod = !G.hasHuman || !r.running;
      godBox.disabled = !canGod;
      if (!canGod && G.god) { G.god = false; godBox.checked = false; }
      if (r.events.length) {
        if (G.idx < 0 || follow) setIdx(G.events.length - 1, follow && G.idx >= 0);
        else { range.max = G.events.length - 1; pos.textContent = `${G.idx + 1} / ${G.events.length}`; }
        paintRolePills();
      }
      paintTurn(r.pending);
      if (r.error) toast(r.error, true);
      if (!r.running) clearInterval(timer);
    } catch (e) { fail(e); clearInterval(timer); }
  }
  const timer = setInterval(poll, 1000);
  onLeave(() => clearInterval(timer));
  await poll();
  if (startAt !== undefined && G.events.length) setIdx(Math.min(+startAt, G.events.length - 1), true);
  // a finished game opens at its end; with a human seated, roles stay hidden until it ends
  G.god = godBox.checked;
  paintAll();
}

// ── profiles ───────────────────────────────────────────────────────
const AIDS = {1: "no aids", 2: "vote ledger, latest round", 3: "full vote ledger + claim tracker",
              4: "ledger + claim contradictions + world solver, blurred", 5: "ledger + claim contradictions + exact world solver"};
let profileDraft = null;

async function pageProfiles(id) {
  const [M, profiles, prov] = await Promise.all([meta(), api("GET", "/api/profiles"), api("GET", "/api/providers")]);
  const list = h("div", {class: "list"}, profiles.map((p) => h("a", {href: "#/profiles/" + p.id, "aria-current": p.id === id ? "true" : "false"},
    h("span", {class: "t"}, p.name, h("span", {class: "dim", text: "  " + (p.title || "")})),
    h("span", {class: "r", text: p.provider || ""}))));
  const left = h("section", {}, head("Profiles", h("button", {type: "button", text: "New", on: {click: () => {
    profileDraft = null; location.hash = "#/profiles/:new"; }}})), list);
  const right = h("section", {});
  $main.append(h("div", {class: "grid2"}, left, right));
  if (!id) { right.append(h("div", {class: "empty", text: "Pick a profile, or make a new one."})); return; }

  const isNew = id === ":new";
  const p = isNew ? (profileDraft || {name: "", aggression: 3, deception: 3, trust: 3, risk: 3, verbosity: 2})
                  : profiles.find((x) => x.id === id);
  if (!p) { right.append(h("div", {class: "empty", text: "No such profile."})); return; }
  const v = {...p};
  const idIn = h("input", {value: isNew ? "" : id, disabled: !isNew, placeholder: "lowercase id, e.g. iris"});
  const inp = (k, ph) => { const el = h("input", {value: v[k] ?? "", placeholder: ph || ""}); el.addEventListener("input", () => v[k] = el.value); return el; };
  const area = (k, ph, list = false) => {
    const el = h("textarea", {placeholder: ph || "", rows: list ? 3 : 4});
    el.value = list ? (v[k] || []).join("\n") : (v[k] || "");
    el.addEventListener("input", () => v[k] = list ? lines(el.value) : el.value);
    return el;
  };
  delete v.intelligence; delete v.effort;   // seat settings now (lineups)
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
    try { await api("PUT", "/api/profiles/" + pid, v); toast("Saved"); profileDraft = null;
          if (isNew) location.hash = "#/profiles/" + pid; else route(); } catch (e) { fail(e); }
  });
  const dup = h("button", {type: "button", text: "Duplicate", on: {click: () => {
    profileDraft = {...v, name: v.name + " II"}; location.hash = "#/profiles/:new"; route(); }}});
  const del = isNew ? null : twoClick("Delete", "Click again to delete", async () => {
    try { await api("DELETE", "/api/profiles/" + id); location.hash = "#/profiles"; } catch (e) { fail(e); } });

  right.append(head(isNew ? "New profile" : v.name), h("div", {class: "panel"},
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
}

// ── lineups ────────────────────────────────────────────────────────
async function pageLineups(name) {
  const [M, lineups, profiles, prov] = await Promise.all([meta(), api("GET", "/api/lineups"), api("GET", "/api/profiles"),
                                                          api("GET", "/api/providers")]);
  const list = h("div", {class: "list"}, Object.entries(lineups).map(([n, l]) => h("a", {href: "#/lineups/" + n, "aria-current": n === name ? "true" : "false"},
    h("span", {class: "t", text: n}), h("span", {class: "r", text: `${l.seats?.length || 0} seats`}),
    h("span", {class: "s", text: l.description || ""}))));
  const right = h("section", {});
  $main.append(h("div", {class: "grid2"}, h("section", {},
    head("Lineups", h("button", {type: "button", text: "New", on: {click: () => location.hash = "#/lineups/:new"}})), list), right));
  if (!name) { right.append(h("div", {class: "empty", text: "Pick a lineup, or make a new one."})); return; }

  const isNew = name === ":new";
  const src = isNew ? {game: "werewolf", language: "zh", default_provider: Object.keys(prov.providers)[0], options: {sheriff: true},
                       seats: profiles.map((p) => ({profile: p.id}))} : lineups[name];
  if (!src) { right.append(h("div", {class: "empty", text: "No such lineup."})); return; }
  const v = JSON.parse(JSON.stringify(src));
  v.options = v.options || {};
  const provOpts = Object.keys(prov.providers).map((n) => [n, n]);
  const profName = Object.fromEntries(profiles.map((p) => [p.id, p.name]));

  const nameIn = h("input", {value: isNew ? "" : name, disabled: !isNew, placeholder: "lowercase, e.g. friday12"});
  const descIn = h("input", {value: v.description || ""}); descIn.addEventListener("input", () => v.description = descIn.value);
  const gameSel = select(Object.keys(M.games).map((g) => [g, g]), v.game);
  gameSel.addEventListener("change", () => { v.game = gameSel.value; paintComp(); });
  const langSel = select([["zh", "中文"], ["en", "English"]], v.language || "zh");
  langSel.addEventListener("change", () => v.language = langSel.value);
  const defSel = select([["", "none"], ...provOpts], v.default_provider || "");
  defSel.addEventListener("change", () => v.default_provider = defSel.value || null);
  const presetSel = h("select");
  presetSel.addEventListener("change", () => { v.options.preset = presetSel.value || null; paintComp(); });
  const sheriff = h("input", {type: "checkbox", checked: v.options.sheriff !== false});
  sheriff.addEventListener("change", () => v.options.sheriff = sheriff.checked);
  const selfDestruct = h("input", {type: "checkbox", checked: v.options.self_destruct !== false});
  selfDestruct.addEventListener("change", () => v.options.self_destruct = selfDestruct.checked ? null : false);
  const auto = M.difficulty[v.game];
  const autoText = auto ? `auto (now ${auto.intelligence})` : "auto (starts at 3)";
  const intOpts = (none) => [["", none], ["1", "1"], ["2", "2"], ["3", "3"], ["4", "4"], ["5", "5"], ["auto", autoText]];
  const parseInt_ = (x) => x === "" ? null : x === "auto" ? "auto" : +x;
  const intSel = select(intOpts("3"), v.intelligence ?? "");
  const intNote = h("span", {class: "hint"});
  const paintIntNote = () => {
    const lv = v.intelligence === "auto" ? (auto?.intelligence ?? 3) : (v.intelligence || 3);
    intNote.textContent = (v.intelligence === "auto"
      ? (auto ? `follows your results: level ${auto.level}, you won ${auto.human_wins} of ${auto.games}. ` : "follows your results, from 3. ")
      : "") + `At ${lv}: ${AIDS[lv]}.`;
  };
  intSel.addEventListener("change", () => { v.intelligence = parseInt_(intSel.value); paintIntNote(); });
  paintIntNote();
  const maxDays = h("input", {value: v.options.max_days ?? "", placeholder: "20", inputmode: "numeric"});
  maxDays.addEventListener("input", () => v.options.max_days = maxDays.value ? +maxDays.value : null);
  const comp = h("div", {class: "comp"});

  function paintComp() {
    const presets = M.games[v.game]?.presets || {};
    presetSel.replaceChildren(...[["", "fits the seat count"], ...Object.entries(presets).map(([k, r]) => [k, `${k} · ${r.length} players`])]
      .map(([k, t]) => h("option", {value: k, selected: (v.options.preset || "") === k}, t)));
    const roles = presets[v.options.preset] || Object.values(presets).find((r) => r.length === v.seats.length);
    const n = v.seats.length;
    if (!roles || roles.length !== n) { comp.className = "comp bad"; comp.textContent = `${n} seats: no preset fits; add or remove seats.`; return; }
    const count = {}; roles.forEach((r) => count[r] = (count[r] || 0) + 1);
    comp.className = "comp";
    comp.textContent = `${n} seats · ` + Object.entries(count).map(([r, c]) => `${c} ${ROLE[r]}`).join(", ");
  }

  const tbody = h("tbody");
  function paintSeats() {
    tbody.replaceChildren(...v.seats.map((s, i) => {
      const who = select([["__human", "— You (human) —"], ...profiles.map((p) => [p.id, `${p.name} · ${p.title || p.id}`])],
                         s.human ? "__human" : s.profile);
      who.addEventListener("change", () => {
        if (who.value === "__human") { v.seats[i] = {human: true, name: "You"}; }
        else { delete s.human; s.profile = who.value; if (s.name === "You") delete s.name; v.seats[i] = s; }
        paintSeats();
      });
      const nm = h("input", {value: s.name || "", placeholder: s.human ? "You" : profName[s.profile] || ""});
      nm.addEventListener("input", () => s.name = nm.value || null);
      const pv = select([["", s.human ? "—" : "default"], ...provOpts], s.provider || "", {disabled: s.human});
      pv.addEventListener("change", () => s.provider = pv.value || null);
      const it = select(s.human ? intOpts("no aids").slice(0, 6) : intOpts("lineup's"), s.intelligence ?? "");
      it.addEventListener("change", () => s.intelligence = parseInt_(it.value));
      const mv = (d) => () => { const j = i + d; if (j < 0 || j >= v.seats.length) return;
        [v.seats[i], v.seats[j]] = [v.seats[j], v.seats[i]]; paintSeats(); };
      return h("tr", {}, h("td", {class: "n", text: i + 1}), h("td", {}, who), h("td", {}, nm), h("td", {}, pv), h("td", {}, it),
        h("td", {class: "ops"}, h("button", {type: "button", class: "ghost", text: "↑", on: {click: mv(-1)}}),
          h("button", {type: "button", class: "ghost", text: "↓", on: {click: mv(1)}}),
          h("button", {type: "button", class: "ghost", text: "✕", on: {click: () => { v.seats.splice(i, 1); paintSeats(); }}})));
    }));
    paintComp();
  }
  paintSeats();

  const doSave = async () => {
    const n = isNew ? nameIn.value.trim() : name;
    if (!n) throw new Error("Give the lineup a name");
    await api("PUT", "/api/lineups/" + n, v);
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
    try { await api("DELETE", "/api/lineups/" + name); location.hash = "#/lineups"; } catch (e) { fail(e); } });

  right.append(head(isNew ? "New lineup" : name), h("div", {class: "panel"},
    h("div", {class: "row"}, field("Name (file name)", nameIn), field("Game", gameSel)),
    field("Description", descIn),
    h("div", {class: "row"}, field("Speech", langSel), field("Default provider", defSel, "for seats and profiles that set none")),
    h("div", {class: "row"}, field("Preset", presetSel), field("Max days", maxDays),
      h("label", {class: "f"}, "Sheriff election", h("span", {}, sheriff)),
      h("label", {class: "f"}, "自爆 allowed", h("span", {}, selfDestruct))),
    field("Intelligence", intSel, null), intNote,
    comp,
    h("h2", {style: "margin-top:8px", text: "Seats"}),
    h("table", {class: "seats-table"}, h("thead", {}, h("tr", {}, ["#", "Player", "Name", "Provider", "Intelligence", ""].map((t) => h("th", {text: t})))), tbody),
    h("div", {class: "btns", style: "margin:10px 0 16px"}, h("button", {type: "button", class: "ghost", text: "+ Seat", on: {click: () => {
      v.seats.push({profile: profiles[0]?.id}); paintSeats(); }}})),
    h("div", {class: "btns"}, save, play, del)));
}

// ── providers ──────────────────────────────────────────────────────
const kv = (d) => Object.entries(d || {}).map(([k, x]) => `${k}=${x}`).join(", ");
const parseKv = (s) => Object.fromEntries((s || "").split(",").map((x) => x.split("=").map((y) => y.trim())).filter((x) => x[0] && x[1]));

async function pageProviders() {
  const M = await meta();
  let {providers, keys} = await api("GET", "/api/providers");
  const cards = h("div");
  const state = Object.entries(providers).map(([name, spec]) => ({name, spec: {...spec}}));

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

    function thinkingRow() {
      const cur = s.thinking || M.efforts;
      const cells = [1, 2, 3, 4, 5].map((i) => {
        const sel = select(M.thinking.map((t) => [t, t]), cur[i - 1]);
        sel.addEventListener("change", () => {
          const t = (s.thinking || [...M.efforts]).slice(); t[i - 1] = sel.value;
          s.thinking = t.every((x, k) => x === M.efforts[k]) ? null : t;
        });
        return h("label", {class: "f"}, `int ${i}`, sel);
      });
      return h("div", {}, h("div", {class: "row thinking"}, ...cells),
        h("div", {class: "aidnote", text: "Thinking level for each intelligence on this model. \"none\" sends nothing."}));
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
                  "switch model by thinking level; nearest lower entry wins")),
          thinkingRow(),
          field("Extra headers", kvIn("headers", "X-Title=BoardGame")),
          keyRow());
      } else if (s.type === "claude-cli") {
        body.append(h("div", {class: "row"}, field("Model", inp("model", "sonnet")), field("Binary", inp("binary", "claude")),
          field("Timeout (s)", inp("timeout", "300", true))),
          thinkingRow(),
          h("div", {class: "aidnote", text: "Uses your Claude login. The thinking level is passed as --effort."}));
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
    try { await api("PUT", "/api/providers", out); toast("Saved"); META = null; } catch (e) { fail(e); }
  });
  const add = h("button", {type: "button", text: "+ Provider", on: {click: () => {
    state.push({name: "new-provider", spec: {type: "openai", base_url: "", model: "", api_key_env: ""}}); paintCards(); }}});
  $main.append(head("Providers", add, save), cards,
    h("p", {class: "aidnote", text: "Keys are written to .env in the repo (git-ignored), not to providers.toml."}));
}

route();
