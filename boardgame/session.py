"""One place that turns a lineup into a running game: used by the CLI and the GUI."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import config
from .games import get_game
from .narrator import Diverged, GameStopped, Narrator, append_to
from .players import Replayed

LOGS = config.ROOT / "logs"


@dataclass
class Session:
    id: str
    lineup_name: str
    lineup: dict
    seed: int
    log_path: Path
    players: list
    narrator: Narrator
    game: object
    result: dict | None = None
    error: str = ""
    done: bool = False
    meta: dict = field(default_factory=dict)

    def run(self) -> dict | None:
        try:
            self.result = self.game.run()
            self.adjust_difficulty()
        except GameStopped:
            self.narrator.event("stop", {"reason": "stopped by you"}, "Stopped.")
        except Diverged:   # its log is as it was
            self.error = "This game was played with other rules than today's, so it can't be continued."
        except Exception as e:  # keep the log readable when something breaks mid-game
            self.error = f"{type(e).__name__}: {e}"
            self.narrator.event("stop", {"reason": self.error}, f"Error: {self.error}")
            raise
        finally:
            self.done = True
            self.narrator.close()
        return self.result

    def adjust_difficulty(self):
        """After a finished game with a human and "auto" seats, move the auto level (difficulty.py)."""
        res = self.result or {}
        humans = [p.seat for p in self.players if p.is_human]
        if not humans or not any(getattr(p, "auto", False) for p in self.players) or "winners" not in res:
            return
        from . import difficulty
        won = humans[0] in res["winners"]
        before, after = difficulty.record(self.lineup.get("game", ""), won, res.get("share", 0.5))
        self.narrator.event("info", {"difficulty": {"before": before, "after": after, "human_won": won}},
                            f"Auto intelligence: {before:g} → {after:g} ({'you won' if won else 'you lost'}).")


def create(lineup_name: str, *, lineup: dict | None = None, provider: str | None = None, seed: int | None = None,
           lang: str | None = None, thoughts: bool = False, quiet: bool = False, human_factory=None) -> Session:
    lineup = dict(lineup if lineup is not None else config.load_lineup(lineup_name))
    if lang:
        lineup["language"] = lang
    seed = seed if seed is not None else int(time.time())
    players = config.seat_players(lineup, provider_override=provider, seed=seed, human_factory=human_factory)
    LOGS.mkdir(exist_ok=True)
    sid = f"{time.strftime('%Y%m%d-%H%M%S')}-{lineup.get('game')}-{seed}"
    log_path = LOGS / f"{sid}.jsonl"
    narr = Narrator(log_path, reveal=not any(p.is_human for p in players), thoughts=thoughts, quiet=quiet)
    narr.event("start", {"lineup": lineup_name, "seed": seed, "game": lineup.get("game"),
                         "language": lineup.get("language", "zh"), "options": lineup.get("options", {}),
                         "seats": [{"seat": p.seat, "name": p.name, "human": p.is_human,
                                    "intelligence": p.intelligence, "auto": getattr(p, "auto", False),
                                    "title": getattr(getattr(p, "profile", None), "title", ""),
                                    "provider": getattr(getattr(p, "provider", None), "name", None)}
                                   for p in players],
                         "seating": lineup, "provider": provider},   # what `resume` seats again
               f"Seed {seed} · log {log_path.relative_to(config.ROOT) if log_path.is_relative_to(config.ROOT) else log_path}")
    return _session(sid, lineup_name, lineup, seed, log_path, players, narr)


def _session(sid, name, lineup, seed, log_path, players, narr) -> Session:
    game = get_game(lineup["game"]).Game(players, lineup.get("options", {}), narr, seed=seed)
    return Session(sid, name, lineup, seed, log_path, players, narr, game)


def can_resume(events: list[dict]) -> bool:
    """Stopped, broken off by an error, or cut off with the server; and logged with all it takes to go on."""
    return bool(events) and "seating" in events[0] and not any(e["kind"] == "end" for e in events)


def resume(sid: str, *, quiet: bool = True, human_factory=None) -> Session:
    """The same game again: the seed deals the same, each player repeats their logged answers, and it goes on from there."""
    log_path = LOGS / f"{sid}.jsonl"
    events = read_log(log_path)
    if not can_resume(events):
        raise ValueError("this game can't be continued")
    start, past = events[0], [e for e in events[1:] if e["kind"] not in ("stop", "resume")]
    lineup, seed = start["seating"], start["seed"]
    players = config.seat_players(lineup, provider_override=start["provider"], seed=seed, human_factory=human_factory)
    for p, was in zip(players, start["seats"]):
        p.intelligence, p.auto = was["intelligence"], was["auto"]   # "auto" may have moved since
    narr = Narrator(log_path, reveal=not any(p.is_human for p in players), thoughts=False, quiet=quiet, past=past)
    said = [e for e in past if e["kind"] == "decision"]
    players = [Replayed(p, [e for e in said if e["seat"] == p.seat]) for p in players]
    return _session(sid, start["lineup"], lineup, seed, log_path, players, narr)


def finish(sid: str):
    """Ends a stopped game for good, which opens what its players hid."""
    path = LOGS / f"{sid}.jsonl"
    if not can_resume(read_log(path)):
        raise ValueError("this game is over already")
    with append_to(path) as f:
        f.write(json.dumps({"t": round(time.time(), 2), "kind": "end", "winner": "stopped", "reason": "ended by you"}) + "\n")


def read_log(path: Path) -> list[dict]:
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    break   # a line still being written
    return out
