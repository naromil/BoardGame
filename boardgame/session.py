"""One place that turns a lineup into a running game: used by the CLI and the GUI."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import config
from .games import get_game
from .narrator import GameStopped, Narrator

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
            self.narrator.stop.clear()
            self.narrator.event("end", {"winner": "stopped", "reason": "stopped by you"}, "Stopped.")
        except Exception as e:  # keep the log readable when something breaks mid-game
            self.error = f"{type(e).__name__}: {e}"
            self.narrator.stop.clear()
            self.narrator.event("end", {"winner": "error", "reason": self.error}, f"Error: {self.error}")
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
    has_human = any(p.is_human for p in players)
    LOGS.mkdir(exist_ok=True)
    sid = f"{time.strftime('%Y%m%d-%H%M%S')}-{lineup.get('game')}-{seed}"
    log_path = LOGS / f"{sid}.jsonl"
    narr = Narrator(log_path, reveal=not has_human, thoughts=thoughts, quiet=quiet)
    narr.event("start", {"lineup": lineup_name, "seed": seed, "game": lineup.get("game"),
                         "language": lineup.get("language", "zh"), "options": lineup.get("options", {}),
                         "seats": [{"seat": p.seat, "name": p.name, "human": p.is_human,
                                    "intelligence": p.intelligence, "auto": getattr(p, "auto", False),
                                    "title": getattr(getattr(p, "profile", None), "title", ""),
                                    "provider": getattr(getattr(p, "provider", None), "name", None)}
                                   for p in players]},
               f"Seed {seed} · log {log_path.relative_to(config.ROOT) if log_path.is_relative_to(config.ROOT) else log_path}")
    game = get_game(lineup["game"]).Game(players, lineup.get("options", {}), narr, seed=seed)
    return Session(sid, lineup_name, lineup, seed, log_path, players, narr, game)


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
