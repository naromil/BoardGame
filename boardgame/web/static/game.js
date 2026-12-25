/* One game: the round table with speeches, votes and night actions on it, the phase timeline, the feed. */
"use strict";

const ROLE = {wolf: "Werewolf", villager: "Villager", seer: "Seer", witch: "Witch", hunter: "Hunter", guard: "Guard"};
/** How each game is drawn. A game's own file adds its entry; 狼人杀 is what this file draws by itself. All optional:
    build(B, G) · step(st, e, G) · paint(B, st, G, live) · caption(st, live, G) · node(e, G) · rows(G, seat, votes) ·
    tick(e) → [class, title] · hand(G, st, pending, answer), the player's own place under the table · key(G, key), true if it
    used the key · bubbleAt(at, n), where a short bubble goes · seated, true if things lie before every seat: whoever plays
    from this page sits at the bottom · gone, the word for a player who has left the game ·
    tagAt([x, y]), where a vote count or the dots of someone thinking go, from the middle of their token ·
    paced(e), how many ms to stay on an event when several arrive together ·
    sounds(e, G), what an event sounds like, as `soundsOf` returns it */
const VIEWS = {};
const GODS = new Set(["seer", "witch", "hunter", "guard"]);
const roleClass = (r) => r === "wolf" || r === "undercover" ? "wolf" : GODS.has(r) ? "god" : "villager";
const reduced = matchMedia("(prefers-reduced-motion: reduce)"), narrow = matchMedia("(max-width: 960px)");

/** Games logged before night actions were structured carry them only as text. */
function readOldAction(e) {
  if (!e.secret || e.act || e.whisper || !e.to) return;
  const t = e.text || "", find = (re) => t.match(re);
  let m;
  if ((m = find(/Wolf Seat (\d+) \(.*?\) whispered: ([^]*) \(proposes (?:Seat (\d+)|nobody)/)))
    e.whisper = {seat: +m[1], speech: m[2], target: m[3] ? +m[3] : null};
  else if ((m = find(/The wolves kill Seat (\d+)/))) e.act = {do: "kill", by: e.to, target: +m[1]};
  else if ((m = find(/You checked Seat (\d+) .*: (a werewolf|good)/)))
    e.act = {do: "check", by: e.to, target: +m[1], wolf: m[2] !== "good"};
  else if ((m = find(/You (saved|poisoned|protected) Seat (\d+)/)))
    e.act = {do: {saved: "save", poisoned: "poison", protected: "guard"}[m[1]], by: e.to, target: +m[2]};
}

/** Ballots by target, most votes first; the sheriff's vote weighs 1.5. */
function tallyOf(ballots, sheriff) {
  const by = new Map(), abstain = [];
  for (const [v, t] of Object.entries(ballots)) {
    if (t === null) { abstain.push(+v); continue; }
    if (!by.has(t)) by.set(t, {target: t, voters: [], count: 0});
    const row = by.get(t);
    row.voters.push(+v); row.count += +v === sheriff ? 1.5 : 1;
  }
  const rows = [...by.values()].sort((a, b) => b.count - a.count || a.target - b.target);
  rows.forEach((r) => r.top = r.count === rows[0].count);
  return {rows, abstain};
}

/** The order the votes fall in: the leading pile lands last, on top. */
const inOrder = (rows) => [...rows].reverse().flatMap((row) => row.voters.map((voter) => ({voter, row})));
const VOTE_STEP = 140;   // ms between two votes, slow enough to hear each

/** `base` is where the game is read from: the host's `/api/games/<id>`, or a guest's own seat. */
async function pageGame(id, startAt, base = `/api/games/${id}`) {
  const G = {events: [], nodes: [], phases: [], idx: -1, follow: true, running: true, paused: false, playing: null, asking: [],
             god: true, me: null, filtered: false, view: {}, seats: [], seatMap: {}, board: null, turnKey: null, picked: null,
             targets: null, chosen: undefined, send: null, base};
  const feed = h("div", {class: "feed"});
  const waitLine = h("div", {class: "waitline hidden"});
  const card = h("div", {class: "cardspot"});
  const boardWrap = h("div", {class: "board"});
  const track = h("div", {class: "track", tabindex: 0, role: "slider", "aria-label": "Timeline"});
  const cursor = h("div", {class: "cursor"});
  const pos = h("span", {class: "pos"});
  const playBtn = iconButton("play", "Play (Space)", () => G.playing ? stopPlay() : startPlay(), "");
  const turn = h("div"), hand = h("div", {class: "hand"}), guests = h("div");
  const latest = h("button", {class: "latest hidden", type: "button", on: {click: () => toLatest()}});
  const godBox = h("input", {type: "checkbox", checked: true});
  const thBox = h("input", {type: "checkbox", checked: true});
  const soundBox = h("input", {type: "checkbox", checked: Sounds.on()});
  const act = (path, then) => async () => { try { const r = await api("POST", path); then(r); } catch (e) { fail(e); } };
  const stopBtn = h("button", {type: "button", class: "danger", text: "Stop game", title: "You can continue it later",
                               on: {click: act(`/api/games/${id}/stop`, () =>
    G.asking.some((a) => !G.seatMap[a.seat].human) && toast("Stopping after the current answer"))}});
  const goOnBtn = h("button", {type: "button", class: "primary", text: "Continue", title: "Go on from here (N)",
                               on: {click: act(`/api/games/${id}/continue`, () => { G.running = true; paintButtons(); listen(); poll(); })}});
  const openBtn = twoClick("End and reveal", "Click again to end it", act(`/api/games/${id}/finish`, () => { listen(); poll(); }));
  const againBtn = h("button", {type: "button", text: "Play again", title: "The same lineup, dealt anew (N)", on: {click: async () => {
    const s = G.events[0];
    try { location.hash = "#/game/" + (await api("POST", "/api/games", {lineup: s.lineup, provider: s.provider || "", lang: s.language})).id; }
    catch (e) { fail(e); }
  }}});
  /** What can be done with the game itself: stop it, go on with it, or play it again. */
  function paintButtons() {
    const show = (b, on) => b.classList.toggle("hidden", !on);
    show(stopBtn, G.running); show(delBtn, !G.running);
    show(goOnBtn, !G.running && G.paused); show(openBtn, !G.running && G.paused && G.hasHuman);
    show(againBtn, !G.running && !G.paused);
  }
  const delBtn = twoClick("Delete", "Click again to delete", async () => {
    try { await api("DELETE", `/api/games/${id}`); location.hash = "#/"; } catch (e) { fail(e); }
  });
  const title = h("div", {class: "head"}, h("h2", {text: "Game"}), h("div", {class: "rule"}),
                  h("span", {class: "dim hostonly", text: id}));
  const root = h("div", {});
  root.append(title, h("div", {class: "gamegrid"},
    h("section", {class: "tableside"}, boardWrap, hand,
      h("div", {class: "scrub"}, playBtn, track, pos),
      h("div", {class: "toggles"},
        h("label", {title: "Roles, night actions and thoughts (G)"}, godBox, "God view"), h("label", {title: "Show private thoughts (T)"}, thBox, "Thoughts"),
        h("label", {title: "The sounds of the table (M)"}, soundBox, "Sound"),
        h("span", {class: "spacer"}), h("span", {class: "hostonly btns"}, goOnBtn, againBtn, stopBtn, openBtn, delBtn))),
    h("section", {}, guests, card, feed, waitLine, turn, latest)));
  $main.append(root);

  godBox.addEventListener("change", () => { G.god = godBox.checked; paintAll(); });
  thBox.addEventListener("change", () => { root.classList.toggle("nothoughts", !thBox.checked); });
  soundBox.addEventListener("change", () => Sounds.set(soundBox.checked));
  onLeave(Sounds.hush);
  const press = (box) => { if (!box.disabled) box.click(); };
  const typing = () => document.activeElement.matches("textarea, select, input:not([type=checkbox])");
  const KEYS = {
    ArrowRight: () => { stopPlay(); setIdx(nextShown(G.idx, 1), true); },
    ArrowLeft: () => { stopPlay(); setIdx(nextShown(G.idx, -1), true); },
    Home: () => { stopPlay(); setIdx(nextShown(-1, 1), true); },
    End: () => toLatest(),
    " ": () => playBtn.click(),
    g: () => press(godBox), t: () => press(thBox), m: () => press(soundBox),
    Enter: () => G.send?.click(),
    n: () => GUEST || [goOnBtn, againBtn].find((b) => !b.classList.contains("hidden"))?.click(),
    Escape: () => G.picked && pick(null),
  };
  const keys = (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || typing()) return;
    if ((e.key === " " || e.key === "Enter") && document.activeElement.matches("button, a, summary, input, [role=button]")) return;
    const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    if (G.view.key?.(G, key)) return e.preventDefault();
    const seat = /^\d$/.test(key) ? +key || 10 : null;   // a digit is a click on that seat
    if (!KEYS[key] && !G.seatMap[seat]) return;
    e.preventDefault();
    if (seat) touchSeat(seat); else KEYS[key]();
  };
  document.addEventListener("keydown", keys);
  onLeave(() => document.removeEventListener("keydown", keys));

  function nextShown(i, dir) {
    let j = i + dir;
    while (j >= 0 && j < G.events.length && !G.nodes[j]) j += dir;
    return Math.max(0, Math.min(G.events.length - 1, j));
  }
  function setPlayIcon(name, label) {
    playBtn.replaceChildren(icon(name)); playBtn.title = label; playBtn.setAttribute("aria-label", label);
  }
  function startPlay() {
    if (G.idx >= G.events.length - 1) setIdx(0, true);
    Sounds.hush();
    setPlayIcon("pause", "Pause (Space)");
    G.playing = setInterval(() => {
      if (G.idx >= G.events.length - 1) return stopPlay(false);   // the last sound rings out
      moveOn(nextShown(G.idx, 1), true);
    }, 900);
  }
  function stopPlay(hush = true) {
    clearInterval(G.playing); G.playing = null; setPlayIcon("play", "Play (Space)");
    if (hush) Sounds.hush();
  }
  onLeave(stopPlay);

  // ── the reader's place: whoever scrolled up to read stays there while the game goes on ──
  let away = false, lastY = scrollY;
  const lastShown = () => { for (let k = Math.min(G.idx, G.nodes.length - 1); k >= 0; k--) if (G.nodes[k]) return G.nodes[k]; };
  const inView = (el) => { const r = el.getBoundingClientRect(); return r.height > 0 && r.top < innerHeight - 40 && r.bottom > 0; };
  const atEnd = () => { const n = lastShown(); return !n || n.getBoundingClientRect().bottom < innerHeight + 120; };
  function onScroll() {
    if (scrollY < lastY - 2) away = !atEnd(); else if (away && atEnd()) away = false;
    lastY = scrollY;
    paintLatest();
  }
  window.addEventListener("scroll", onScroll, {passive: true});
  onLeave(() => window.removeEventListener("scroll", onScroll));
  /** The way back to the newest moment, shown only to someone who is elsewhere in a running game. */
  function paintLatest() {
    const asked = !!G.pending, behind = G.running && (!G.follow || (away && !narrow.matches));
    latest.classList.toggle("hidden", !(behind || (asked && !G.view.hand && turn.firstChild && !inView(turn.firstChild))));
    latest.classList.toggle("primary", asked);
    latest.textContent = asked ? "Your turn" : "Latest";
    latest.title = "To the latest moment (End)";
  }
  function toLatest() {
    stopPlay(); away = false;
    setIdx(G.events.length - 1, true);
    if (G.pending) (turn.firstChild || hand).scrollIntoView({block: "nearest", behavior: reduced.matches ? "auto" : "smooth"});
    paintLatest();
  }
  function paintTitle() {
    document.title = (G.pending ? "Your turn · " : G.running && G.phases.length ? G.phases[G.phases.length - 1] + " · " : "") + "The Table";
  }
  onLeave(() => (document.title = "The Table"));

  /** A player's page holds only what they may see, so all of it is shown; the god view is for everyone else. */
  const sees = () => G.god || G.filtered;

  // ── the state of the table after event i ─────────────────────────
  function stateAt(i) {
    const st = {roles: null, known: {}, dead: new Set(), sheriff: null, phase: "", night: false, say: null, act: null,
                marks: [], vote: null, end: null, exploded: null};
    for (let k = 0; k <= i && k < G.events.length; k++) {
      const e = G.events[k];
      if (e.kind === "setup") st.roles = e.roles;
      if (e.kind === "role" && G.filtered) { st.known[e.seat] = e.role; e.mates.forEach((m) => (st.known[m] = "wolf")); }
      if (G.phases[k] !== st.phase) {
        st.phase = G.phases[k]; st.night = st.phase.startsWith("Night");
        st.vote = st.say = null; st.marks = [];
      }
      st.act = null;
      if (e.dead) { e.dead.forEach((d) => st.dead.add(d)); st.say = null; }
      if ("sheriff" in e) st.sheriff = e.sheriff;
      if (e.kind === "speech") { st.say = {k, seat: e.seat, text: e.speech, claim: e.claim}; st.vote = null; }
      if (e.whisper) st.say = {k, seat: e.whisper.seat, text: e.whisper.speech || "……", whisper: true, target: e.whisper.target};
      if (e.act && e.act.target) { st.act = {k, ...e.act}; st.marks.push(st.act); st.say = null; }
      if (e.ballots) { st.vote = {k, ballots: e.ballots, label: voteLabel(e), sheriff: st.sheriff}; st.say = null; }
      if (e.exploded) st.exploded = {k, seat: e.exploded}; else if (e.kind !== "info") st.exploded = null;
      if (e.kind === "end") st.end = e;
      if (e.kind === "stop") st.stopped = e; else if (e.kind === "resume") st.stopped = null;
      G.view.step?.(st, e, G);
    }
    return st;
  }
  const voteLabel = (e) => (e.text || "").replace(/^\[.*?\]\s*/, "").replace(/( votes)?: .*$/, "");
  const who = (s) => `${s}号 ${G.seatMap[s]?.name || ""}`;

  // ── the board ────────────────────────────────────────────────────
  function buildBoard(seats) {
    const T = drawTable(), n = seats.length, at = {}, tokens = {};
    const tail = svg("path", {class: "tail"});
    const badge = svg("g", {class: "badge"}, svg("path", {d: "M0 -14L12 -9V2C12 9 6 13 0 16C-6 13 -12 9 -12 2V-9Z"}),
                      svg("text", {y: 1}, "警"));
    const lines = svg("g", {}), aim = svg("g", {}), marks = svg("g", {}), counts = svg("g", {}), waits = svg("g", {});
    T.under.append(lines, aim, tail);
    T.over.append(marks, counts, waits, badge);
    const moon = svg("path", {class: "moon", d: "M66 38A24 24 0 1 0 82 74A19 19 0 0 1 66 38Z"});
    const sun = svg("g", {class: "sun"}, svg("circle", {cx: 60, cy: 60, r: 13}),
      svg("path", {d: Array.from({length: 8}, (_, k) => { const a = k * Math.PI / 4, c = Math.cos(a), s = Math.sin(a);
        return `M${60 + 19 * c} ${60 + 19 * s}L${60 + 25 * c} ${60 + 25 * s}`; }).join("")}));
    const phase = svg("text", {class: "phase", x: 98, y: 58});
    const sub1 = svg("text", {class: "sub", x: 98, y: 78}), sub2 = svg("text", {class: "sub faint", x: 98, y: 95});
    T.corner.append(moon, sun, phase, sub1, sub2);
    const mine = G.view.seated ? seats.findIndex((s) => s.seat === G.me) : -1;
    seats.forEach((st, k) => {
      const t = drawToken(st), i = mine < 0 ? k : k - mine + n / 2;   // who plays from this page sits at the bottom
      t.number(st.seat);
      t.moveTo(onRay(i, n, TB.seat));
      t.g.addEventListener("click", () => touchSeat(st.seat));
      t.g.addEventListener("keydown", (e) => { 
        if (e.key !== "Enter" && e.key !== " ") return;
        e.preventDefault();
        if (e.key === "Enter" && G.chosen === st.seat) G.send?.click(); else touchSeat(st.seat);
      });
      tokens[st.seat] = t; at[st.seat] = i;
      T.tokens.append(t.g);
    });
    const bubble = h("div", {class: "bubble"});
    boardWrap.replaceChildren(T.svg, bubble);
    const B = {...T, n, at, tokens, tail, badge, lines, aim, marks, counts, waits, moon, sun, phase, sub1, sub2, bubble,
            key: {}};
    G.view.build?.(B, G);
    return B;
  }
  /** A point in front of a seat: d units from the centre, t units sideways. */
  const front = (seat, d, t = 0) => onRay(G.board.at[seat], G.board.n, d, t);
  const tagAt = (seat) => G.view.tagAt?.(front(seat, TB.seat));
  /** Repaints a layer only when what it shows has changed, so its entrance plays once. */
  function once(layer, key, paint) {
    if (G.board.key[layer] === key) return;
    G.board.key[layer] = key; paint();
  }
  const curve = ([x1, y1], [x2, y2]) => {
    const mx = (x1 + x2) / 2, my = (y1 + y2) / 2, pull = .38;
    return `M${x1} ${y1}Q${mx + (TB.c - mx) * pull} ${my + (TB.c - my) * pull} ${x2} ${y2}`;
  };
  const arrowHead = ([x, y], seat, cls) => {
    const a = seatAngle(G.board.at[seat], G.board.n) * 180 / Math.PI;
    return svg("path", {class: cls, d: "M0 0L-11 -6L-8 0L-11 6Z", transform: `translate(${x} ${y}) rotate(${a})`});
  };

  function paintBoard() {
    const B = G.board;
    if (!B) return;
    const st = stateAt(G.idx), god = G.god;
    const live = G.running && G.follow ? G.asking : [];
    boardWrap.classList.toggle("night", st.night);
    boardWrap.classList.toggle("picking", !!G.picked);
    B.moon.style.opacity = st.night ? 1 : 0;
    B.sun.style.opacity = st.night || !st.phase || st.end ? 0 : 1;
    B.phase.textContent = st.end ? winText(st.end.winner) : (st.phase || "Dealing");
    const [c1, c2] = caption(st, live);
    B.sub1.textContent = c1; B.sub2.textContent = c2;

    const winners = st.end && st.roles && god && ["good", "wolves"].includes(st.end.winner) ? st.end.winner : null;
    const roleOf = (seat) => (st.roles && god ? st.roles[seat] : st.known[seat]) || null;
    const aims = G.follow ? G.targets : null;   // the seats your question is about, while the table shows now
    for (const [seat, t] of Object.entries(B.tokens)) {
      const r = roleOf(seat), s = +seat;
      t.tip(`${aims?.has(s) ? "Choose" : G.picked === s ? "Stop following" : "Follow"} ${who(s)}` + (s <= 10 ? ` (${s % 10})` : ""));
      t.g.setAttribute("class", ["seat", r ? roleClass(r) : "", st.dead.has(s) ? "dead" : "",
        st.say?.seat === s ? "speaking" : "", live.some((a) => a.seat === s) ? "thinking" : "",
        G.picked === s ? "picked" : "", aims?.has(s) ? "target" : "", aims && G.chosen === s ? "chosen" : "", (winners && (r === "wolf") === (winners === "wolves")) || st.end?.winners?.includes(s) ? "won" : "",
        G.seatMap[seat].human ? "human" : ""].join(" "));
      t.role_(r);
      t.label(G.seatMap[seat].name, r ? ROLE[r] : G.filtered && s === G.me ? "you" : G.seatMap[seat].human ? "human" : "");
    }

    // the badge is one object that travels
    B.badge.classList.toggle("on", !!st.sheriff);
    if (st.sheriff) { const [x, y] = front(st.sheriff, TB.seat); B.badge.style.transform = `translate(${x + 29}px, ${y - 27}px)`; }

    once("say", st.say ? st.say.k + "" : "", () => paintBubble(st.say));
    once("marks", sees() ? st.marks.map((m) => m.k).join() : "", () => paintMarks(sees() ? st.marks : []));
    once("lines", st.vote ? "v" + st.vote.k : st.act && sees() ? "a" + st.act.k : "", () => {
      B.lines.replaceChildren(); B.counts.replaceChildren();
      if (st.vote) paintVote(st.vote); else if (st.act && sees()) paintActLine(st.act);
    });
    once("aim", aims?.has(G.chosen) ? "" + G.chosen : "", () => {   // your line, before you send it
      if (!aims?.has(G.chosen)) return B.aim.replaceChildren();
      const end = front(G.chosen, 172);
      B.aim.replaceChildren(...(G.chosen === G.me ? [] : [svg("path", {class: "vote top", pathLength: 1, d: curve(front(G.me, 214), end)})]),
                            arrowHead(end, G.chosen, "tip top"));
    });
    once("waits", live.map((a) => a.seat).join() + "|" + (st.say?.seat ?? ""), () => B.waits.replaceChildren(...live.map((a) => {
      const [x, y] = tagAt(a.seat) || front(a.seat, G.view.seated ? 152 : 194, st.say?.seat === a.seat ? 48 : 0);   // clear of their own bubble's tail
      return svg("g", {class: "wait", transform: `translate(${x} ${y})`}, svg("rect", {x: -23, y: -12, width: 46, height: 24}),
        [-11, 0, 11].map((dx, k) => svg("circle", {cx: dx, r: 3.4, style: `animation-delay:${k * .22}s`})));
    })));
    once("boom", st.exploded ? st.exploded.k + "" : "", () => {
      if (!st.exploded) return;
      const [x, y] = front(st.exploded.seat, TB.seat);
      const ring = svg("circle", {class: "boom", cx: x, cy: y, r: TB.r});
      ring.addEventListener("animationend", () => ring.remove());
      B.top.append(ring);
    });
    G.view.paint?.(B, st, G, live);
    paintHand(st);
  }
  /** The place of whoever plays from this page. Answers are taken only once the table shows the latest moment. */
  function paintHand(st) {
    const el = G.view.hand && G.me ? G.view.hand(G, st, G.follow ? G.pending : null, answer) : null;
    if (hand.firstChild !== el) hand.replaceChildren(...(el ? [el] : []));   // moving it would drop what is being typed
    root.classList.toggle("ownhand", !!el);
  }

  function caption(st, live) {
    if (st.end) return [st.end.reason, st.end.more || ""];
    if (st.stopped && !live.length) return [cap(st.stopped.reason), "it can be continued"];
    const own = G.view.caption?.(st, live, G);
    if (own) return own;
    if (live.length === 1) return [who(live[0].seat), `${live[0].doing} · ${secs(live[0])}`];
    if (live.length) return [`${live.length} players`, `${live[0].doing} · ${secs(live[0])}`];
    if (st.act && sees()) {
      const a = st.act, by = a.by.length > 1 ? "The wolves" : who(a.by[0]);
      return [`${by} → ${who(a.target)}`, {kill: "wolf kill", check: a.wolf ? "checked: a werewolf" : "checked: good",
              save: "saved with the antidote", poison: "poisoned", guard: "protected", shoot: "hunter's shot"}[a.do]];
    }
    if (st.say) return [who(st.say.seat), st.say.whisper ? "whispers to the wolves" : "speaking"];
    if (st.vote) return [st.vote.label.replace(/^Day \d+ /, ""), ""];
    return ["", ""];
  }
  const cap = (t) => t[0].toUpperCase() + t.slice(1);
  /** A night action as one sentence naming who did it to whom. */
  function actText(a) {
    const by = a.by.length > 1 ? "The wolves" : who(a.by[0]), to = who(a.target);
    return {kill: `${by} attack${a.by.length > 1 ? "" : "s"} ${to}`, check: `${by} checks ${to}: ${a.wolf ? "a werewolf" : "good"}`,
            save: `${by} saves ${to} with the antidote`, poison: `${by} poisons ${to}`, guard: `${by} protects ${to}`}[a.do];
  }
  const secs = (a) => Math.max(0, Math.round(Date.now() / 1000 - a.since)) + "s";

  function paintBubble(say) {
    const B = G.board, b = B.bubble;
    B.tail.setAttribute("d", "");
    b.className = "bubble";
    if (!say) return;
    const [x, y] = front(say.seat, G.view.bubbleAt?.(B.at[say.seat], B.n) ?? 42), a = seatAngle(B.at[say.seat], B.n);
    const fresh = B.tail.cloneNode();   // a new node, so it fades in with the bubble each time
    B.tail.replaceWith(fresh); B.tail = fresh;
    const nx = -Math.sin(a) * 26, ny = Math.cos(a) * 26, [tx, ty] = front(say.seat, TB.seat - 50);
    B.tail.setAttribute("d", `M${x + nx} ${y + ny}L${tx} ${ty}L${x - nx} ${y - ny}Z`);
    b.style.left = x / TB.size * 100 + "%"; b.style.top = y / TB.size * 100 + "%";
    b.replaceChildren(h("div", {class: "from"}, h("b", {text: who(say.seat)}),
        say.whisper ? `  proposes ${say.target ? who(say.target) : "no kill"}` : null,
        say.claim ? h("span", {class: "cl", text: "claims " + say.claim}) : null),
      h("div", {class: "said", text: say.text}));
    const said = b.lastChild;
    const more = () => b.classList.toggle("long", said.scrollTop + said.clientHeight < said.scrollHeight - 2);
    said.addEventListener("scroll", more);
    void b.offsetWidth;   // restart the entrance
    b.classList.add("on"); b.classList.toggle("whisper", !!say.whisper);
    more();
    B.tail.setAttribute("class", "tail" + (say.whisper ? " whisper" : ""));
  }

  function paintMarks(marks) {
    const B = G.board, per = {}, kept = new Map([...B.marks.children].map((el) => [el.dataset.k, el]));
    marks.forEach((m) => (per[m.target] = per[m.target] || []).push(m));
    const out = [];
    for (const [seat, ms] of Object.entries(per)) ms.forEach((m, j) => {
      const [x, y] = front(seat, 192, (j - (ms.length - 1) / 2) * 36);
      const [name, cls, words] = ACT[m.do];
      let el = kept.get(String(m.k));
      if (!el) {
        el = svg("g", {class: `mark ${cls}` + (m.do === "check" ? (m.wolf ? " bad" : " fine") : ""), "data-k": m.k},
          svg("title", {}, `${who(seat)}: ${words}` + (m.do === "check" ? (m.wolf ? ", a werewolf" : ", good") : "")),
          svg("rect", {x: -15, y: -15, width: 30, height: 30}), iconPath(name, 20));
      }
      el.style.transform = `translate(${x}px, ${y}px)`;
      out.push(el);
    });
    B.marks.replaceChildren(...out);
  }

  function paintActLine(a) {
    const cls = "actline " + ACT[a.do][1];
    a.by.filter((s) => s !== a.target).forEach((s) => {
      G.board.lines.append(svg("path", {class: cls, pathLength: 1, d: curve(front(s, 214), front(a.target, 170))}));
    });
  }

  function paintVote(v) {
    const B = G.board, {rows, abstain} = tallyOf(v.ballots, v.sheriff);
    const votes = inOrder(rows);
    votes.forEach(({voter, row}, order) => {
      const end = front(row.target, 172), delay = order * VOTE_STEP;
      B.lines.append(svg("path", {class: "vote" + (row.top ? " top" : ""), pathLength: 1, style: `animation-delay:${delay}ms`, d: curve(front(voter, 214), end)}));
      const tip = arrowHead(end, row.target, "tip" + (row.top ? " top" : ""));
      tip.style.animationDelay = `${delay + 330}ms`;
      B.lines.append(tip);
    });
    const tile = (seat, cls, kid, k, side = 0) => {
      const [x, y] = tagAt(seat) || front(seat, 192, side);
      const g = svg("g", {class: "count " + cls, transform: `translate(${x} ${y})`}, svg("g", {}, kid));
      g.firstChild.style.animationDelay = `${k}ms`;
      return g;
    };
    rows.forEach((r) => B.counts.append(tile(r.target, r.top ? "top" : "",
      [svg("rect", {x: -16, y: -14, width: 32, height: 28}), svg("text", {y: 1}, r.count)], votes.length * VOTE_STEP + 200)));
    abstain.forEach((s) => B.counts.append(tile(s, "none", [svg("title", {}, `${who(s)} abstains`), iconPath("abstain", 22)], 100,
      rows.some((r) => r.target === s) ? 36 : 0)));   // beside their own count, if they have one
  }

  // ── following one player ─────────────────────────────────────────
  /** A click on a seat answers the question on the table if that seat is one of its choices; else it follows the player. */
  function touchSeat(seat) {
    if (G.follow && G.targets?.has(seat)) G.choose(seat);
    else pick(G.picked === seat ? null : seat);
  }
  G.touch = touchSeat;
  function pick(seat) { G.picked = seat; paintBoard(); paintCard(); paintFollow(); }

  function touches(e, seat) {
    return e.seat === seat || e.target === seat || e.whisper?.seat === seat || e.act?.target === seat || !!e.act?.by.includes(seat)
      || !!e.dead?.includes(seat) || e.sheriff === seat || !!(e.ballots && (seat in e.ballots || Object.values(e.ballots).includes(seat)));
  }
  function paintFollow() {
    feed.classList.toggle("following", !!G.picked);
    G.nodes.forEach((n, k) => n && n.classList.toggle("mine", !!G.picked && touches(G.events[k], G.picked)));
    feed.querySelectorAll(".ballots [data-v]").forEach((el) => el.classList.toggle("me", +el.dataset.v === G.picked));
  }

  function paintCard() {
    const s = G.seatMap[G.picked];
    if (!s) return card.replaceChildren();
    const st = stateAt(G.idx), role = (st.roles && G.god ? st.roles[s.seat] : st.known[s.seat]) || null;
    const voted = [], against = [], claims = [];
    let spoke = 0, chars = 0;
    for (let k = 0; k <= G.idx; k++) {
      const e = G.events[k], day = (G.phases[k] || "").replace("Day ", "D").replace("Night ", "N").replace("Round ", "R");
      if (e.speech && e.seat === s.seat && e.kind !== "decision") {
        spoke++; chars += e.speech.length;
        if (e.claim) claims.push(`${day} ${e.claim}`);
      }
      if (!e.ballots) continue;
      const when = day + (voteLabel(e).includes("sheriff") ? " sheriff" : "") + (voteLabel(e).includes("(PK)") ? " PK" : "");
      if (s.seat in e.ballots) voted.push(`${when} → ${e.ballots[s.seat] ?? "abstained"}`);
      const from = Object.entries(e.ballots).filter(([, t]) => t === s.seat).map(([v]) => v);
      if (from.length) against.push(`${when} by ${from.join(", ")}`);
    }
    const row = (k, v) => v?.length ? [h("dt", {text: k}), h("dd", {}, v)] : null;
    const votes = [["voted", voted.join(" · ") || "not yet"], ["voted against", against.join(" · ") || "no one yet"]];
    card.replaceChildren(h("div", {class: "pcard" + (role ? " " + roleClass(role) : "")},
      h("div", {class: "pt"}, h("b", {text: who(s.seat)}), h("span", {class: "dim", text: s.title || (s.human ? "human" : "")}),
        role ? h("span", {class: "pill " + (role === "wolf" ? "wolves" : ""), text: ROLE[role]}) : null,
        st.dead.has(s.seat) ? h("span", {class: "pill", text: G.view.gone || "dead"}) : null,
        h("span", {class: "spacer"}), iconButton("close", "Stop following", () => pick(null))),
      h("dl", {}, row("intelligence", [s.intelligence, s.auto ? "auto" : "", s.provider].filter(Boolean).join(" · ")),
        ...(G.view.rows?.(G, s.seat, votes) || [["claimed", claims.join(" · ")], ...votes]).map(([k, v]) => row(k, v)),
        row("spoke", spoke ? `${spoke} time${spoke > 1 ? "s" : ""} · ${chars} characters` : "not yet"))));
  }

  // ── the feed ─────────────────────────────────────────────────────
  function nodeFor(e) {
    const strip = (t) => (t || "").replace(/^\[(Day|Night|Setup|Round) \d*\]\s*/, "");
    if (["start", "decision", "hand"].includes(e.kind)) return null;
    if (e.kind === "role") return G.filtered ? h("div", {class: "line secret", text: `You are the ${ROLE[e.role]}`
      + (e.mates.length ? `, with ${e.mates.map(who).join(" and ")}.` : ".")}) : null;
    const own = G.view.node?.(e, G);
    if (own) return own;
    if (e.kind === "phase") return h("div", {class: "phase" + (e.text.startsWith("Night") ? " night" : ""), text: e.text});
    if (e.kind === "setup") return h("div", {class: "line secret", text: "Roles dealt: " +
      Object.entries(e.roles).map(([s, r]) => `${s} ${ROLE[r]}`).join(" · ")});
    if (e.kind === "speech" || e.whisper) {
      const w = e.whisper, seat = w ? w.seat : e.seat;
      return h("div", {class: "speech" + (w ? " line secret wolf" : "")},
        h("div", {class: "who"}, h("span", {class: "n", text: seat + "号"}), G.seatMap[seat]?.name || "",
          w ? h("span", {class: "lb", text: `whispers, for ${w.target ? who(w.target) : "no kill"}`}) : null,
          e.label ? h("span", {class: "lb", text: e.label}) : null, w ? null : h("span", {class: "rl", "data-seat": seat})),
        h("div", {class: "tx", text: w ? w.speech : e.speech}),
        e.claim ? h("div", {class: "claim", text: "claims " + e.claim}) : null,
        e.thought ? h("div", {class: "th", text: "⟨" + e.thought + "⟩"}) : null);
    }
    if (e.kind === "stop") return h("div", {class: "line", text: cap(e.reason) + "."});
    if (e.kind === "resume") return h("div", {class: "line", text: "The game goes on."});
    if (e.kind === "end") return h("div", {class: "end", text: `${winText(e.winner)}: ${e.reason}`}, e.more ? h("div", {class: "more", text: e.more}) : null);
    if (!e.text) return null;
    if (e.ballots) {
      const {rows, abstain} = tallyOf(e.ballots, stateAt(G.events.length - 1).sheriff);
      const v = (s) => h("span", {"data-v": s, text: s});
      return h("div", {class: "line"}, voteLabel(e), h("div", {class: "ballots"},
        rows.map((r) => h("div", {class: r.top ? "top" : ""}, h("b", {"data-v": r.target, text: r.target}), h("i", {text: "←"}),
          r.voters.map(v), h("em", {text: r.count}))),
        abstain.length ? h("div", {}, h("u", {text: "abstain"}), abstain.map(v)) : null),
        e.said ? h("div", {class: "whys"}, Object.entries(e.said).map(([s, why]) => h("div", {}, h("b", {text: who(+s)}), why))) : null);
    }
    const cls = ["line", e.kind === "death" ? "death" : "", e.secret ? "secret" : "", e.kind === "wolf" ? "wolf" : ""];
    return h("div", {class: cls.join(" ")},
      e.act ? h("span", {class: "sign " + ACT[e.act.do][1]}, icon(ACT[e.act.do][0], 15)) : null,
      e.secret && e.act?.target ? actText(e.act) + "." : strip(e.text));
  }

  function paintRolePills() {
    const st = stateAt(G.events.length - 1);
    feed.querySelectorAll(".rl").forEach((el) => {
      const r = st.roles && G.god ? st.roles[el.dataset.seat] : null;
      el.replaceChildren(r ? h("span", {class: "pill " + (r === "wolf" ? "wolves" : ""), text: ROLE[r]}) : "");
    });
    feed.querySelectorAll(".line.secret").forEach((el) => el.classList.toggle("hidden", !sees()));
  }

  // ── the timeline: one block per phase, as wide as it is long ─────
  let blocks = [];
  function buildTimeline() {
    blocks = [];
    G.events.forEach((e, k) => {
      const label = G.phases[k];
      if (!blocks.length || (label !== blocks[blocks.length - 1].label && blocks[blocks.length - 1].label !== ""))
        blocks.push({label, start: k, shown: [], marks: [], sheriff: false});
      const b = blocks[blocks.length - 1];
      if (!b.label) { b.label = label; b.start = k; }
      if (!G.nodes[k]) return;
      b.shown.push(k);
      if (/Sheriff election \(/.test(e.text || "")) b.sheriff = true;
      if (e.dead) b.marks.push([k, "dead", `${e.dead.map(who).join(", ")} ${G.view.gone ? "is " + G.view.gone : "died"}`]);
      if (e.ballots) b.marks.push([k, "voted", voteLabel(e)]);
      const own = G.view.tick?.(e, G);
      if (own) b.marks.push([k, ...own]);
    });
    blocks = blocks.filter((b) => b.shown.length);
    track.replaceChildren(...blocks.map((b) => {
      const night = b.label.startsWith("Night"), over = b.label === "Game over";
      const el = h("div", {class: "blk" + (night ? " night" : over ? " over" : ""), style: `flex-grow:${Math.max(3, b.shown.length)}`, title: b.label},
        h("span", {class: "bl", text: night ? b.label.replace("Night ", "N") : over ? "End" : b.label + (b.sheriff ? " · sheriff" : "")}),
        b.marks.map(([k, cls, t]) => h("i", {class: "tick " + cls, title: t, "data-k": k,
                                              style: `left:${(b.shown.indexOf(k) + .5) / b.shown.length * 100}%`})));
      b.el = el;
      return el;
    }), cursor);
    paintCursor();
  }
  function paintCursor() {
    const b = blocks.findLast((x) => x.start <= G.idx) || blocks[0];
    if (!b) return;
    const at = b.shown.findLastIndex((k) => k <= G.idx);
    blocks.forEach((x) => { x.el.classList.toggle("here", x === b); x.el.classList.toggle("ahead", x.start > G.idx); });
    cursor.style.left = (b.el.offsetLeft + (Math.max(0, at) + .5) / b.shown.length * b.el.offsetWidth) / (track.clientWidth || 1) * 100 + "%";
    pos.textContent = `${b.label} · ${at + 1}/${b.shown.length}`;
    track.setAttribute("aria-valuetext", pos.textContent);
  }
  function idxAt(clientX) {
    const x = clientX - track.getBoundingClientRect().left;
    const b = blocks.find((q) => x < q.el.offsetLeft + q.el.offsetWidth) || blocks[blocks.length - 1];
    const k = Math.floor((x - b.el.offsetLeft) / b.el.offsetWidth * b.shown.length);
    return b.shown[Math.max(0, Math.min(b.shown.length - 1, k))];
  }
  track.addEventListener("pointerdown", (e) => {
    if (!blocks.length || e.button) return;
    stopPlay();
    const x0 = e.clientX, tick = e.target.closest(".tick"), blk = blocks.find((b) => b.el === e.target.closest(".blk"));
    let dragging = false;
    track.setPointerCapture(e.pointerId);
    const move = (m) => {
      if (!dragging && Math.abs(m.clientX - x0) < 4) return;
      dragging = true; setIdx(idxAt(m.clientX), true);
    };
    const up = () => {
      track.removeEventListener("pointermove", move);
      if (dragging) return;
      setIdx(tick ? +tick.dataset.k : blk ? blk.shown.find((k) => k >= blk.start) : idxAt(x0), true);
    };
    track.addEventListener("pointermove", move);
    track.addEventListener("pointerup", up, {once: true});
    track.addEventListener("pointercancel", () => { dragging = true; up(); }, {once: true});
  });
  window.addEventListener("resize", paintCursor);
  onLeave(() => window.removeEventListener("resize", paintCursor));

  function setIdx(i, scroll, auto) {
    if (!auto) stopPace();
    G.idx = i;
    G.follow = i >= G.events.length - 1;
    let cur = null;
    G.nodes.forEach((n, k) => {
      if (!n) return;
      n.classList.toggle("later", k > i);
      n.classList.remove("cur");
      if (k <= i) cur = n;
    });
    if (cur && !G.follow) cur.classList.add("cur");
    // on a narrow screen the feed lies below the table: following it would carry the table (and a hand) out of view
    if (scroll && cur && !(auto && (narrow.matches || away))) cur.scrollIntoView({block: "nearest", behavior: reduced.matches ? "auto" : "smooth"});
    paintCursor(); paintBoard(); paintWait();
    if (G.picked) paintCard();
    paintLatest();
  }

  // ── what is heard ────────────────────────────────────────────────
  /** The sounds of event k: `[name, the seat it comes from (null: the middle), how to play it]`. */
  function soundsOf(e, k) {
    const own = G.view.sounds?.(e, G);
    if (own) return own;
    if (e.kind === (G.view.step ? "deal" : G.filtered ? "role" : "setup")) return G.seats.map((s) => ["card", s.seat, {hold: .21}]);
    if (e.ballots) return inOrder(tallyOf(e.ballots, stateAt(k).sheriff).rows)
      .map(({voter}, i, all) => ["vote", voter, {i, lag: .25, hold: i < all.length - 1 ? VOTE_STEP / 1000 : .5}]);
    if (e.dead?.length) return [["death", e.dead]];
    if (e.kind === "phase" && e.text.startsWith("Night")) return [["night", null]];
    return [];
  }
  /** Which side of the table a seat is on, -1 to 1; for several seats, the middle between them. */
  const side = (seats) => {
    const all = [seats ?? []].flat();
    return all.reduce((sum, s) => sum + Math.cos(seatAngle(G.board.at[s], G.board.n)), 0) / (all.length || 1);
  };
  /** Goes on to event i by itself, and lets what happens on the way be heard. Moving through a game by hand is silent.
      `since`: leave out what happened before this time (in seconds). */
  function moveOn(i, scroll, auto, since = 0) {
    const from = G.idx + 1;
    setIdx(i, scroll, auto);
    if (document.hidden) return;
    for (let k = from; k <= i; k++) {
      if (G.events[k].t < since || Sounds.behind() > 5) continue;   // a long pile-up is dropped, not played late
      for (const [name, seats, how] of soundsOf(G.events[k], k)) Sounds.play(name, {side: side(seats), ...how});
    }
  }
  /** Calls whoever plays from this page, also when they are in another tab; not when they have only just answered. */
  function ring() {
    if (!G.pending || G.pending.asked === G.rung || pace !== null) return;
    G.rung = G.pending.asked;
    if (!(performance.now() - G.answered < 1500)) Sounds.play("turn", {side: side(G.me)});
  }

  /** Walks through moves that arrived together, so each is seen being made. */
  let pace = null;
  function stopPace() { clearTimeout(pace); pace = null; }
  function catchUp() {
    moveOn(nextShown(G.idx, 1), true, true);
    if (nextShown(G.idx, 1) > G.idx && G.nodes[nextShown(G.idx, 1)]) pace = setTimeout(catchUp, reduced.matches ? 0 : G.view.paced(G.events[G.idx]));
    else { moveOn(G.events.length - 1, true, true); stopPace(); ring(); }
  }
  onLeave(stopPace);

  function paintAll() { paintRolePills(); paintBoard(); paintCard(); }

  function addEvents(evs) {
    for (const e of evs) {
      readOldAction(e);
      G.events.push(e);
      const last = G.phases[G.phases.length - 1] || "";
      G.phases.push(e.kind === "phase" ? e.text : last);
      if (e.kind === "start") {
        G.seats = e.seats; G.seatMap = Object.fromEntries(e.seats.map((s) => [s.seat, s]));
        G.hasHuman = e.seats.some((s) => s.human);
        G.view = VIEWS[e.game] || {};
        G.board = buildBoard(e.seats);
        root.classList.toggle("cards", !!G.view.bubbleAt);
        title.querySelector("h2").textContent = `${e.game || "werewolf"} · ${e.lineup}`;
      }
      const n = nodeFor(e);
      G.nodes.push(n);
      if (n) feed.append(n);
    }
    buildTimeline();
    if (G.picked) paintFollow();
  }

  function paintWait() {
    const a = G.running && G.follow ? G.asking : [];
    waitLine.classList.toggle("hidden", !a.length);
    if (a.length) waitLine.textContent = a.length === 1 && a[0].seat === G.me ? `Your turn · ${a[0].doing} · ${secs(a[0])}` : a.length === 1
      ? `${who(a[0].seat)} is ${a[0].doing} · ${G.seatMap[a[0].seat]?.provider || "you"} · ${secs(a[0])}`
      : `${a.map((x) => x.seat).join(", ")} are ${a[0].doing} · ${secs(a[0])}`;
  }

  /** Sends an answer to the question on the table and looks at once at what came of it. */
  async function answer(ans) {
    if (!G.pending) return false;
    try {
      await api("POST", `${base}/answer`, {...ans, asked: G.pending.asked});
      G.pending = null; G.answered = performance.now(); paintTitle(); setTimeout(poll, 150);
      return true;
    } catch (e) { fail(e); return false; }
  }

  // ── the other humans: their links, and whether they are here ─────
  let guestKey = "";
  function paintGuests(list) {
    const key = JSON.stringify(list || []);
    if (key === guestKey) return;
    guestKey = key;
    if (!list?.length) return guests.replaceChildren();
    const words = {invited: "not here yet", here: "at the table", away: "away"};
    guests.replaceChildren(h("div", {class: "guests"},
      h("div", {class: "gt", text: "Send each player their own link. They need to be on your network."}),
      list.map((g) => h("div", {class: "gseat " + g.state},
        h("b", {text: who(g.seat)}), h("span", {class: "gs", text: words[g.state] + (g.asked ? " · their turn" : "")}),
        h("span", {class: "spacer"}),
        g.asked && g.state !== "here" ? h("button", {type: "button", text: "Play for them", title: "Makes one random legal move",
          on: {click: () => api("POST", `${base}/skip`, {seat: g.seat}).catch(fail)}}) : null,
        g.link ? h("button", {type: "button", text: "Copy link", on: {click: () => copyText(g.link)}}) : null,
        h("input", {class: "gl", readonly: true, value: g.link || "The guest port is taken; restart with --guest-port",
                    "aria-label": `Link for ${g.name}`, on: {focus: (e) => e.target.select()}})))));
  }
  const copyText = (t) => navigator.clipboard.writeText(t).then(() => toast("Link copied"), () => toast("Select the link and copy it", true));

  /** The question for whoever plays from this page. Seats are chosen here or at the table; half an answer outlives a reload. */
  function paintTurn(p) {
    if (G.view.hand) return;
    const key = p ? p.asked + p.task : null;
    if (key === G.turnKey) return;
    G.turnKey = key; G.targets = G.send = G.choose = null; G.chosen = undefined;
    turn.replaceChildren();
    if (!p) return paintBoard();
    const [log, status] = p.view.split("\n\n# Current state\n"), spot = "say:" + base;
    const kept = keep.get(spot)?.asked === p.asked ? keep.get(spot) : {};
    const name = (c) => c === null ? (/vote/i.test(p.task) ? "Abstain" : "No one")
      : typeof c === "number" ? who(c)
      : {run: "Run", stay: "Stay out", save: "Save them", no: "Don't save", speak: "Just speak",
         explode: "Speak, then 自爆", up: "Up from my seat", down: "Down from my seat"}[c] || c;
    const buttons = new Map((p.choices || []).map((c) => [c, h("button", {type: "button", text: name(c), on: {click: () => G.choose(c)}})]));
    const box = (k, tag, attrs) => p.fields.includes(k) ? h(tag, {...attrs, value: kept[k] || "", on: {input: hold}}) : null;
    const speech = box("speech", "textarea", {placeholder: "What you say to the table", rows: G.view.seated ? 2 : 4});
    const claim = box("claim", "input", {placeholder: "Claim, if this speech claims a role: seer 5:wolf 2:good · witch saved 3 · hunter (blank = none)"});
    const guess = box("guess", "input", {placeholder: "The word"});
    const send = h("button", {class: "primary", type: "button", text: "Send", title: speech ? "Send (Ctrl+Enter)" : "Send (Enter)"});
    function hold() { keep.set(spot, {asked: p.asked, speech: speech?.value, claim: claim?.value, guess: guess?.value, choice: G.chosen}); }
    G.choose = (c) => {
      G.chosen = c;
      buttons.forEach((b, x) => b.classList.toggle("on", x === c));
      send.textContent = `Send: ${name(c)}`;
      hold(); paintBoard();
    };
    send.addEventListener("click", async () => {
      if (p.choices && G.chosen === undefined) return toast("Pick one first", true);
      send.disabled = true;
      if (await answer({speech: speech?.value || "", choice: G.chosen ?? null, claim: claim?.value.trim() || null,
                        guess: guess?.value.trim() || null})) {
        keep.set(spot, null); G.targets = G.send = null; turn.replaceChildren(); paintBoard();
      } else send.disabled = false;
    });
    turn.append(h("div", {class: "turn", on: {keydown: (e) => {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey || e.target === guess || e.target.matches(".choices .on"))) { e.preventDefault(); send.click(); }
    }}},
      h("div", {class: "task", text: p.task}),
      h("details", {}, h("summary", {text: "What you know"}), h("pre", {text: (status || "").trim()}),
        h("pre", {text: (log || "").trim()})),
      speech, claim, guess, p.choices ? h("div", {class: "choices"}, ...buttons.values()) : null, h("div", {class: "btns"}, send)));
    G.send = send;
    G.targets = new Set((p.choices || []).filter((c) => typeof c === "number"));
    if ("choice" in kept && buttons.has(kept.choice)) G.choose(kept.choice); else paintBoard();
    if (away) return;   // still reading: the button at the foot of the page says it is their turn
    turn.scrollIntoView({block: "nearest", behavior: "smooth"});
    (speech || guess)?.focus({preventScroll: true});
  }

  let polling = false, lost = 0;
  async function poll() {
    if (polling) return;
    polling = true;
    try {
      const r = await api("GET", `${base}?since=${G.events.length}`);
      if (lost) { lost = 0; waitLine.textContent = ""; }
      G.me = r.me; G.pending = r.pending;
      if (G.filtered && !r.filtered) return route();   // the game ended: the whole log is open now, so read it afresh
      G.filtered = r.filtered;
      const follow = G.follow || pace !== null, first = G.idx < 0;
      G.running = r.running; G.paused = !!r.paused;
      G.asking = r.asking || [];
      if (r.events.length) addEvents(r.events);
      paintButtons();
      const canGod = !G.hasHuman || !(r.running || r.paused);
      godBox.disabled = !canGod;
      if (!canGod && G.god) { G.god = false; godBox.checked = false; }
      if (r.events.length) {
        const paced = G.view.paced && follow && !first && !document.hidden;
        if (paced) { if (pace === null) catchUp(); }
        else if (first || follow) moveOn(G.events.length - 1, follow && !first, true,
                                           !first ? 0 : startAt === undefined ? Date.now() / 1000 - 4 : Infinity);
        else setIdx(G.idx, false, true);
        paintRolePills();
      } else if (G.follow) { paintBoard(); paintWait(); }
      paintTurn(r.pending); paintGuests(r.guests); paintTitle(); paintLatest(); ring();
      if (r.error) toast(r.error, true);
      if (r.running) return;
      if (!r.paused) keep.set("say:" + base, null);
      if (!r.paused || !GUEST) clearInterval(timer);   // a guest waits for the host to go on
    } catch (e) {
      if (e.status || lost++ > 60) { fail(e); clearInterval(timer); if (!G.events.length) throw e; }
      else { waitLine.classList.remove("hidden"); waitLine.textContent = "Lost the table; trying again…"; }
    } finally { polling = false; }
  }
  let timer;
  const listen = () => { clearInterval(timer); timer = setInterval(poll, 1000); };
  listen();
  onLeave(() => clearInterval(timer));
  await poll();
  if (startAt !== undefined && G.events.length) setIdx(Math.min(+startAt, G.events.length - 1), true);
  // a finished game opens at its end; with a human seated, roles stay hidden until it ends
  G.god = godBox.checked;
  paintAll();
}
