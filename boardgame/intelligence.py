"""Intelligence is capability, not character, and belongs to the seat, not the profile.

A seat's `intelligence` (1-5) is set in the lineup (per seat, or the lineup's
default), or "auto" to follow the human player's results (difficulty.py). It
is never described to the model in words (personality limits belong in the
profile's `flaws`). It sets two things:

1. Thinking: each provider maps intelligence 1-5 onto a thinking level with
   its `thinking` list in providers.toml (default low, medium, high, xhigh,
   max; "none" sends nothing). A seat may pin `effort` instead.
2. Helper tools: deterministic aids a game offers (brute-force solvers,
   ledgers). Each tool sets the lowest intelligence that gets it and may
   limit or blur its output below the top level. Results are computed by the
   game and put in the player's view, so they work on every provider.
"""

from __future__ import annotations

import random

EFFORTS = ["low", "medium", "high", "xhigh", "max"]
THINKING = [*EFFORTS, "none"]   # what a provider's `thinking` list may hold
DEFAULT_INTELLIGENCE = 3


def effort_for(intelligence: int | None, thinking: list[str] | None = None) -> str | None:
    """The thinking level for an intelligence, through a provider's table (None = send nothing)."""
    if intelligence is None:
        return None
    table = thinking or EFFORTS
    e = table[max(1, min(5, intelligence)) - 1]
    return None if e == "none" else e


def check_thinking(thinking, where: str) -> list[str] | None:
    if thinking is None:
        return None
    if not (isinstance(thinking, list) and len(thinking) == 5 and all(t in THINKING for t in thinking)):
        raise ValueError(f"{where}: thinking must list 5 levels (intelligence 1-5), each one of "
                         f"{', '.join(THINKING)}; got {thinking!r}")
    return thinking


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
