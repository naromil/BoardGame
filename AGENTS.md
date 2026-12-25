# BoardGame: notes for whoever changes the code

What the program does and how to use it is in README.md. This file holds what is not
visible in one place in the code.

## Ground rules
- Python 3.11+ standard library only; the page has no build step and no libraries.
- Model providers, player profiles, games and lineups stay apart: a game never knows
  which model answers, a profile never holds a seat's settings (intelligence, effort).
- Everything can be done from The Table (`./gui`); the command line is a shortcut.
- Prompts, logs and the interface are in English; what players say follows the
  lineup's `language` (zh by default).
- Checks: `python -m unittest discover -s tests -t .`, and look at the page itself.
  The `mock` provider plays for free; give `providers.Mock.complete` a `sleep` to see
  waiting states.

## What a game must keep
- **Private things are logged as private**: `secret=True` with `to: [seats]`. While a
  human is seated, `visible()` (`web/server.py`) shows a seat only public events and its
  own secrets. Pass `secret=True` to the narrator's `waiting` when being asked gives a
  role away.
- **The same seed and the same answers give the same game.** Continuing a stopped game
  (`session.resume`) plays it again from the answers in its log and checks each event
  against it. So: draw from `self.rng` only on the main thread, never let an answer that
  a helper tool gives change the course of the game, use a separate `tool_rng` for the
  tools, don't iterate over sets of strings, and log a decision with `Decision.record`.
  Changing the wording of a task or an event makes older stopped games impossible to
  continue; the page says so and leaves the log alone.
- `Player.decide` is the only way to ask, through `Table.put` (`games/table.py`), which adds what the seat knows, its
  aids and the log. Tasks are worded for a JSON answer; a person
  gets plain words (`is_human`).
- Helper tools are computed by the game and put in the player's view (no function
  calling), so they work on every provider.

## The page (`web/static/`)
- `table.js` draws the table, tokens and icons (shared with the lineup editor), `game.js`
  is the game page, `app.js` everything else, `<game>.js` one game's own drawing through
  the `VIEWS` hooks listed at the top of `game.js`.
- **What happens is shown where its player sits**, and a player acts there too: clicking a
  seat that is a legal answer chooses it.
- **Sounds go with what the page plays by itself** (`moveOn` in `game.js`): live moves and Play. Stepping
  through by hand is silent, and so is a page opened onto an older game. `sounds.js` makes the five sounds,
  `soundsOf` says which event has which, a game adds its own with `sounds` in its view. One sound at a time.
- **The page never scrolls away from someone reading back** (`away` in `game.js`).
- **Nothing a person wrote is lost**: `keep` holds half-written speeches, `working` the
  unsaved edits of an editor with their undo. What can't be undone takes a second click
  (`twoClick`), never a native dialog.
- **Playing needs no mouse**: give a new operation a key and name it in its tooltip: `KEYS` in `game.js`, `key` in a
  game's view. Keys do nothing while someone types.
- Colours keep one meaning everywhere (top of `style.css`): ember leads, wine is wolves
  and death, moss the good side, brass the badge and the gods. Corners are square, motion
  eases and settles, `prefers-reduced-motion` turns it off.

## The guests' door
Port 8768 is open to the network once a game with several humans starts. `GuestHandler`
must never serve anything but the listed static files and `/api/seat/<token>`; it is an
allow list, tested in `tests/test_seats.py`. The host's own server answers only this
computer and refuses other websites (`from_here`).
