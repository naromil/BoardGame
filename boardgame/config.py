"""Loads the three modular layers and wires a lineup into seated players.

  config/providers.toml      model providers, one table each
  config/profiles/*.toml     AI player profiles
  config/lineups/*.toml      a saved table: game, options, and who sits where

Provider resolution for a seat: seat.provider > profile.provider > lineup.default_provider.
Intelligence for a seat: seat.intelligence > lineup.intelligence > 3; "auto" follows
the human player's results (difficulty.py). A seat's `effort` pins its thinking level.
API keys never live in these files: they come from the environment or from a
git-ignored .env at the repo root.
"""

from __future__ import annotations

import os
import random
import tomllib
from dataclasses import replace
from pathlib import Path

from .intelligence import DEFAULT_INTELLIGENCE, EFFORTS, check_intelligence
from .players import AIPlayer, HumanPlayer, Player
from .profiles import Profile
from .providers import Provider, build_provider

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"


def load_env(path: Path = ROOT / ".env") -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def load_providers(path: Path = CONFIG / "providers.toml") -> dict[str, dict]:
    return tomllib.loads(path.read_text())


def load_profiles(folder: Path = CONFIG / "profiles") -> dict[str, Profile]:
    out = {}
    for f in sorted(folder.glob("*.toml")):
        d = tomllib.loads(f.read_text())
        d.setdefault("id", f.stem)
        out[d["id"]] = Profile.from_dict(d)
    return out


def find_lineup(name: str) -> Path:
    p = Path(name)
    if p.exists():
        return p
    p = CONFIG / "lineups" / (name if name.endswith(".toml") else name + ".toml")
    if p.exists():
        return p
    raise FileNotFoundError(f"no lineup {name!r} (looked in config/lineups/)")


def load_lineup(name: str) -> dict:
    return tomllib.loads(find_lineup(name).read_text())


def seat_players(lineup: dict, *, provider_override: str | None = None, seed: int | None = None,
                 human_factory=None) -> list[Player]:
    """Build the players of a lineup, in seat order (seat numbers start at 1)."""
    load_env()
    specs = load_providers()
    profiles = load_profiles()
    cache: dict[tuple, Provider] = {}
    rng = random.Random(seed)
    language = lineup.get("language", "zh")
    default_int = check_intelligence(lineup.get("intelligence"), "lineup") or DEFAULT_INTELLIGENCE

    def provider_for(name: str, model: str | None) -> Provider:
        if name not in specs:
            raise KeyError(f"provider {name!r} is not in config/providers.toml")
        key = (name, model)
        if key not in cache:
            spec = dict(specs[name])
            env = spec.get("api_key_env")
            if env and not os.environ.get(env):
                raise ValueError(f"provider {name!r} needs {env}: add it to .env (see .env.example), "
                                 f"or play with --provider claude / --provider mock")
            if model:
                spec["model"] = model
            if spec.get("type") == "mock" and seed is not None:
                spec.setdefault("seed", seed)
            cache[key] = build_provider(name, spec)
        return cache[key]

    players: list[Player] = []
    seats = lineup.get("seats", [])
    if not seats:
        raise ValueError("lineup has no [[seats]]")
    for i, s in enumerate(seats, start=1):
        if s.get("human"):
            make = human_factory or HumanPlayer
            players.append(make(seat=i, name=s.get("name", "You"),
                                intelligence=check_intelligence(s.get("intelligence"), f"seat {i}", allow_auto=False)))
            players[-1].language = language
            continue
        pid = s.get("profile")
        if pid not in profiles:
            raise KeyError(f"seat {i}: profile {pid!r} not in config/profiles/")
        prof = profiles[pid]
        if s.get("name"):
            prof = replace(prof, name=s["name"])
        intel = check_intelligence(s.get("intelligence"), f"seat {i}") or default_int
        auto = intel == "auto"
        if auto:
            from . import difficulty
            intel = difficulty.intelligence(lineup.get("game", ""))
        effort = s.get("effort")
        if effort is not None and effort not in EFFORTS:
            raise ValueError(f"seat {i}: effort must be one of {', '.join(EFFORTS)}, got {effort!r}")
        pname = provider_override or s.get("provider") or prof.provider or lineup.get("default_provider")
        if not pname:
            raise ValueError(f"seat {i} ({pid}): no provider set on seat, profile or lineup")
        model = None if provider_override else (s.get("model") or prof.model)
        players.append(AIPlayer(seat=i, profile=prof, provider=provider_for(pname, model), language=language,
                                rng=random.Random(rng.random()), intelligence=intel, effort_pin=effort, auto=auto))
    names = [p.name for p in players]
    dupes = {n for n in names if names.count(n) > 1}
    if dupes:
        raise ValueError(f"two seats share a name: {', '.join(sorted(dupes))} (give one a `name` in the lineup)")
    return players
