"""Deterministic aids for 狼人杀, unlocked by intelligence.

  Vote ledger    int 2: the latest vote round only · int 3+: every round
  World solver   int 4: rough, noisy percentages    · int 5: exact
  (int 1 gets no aids)

The solver brute-forces every way the hidden roles could be dealt that fits
the hard facts this player holds: their own role, wolf teammates, seer
results, public hunter reveals, and the fact that the game has not ended
(every side still has someone alive). It reads no speeches; claims are
lies until proven, so they are left to the model.
"""

from __future__ import annotations

import random

from ...intelligence import Tool
from .rules import GODS, WOLF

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


TOOLS = [VoteLedger(), WorldSolver()]
