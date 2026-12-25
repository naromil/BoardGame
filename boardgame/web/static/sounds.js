/* What the table sounds like. Made on the spot: no files, no library.
   One motif in D for everything (D and A, with F between): it rises when you are asked, falls when someone dies,
   sounds alone and low when night comes, and votes climb its scale. Wood is what touches the table and what calls
   you, bronze what befalls everyone. Each sound comes from its player's side, one at a time: a new one lets the
   last fade. The materials, the width and the loudness were chosen by ear (2026-12-24). */
"use strict";

const Sounds = (() => {
  const WIDTH = .6, LOUDNESS = .6;
  const HOLD = {card: .12, vote: .14, turn: .6, death: 2, night: 1.8};     // seconds before the next sound may start
  const TRIM = {card: .82, vote: .95, turn: .98, death: .8, night: .58};   // evens out how loud they are
  const SCALE = [0, 3, 5, 7, 10];                                          // D F G A C
  const hz = (semi) => 146.83 * 2 ** (semi / 12);                          // from D3
  const climb = (i) => SCALE[i % 5] + 12 * Math.floor(i / 5);

  let ctx = null, out = null, last = null, free = 0;

  // ── one struck note ──
  function env(to, t, peak, attack, decay) {
    const g = ctx.createGain();
    g.gain.setValueAtTime(0, t);
    g.gain.linearRampToValueAtTime(peak, t + attack);
    g.gain.exponentialRampToValueAtTime(peak * .001, t + attack + decay);
    g.connect(to);
    return g;
  }
  function tone(to, t, f, peak, decay, fall = 0) {
    const o = ctx.createOscillator();
    o.frequency.setValueAtTime(f, t);
    if (fall) o.frequency.exponentialRampToValueAtTime(fall, t + .05);
    o.connect(env(to, t, peak, .002, decay));
    o.start(t); o.stop(t + decay + .022);
  }
  let hiss;
  /** A short brush of noise, its pitch falling. */
  function noise(to, t, from, end, q, peak, decay) {
    if (!hiss) {
      hiss = ctx.createBuffer(1, ctx.sampleRate / 2, ctx.sampleRate);
      const d = hiss.getChannelData(0);
      for (let i = 0, s = 7; i < d.length; i++) { s = (s * 16807) % 2147483647; d[i] = s / 1073741824 - 1; }
    }
    const b = ctx.createBufferSource(), f = ctx.createBiquadFilter();
    b.buffer = hiss; f.type = "bandpass"; f.Q.value = q;
    f.frequency.setValueAtTime(from, t); f.frequency.exponentialRampToValueAtTime(end, t + decay);
    b.connect(f); f.connect(env(to, t, peak, .001, decay));
    b.start(t); b.stop(t + decay + .03);
  }
  const modes = (to, t, f, peak, list) => list.forEach(([ratio, gain, decay]) => tone(to, t, f * ratio, peak * gain, decay));
  function wood(to, t, f, peak, long = 1) {
    noise(to, t, 2600, 1200, 1.2, peak * .5, .018);
    modes(to, t, f, peak, [[1, 1, .16 * long], [2.57, .42, .08 * long], [4.95, .2, .04 * long]]);
  }
  const bronze = (to, t, f, peak, long) => modes(to, t, f, peak, [[.5, .35, 2.6 * long], [1, 1, 1.9 * long], [1.004, .5, 1.9 * long],
    [1.2, .3, 1.2 * long], [2, .38, .9 * long], [3.01, .2, .5 * long], [4.17, .12, .28 * long]]);

  const STRIKE = {
    card(to, t) { noise(to, t, 2100, 620, .8, 1.15, .06); tone(to, t, 150, .5, .07, 90); },
    vote(to, t, i) { wood(to, t, hz(12 + climb(i)), .62); },
    turn(to, t) { wood(to, t, hz(12), .6); wood(to, t + .17, hz(19), .66, 1.3); },
    death(to, t) { bronze(to, t, hz(7), .24, .5); bronze(to, t + .42, hz(3), .25, .6); bronze(to, t + .92, hz(0), .3, 1.1); },
    night(to, t) { bronze(to, t, hz(-5), .4, 2); },
  };

  // a browser makes no sound before someone has touched the page
  function wake() {
    ctx ??= new AudioContext();
    if (ctx.state !== "running") ctx.resume();
  }
  for (const ev of ["click", "keydown"]) document.addEventListener(ev, wake, {capture: true, passive: true});

  /** Plays a sound after those already waiting. `side` runs from -1 (left) to 1 (right), `i` counts the votes before this
      one, `lag` waits for the picture to land and `hold` keeps the next sound back, both in seconds. */
  function play(name, {side = 0, i = 0, lag = 0, hold = HOLD[name]} = {}) {
    if (!on() || ctx?.state !== "running") return;
    const t = Math.max(ctx.currentTime + lag, free) + .005;
    free = t + hold;
    if (!out) { out = ctx.createGain(); out.gain.value = LOUDNESS; out.connect(ctx.destination); }
    last?.setTargetAtTime(0, t, .05);
    const g = ctx.createGain(), p = ctx.createStereoPanner();
    g.gain.value = TRIM[name]; p.pan.value = side * WIDTH;
    g.connect(p); p.connect(out);
    STRIKE[name](g, t, i);
    last = g.gain;
  }
  /** How many seconds of sounds are still waiting. */
  const behind = () => ctx ? free - ctx.currentTime : 0;
  /** Lets everything fade, what is still waiting included. */
  function hush() {
    out?.gain.setTargetAtTime(0, ctx.currentTime, .05);
    out = last = null; free = 0;
  }
  const on = () => keep.get("sound") !== false;
  function set(yes) {
    keep.set("sound", yes ? null : false);
    if (yes) play("turn"); else hush();
  }
  return {play, behind, hush, on, set};
})();
