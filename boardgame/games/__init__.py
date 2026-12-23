"""Game registry. A game module exposes a class with:

    Game(players, options: dict, narrator: Narrator, seed: int | None)
    Game.run() -> dict   # result, at least {"winner": ..., "winners": [seats]}

and at module level
    DESCRIPTION          one line about the game
    AIDS                 {1..5: what that intelligence gets}, shown in the lineup editor
    OPTIONS              the lineup options the editor offers: key, label, type (bool | int), default, hint
    PRESETS or SEATS     named role lists, one role a seat; or (fewest, most) players
    check(n, options)    optional: raises ValueError when a table of n can't play with these options
`Table` in table.py puts questions to the seats.
Add a game by adding a package here, an entry in GAMES, and a view for The Table
(web/static/<game>.js, see VIEWS in game.js).
"""

from importlib import import_module

GAMES = {
    "werewolf": "boardgame.games.werewolf",
    "uno": "boardgame.games.uno",
    "undercover": "boardgame.games.undercover",
}


def get_game(name: str):
    if name not in GAMES:
        raise KeyError(f"unknown game {name!r}; known: {', '.join(GAMES)}")
    return import_module(GAMES[name])
