/* 谁是卧底 on the round table: a card before every seat, its head for the word and its body for what the player said
   this round; who is still hidden in the middle. */
"use strict";

Object.assign(ROLE, {civilian: "Civilian", undercover: "Undercover", blank: "Blank"});
Object.assign(ROLE_ICON, {civilian: "villager", undercover: "mask", blank: "abstain"});

const CARD_R = 158, CARD_HEAD = 19;
/** A card's size: as large as its neighbours on the ring allow, whichever way round the table they lie. */
function cardSize(n) {
  const gap = 2 * CARD_R * Math.sin(Math.PI / n);
  return {w: Math.min(136, gap * .775), h: Math.min(92, gap * .63), font: n > 8 ? 10.5 : n > 7 ? 11.5 : 12.5};
}

VIEWS.undercover = {
  seated: true,
  paced: (e) => e.ballots ? 2800 : e.kind === "death" || e.kind === "guessed" ? 1900 : e.kind === "speech" ? 1100 : 300,
  gone: "out",
  bubbleAt: () => 26,
  tagAt: ([x, y]) => [x + 31, y - 27],

  emblem: () => svg("g", {class: "camp wolf"}, iconPath("mask", 74, TB.c, TB.c + 34)),

  build(B, G) {
    B.phase.setAttribute("x", 40); B.sub1.setAttribute("x", 40); B.sub2.setAttribute("x", 40);
    const {w, h: high, font} = cardSize(B.n), cards = {};
    const ring = svg("g", {}), hidden = svg("g", {class: "hiddenside"}), shout = svg("g", {});
    for (const seat of Object.keys(B.at)) {
      const [x, y] = onRay(B.at[seat], B.n, CARD_R);
      const head = svg("g", {class: "whead"}), clue = h("div", {class: "clue", style: `font-size:${font}px;-webkit-line-clamp:${Math.floor((high - CARD_HEAD - 3) / (font * 1.32))}`});
      const g = svg("g", {class: "wcard"}, svg("rect", {class: "wshadow", x: -w / 2 + 2, y: -high / 2 + 5, width: w, height: high}),
        svg("rect", {class: "wpaper", x: -w / 2, y: -high / 2, width: w, height: high}),
        svg("foreignObject", {x: -w / 2, y: -high / 2 + CARD_HEAD, width: w, height: high - CARD_HEAD}, clue), head);
      ring.append(svg("g", {transform: `translate(${x} ${y})`}, g));
      cards[seat] = {g, head, clue};
      g.addEventListener("click", () => G.touch(+seat));
    }
    B.under.insertBefore(ring, B.tail);
    B.under.prepend(hidden);
    B.top.append(shout);
    B.words = {cards, hidden, shout, w, high};
  },

  step(st, e) {
    if (e.kind === "deal") st.size = e;
    if (e.kind === "card") (st.cards = st.cards || {})[e.seat] = e.word;
    if (e.kind === "phase" && e.text.startsWith("Round")) { st.clues = {}; st.shout = null; }
    if (e.kind === "speech") { (st.clues = st.clues || {})[e.seat] = e.speech; st.shout = null; }
    if (e.kind === "death") {
      (st.found = st.found || []).push(e.camp || null);
      if (e.camp) st.known[e.dead[0]] = e.camp;
      st.shout = {seat: e.dead[0], text: e.camp ? ROLE[e.camp].toLowerCase() : "out", bad: e.camp === "civilian"};
    }
    if (e.kind === "guessed") st.shout = {seat: e.seat, text: e.right ? "guessed it!" : "wrong word", bad: !e.right};
    if (e.kind === "end") { st.shout = null; st.cards = Object.fromEntries(Object.entries(e.roles).map(([s, r]) => [s, e.words[r]])); st.known = {...e.roles}; }
  },

  paint(B, st, G, live) {
    const W = B.words, key = (el, k, make) => { if (el.dataset.key !== k) { el.dataset.key = k; el.replaceChildren(...[make()].flat(9)); } };
    B.moon.style.opacity = B.sun.style.opacity = 0;
    const voting = live[0]?.doing === "voting";   // every clue counts now, not the last one alone
    B.bubble.style.display = B.tail.style.display = voting ? "none" : "";
    for (const [seat, c] of Object.entries(W.cards)) {
      const me = G.filtered && +seat === G.me, open = (G.god || st.end || me) && st.cards && seat in st.cards;
      const word = open ? st.cards[seat] : null, camp = open && !me ? (st.roles && G.god ? st.roles[seat] : st.known[seat]) : me ? "own" : "";
      c.g.setAttribute("class", ["wcard", camp || "", st.dead.has(+seat) ? "gone" : "", st.say?.seat === +seat && !voting ? "now" : ""].join(" "));
      key(c.head, open ? "w" + word + camp : "?", () => {
        const x = -W.w / 2, y = -W.high / 2;
        const back = svg("rect", {class: "wband", x, y, width: W.w, height: CARD_HEAD});
        if (!open) return [back, svg("path", {class: "wweave", d: Array.from({length: Math.floor(W.w / 9)}, (_, i) =>
          `M${x + 4.5 + i * 9} ${y + CARD_HEAD / 2 - 4}l4 4l-4 4l-4 -4z`).join("")})];
        const text = word ?? "blank", wide = [...text].reduce((a, ch) => a + (ch > "\u2e80" ? 1 : .56), 0);
        return svg("g", {class: st.end ? "turned" : ""}, back, svg("text", {class: "wword" + (word ? "" : " none"), y: y + CARD_HEAD / 2 + .5,
          style: `font-size:${Math.min(14, (W.w - 10) / wide)}px`}, text));
      });
      if (voting) B.tokens[seat].g.classList.remove("speaking");
      const clue = st.clues?.[seat] || "";
      if (c.clue.textContent !== clue) c.clue.textContent = clue;
      if (me) B.tokens[seat].label(G.seatMap[seat].name, st.known[seat] ? ROLE[st.known[seat]] : G.seatMap[seat].name === "You" ? "" : "you");
    }
    // the undercover side in the middle: a sign for each, struck once found
    const of = st.size, found = st.found || [];
    key(W.hidden, JSON.stringify([of?.under, of?.blanks, found]), () => {
      if (!of) return [];
      const signs = [...Array(of.under).fill("undercover"), ...Array(of.blanks).fill("blank")];
      const left = {undercover: found.filter((c) => c === "undercover").length, blank: found.filter((c) => c === "blank").length};
      return [signs.map((r, i) => {
        const x = TB.c + (i - (signs.length - 1) / 2) * 62, caught = left[r]-- > 0;
        return svg("g", {class: "hid" + (caught ? " caught" : "")}, svg("title", {}, ROLE[r] + (caught ? ", found" : ", not found yet")),
                   iconPath(ROLE_ICON[r], 46, x, TB.c - 8), caught ? svg("path", {class: "strike", d: `M${x - 25} ${TB.c + 17}L${x + 25} ${TB.c - 33}`}) : null);
      }), svg("text", {class: "upile", x: TB.c, y: TB.c + 36}, `among ${G.seats.length}`)];
    });
    key(W.shout, st.shout && !st.end ? st.shout.seat + st.shout.text : "", () => {
      if (!st.shout || st.end) return [];
      const [x, y] = onRay(B.at[st.shout.seat], B.n, TB.seat);
      return svg("g", {transform: `translate(${x} ${y})`}, svg("text", {class: "shout" + (st.shout.bad ? " bad" : "")}, st.shout.text));
    });
  },

  node(e, G) {
    const name = (s) => `${s}号 ${G.seatMap[s]?.name || ""}`;
    if (e.kind === "setup") return h("div", {class: "line secret"}, "Words dealt: ", ["civilian", "undercover", "blank"].map((c) => {
      const seats = Object.keys(e.roles).filter((s) => e.roles[s] === c);
      return seats.length ? h("span", {class: "dealtword " + c}, h("b", {text: e.words[c] ?? "blank card"}), " " + seats.join(", ")) : null;
    }));
    if (e.kind === "card") return G.filtered ? h("div", {class: "line secret"}, e.word ? ["Your word: ", h("b", {class: "myword", text: e.word})]
                                                                                       : "Your card is empty: you are the blank.") : null;
    if (e.kind === "guess") return h("div", {class: "line secret"}, `${name(e.seat)} guesses `, h("b", {text: e.guess || "nothing"}), e.right ? ": right." : ": wrong.",
                                     e.thought ? h("div", {class: "th", text: "⟨" + e.thought + "⟩"}) : null);
  },

  rows(G, seat, votes) {
    const evs = G.events.slice(0, G.idx + 1), said = evs.filter((e) => e.kind === "speech" && e.seat === seat);
    const card = evs.find((e) => e.kind === "card" && e.seat === seat);
    return [["word", card && (G.god || G.filtered) ? card.word ?? "a blank card" : ""],
            ["said", said.map((e) => h("div", {}, h("span", {class: "dim", text: `R${e.round} `}), e.speech))], ...votes];
  },
};
