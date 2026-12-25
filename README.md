# BoardGame

Board games played by AI player profiles. Three layers are kept apart so any of
them can be swapped:

| Layer | Where | What it is |
|---|---|---|
| Model providers | `config/providers.toml` | DeepSeek, OpenRouter (OpenAI-compatible), headless Claude (`claude -p`), mock |
| Player profiles | `config/profiles/*.toml` | who a player is: persona, style, 1–5 scales |
| Games | `boardgame/games/` | rules engines: 狼人杀, UNO and 谁是卧底 |
| Lineups | `config/lineups/*.toml` | a saved table: game, options, who sits where, on which provider |

Python 3.11+ standard library only; no install step.

## The Table (GUI)

```sh
./gui            # or "The Table" in the app menu after ./install.sh
```

A local page (http://127.0.0.1:8767/) for everything. The server stops after 5
idle minutes, but never while a game is running.

- **Games** starts a game and lists past ones. A game page shows the round table
  (speeches as bubbles, who is thinking, night actions, votes with counts, deaths,
  the sheriff's badge), the feed with private thoughts, and a timeline with one
  block per night and day: click a block, a death or a vote to jump there, drag to
  scrub, ←/→ to step (`#/game/<id>/<step>` links to one moment). Click a seat to
  follow that player. Scroll up to read back and the page stays there while the
  game goes on; **Latest** (End) returns.
- **With a human seat** you answer your turns there: when a question is about a
  player, click them at the table. The browser tab says when it is your turn, a
  half-written speech survives leaving the page, and what the others hide stays
  hidden until the game ends.
- **The table can be heard**: a card landing, a vote, your turn, a death, night
  falling, each from its player's side (headphones help). Your turn is called in
  another tab too. **Sound** (M) turns it off, and the browser remembers it.
- **Stop and continue.** A game can be stopped and continued later, also after the
  server or the computer went down in the middle: the same seed deals the same
  game, everyone repeats the answers in the log, and it goes on from there without
  asking a model again. A stopped game with a human seat keeps its secrets until
  you **End and reveal** it. **Play again** deals a finished game's lineup anew.
  Games logged before 2026-12-21 can only be watched.
- **Lineups** (drag seats round the table), **Profiles** and **Providers** edit the
  config files (saving, Ctrl+S, rewrites the TOML and drops its comments); keys
  are written to `.env`. Changes you haven't saved stay in this browser until you
  save or discard them, and Ctrl+Z takes each one back.

Keys, also named in the tooltips: ←/→, Home, End and Space for the
timeline, 1–9 and 0 for the seats (follow or choose), G god view, T thoughts, M
sound, Esc to stop following, Enter or Ctrl+Enter to send, N to continue or play again. In
UNO, H goes to your hand, ←/→ move along it and Enter plays; D draws, K keeps, U
calls UNO, A accepts, C challenges, and R Y G B name a colour.

### Several people at one table

Give a lineup more than one human seat. The first is yours; when the game starts,
its page lists a link for each of the others, to open on their own computer or
phone on the same network. A guest sees their seat and nothing else: their own
hand, role and night results, what is public, and their own turns. The page
shows who has joined, and "Play for them" makes a random legal move for someone
who left.

The Table itself answers only this computer. The links lead to a second port
(8768, `--guest-port`), opened when a game with several humans starts, which
serves only the seats of running games, each behind the random code in its link.
Anyone with the link can play that seat, and the connection is plain HTTP, so
use it on a network you trust. If a guest can't connect, a firewall on this
computer may be closing the port.

## Run (CLI)

```sh
./bg list                                  # games, providers (and missing keys), profiles, lineups
./bg play watch8 --provider mock           # free dry run, random players
./bg play watch8 --thoughts                # 8 AIs on DeepSeek; god view with private thoughts
./bg play watch8 --provider claude-haiku   # everyone on headless Claude Haiku
./bg play with-me9                         # you take seat 5 at the terminal; roles stay hidden
./bg play mixed8 --lang en                 # DeepSeek vs Claude, speech in English
./bg play uno-watch6                       # six AIs at UNO; uno-me5 seats you
./bg play undercover-watch8                # eight AIs at 谁是卧底; undercover-me7 seats you
```

Keys go in `.env` (git-ignored; copy `.env.example`). Each game writes a full
JSONL log, every decision and private thought included, to `logs/`.

## Which provider a seat uses

`seat.provider` > `profile.provider` > `lineup.default_provider`, and
`--provider` overrides all of them for one run. A seat or a profile can also set
`model` to pick another model on the same provider (e.g. an OpenRouter model id).

## Profiles

Each profile has `name`, `title`, `persona`, `style`, `quirks`, `flaws`, five
1–5 personality scales (`aggression`, `deception`, `trust`, `risk`,
`verbosity`) that become plain sentences in the prompt. Intelligence is not part
of a profile: it is set per seat, so the same character can play at any strength.

The eight: Ada the Analyst, Bram the Bulldozer, Cleo the Diplomat, Dov the
Gambler, Eli the Novice, Faye the Skeptic, Gus the Quiet Watcher, Hana the
Storyteller.

## Intelligence

`intelligence` (1–5) is capability, set in the lineup: on a seat, or for the
whole lineup (`intelligence = 4` at the top), else 3. It never appears in the
prompt (`boardgame/intelligence.py`).

- **Auto**: `intelligence = "auto"` (lineup or seat) plays at a level that
  follows you. After each finished game with you seated and an auto seat, the
  level moves half a point up when your side won and down when it lost (1–5,
  from 3), so you win about half your games. Where everyone plays alone it moves
  down less, so you win about as often as an even player would. Kept in `state/difficulty.json`;
  `./bg list` and the lineup page show it.
- **Thinking** does not follow intelligence: every AI player uses medium
  effort, since the levels mean something different on each model. A seat can
  pin `effort` (low to max). Claude gets `--effort`; OpenRouter gets
  `reasoning.effort`; `model_by_effort` can switch a provider's model by level.
- **Helper tools**: deterministic aids that a game computes and puts in the
  player's view. 狼人杀 (`games/werewolf/tools.py`):

  | Intelligence | Aids |
  |---|---|
  | 1 | none |
  | 2 | vote ledger, latest round only |
  | 3 | full vote ledger, claim tracker |
  | 4 | + claim contradictions, world solver blurred (±20 points, rounded) |
  | 5 | + world solver, exact, with certain wolves / certain good |

  The world solver brute-forces every deal of the hidden roles that fits the
  player's hard facts: own role, wolf teammates, seer results, hunter reveals,
  and that the game hasn't ended. The claim tracker lists the roles and seer
  results players declared aloud (each speech's structured `claim`, never its
  wording) and finds contradictions: more claimants than the role has seats,
  changed claims, checks against proven roles, more checks than nights allow
  once deaths are counted (one living player a night), seers who disagree, and
  what only this player knows (a 查杀 on you when you're good, a claim of your
  own role, a teammate's fake check).
  UNO (`games/uno/tools.py`):

  | Intelligence | Aids |
  |---|---|
  | 1 | none |
  | 2 | how many cards of each colour are still unseen |
  | 3 | every unseen card, and who could not play on which colour |
  | 4 | + move rater from 40 tries, blurred; rough odds that a wild+4 is a bluff |
  | 5 | + move rater from up to 800 tries; exact odds of a bluff |

  The move rater deals the unseen cards at random in ways that fit what this
  player has seen, plays every legal move to the end with simple players, and
  reports how often each one wins.
  谁是卧底 (`games/undercover/tools.py`):

  | Intelligence | Aids |
  |---|---|
  | 1 | none |
  | 2 | the latest votes |
  | 3 | every vote, everything each player said side by side, and the count: how many wrong votes are left, how often the odd word is yours by numbers alone |
  | 4 | + about ten words, one of which is the other word |
  | 5 | + the two or three words the other one can be |

  Whether a clue fits a word is always left to the model.
- **Flaws** limit a player in character, for when the model is too smart:
  "Believes the first confident Seer claim he hears."

## 狼人杀 rules implemented

- Presets: `std8` (2 wolves, 3 villagers, seer, witch, hunter), `std9` (预女猎,
  3 wolves), `std12` (预女猎守, 4 wolves, adds guard); or list `roles` yourself.
- Night: guard (not the same player twice), wolves whisper and vote a kill (or
  空刀), witch (told the target only while she holds the antidote; never saves
  herself; not both potions in one night), seer. 同守同救 kills.
- Day 1 sheriff election before deaths are announced (night-killed players may
  still run); 1.5 vote; the sheriff chooses whether speeches go up or down from
  their seat and speaks last; badge passed or torn on death.
- 自爆 (option `self_destruct`, on by default): in any day speech a living wolf
  may self-destruct: revealed as a wolf, dead at once with no last words, the
  day ends with no vote. In the sheriff campaign it moves the election to the
  next day, the second time cancels it; a sheriff takes the badge with them.
- Speeches carry an optional `claim` (role, seer checks, a witch's save), shown
  to the table as what was claimed.
- First-night deaths and exiled players give last words; hunter shoots unless
  poisoned; ties go to PK speeches and a revote among the tied, a second tie
  exiles no one.
- 屠边: wolves win when all villagers or all gods are dead.
- Each player is prompted only with what they have seen (`Werewolf.know`).

## UNO rules implemented

- The classic 108 cards, 2–10 players. `target` (points) plays a match, e.g. 500;
  0, the default, is one round.
- Play a card or draw one; a drawn card that fits may be played at once. With no
  card that fits, the draw happens by itself.
- wild+4 may be a bluff: the next player accepts, or challenges (4 cards for a
  caught bluffer, 6 for a wrong challenge). `challenge = false` allows only
  honest ones.
- Two cards left: call UNO with your play, or draw two.
- Draw cards don't stack. An empty deck is refilled from the pile.
- Every play can carry a line of table talk.

## 谁是卧底 rules implemented

- 4–10 players. The civilians share a word, the undercovers hold one close to it, and nobody is told which is which.
  One undercover, two from 8 players; `undercovers` sets another number, as long as the civilians are the majority.
- Each round everyone gives one short clue in turn, then all vote at once, each with a reason. The most votes is out. A
  tie means one more clue from the tied players and a second vote; tied again, nobody is out.
- A clue may not hold the word or a telling character of it (饺, but not 子), repeat an earlier clue, or run long. Such a
  clue is asked for again, unseen by the others; after three tries the word is blacked out (□).
- The civilians win when nobody else is left. The undercovers win when three players are left and one of them is still in,
  or once the civilians are no longer the majority.
- Options: `blank` adds a player with an empty card (白板), who wins by lasting or, voted out, by guessing the civilians'
  word; `last_guess` gives a caught undercover the same guess; `reveal = false` keeps what an outed player was a secret
  until the end.
- The words come from `games/undercover/words.py`: about 140 groups in Chinese and 80 in English of three or four things that are
  easy to confuse. `words = ["牛奶", "豆浆"]` under `[options]` plays a pair of your own.

## Adding a game

Add a package under `boardgame/games/` exposing `Game(players, options,
narrator, seed).run()`, `DESCRIPTION`, `OPTIONS` and `AIDS`, and register it in
`boardgame/games/__init__.py` (which lists what each is). To draw it, add
`web/static/<game>.js` with its entry in `VIEWS` (see `game.js` and `uno.js`), load it in `index.html` and list it in
`GUEST_FILES` (`web/server.py`). `Table` (`games/table.py`) asks the players and collects votes.
AGENTS.md lists what the rest of the program relies on.
Log anything private with `secret=True` and `to: [seats]`: a human sees only the
secrets addressed to their seat. Ask players through `Player.decide(rules, view,
task, fields, choices)`; humans and AIs answer the same way.

## Tests

```sh
python -m unittest discover -s tests -t .
```
