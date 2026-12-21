"""Intelligence is capability, not character, and belongs to the seat, not the profile.

A seat's `intelligence` (1-5) is set in the lineup (per seat, or the lineup's
default), or "auto" to follow the human player's results (difficulty.py). It
is never described to the model in words (personality limits belong in the
profile's `flaws`). It decides the helper tools: deterministic aids a game
offers (brute-force solvers, ledgers). Each tool sets the lowest intelligence
that gets it and may limit or blur its output below the top level. Results are
computed by the game and put in the player's view, so they work on every provider.

Thinking effort does not follow intelligence: every AI player uses
DEFAULT_EFFORT, because the levels mean something different on each model and
tuning them per model costs too much. A seat may still pin `effort`.
"""

from __future__ import annotations

import random

EFFORTS = ["low", "medium", "high", "xhigh", "max"]
DEFAULT_EFFORT = "medium"
DEFAULT_INTELLIGENCE = 3


def check_intelligence(v, where: str, allow_auto: bool = True):
    if v is None or (allow_auto and v == "auto"):
        return v
    if isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 5:
        return v
    raise ValueError(f"{where}: intelligence must be 1-5" + (' or "auto"' if allow_auto else "") + f", got {v!r}")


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
    return ("# Your aids\nDeterministic tools computed for you from facts you know. Trust them as far as they say."
            " They read hard facts and what players declared aloud, never the meaning of speeches.\n\n" + "\n\n".join(parts))
