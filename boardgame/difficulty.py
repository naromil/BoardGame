"""Auto intelligence: AI seats set to "auto" play at a level that follows the human.

One level per game (1.0-5.0, starting at 3), kept in state/difficulty.json
(git-ignored). After each finished game that had a human seat and at least
one "auto" seat, the level steps up half a point when the human's side won
and down when it lost: a staircase. The step down is smaller the fewer games
an even player would win (`share`: a half between two sides, a quarter among
four who each play alone), so over many games the human wins about their fair
share. Seats use the level rounded half up. With several humans it follows the
first one, who runs the table.
"""

from __future__ import annotations

import json
import threading

from . import config

STATE = config.ROOT / "state" / "difficulty.json"
START, STEP, LOW, HIGH = 3.0, 0.5, 1.0, 5.0
_lock = threading.Lock()


def _read() -> dict:
    try:
        return json.loads(STATE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def level(game: str) -> float:
    return float(_read().get(game, {}).get("level", START))


def intelligence(game: str) -> int:
    return int(level(game) + 0.5)


def record(game: str, human_won: bool, share: float = 0.5) -> tuple[float, float]:
    """Move the level after a game; returns (before, after)."""
    move = STEP if human_won else -STEP * share / (1 - share)
    with _lock:
        data = _read()
        g = data.setdefault(game, {"level": START, "games": 0, "human_wins": 0})
        before = float(g.get("level", START))
        after = min(HIGH, max(LOW, round(before + move, 3)))
        g.update(level=after, games=g.get("games", 0) + 1, human_wins=g.get("human_wins", 0) + (1 if human_won else 0))
        STATE.parent.mkdir(exist_ok=True)
        STATE.write_text(json.dumps(data, indent=2) + "\n")
        return before, after


def summary() -> dict:
    out = {}
    for game, g in _read().items():
        out[game] = {"level": g.get("level", START), "games": g.get("games", 0), "human_wins": g.get("human_wins", 0),
                     "intelligence": int(float(g.get("level", START)) + 0.5)}
    return out
