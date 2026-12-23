"""The 谁是卧底 engine. Everyone knows their own word and nobody knows whose word is the odd one.

Events for whoever draws the table: `setup` (secret) holds every camp and word; `deal` how many are hidden; `card` (secret, to its owner) one
player's word, null for a blank card; a description is a `speech` with its `round`; `ballots` come with `said`, the reason
each voter gave; `death` is a player voted out, with their `camp` when the table is told.
"""

from __future__ import annotations

import random
import re
from collections import Counter

from ...players import Decision, Player
from ..table import Table
from .tools import TOOLS
from .words import draw

CIVILIAN, UNDERCOVER, BLANK = "civilian", "undercover", "blank"
A = {CIVILIAN: "a civilian", UNDERCOVER: "an undercover", BLANK: "the blank"}
WINS = {CIVILIAN: "The civilians win", UNDERCOVER: "The undercover side wins", BLANK: "The blank wins"}
SEATS = (4, 10)
LAST = 3            # the undercover side has won once so few are left
LONGEST = 60        # of one description; a Chinese character counts double
FILLER = set("子儿头人大小一的")   # characters too common to forbid


# ── what may not be said ─────────────────────────────────────────────
def parts(word: str) -> list[str]:
    """The pieces of a word that give it away: each Chinese character, each longer word of a phrase."""
    out = [c for c in dict.fromkeys(word) if "\u4e00" <= c <= "\u9fff" and c not in FILLER]
    out += [w for w in re.findall(r"[A-Za-z][A-Za-z'-]*[A-Za-z]", word) if len(w) > 3 or w == word]
    return [p for p in out if p != word]


def mask(text: str, word: str | None) -> tuple[str, list[str]]:
    """`text` with the word and its pieces blacked out, and which of them were said."""
    said = []
    for p in [word, *parts(word)] if word else []:
        latin = p[0].isascii() and p[0].isalpha()
        find = rf"(?<![A-Za-z]){re.escape(p)}(?:'?s|es)?(?![A-Za-z])" if latin else re.escape(p)
        text, n = re.subn(find, "□" * len(p), text, flags=re.I)
        if n:
            said.append(p)
    return text, said


def bare(text: str) -> str:
    return re.sub(r"[\W_]", "", text).lower()


def undercovers_for(n: int) -> int:
    return 1 if n < 8 else 2


def check(n: int, options: dict) -> tuple[int, int]:
    """How many undercovers and blanks a table of n plays with."""
    under, blanks = int(options.get("undercovers") or undercovers_for(n)), int(bool(options.get("blank")))
    if not SEATS[0] <= n <= SEATS[1]:
        raise ValueError(f"谁是卧底 is for {SEATS[0]} to {SEATS[1]} players, not {n}")
    if under < 1 or 2 * (under + blanks) >= n:
        raise ValueError(f"{n} players are too few for {under} undercover{'s' if under != 1 else ''}"
                         + (" and a blank" if blanks else "") + ": the civilians must be more than half")
    return under, blanks


def rules_text(n: int, under: int, blanks: int, reveal: bool, last_guess: bool) -> str:
    many = under > 1
    lines = [
        "# The game: 谁是卧底 (Who Is the Undercover)",
        f"{n} players. Everyone holds a card with a secret word. {n - under - blanks} civilians (平民) all hold the same word;"
        f" {under} undercover{'s' if many else ''} (卧底) hold{'' if many else 's'} another word that is close to it"
        + (", the same one each." if many else ".")
        + (" One player, the blank (白板), holds an empty card and knows it." if blanks else ""),
        "Nobody is told whose word is the civilians'. You may be an undercover without knowing it: only the others'"
        " descriptions tell you.",
        "",
        "## Each round",
        "- In turn, everyone gives one clue to their word aloud: a few words, at most one short sentence. It must be true of"
        " your own word. Never say the word or a piece of it, and never repeat a clue that was already given.",
        "- Then everyone votes at once for the player they think holds the other word, with a short reason. The most votes is"
        " out. On a tie the tied players each give one more clue and the others vote again among them; tied again, nobody is out.",
        "- When a player is out, the table is told whether they were a civilian or an undercover, never their word." if reveal else
        "- When a player is out, nobody is told what they were.",
    ]
    if last_guess:
        lines.append("- An undercover who is voted out may guess the civilians' word; if it is right, the undercover side wins at once.")
    if blanks:
        lines.append("- The blank must bluff. Voted out, the blank may guess the civilians' word and wins alone if it is right.")
    lines += [
        "",
        "## Winning",
        f"- The civilians win when every undercover{' and the blank' if blanks else ''} is out.",
        f"- The undercover{'s win' if many else ' wins'} by lasting: when {LAST} players are left, or when the civilians are no longer"
        f" the majority, and {'one of them' if many else 'they'} {'is' if many else 'are'} still in."
        + (" The blank wins too by lasting that long." if blanks else ""),
        "",
        "## Playing well",
        "- Start loose. In the first round name one trait that many things share: where it is found, when people want it, how it"
        " feels. Whoever hears it should not be able to tell what your word is: an undercover who can tell will hide. Say a"
        " little more each round, just enough that players with your word trust you.",
        "- Take a different side of the word than the players before you, not the same one in other words.",
        "- Before you speak, hold your own clue against what the others seem to have: if it isn't true of that too, pick another.",
        "- Hold every clue against your own word. If several don't quite fit it, yours is probably the odd one: work out their"
        " word, then give clues that are true of both, and vote like a civilian.",
        "- Judge a clue by whether it fits your word, not by how it is said. When you accuse someone, name what didn't fit.",
        "- Never say aloud what either word is, not even as a guess: the undercover is listening.",
        "- Refer to players by seat number, e.g. 3号.",
    ]
    return "\n".join(lines)


class Undercover(Table):
    tools = TOOLS

    def __init__(self, players: list[Player], options: dict, narrator, seed: int | None = None):
        self.players = {p.seat: p for p in players}
        self.n = len(players)
        self.under, self.blanks = check(self.n, options)
        self.rng = random.Random(seed)
        self.tool_rng = random.Random(None if seed is None else seed + 1)
        self.narr = narrator
        self.reveal = options.get("reveal", True)
        self.last_guess = options.get("last_guess", False)
        self.max_rounds = options.get("max_rounds", 10)
        self.language = players[0].language
        self.rules = rules_text(self.n, self.under, self.blanks, self.reveal, self.last_guess)
        own = options.get("words")   # a pair of your own, in the lineup's file
        if own is not None and (not isinstance(own, list) or len(own) != 2 or bare(own[0]) == bare(own[1])):
            raise ValueError('words must be two different words, e.g. words = ["牛奶", "豆浆"]')
        a, b = self.rng.sample(own, 2) if own else draw(self.language, self.rng)
        self.words = {CIVILIAN: a, UNDERCOVER: b, BLANK: None}
        camps = [UNDERCOVER] * self.under + [BLANK] * self.blanks
        camps += [CIVILIAN] * (self.n - len(camps))
        self.rng.shuffle(camps)
        self.camp = dict(zip(sorted(self.players), camps))
        self.alive = set(self.players)
        self.know: dict[int, list[str]] = {s: [] for s in self.players}
        self.round = 0
        self.gone: list[int] = []                            # voted out, in order
        self.named = False                                   # the last of them named the civilians' word
        self.said: dict[int, list[tuple[int, str]]] = {s: [] for s in self.players}   # seat → (round, description)
        self.vote_log: list[dict] = []

    # ── who knows what ──────────────────────────────────────────────
    def word(self, s: int) -> str | None:
        return self.words[self.camp[s]]

    def left(self, camp: str) -> int:
        return sum(self.camp[s] == camp for s in self.alive)

    def public(self, text: str, kind: str = "info", **data):
        for s in self.players:
            self.know[s].append(text)
        self.narr.event(kind, {"text": text, **data}, text)

    def in_play(self) -> str:
        """How many of the undercover side are left, as far as the table is told."""
        if not self.reveal:
            return f"{self.under} undercover{'s' if self.under > 1 else ''}" + (" and a blank" if self.blanks else "") + " at the start"
        u, b = self.left(UNDERCOVER), self.left(BLANK)
        return " and ".join(([f"{u} undercover{'s' if u != 1 else ''}"] if u or not b else []) + (["the blank"] if b else [])) + " still in"

    def status(self, s: int) -> str:
        w = self.word(s)
        lines = [f"You are {self.L(s)}. " + (f"Your word: {w}. Nobody has told you whether it is the civilians'." if w else
                                             "Your card is empty: you are the blank."),
                 f"Round {self.round}. {len(self.alive)} players left: " + ", ".join(self.L(a) for a in sorted(self.alive)) + ".",
                 f"Of the undercover side: {self.in_play()}."]
        if self.gone:
            lines.append("Out: " + ", ".join(self.L(g) + (f", {A[self.camp[g]]}" if self.reveal else "") for g in self.gone) + ".")
        return "\n".join(lines)

    # ── describing ──────────────────────────────────────────────────
    def fault(self, s: int, text: str) -> str:
        """Why a description can't stand, or nothing."""
        said = mask(text, self.word(s))[1]
        if said:
            return f"You may not say {', '.join(said)}: it is your word or a piece of it."
        if not bare(text):
            return "Say something about your word."
        if bare(text) in {bare(t) for x in self.players for _, t in self.said[x]}:
            return "That was already said. Say something else."
        if sum(1 + (c > "\u2e80") for c in text) > LONGEST:
            return "That is too long. A few words."
        return ""

    def describe(self, s: int, label: str = ""):
        w, human = self.word(s), self.players[s].is_human
        again = bool(self.said[s])
        if w:
            task = (f"Your word is {w}. " if human else "") + "Give one clue to it in a few words" + (", about something new." if again else ".")
            task += f" You may not say {', '.join([w, *parts(w)])}."
        else:
            task = "Your card is empty. Say a few words that could pass for a clue to the others' word."
        if self.round == 1 and not human:
            task += " Keep it loose: nobody should be able to name your word from it."
        if label:
            task = "The vote is tied and you are in it. " + task
        if not human:
            task = f"Round {self.round}. It is your turn. {task} \"speech\" is the clue alone, about 4 to 14 Chinese characters or 3 to 9 words."
        fault = ""
        for _ in range(3):
            d = self.ask(s, (fault + " " if fault else "") + task, ["thought", "speech"], doing="describing")
            fault = "" if d.fallback else self.fault(s, d.speech)
            if not fault:
                break
        text = mask(d.speech, w)[0].strip() or "……"
        self.said[s].append((self.round, text))
        line = f"[Round {self.round}] {self.L(s)}{(' ' + label) if label else ''} said: {text}"
        for p in self.players:
            self.know[p].append(line)
        self.narr.event("speech", {"seat": s, "round": self.round, "label": label, "speech": text, "thought": d.thought})
        self.narr.say(self.L(s) + (f" [{w or 'blank'}]" if self.narr.reveal else ""), text, d.thought, label)

    # ── voting ──────────────────────────────────────────────────────
    def vote(self, voters: list[int], among: list[int], again: bool = False) -> int | None:
        """Who is voted out; the tied give one more clue before a second and last vote."""
        def make(s):
            task = "Vote: who holds the other word?"
            if self.players[s].is_human:
                task += " What you write is said as the votes are shown."
            else:
                task = (f"Round {self.round}. {task} Vote for one player. \"speech\" is one short line you say as the votes are"
                        " shown: what didn't fit. Don't say your word, nor what you think the other one is.")
            return task, ["thought", "speech", "choice"], [c for c in among if c != s]
        got = self.ask_many(voters, make, doing="voting")
        ballots = {s: d.choice for s, d in sorted(got.items())}
        said = {s: mask(d.speech, self.word(s))[0] for s, d in sorted(got.items()) if d.speech}
        label = f"Round {self.round}" + (" (PK)" if again else "")
        self.vote_log.append({"label": label, "ballots": ballots})
        self.public(f"[Round {self.round}] The vote{' (PK)' if again else ''}: " + ", ".join(f"{s}→{c}" for s, c in ballots.items()), ballots=ballots, said=said)
        for s, why in said.items():
            for p in self.players:
                self.know[p].append(f"[{label}] {self.L(s)} on their vote: {why}")
            self.narr.say(self.L(s), why, label=f"→ {ballots[s]}")
        tally = Counter(ballots.values())
        tied = sorted(c for c, k in tally.items() if k == max(tally.values()))
        if len(tied) == 1:
            return tied[0]
        if again:
            self.public(f"[Round {self.round}] Tied again: nobody is out.")
            return None
        self.public(f"[Round {self.round}] Tied: {', '.join(self.L(t) for t in tied)} give one more clue.")
        for t in tied:
            self.describe(t, "(PK)")
        return self.vote([v for v in voters if v not in tied] or voters, tied, again=True)

    def guess(self, s: int) -> bool:
        """Whoever leaves may win by naming the civilians' word."""
        task = "You are out. Guess the civilians' word: if you are right, " + ("you win." if self.camp[s] == BLANK else "your side wins.")
        d: Decision = self.ask(s, task + ("" if self.players[s].is_human else ' "guess" is the word alone.'), ["thought", "guess"],
                               doing="guessing the word", secret=not self.reveal)
        word = " ".join(str(d.data.get("guess") or "").split())[:40]
        right = bare(word) == bare(self.words[CIVILIAN])
        self.narr.event("guess", {"to": [s], "seat": s, "guess": word, "right": right, "thought": d.thought},
                        f"{self.L(s)} guesses {word or 'nothing'}.", secret=True)
        if right:
            self.public(f"{self.L(s)} guesses the civilians' word: {word}. Right.", "guessed", seat=s, right=True)
        elif self.reveal:
            self.public(f"{self.L(s)} guesses the civilians' word, wrongly.", "guessed", seat=s, right=False)
        return right

    # ── the game ────────────────────────────────────────────────────
    def standing(self) -> tuple[str, str] | None:
        """The side that has won, and why."""
        hidden = [s for s in self.alive if self.camp[s] != CIVILIAN]
        if not hidden:
            return CIVILIAN, "everyone with another card is out"
        side = UNDERCOVER if self.left(UNDERCOVER) else BLANK
        if len(self.alive) <= LAST:
            return side, f"{len(self.alive)} left, with {self.names(side)} still in"
        if 2 * len(hidden) >= len(self.alive):
            return side, "the civilians are no longer the majority"
        return None

    def names(self, camp: str) -> str:
        return " and ".join(self.players[s].name for s in sorted(self.alive) if self.camp[s] == camp)

    def play_round(self, first: int) -> tuple[str, str] | None:
        self.round += 1
        self.narr.heading(f"Round {self.round}", "day")
        alive = sorted(self.alive)
        i = alive.index(first)
        order = alive[i:] + alive[:i]
        self.public(f"[Round {self.round}] {len(alive)} players, {self.in_play()}. Speaking order: {', '.join(map(str, order))}.")
        for s in order:
            self.describe(s)
        out = self.vote(alive, alive)
        if out is None:
            return None
        self.alive.discard(out)
        self.gone.append(out)
        camp = self.camp[out]
        self.public(f"[Round {self.round}] {self.L(out)} is voted out" + (f": {A[camp]}." if self.reveal else "."), "death",
                    dead=[out], **({"camp": camp} if self.reveal else {}))
        if (camp == BLANK or (camp == UNDERCOVER and self.last_guess)) and self.guess(out):
            self.named = True
            return camp, f"{self.players[out].name} guessed the civilians' word"
        return self.standing()

    def run(self) -> dict:
        seats = sorted(self.players)
        self.narr.event("setup", {"roles": self.camp, "words": self.words, "names": {s: self.players[s].name for s in seats}},
                        f"{self.words[CIVILIAN]} for the civilians, {self.words[UNDERCOVER]} for "
                        + ", ".join(self.L(s) for s in seats if self.camp[s] == UNDERCOVER)
                        + "".join(f", an empty card for {self.L(s)}" for s in seats if self.camp[s] == BLANK) + ".", secret=True)
        for s in seats:
            self.narr.event("card", {"to": [s], "seat": s, "word": self.word(s)}, secret=True)
        u, b = self.under, self.blanks
        self.public(f"The cards are dealt: {u} undercover{'s' if u > 1 else ''}{' and a blank' if b else ''} among {self.n} players.",
                    "deal", under=u, blanks=b)
        first, won = self.rng.choice(seats), None
        while not won:
            if self.round == self.max_rounds:
                won = (UNDERCOVER if self.left(UNDERCOVER) else BLANK), f"not found in {self.max_rounds} rounds"
                break
            won = self.play_round(first)
            after = self.gone[-1] if self.gone else first   # the seat after whoever left opens the next round
            first = next((s for s in sorted(self.alive) if s > after), min(self.alive))
        side, why = won
        if side == CIVILIAN:
            winners = [s for s in seats if self.camp[s] == CIVILIAN]
        elif self.named:
            winners = [self.gone[-1]] if side == BLANK else [s for s in seats if self.camp[s] == UNDERCOVER]
        else:   # a blank wins only by being there at the end
            winners = [s for s in seats if self.camp[s] == side or (self.camp[s] == BLANK and s in self.alive)]
        words = f"Civilians: {self.words[CIVILIAN]} · Undercover{'s' if u > 1 else ''}: {self.words[UNDERCOVER]}"
        self.narr.heading("Game over", "day")
        self.narr.event("end", {"winner": side, "reason": why, "more": words, "winners": winners, "words": self.words, "roles": self.camp},
                        f"{WINS[side]}: {why}. {words}.")
        return {"winner": side, "reason": why, "winners": winners, "rounds": self.round, "words": self.words,
                "roles": dict(self.camp), "names": {s: self.players[s].name for s in seats}}
