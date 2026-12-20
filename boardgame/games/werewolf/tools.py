"""Deterministic aids for 狼人杀, unlocked by intelligence.

  Vote ledger    int 2: the latest vote round only · int 3+: every round
  Claim tracker  int 3: who claimed what, aloud     · int 4+: plus the contradictions
  World solver   int 4: rough, noisy percentages    · int 5: exact
  (int 1 gets no aids)

The claim tracker reads the structured "claim" a speech carries (a role, seer
checks, a witch's save), never the speech's wording. It holds the claims
against each other, against deaths (a seer checks one living player a
night) and against proven roles, and, with the player's own secrets, against
what that player knows for sure.

The solver brute-forces every way the hidden roles could be dealt that fits
the hard facts this player holds: their own role, wolf teammates, seer
results, public hunter reveals, and the fact that the game has not ended
(every side still has someone alive). It reads no speeches; claims are
lies until proven, so they are left to the model.
"""

from __future__ import annotations

import random
import re

from ...intelligence import Tool
from .rules import GODS, GUARD, HUNTER, ROLE_NAMES, SEER, VILLAGER, WITCH, WOLF

W, V, G = "W", "V", "G"


def role_class(role: str) -> str:
    return W if role == WOLF else (G if role in GODS else V)


class VoteLedger(Tool):
    name = "Vote ledger"
    summary = "every ballot so far, by round"
    min_intelligence = 2

    def run(self, game, seat, intelligence, rng):
        rounds = game.vote_log if intelligence >= 3 else game.vote_log[-1:]
        if not rounds:
            return None
        lines = []
        for r in rounds:
            ballots = " ".join(f"{v}→{'弃' if c is None else c}" for v, c in sorted(r["ballots"].items()))
            lines.append(f"- {r['label']}: {ballots}")
        if intelligence < 3 and len(game.vote_log) > 1:
            lines.append("(only the latest round; you lose track of older ones)")
        return "\n".join(lines)


class WorldSolver(Tool):
    name = "World solver"
    summary = "brute-force role odds from hard facts"
    min_intelligence = 4

    def run(self, game, seat, intelligence, rng):
        fixed, banned = self.facts(game, seat)
        key = (seat, tuple(sorted(fixed.items())), tuple(sorted((s, tuple(sorted(b))) for s, b in banned.items())),
               frozenset(game.confirmed_alive))
        cache = game.__dict__.setdefault("_solver_cache", {})
        if key not in cache:
            cache[key] = self.count(game, fixed, banned)
        total, hits = cache[key]
        if total == 0:
            return None
        return self.report(game, seat, intelligence, rng, fixed, total, hits)

    @staticmethod
    def count(game, fixed, banned):
        counts = {W: 0, V: 0, G: 0}
        for r in game.role.values():
            counts[role_class(r)] += 1
        for c in fixed.values():
            counts[c] -= 1
        unknown = [s for s in sorted(game.players) if s not in fixed]
        alive = game.confirmed_alive
        has_v = counts[V] + sum(c == V for c in fixed.values()) > 0

        total = 0
        hits = {s: {W: 0, V: 0, G: 0} for s in unknown}
        assign = dict(fixed)

        def ongoing():
            seen = {assign[s] for s in alive}
            return W in seen and G in seen and (V in seen or not has_v)

        def rec(i, left):
            nonlocal total
            if i == len(unknown):
                if ongoing():
                    total += 1
                    for s in unknown:
                        hits[s][assign[s]] += 1
                return
            s = unknown[i]
            for c in (W, V, G):
                if left[c] and c not in banned.get(s, ()):
                    left[c] -= 1
                    assign[s] = c
                    rec(i + 1, left)
                    left[c] += 1
            assign.pop(s, None)

        rec(0, dict(counts))
        return total, hits

    @staticmethod
    def report(game, seat, intelligence, rng, fixed, total, hits):
        mine = role_class(game.role[seat])
        target = G if mine == W else W          # wolves hunt gods; the good side hunts wolves
        word = "god" if target == G else "wolf"
        odds = {}
        for s in sorted(game.players):
            if s == seat:
                continue
            if s in fixed:
                odds[s] = 100.0 if fixed[s] == target else 0.0
            else:
                odds[s] = 100.0 * hits[s][target] / total
        exact = intelligence >= 5
        if not exact:
            for s in odds:
                odds[s] = min(100.0, max(0.0, odds[s] + rng.gauss(0, 15)))
                odds[s] = round(odds[s] / 10) * 10
        dead = set(game.players) - game.alive
        cells = [f"{s}号{'†' if s in dead else ''} {odds[s]:.0f}%" for s in odds]
        head = (f"{total} deals of the hidden roles fit your facts. Chance each player is a {word}"
                + (":" if exact else " (rough: blurred by up to ±20 points, may mislead):"))
        out = [head, "  " + " · ".join(cells)]
        if exact:
            sure = [s for s, p in odds.items() if p == 100 and s not in dead]
            clear = [s for s, p in odds.items() if p == 0 and s not in dead and s not in fixed]
            if sure:
                out.append(f"Certainly {word}: " + ", ".join(f"{s}号" for s in sure))
            if clear and target == W:
                out.append("Certainly not wolves (by deduction): " + ", ".join(f"{s}号" for s in clear))
        out.append("(† = dead)")
        return "\n".join(out)

    @staticmethod
    def facts(game, seat):
        """Seats whose class this player knows for sure, and classes ruled out for others."""
        fixed = {seat: role_class(game.role[seat])}
        banned: dict[int, set] = {}
        if game.role[seat] == WOLF:   # wolves know each other, so everyone else is good
            for s in game.players:
                if game.role[s] == WOLF:
                    fixed[s] = W
                elif s != seat:
                    banned[s] = {W}
        for s, is_wolf in game.seer_facts.get(seat, {}).items():
            if is_wolf:
                fixed[s] = W
            else:
                banned.setdefault(s, set()).add(W)
        for s, role in game.revealed.items():
            fixed[s] = role_class(role)
        return fixed, banned


# ── claims ───────────────────────────────────────────────────────────
CLAIM_ROLES = {SEER, WITCH, HUNTER, GUARD, VILLAGER}
_ROLE_WORDS = {"seer": SEER, "预言家": SEER, "预": SEER, "witch": WITCH, "女巫": WITCH, "hunter": HUNTER, "猎人": HUNTER,
               "guard": GUARD, "守卫": GUARD, "villager": VILLAGER, "平民": VILLAGER, "村民": VILLAGER, "民": VILLAGER}
_WOLF_WORDS = {"wolf", "werewolf", "bad", "evil", "查杀", "狼", "狼人"}
_GOOD_WORDS = {"good", "innocent", "金水", "好人", "好"}
SHORT = {SEER: "Seer", WITCH: "Witch", HUNTER: "Hunter", GUARD: "Guard", VILLAGER: "Villager"}


def _result(v) -> str | None:
    v = str(v).strip().lower()
    if v in _WOLF_WORDS:
        return "wolf"
    if v in _GOOD_WORDS:
        return "good"
    return None


def parse_claim(value, seats: set[int]) -> dict | None:
    """Normalize a claim: {"role": "seer", "checks": {5: "wolf"}, "saved": [3]}, from a dict or a typed line
    ("seer 5:wolf 2:good", "预言家 5查杀 2金水", "witch saved 3"). Anything unreadable is dropped, not guessed."""
    if not value:
        return None
    out: dict = {"checks": {}, "saved": []}
    if isinstance(value, dict):
        role = _ROLE_WORDS.get(str(value.get("role") or "").strip().lower())
        checks = value.get("checks") or {}
        if isinstance(checks, list):   # [{"seat": 5, "result": "wolf"}] or [[5, "wolf"]]
            checks = {(c.get("seat") if isinstance(c, dict) else c[0]): (c.get("result") if isinstance(c, dict) else c[1])
                      for c in checks if isinstance(c, (dict, list, tuple)) and len(c) >= 2}
        for k, v in (checks.items() if isinstance(checks, dict) else []):
            m = re.search(r"\d+", str(k))
            r = _result(v)
            if m and int(m.group()) in seats and r:
                out["checks"][int(m.group())] = r
        saved = value.get("saved")
        for x in (saved if isinstance(saved, list) else [saved] if saved is not None else []):
            m = re.search(r"\d+", str(x))
            if m and int(m.group()) in seats:
                out["saved"].append(int(m.group()))
    else:
        text = str(value).strip().lower()
        role = next((r for w, r in sorted(_ROLE_WORDS.items(), key=lambda x: -len(x[0])) if w in text), None)
        for m in re.finditer(r"(\d+)\s*(?:号)?\s*[:=]?\s*(wolf|werewolf|bad|good|innocent|查杀|金水|狼人|狼|好人|好)", text):
            if int(m.group(1)) in seats:
                out["checks"][int(m.group(1))] = _result(m.group(2))
        m = re.search(r"(?:saved?|救了?|银水)\s*(\d+)|(\d+)\s*号?\s*(?:银水)", text)
        if m and int(m.group(1) or m.group(2)) in seats:
            out["saved"].append(int(m.group(1) or m.group(2)))
    out["role"] = role
    if role not in CLAIM_ROLES:
        out["role"] = None
    if out["checks"] and out["role"] is None:
        out["role"] = SEER   # announcing check results is a seer claim
    if out["saved"] and out["role"] is None:
        out["role"] = WITCH
    if not out["role"]:
        return None
    if out["role"] != SEER:
        out["checks"] = {}
    if out["role"] != WITCH:
        out["saved"] = []
    return out


def describe_claim(c: dict | None) -> str:
    if not c:
        return ""
    bits = [f"{t}号 {'查杀' if r == 'wolf' else '金水'}" for t, r in sorted(c.get("checks", {}).items())]
    bits += [f"{t}号 银水 (saved)" for t in c.get("saved", [])]
    return SHORT[c["role"]] + (": " + ", ".join(bits) if bits else "")


class ClaimTracker(Tool):
    name = "Claim tracker"
    summary = "role claims declared aloud, held against deaths, proven roles and your own secrets"
    min_intelligence = 3

    def run(self, game, seat, intelligence, rng):
        if not game.claims:
            return None
        dead = set(game.players) - game.alive
        lines = ["Declared aloud so far (claims can be lies):"]
        for s, c in sorted(game.claims.items()):
            if not c["role"]:
                continue
            hist = " → ".join(f"{SHORT[r]} (Day {d})" for r, d in c["roles"])
            bits = [f"{t}号 {'查杀' if r == 'wolf' else '金水'}" for t, (r, _) in sorted(c["checks"].items())]
            bits += [f"saved {t}号" for t in sorted(c["saved"])]
            lines.append(f"- {s}号{'†' if s in dead else ''} claims {hist}" + (": " + ", ".join(bits) if bits else ""))
        if intelligence >= 4:
            issues = self.contradictions(game, seat)
            lines.append("Contradictions:" if issues else "Contradictions: none found.")
            lines += [f"- {i}" for i in issues]
        lines.append("(† = dead)")
        return "\n".join(lines)

    @staticmethod
    def contradictions(game, seat) -> list[str]:
        out = []
        claims = {s: c for s, c in game.claims.items() if c["role"]}
        mine = game.role[seat]

        # 1. more claimants than the role has seats (the composition is public)
        by_role: dict[str, list[int]] = {}
        for s, c in claims.items():
            by_role.setdefault(c["role"], []).append(s)
        for role, seats in sorted(by_role.items()):
            n = game.role_counts.get(role, 0)
            if len(seats) > n:
                who = ", ".join(f"{s}号" for s in sorted(seats))
                out.append(f"{len(seats)} players claim {SHORT[role]} ({who}) but there "
                           + (f"is {n}" if n == 1 else f"are {n}") + f": at least {len(seats) - n} lying.")

        for s, c in sorted(claims.items()):
            # 2. a claimant changed role, or flipped a result
            if len(c["roles"]) > 1:
                out.append(f"{s}号 changed their claim: " + " → ".join(SHORT[r] for r, _ in c["roles"]) + ".")
            for t, old, new, d in c.get("flips", []):
                out.append(f"{s}号 called {t}号 {'查杀' if old == 'wolf' else '金水'}, then {'查杀' if new == 'wolf' else '金水'} on Day {d}.")
            # 3. a claim against a proven role
            if c["role"] in game.revealed.values() and game.revealed.get(s) != c["role"] \
                    and game.role_counts.get(c["role"], 0) == 1:
                out.append(f"{s}号 claims {SHORT[c['role']]}, but that role was proven on another player.")
            if c["role"] != SEER:
                continue
            for t, (r, _) in sorted(c["checks"].items()):
                if t == s:
                    out.append(f"{s}号 reports a check on themself: a seer cannot check themself.")
                proven = game.revealed.get(t)
                if proven and (proven == WOLF) != (r == "wolf"):
                    out.append(f"{s}号 called {t}号 {'查杀' if r == 'wolf' else '金水'}, but {t}号 was proven"
                               f" {SHORT.get(proven, 'a werewolf') if proven != WOLF else 'a werewolf'}.")
            # 4. checks against deaths: one check a night, only on the living, only nights the claimant lived
            nights_alive = game.death_day.get(s, game.day)
            deadlines = sorted(min(d, game.death_day.get(t, d), nights_alive) for t, (_, d) in c["checks"].items())
            for i, dl in enumerate(deadlines, start=1):
                if i > dl:
                    out.append(f"{s}号 reports {len(deadlines)} checks, more than the nights allow: a seer checks one"
                               f" living player a night, and some were already dead.")
                    break

        # 5. seer claimants who disagree about a player
        seers = [s for s, c in claims.items() if c["role"] == SEER]
        for i, a in enumerate(seers):
            for b in seers[i + 1:]:
                for t in sorted(set(claims[a]["checks"]) & set(claims[b]["checks"])):
                    if claims[a]["checks"][t][0] != claims[b]["checks"][t][0]:
                        out.append(f"{a}号 and {b}号 disagree on {t}号: one of them is not the Seer.")

        # 6. what only this player knows
        wolves = {s for s in game.players if game.role[s] == WOLF}
        for s, c in sorted(claims.items()):
            if s == seat:
                continue
            if c["role"] == mine and game.role_counts.get(mine, 0) == 1 and mine != VILLAGER:
                out.append(f"You know: {s}号 claims your role, {SHORT[mine]}, so {s}号 is lying.")
                continue
            if c["role"] != SEER:
                continue
            for t, (r, _) in sorted(c["checks"].items()):
                if t == seat and mine != WOLF and r == "wolf":
                    out.append(f"You know: {s}号 called you 查杀 and you are good, so {s}号 is not the Seer.")
                elif mine == WOLF and (t in wolves) != (r == "wolf"):
                    note = " (your teammate's fake claim)" if s in wolves else ""
                    out.append(f"You know: {s}号 called {t}号 {'查杀' if r == 'wolf' else '金水'}, which is false,"
                               f" so {s}号 is not the Seer{note}.")
                elif mine == SEER and t in game.seer_facts.get(seat, {}) and game.seer_facts[seat][t] != (r == "wolf"):
                    out.append(f"You know: {s}号's result on {t}号 contradicts your own check.")
        return out


TOOLS = [VoteLedger(), ClaimTracker(), WorldSolver()]
