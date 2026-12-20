# BoardGame

Board games played by AI player profiles. Three layers are kept apart so any of
them can be swapped:

| Layer | Where | What it is |
|---|---|---|
| Model providers | `config/providers.toml` | DeepSeek, OpenRouter (OpenAI-compatible), headless Claude (`claude -p`), mock |
| Player profiles | `config/profiles/*.toml` | who a player is: persona, style, 1–5 scales |
| Games | `boardgame/games/` | rules engines; the first is 狼人杀 |
| Lineups | `config/lineups/*.toml` | a saved table: game, options, who sits where, on which provider |

Python 3.11+ standard library only; no install step.

## Run

```sh
./bg list                                  # games, providers (and missing keys), profiles, lineups
./bg play watch8 --provider mock           # free dry run, random players
./bg play watch8 --thoughts                # 8 AIs on DeepSeek; god view with private thoughts
./bg play watch8 --provider claude-haiku   # everyone on headless Claude Haiku
./bg play with-me9                         # you take seat 5 at the terminal; roles stay hidden
./bg play mixed8 --lang en                 # DeepSeek vs Claude, speech in English
```

Keys go in `.env` (git-ignored; copy `.env.example`). Each game writes a full
JSONL log, every decision and private thought included, to `logs/`.

## Which provider a seat uses

`seat.provider` > `profile.provider` > `lineup.default_provider`, and
`--provider` overrides all of them for one run. A seat or a profile can also set
`model` to pick another model on the same provider (e.g. an OpenRouter model id).

## Profiles

Each profile has `name`, `title`, `persona`, `style`, `quirks`, and six 1–5
scales: `intelligence`, `aggression`, `deception`, `trust`, `risk`, `verbosity`.
The scales become plain sentences in the system prompt (`boardgame/profiles.py`),
so they work on any model. `intelligence` is acted, not real: a profile can be
put on a stronger model with `provider`/`model` for real strength.

The eight: Ada the Analyst, Bram the Bulldozer, Cleo the Diplomat, Dov the
Gambler, Eli the Novice, Faye the Skeptic, Gus the Quiet Watcher, Hana the
Storyteller.

## 狼人杀 rules implemented

- Presets: `std8` (2 wolves, 3 villagers, seer, witch, hunter), `std9` (预女猎,
  3 wolves), `std12` (预女猎守, 4 wolves, adds guard); or list `roles` yourself.
- Night: guard (not the same player twice), wolves whisper and vote a kill (or
  空刀), witch (told the target only while she holds the antidote; never saves
  herself; not both potions in one night), seer. 同守同救 kills.
- Day 1 sheriff election before deaths are announced (night-killed players may
  still run); 1.5 vote; sheriff speaks last; badge passed or torn on death.
- First-night deaths and exiled players give last words; hunter shoots unless
  poisoned; ties go to PK speeches and a revote among the tied, a second tie
  exiles no one.
- 屠边: wolves win when all villagers or all gods are dead.
- Each player is prompted only with what they have seen (`Werewolf.know`).

## Adding a game

Add a package under `boardgame/games/` exposing `Game(players, options,
narrator, seed).run()` and `DESCRIPTION`, and register it in
`boardgame/games/__init__.py`. Ask players through `Player.decide(rules, view,
task, fields, choices)`; humans and AIs answer the same way.

## Tests

```sh
python -m unittest discover -s tests -t .
```
