/* The round table drawn as an object: wood, felt and turned tokens, plus the icon set.
   Shared by the game page and the lineup editor. */
"use strict";

// ── icons: 24×24 strokes, drawn from what each thing does ──────────
const ICONS = {
  wolf: "M6 3C8 9 7.500 15 4 21M13 2C14 9 13 16 10 22M20 3C20 9 19 15 16 20",
  seer: "M12 3a7 7 0 1 0 .01 0M8.500 8.500A4 4 0 0 1 11 6.200M7.500 17L5.500 21H18.500L16.500 17",
  witch: "M9.500 3H14.500M10.800 3V9L5.500 18.500A1.700 1.700 0 0 0 7 21H17A1.700 1.700 0 0 0 18.500 18.500L13.200 9V3M8 15H16",
  hunter: "M12 5a7 7 0 1 0 .01 0M12 2V8M12 16V22M2 12H8M16 12H22",
  guard: "M12 2.500L20 5.500V12C20 17 16 20 12 22C8 20 4 17 4 12V5.500Z",
  villager: "M3 11.500L12 4L21 11.500M6 9.500V20.500H18V9.500M10 20.500V14.500H14V20.500",
  skull: "M8 17.500A8 8 0 1 1 16 17.500V21H8ZM9 11V12M15 11V12M12 21V18.500",
  shot: "M12 5a7 7 0 1 0 .01 0M12 2V8M12 16V22M2 12H8M16 12H22",
  mask: "M2.500 8.500C6 6.500 9 7 12 9C15 7 18 6.500 21.500 8.500C21.500 13.500 19.500 16.500 16.500 16.500C14.500 16.500 13.500 14.500 12 14.500C10.500 14.500 9.500 16.500 7.500 16.500C4.500 16.500 2.500 13.500 2.500 8.500ZM6 11.500C7.300 10.700 8.700 10.900 9.700 12.200M18 11.500C16.700 10.700 15.300 10.900 14.300 12.200",
  abstain: "M5 5H19V19H5Z",
  play: "!M7 4L20 12L7 20Z",
  pause: "!M6 4H10V20H6ZM14 4H18V20H14Z",
  close: "M5 5L19 19M19 5L5 19",
  plus: "M12 4V20M4 12H20",
};
const ROLE_ICON = {wolf: "wolf", seer: "seer", witch: "witch", hunter: "hunter", guard: "guard", villager: "villager"};
const ACT = {   // night (and hunter) actions: icon, colour class, words
  kill: ["wolf", "a-kill", "attacked by the wolves"], check: ["seer", "a-check", "checked by the seer"],
  save: ["witch", "a-save", "saved by the witch"], poison: ["skull", "a-poison", "poisoned by the witch"],
  guard: ["guard", "a-guard", "guarded"], shoot: ["shot", "a-kill", "shot by the hunter"],
};

function iconPath(name, size, x = 0, y = 0) {
  const d = ICONS[name], solid = d[0] === "!", k = size / 24;
  return svg("path", {class: solid ? "ico solid" : "ico", d: solid ? d.slice(1) : d,
                      transform: `translate(${x - size / 2} ${y - size / 2}) scale(${k})`});
}
const icon = (name, size = 14) =>
  svg("svg", {class: "icon", width: size, height: size, viewBox: "0 0 24 24", "aria-hidden": "true"}, iconPath(name, 24, 12, 12));
function iconButton(name, label, onClick, cls = "ghost") {
  return h("button", {class: "ib " + cls, type: "button", title: label, "aria-label": label, on: {click: onClick}}, icon(name));
}

// ── geometry ───────────────────────────────────────────────────────
const TB = {size: 760, c: 380, felt: 216, seat: 284, r: 38};
const seatAngle = (i, n) => -Math.PI / 2 + (i * 2 * Math.PI) / n;
/** A point on the ray from the table's centre to seat i, `d` units out, `t` units sideways. */
function onRay(i, n, d, t = 0) {
  const a = seatAngle(i, n);
  return [TB.c + d * Math.cos(a) - t * Math.sin(a), TB.c + d * Math.sin(a) + t * Math.cos(a)];
}

function grad(kind, id, attrs, stops) {
  return svg(kind + "Gradient", {id, ...attrs}, stops.map(([o, cls]) => svg("stop", {offset: o, class: cls})));
}

/** Draws the empty table. `under` holds lines on the felt, `over` marks lying on it, `top` what covers the tokens. */
function drawTable() {
  const {size, c, felt} = TB;
  const g = () => svg("g", {});
  const under = g(), tokens = g(), over = g(), top = g(), corner = g();
  const spokes = Array.from({length: 24}, (_, i) => {   // the inlay between felt and wood
    const a = (i * Math.PI) / 12, p = (r) => `${c + r * Math.cos(a)} ${c + r * Math.sin(a)}`;
    return `M${p(felt + 5)}L${p(felt + (i % 6 ? 11 : 18))}`;
  }).join("");
  const s = svg("svg", {viewBox: `0 0 ${size} ${size}`, class: "table"},
    svg("defs", {},
      grad("radial", "gFloor", {cx: "50%", cy: "46%", r: "70%"}, [[0, "s-floor1"], [1, "s-floor2"]]),
      grad("radial", "gFelt", {cx: "50%", cy: "42%", r: "62%"}, [[0, "s-felt1"], [.65, "s-felt2"], [1, "s-felt3"]]),
      grad("linear", "gWood", {x1: 0, y1: 0, x2: .25, y2: 1}, [[0, "s-wood1"], [.5, "s-wood2"], [1, "s-wood3"]]),
      grad("linear", "gEdge", {x1: 0, y1: 0, x2: 0, y2: 1}, [[0, "s-edge1"], [1, "s-edge2"]]),
      grad("radial", "gCoin", {cx: "38%", cy: "30%", r: "80%"}, [[0, "s-coin1"], [1, "s-coin2"]]),
      grad("radial", "gWolf", {cx: "38%", cy: "30%", r: "80%"}, [[0, "s-wolf1"], [1, "s-wolf2"]]),
      grad("linear", "gBrass", {x1: 0, y1: 0, x2: .4, y2: 1}, [[0, "s-brass1"], [1, "s-brass2"]]),
      grad("radial", "gSpot", {}, [[0, "s-spot1"], [1, "s-spot2"]]),
      grad("radial", "gNight", {cx: "50%", cy: "50%", r: "72%"}, [[0, "s-night1"], [1, "s-night2"]]),
      svg("pattern", {id: "pFelt", width: 5, height: 5, patternUnits: "userSpaceOnUse", patternTransform: "rotate(38)"},
        svg("path", {class: "weave", d: "M0 1H5M1 0V5"})),
      svg("pattern", {id: "pWood", width: 90, height: 14, patternUnits: "userSpaceOnUse", patternTransform: "rotate(-14)"},
        svg("path", {class: "grain", d: "M0 3Q22 0 45 3T90 3M0 8Q30 11 52 8T90 8M0 12Q18 10 40 12T90 12"}))),
    svg("rect", {width: size, height: size, fill: "url(#gFloor)"}),
    svg("ellipse", {class: "tshadow", cx: c, cy: c + 16, rx: felt + 40, ry: felt + 36}),
    svg("circle", {cx: c, cy: c, r: felt + 32, fill: "url(#gWood)"}),
    svg("circle", {cx: c, cy: c, r: felt + 32, fill: "url(#pWood)"}),
    svg("circle", {cx: c, cy: c, r: felt + 31, fill: "none", stroke: "url(#gEdge)", "stroke-width": 2}),
    svg("path", {class: "inlay", d: spokes}),
    svg("circle", {class: "inlay", cx: c, cy: c, r: felt + 4}),
    svg("circle", {cx: c, cy: c, r: felt, fill: "url(#gFelt)"}),
    svg("circle", {cx: c, cy: c, r: felt, fill: "url(#pFelt)"}),
    svg("circle", {class: "feltline", cx: c, cy: c, r: felt - 12}),
    svg("rect", {class: "nightfall", width: size, height: size, fill: "url(#gNight)"}),
    under, tokens, over, top, corner);
  return {svg: s, under, tokens, over, top, corner};
}

/** One player's token with a name plate. Its group sits at 0,0 and is moved with `moveTo`. */
function drawToken({name, human}) {
  const r = TB.r;
  const num = svg("text", {class: "num"});
  const nm = svg("text", {class: "nm", y: r + 17}, name);
  const role = svg("text", {class: "role", y: r + 32});
  const plate = svg("rect", {class: "plate", y: r + 4});
  const medal = svg("g", {class: "medal"});
  const tip = svg("title", {});
  const g = svg("g", {class: "seat" + (human ? " human" : ""), tabindex: 0, role: "button"}, tip,
    svg("circle", {class: "spot", r: 92, fill: "url(#gSpot)"}),
    svg("ellipse", {class: "cshadow", cy: 7, rx: r + 3, ry: r + 1}),
    svg("circle", {class: "ring", r: r + 7}),
    svg("g", {class: "coin"},
      svg("circle", {class: "rimc", r}), svg("circle", {class: "disc", r: r - 4}), svg("circle", {class: "groove", r: r - 9}),
      num, medal, svg("path", {class: "slash", d: "M-25 25L25 -25", pathLength: 1})),
    svg("g", {class: "nameplate"}, plate, nm, role));
  const token = {g, nm, role, medal,
    number(n) { num.textContent = n; },
    tip(text) { if (tip.textContent !== text) tip.textContent = text; },
    label(name, roleText) {
      nm.textContent = name; role.textContent = roleText;
      const wide = (t, k) => [...t].reduce((a, ch) => a + (ch > "\u2e80" ? 1.9 : 1) * k, 0);
      const w = Math.max(52, wide(name, 8.2) + 18, wide(roleText, 8.4) + 16);
      for (const [k, v] of Object.entries({x: -w / 2, width: w, height: roleText ? 34 : 20})) plate.setAttribute(k, v);
    },
    moveTo([x, y]) { g.style.transform = `translate(${x}px, ${y}px)`; },
    role_(r) {   // the small medallion with the role's sign
      if (medal.dataset.r === (r || "")) return;
      medal.dataset.r = r || "";
      medal.replaceChildren(...(r ? [svg("circle", {cx: -28, cy: -26, r: 14}), iconPath(ROLE_ICON[r], 17, -28, -26)] : []));
    }};
  token.label(name, "");
  return token;
}

/** Pointer position in table units. */
function tablePoint(s, e) {
  const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(s.getScreenCTM().inverse());
  return [p.x, p.y];
}
