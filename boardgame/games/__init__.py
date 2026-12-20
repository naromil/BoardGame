"""Game registry. A game module exposes a class with:

    Game(players, options: dict, narrator: Narrator, seed: int | None)
    Game.run() -> dict   # result, at least {"winner": ...}

and a module-level `DESCRIPTION`. Add a game by adding a package here and an
entry in GAMES.
"""

from importlib import import_module

GAMES = {
    "werewolf": "boardgame.games.werewolf",
}


def get_game(name: str):
    if name not in GAMES:
        raise KeyError(f"unknown game {name!r}; known: {', '.join(GAMES)}")
    return import_module(GAMES[name])
