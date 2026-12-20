"""Intelligence is capability, not character.

An AI player's `intelligence` (1-5) sets two things, and is never described to
the model in words (personality limits belong in the profile's `flaws`):

1. Thinking effort: 1..5 → low, medium, high, xhigh, max. Each provider maps
   that onto what it supports (see providers.py); a profile may pin `effort`.
2. Helper tools: deterministic aids a game offers (brute-force solvers,
   ledgers). Each tool sets the lowest intelligence that gets it and may
   limit or blur its output below the top level. Results are computed by the
   game and put in the player's view, so they work on every provider.
"""

from __future__ import annotations

import random

EFFORTS = ["low", "medium", "high", "xhigh", "max"]


def effort_for(intelligence: int | None) -> str | None:
    if intelligence is None:
        return None
    return EFFORTS[max(1, min(5, intelligence)) - 1]


class Tool:
    """A deterministic aid. Subclasses set name/summary/min_intelligence and implement `run`."""

    name = "tool"
    summary = ""
    min_intelligence = 1

    def run(self, game, seat: int, intelligence: int, rng: random.Random) -> str | None:
        """Return the tool's report for this player now, or None when it has nothing to say."""
        raise NotImplementedError


def run_tools(tools: list[Tool], game, seat: int, intelligence: int | None, rng: random.Random) -> str:
    """The aids block for one player: every tool their intelligence unlocks, in order."""
    if intelligence is None:
        return ""
    parts = []
    for t in tools:
        if intelligence < t.min_intelligence:
            continue
        out = t.run(game, seat, intelligence, rng)
        if out:
            parts.append(f"## {t.name}\n{out}")
    if not parts:
        return ""
    return ("# Your aids\nDeterministic tools computed for you from facts you know. Trust them as far as they say;"
            " they do not read speeches.\n\n" + "\n\n".join(parts))
