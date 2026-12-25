/* UNO on the round table: the piles and the colour in play in the middle, a fan in front of every seat, and the
   player's own hand below the table. */
"use strict";

const UNO_COLOURS = ["red", "yellow", "green", "blue"];
const isWild = (c) => c.startsWith("wild");

// ── the cards: 60 × 90, drawn around 0,0 ──────────────────────────
const LENS = "rotate(28)";
const wildLens = () => ["M0 0V-32A19 32 0 0 1 19 0Z", "M0 0H19A19 32 0 0 1 0 32Z", "M0 0V32A19 32 0 0 1 -19 0Z", "M0 0H-19A19 32 0 0 1 0 -32Z"]
  .map((d, i) => svg("path", {class: "q " + UNO_COLOURS[i], d, transform: LENS}));
function glyph(face, k = 1, x = 0, y = 0) {
  const at = {transform: `translate(${x} ${y}) scale(${k})`};
  if (face === "skip") return svg("path", {class: "gl", d: "M0 -14A14 14 0 1 0 .01 -14M-9.900 9.900L9.900 -9.900", ...at});
  if (face === "reverse") return svg("path", {class: "gl", d: "M-7 13V-11M-14 -3L-7 -12L0 -3M7 -13V11M0 3L7 12L14 3", ...at});
  const minis = {"+2": [[4, -5], [-4, 5]], "wild+4": [[9, -8], [3, -2], [-3, 3], [-9, 8]]}[face];
  if (minis) return svg("g", at, minis.map(([a, b], i) => svg("rect", {class: "mini " + (face === "+2" ? "" : UNO_COLOURS[i]),
    x: a - 7, y: b - 11, width: 14, height: 22, rx: 1.5})));
  return svg("text", {class: "fig" + (face === "6" || face === "9" ? " under" : ""), ...at}, face);
}
function cardFace(card) {
  const wild = isWild(card), [colour, face] = wild ? ["black", card] : card.split(" ");
  const small = {skip: 1, reverse: 1}[face];
  const corner = (s) => small ? glyph(face, .32, -20 * s, -33 * s)
    : wild && face === "wild" ? null
    : svg("text", {class: "idx" + (face.includes("+") ? " two" : ""), transform: `translate(${(face.includes("+") ? -17 : -19.500) * s} ${-32 * s})` + (s < 0 ? " rotate(180)" : "")}, face.replace("wild", ""));
  return svg("g", {class: "ucard " + colour},
    svg("rect", {class: "paper", x: -30, y: -45, width: 60, height: 90, rx: 3}),
    svg("rect", {class: "field", x: -26, y: -41, width: 52, height: 82, rx: 1.5}),
    wild ? wildLens() : svg("ellipse", {class: "lens", rx: 19, ry: 32, transform: LENS}),
    face === "wild" ? null : glyph(face), corner(1), corner(-1));
}
const cardBack = () => svg("g", {class: "ucard back"},
  svg("rect", {class: "paper", x: -30, y: -45, width: 60, height: 90, rx: 3}),
  svg("rect", {class: "field", x: -26, y: -41, width: 52, height: 82, rx: 1.5}),
  svg("ellipse", {class: "lens", rx: 19, ry: 32, transform: LENS}),
  svg("text", {class: "logo", transform: "rotate(-24)"}, "UNO"));
/** A card as a small picture inside text or a button. */
const cardPic = (card, w) => svg("svg", {class: "cardpic", width: w, height: w * 1.5, viewBox: "-31 -46 62 92", role: "img", "aria-label": card},
                                 cardFace(card));

const DECK = [TB.c - 50, TB.c], PILE = [TB.c + 50, TB.c];
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
const WHY = {"+2": "+2", "+4": "+4", challenge: "+6", bluff: "caught +4", uno: "no UNO +2"};

VIEWS.uno = {
  paced: () => 520,
  seated: true,
  bubbleAt: () => 138,

  /** A few cards for the middle of the lineup editor. */
  emblem: () => svg("g", {transform: `translate(${TB.c} ${TB.c + 26})`}, ["red 7", "yellow skip", "wild", "green reverse", "blue +2"]
    .map((c, i) => svg("g", {transform: `rotate(${(i - 2) * 15} 0 90)`}, cardFace(c)))),

  build(B) {
    B.phase.setAttribute("x", 40); B.sub1.setAttribute("x", 40); B.sub2.setAttribute("x", 40);
    const arc = (a0, a1, r) => {
      const p = (a) => `${r * Math.cos(a)} ${r * Math.sin(a)}`, end = p(a1), t = a1 * 180 / Math.PI + 90;
      return [svg("path", {class: "way", d: `M${p(a0)}A${r} ${r} 0 0 1 ${end}`}),
              svg("path", {class: "wayhead", d: "M12 0L-7 -10L-2 0L-7 10Z", transform: `translate(${end}) rotate(${t})`})];
    };
    const flow = svg("g", {class: "flow"}, arc(-2.75, -.55, 112), arc(.39, 2.59, 112));
    const ring = svg("g", {class: "uring", transform: `translate(${TB.c} ${TB.c})`}, svg("circle", {class: "uglow", r: 124}), svg("g", {class: "turnway"}, flow));
    const deck = svg("g", {}), pile = svg("g", {}), left = svg("text", {class: "upile", x: DECK[0], y: TB.c + 66});
    const colour = svg("text", {class: "upile", x: PILE[0], y: TB.c + 66});
    const fans = Object.fromEntries(Object.keys(B.at).map((s) => [s, svg("g", {})]));
    B.under.prepend(ring, deck, pile, left, colour, ...Object.values(fans));
    const shout = svg("g", {}), fly = svg("g", {});
    B.top.append(fly, shout);
    B.uno = {ring, way: ring.lastChild, deck, pile, left, colour, fans, shout, fly, lastK: -1};
  },

  step(st, e) {
    if (e.table) st.table = e.table;
    if (e.kind === "deal") { st.pile = [{k: -1, card: e.card}]; st.shout = null; }
    if (e.kind === "hand") { st.hands = st.hands || {}; st.hands[e.seat] = e.hand; }
    if (e.kind === "round") st.hands = {...st.hands, ...e.hands};
    if (!e.table) return;
    const k = (st.k = (st.k ?? 0) + 1);
    st.move = {...e, k};
    st.say = e.speech ? {k: "u" + k, seat: e.seat, text: e.speech} : null;
    if (e.kind === "play") (st.pile = st.pile || []).push({k, card: e.card, seat: e.seat});
    st.shout = e.uno ? {k, seat: e.seat, text: "UNO!"} : e.kind === "draw" && WHY[e.why] ? {k, seat: e.seat, text: `+${e.n}`, bad: true}
      : e.kind === "skip" ? {k, seat: e.seat, text: "skipped", bad: true}
      : e.kind === "challenge" ? {k, seat: e.guilty ? e.target : e.seat, text: e.guilty ? "caught!" : "it was honest", bad: true}
      : e.kind === "round" ? {k, seat: e.seat, text: `+${e.points} points`} : null;
  },

  paint(B, st, G) {
    const U = B.uno, T = st.table, on = (d, seat, t) => onRay(B.at[seat], B.n, d, t);
    B.moon.style.opacity = B.sun.style.opacity = 0;
    if (!T) return;
    B.svg.dataset.colour = T.colour || "none";
    U.way.classList.toggle("back", T.dir < 0);
    const key = (el, k, make) => { if (el.dataset.key !== k) { el.dataset.key = k; el.replaceChildren(...[make()].flat()); } };
    key(U.deck, "" + Math.min(4, T.deck), () => Array.from({length: Math.min(4, T.deck)}, (_, i) =>
      svg("g", {transform: `translate(${DECK[0] - i * 1.6} ${DECK[1] - i * 2.2})`}, cardBack())));
    U.left.textContent = plural(T.deck, "card"); U.colour.textContent = T.colour;

    const fwd = (st.k ?? 0) > U.lastK, pile = (st.pile || []).slice(-6);
    key(U.pile, pile.map((p) => p.k + p.card).join(), () => pile.map((p, i) => {
      const inner = svg("g", {}, cardFace(p.card));
      if (p.seat && fwd && i === pile.length - 1 && p.k === st.k) {   // thrown in from the player's place
        const [x, y] = on(230, p.seat);
        inner.setAttribute("class", "thrown");
        inner.style.setProperty("--fx", x - PILE[0] + "px"); inner.style.setProperty("--fy", y - PILE[1] + "px");
      }
      return svg("g", {transform: `translate(${PILE[0]} ${PILE[1]}) rotate(${p.k < 0 ? 0 : (p.k * 47) % 38 - 19})`}, inner);
    }));

    for (const [seat, fan] of Object.entries(U.fans)) {
      const n = T.counts[seat], open = (G.god || (G.filtered && +seat === G.me)) && st.hands?.[seat]?.length === n ? st.hands[seat] : null;
      key(fan, open ? open.join() : "" + n, () => {
        const show = Math.min(n, 16), gap = Math.min(15, 92 / Math.max(1, show - 1)), turn = seatAngle(B.at[seat], B.n) * 180 / Math.PI - 90;
        const [x, y] = on(196 - 20 * Math.max(0, -Math.sin(seatAngle(B.at[seat], B.n))), seat);   // clear of the name plates up there
        return svg("g", {transform: `translate(${x} ${y}) rotate(${turn})`}, Array.from({length: show}, (_, i) => {
          const o = i - (show - 1) / 2;
          return svg("g", {transform: `translate(${o * gap} ${Math.abs(o) * gap * .1}) rotate(${o * Math.min(5, 30 / show)}) scale(.5)`},
                     open ? cardFace(open[i]) : cardBack());
        }));
      });
      B.tokens[seat].label(G.seatMap[seat].name, (G.filtered && +seat === G.me ? "you · " : "") + (n ? plural(n, "card") : "out"));
      B.tokens[seat].g.classList.toggle("lastone", n === 1);
    }
    if (st.move?.seat) B.tokens[st.move.seat].g.classList.add("acting");

    if (fwd && st.move?.kind === "draw" && st.move.k === st.k && !reduced.matches) {
      const [x, y] = on(205, st.move.seat);
      for (let i = 0; i < Math.min(6, st.move.n); i++) {
        const c = svg("g", {class: "dealt"}, svg("g", {transform: "scale(.6)"}, cardBack()));
        for (const [a, v] of [["--ax", DECK[0]], ["--ay", DECK[1]], ["--bx", x], ["--by", y]]) c.style.setProperty(a, v + "px");
        c.style.animationDelay = i * 80 + "ms";
        c.addEventListener("animationend", () => c.remove());
        U.fly.append(c);
      }
    }
    key(U.shout, st.shout && !st.end ? st.shout.k + st.shout.text : "", () => {
      if (!st.shout || st.end) return [];
      const [x, y] = on(TB.seat - 4, st.shout.seat);
      return svg("g", {transform: `translate(${x} ${y - 4})`}, svg("text", {class: "shout" + (st.shout.bad ? " bad" : "")}, st.shout.text));
    });
    U.lastK = st.k ?? -1;
  },

  caption(st, live) {
    if (live.length || !st.move) return null;
    return [st.move.text.replace(/^Seat (\d+) \((.*?)\)/, "$1号 $2").replace(/Seat (\d+) \((.*?)\)/g, "$2"), ""];
  },

  node(e, G) {
    if (e.kind === "setup" || !e.table) return null;
    const name = (s) => `${s}号 ${G.seatMap[s]?.name || ""}`;
    const text = (e.text || "").replace(/^Seat \d+ \(.*?\) /, "").replace(/Seat (\d+) \((.*?)\)/g, "$2");
    const words = e.kind === "play" ? ["plays", cardPic(e.card, 20), isWild(e.card) ? h("i", {class: "gem " + e.table.colour, title: e.table.colour}) : null,
                                       e.uno ? h("b", {class: "unocall", text: "UNO!"}) : null]
      : e.kind === "deal" ? ["Seven cards each. First card", cardPic(e.card, 20)]
      : e.kind === "name" ? ["names", h("i", {class: "gem " + e.table.colour, title: e.table.colour})] : [text];
    return h("div", {class: "umove " + e.kind + (WHY[e.why] ? " hit" : "")},
      h("div", {class: "um"}, e.seat ? h("b", {text: name(e.seat)}) : null, ...words),
      e.speech ? h("div", {class: "tx", text: e.speech}) : null,
      e.thought ? h("div", {class: "th", text: "⟨" + e.thought + "⟩"}) : null);
  },

  sounds(e) {
    if (e.kind === "play") return [["card", e.seat, {lag: .32}]];   // when the thrown card lands
    if (e.kind === "draw") return Array.from({length: Math.min(6, e.n)}, () => ["card", e.seat, {hold: .08}]);
  },

  tick(e) {
    if (e.uno) return ["voted", e.text];
    if (e.kind === "draw" && WHY[e.why]) return ["dead", e.text];
  },

  rows(G, seat) {
    let played = 0, drew = 0, hits = 0, uno = 0, four = 0, caught = 0, table = null;
    for (const e of G.events.slice(0, G.idx + 1)) {
      if (!e.table) continue;
      table = e.table;
      if (e.kind === "challenge" && e.guilty && e.target === seat) caught++;
      if (e.seat !== seat) continue;
      if (e.kind === "play") { played++; if (e.uno) uno++; if (e.card === "wild+4") four++; }
      if (e.kind === "draw") { drew += e.n; if (WHY[e.why]) hits += e.n; }
    }
    if (!table) return [];
    return [["holds", plural(table.counts[seat], "card")], ["played", plural(played, "card")],
            ["drew", plural(drew, "card") + (hits ? `, ${hits} of them as a penalty` : "")],
            ["called UNO", uno ? plural(uno, "time") : ""], ["wild+4", four ? plural(four, "time") + (caught ? `, caught bluffing ${caught}` : "") : ""],
            ["score", table.scores[seat] ? `${table.scores[seat]} points` : ""]];
  },

  /** Keys of the hand: H goes to it, ←/→ move along the cards that can be played, the rest are on the buttons. */
  key(G, k) {
    const H = G.myHand, on = document.activeElement;
    if (!H?.keys || !G.follow) return false;
    if (H.row.contains(on) && (k === "ArrowLeft" || k === "ArrowRight")) {
      const ok = [...H.row.querySelectorAll(".ok")], i = ok.indexOf(on) + (k === "ArrowRight" ? 1 : -1);
      ok[(i + ok.length) % ok.length]?.focus();
      return true;
    }
    H.keys[k]?.();
    return !!H.keys[k];
  },

  /** The player's own hand. A click plays the card; a wild asks for its colour first. */
  hand(G, st, p, answer) {
    if (!st.table) return null;
    const H = G.myHand || (G.myHand = (() => {
      const spot = "say:" + G.base;
      const say = h("input", {class: "say", placeholder: "Say something…", title: "Said with your next move", maxlength: 200, value: keep.get(spot) || "",
                              on: {input: () => keep.set(spot, say.value || null)}});
      const top = h("div", {class: "ask"}), row = h("div", {class: "cardsrow"}), acts = h("div", {class: "acts"});
      return {el: h("div", {class: "uhand"}, top, row, h("div", {class: "talk"}, say, acts)), say, spot, top, row, acts, wild: null, uno: false, keys: {}};
    })());
    const cards = st.hands?.[G.me] || [], key = JSON.stringify([cards, p?.asked, st.table.turn, G.running]);
    if (key === H.key) return H.el;
    if (p?.asked !== H.asked) { H.asked = p?.asked; H.wild = null; H.uno = false; }
    H.key = key;
    const send = async (choice) => {
      if (H.row.classList.contains("sent")) return;
      H.row.classList.add("sent");
      if (await answer({choice, speech: H.say.value, uno: H.uno})) { H.say.value = ""; keep.set(H.spot, null); }
      else H.row.classList.remove("sent");
    };
    const paint = () => {
      const opts = p?.choices || [], canPlay = (c) => opts.includes(c) || (isWild(c) && opts.includes(c + " red"));
      H.el.classList.toggle("myturn", !!p);
      H.top.textContent = p ? p.task : G.running ? "Your hand" : "";
      H.row.classList.remove("sent");
      H.keys = {};
      H.row.style.setProperty("--n", cards.length);
      H.row.replaceChildren(...cards.map((c) => {
        const ok = canPlay(c), b = h("button", {type: "button", class: "ucbtn" + (ok ? " ok" : "") + (H.wild === c ? " on" : ""), disabled: !ok,
                                               "aria-label": c, title: ok ? `Play ${c} (Enter; H goes to your hand)` : c}, cardPic(c, 78));
        if (ok) H.keys.h ??= () => b.focus();
        b.addEventListener("click", () => { if (isWild(c)) { H.wild = H.wild === c ? null : c; paint(); } else send(c); });
        return b;
      }));
      const act = (key, label, attrs, fn) => (H.keys[key] = fn, h("button", {type: "button", title: `${label} (${key.toUpperCase()})`, ...attrs, on: {click: fn}}));
      const btn = (key, label, choice, cls = "") => act(key, label, {class: cls, text: label}, () => send(choice));
      const gems = (prefix) => UNO_COLOURS.map((c) => act(c[0], "Name " + c, {class: "gembtn " + c, "aria-label": "Name " + c}, () => send(prefix + c)));
      H.acts.replaceChildren(...[
        p?.fields.includes("uno") ? act("u", "Call UNO", {class: "unobtn" + (H.uno ? " on" : ""), "aria-pressed": String(H.uno), text: "UNO!"},
                                        () => { H.uno = !H.uno; paint(); }) : null,
        ...(H.wild ? gems(H.wild + " ") : []),
        ...(p && opts.length === 4 && opts[0] === "red" ? gems("") : []),
        opts.includes("draw") ? btn("d", "Draw a card", "draw") : null,
        opts.includes("keep") ? btn("k", "Keep it", "keep") : null,
        opts.includes("accept") ? btn("a", "Take the four", "accept") : null,
        opts.includes("challenge") ? btn("c", "Challenge", "challenge", "primary") : null].filter(Boolean));
      H.say.classList.toggle("hidden", !p);
    };
    paint();
    return H.el;
  },
};
