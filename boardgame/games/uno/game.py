"""The UNO engine. Hands are private; the pile, the colour and the number of cards in each hand are public.

Events for whoever draws the table: `hand` (secret, to its owner) holds one player's cards after they changed and
comes just before the public event that changed them; every public event carries `table`, the public state after it.
"""

from __future__ import annotations

import random

from ...intelligence import run_tools
from ...players import STATUS_MARK, Decision, Player
from .cards import (COLOURS, WILD4, colour_of, face_of, full_deck, hand_order, is_wild, playable, points, rules_text,
                    split_choice)
from .tools import TOOLS

HAND = 7
RECENT = 40   # how many lines of the past an AI player is shown; older turns say nothing about the hand now


class Uno:
    def __init__(self, players: list[Player], options: dict, narrator, seed: int | None = None):
        self.players = {p.seat: p for p in players}
        self.n = len(players)
        if not 2 <= self.n <= 10:
            raise ValueError(f"UNO is for 2 to 10 players, not {self.n}")
        self.order = sorted(self.players)
        self.rng = random.Random(seed)
        self.tool_rng = random.Random(None if seed is None else seed + 1)
        self.narr = narrator
        self.target = int(options.get("target") or 0)
        if self.target < 0:
            raise ValueError("target must be 0 (one round) or a number of points")
        self.challenge_on = options.get("challenge", True)
        self.max_turns = options.get("max_turns", 600)   # per round; a real one takes well under 200
        self.rules = rules_text(self.n, self.target, self.challenge_on)
        self.know: dict[int, list[str]] = {s: [] for s in self.players}
        self.scores = {s: 0 for s in self.players}
        self.round = 0
        self.clear()

    def clear(self):
        self.hands: dict[int, list[str]] = {s: [] for s in self.players}
        self.pile: list[str] = []       # face up, the last one on top
        self.deck: list[str] = []
        self.colour = ""
        self.dir = 1
        self.turn = self.order[0]
        # what the table has seen each player lack: seat → {colour: cards drawn since}
        self.lacks: dict[int, dict[str, int]] = {s: {} for s in self.players}

    # ── who knows what ──────────────────────────────────────────────
    def L(self, s: int) -> str:
        return f"Seat {s} ({self.players[s].name})"

    def after(self, s: int, steps: int = 1) -> int:
        return self.order[(self.order.index(s) + steps * self.dir) % self.n]

    def table(self) -> dict:
        return {"top": self.pile[-1] if self.pile else None, "colour": self.colour, "dir": self.dir, "turn": self.turn,
                "counts": {s: len(self.hands[s]) for s in self.order}, "deck": len(self.deck), "scores": dict(self.scores)}

    def public(self, kind: str, text: str, speech: str = "", seat: int | None = None, thought: str = "", **data):
        said = f' "{speech}"' if speech else ""
        for s in self.players:
            self.know[s].append(text + said)
        extra = {"seat": seat} if seat else {}
        if speech:
            extra["speech"] = speech
        if thought:
            extra["thought"] = thought
        self.narr.event(kind, {"text": text, **extra, **data, "table": self.table()}, text)
        if speech:
            self.narr.say(self.L(seat), speech, thought)

    def show_hand(self, s: int):
        self.hands[s].sort(key=hand_order)
        self.narr.event("hand", {"to": [s], "seat": s, "hand": list(self.hands[s])}, secret=True)

    def status(self, s: int) -> str:
        hand, top = self.hands[s], self.pile[-1]
        round_ = [self.after(s, k) for k in range(1, self.n)]
        lines = [f"You are {self.L(s)}.",
                 f"On the pile: {top}. Colour in play: {self.colour}.",
                 f"Your hand ({len(hand)}): {', '.join(sorted(hand, key=hand_order))}.",
                 "Who plays after you, in order: "
                 + ", ".join(f"{self.L(x)} with {len(self.hands[x])} card{'s' if len(self.hands[x]) != 1 else ''}" for x in round_) + ".",
                 f"Cards left to draw: {len(self.deck)}."]
        if self.target:
            lines.append(f"Scores (first to {self.target}): " + ", ".join(f"{self.L(x)} {self.scores[x]}" for x in self.order) + ".")
        return "\n".join(lines)

    def ask(self, s: int, task: str, fields: list[str], choices: list, doing: str = "choosing a card") -> Decision:
        p, known = self.players[s], self.know[s]
        if not p.is_human and len(known) > RECENT:
            known = ["(earlier turns left out)"] + known[-RECENT:]
        view = "# What you have seen so far\n" + "\n".join(known) + STATUS_MARK + self.status(s)
        self.asked = choices   # the move rater reads what is being decided
        aids = run_tools(TOOLS, self, s, p.intelligence, self.tool_rng)
        if aids:
            view += "\n\n" + aids
        with self.narr.waiting(s, doing):
            d = p.decide(self.rules, view, task, fields, choices)
        self.narr.event("decision", {"seat": s, "task": task, "aids": aids, "choice": d.choice, "speech": d.speech,
                                     "thought": d.thought, "fallback": d.fallback, "error": d.error}, secret=True)
        if d.fallback:
            self.narr.event("info", {}, f"   (seat {s}: no usable answer, played at random: {d.error[:120]})", secret=True)
        return d

    # ── cards ───────────────────────────────────────────────────────
    def take(self, s: int, n: int) -> list[str]:
        """Moves up to n cards from the deck to a hand; the pile is shuffled back in when the deck runs out."""
        got = []
        for _ in range(n):
            if not self.deck:
                self.deck, self.pile = self.pile[:-1], self.pile[-1:]
                self.rng.shuffle(self.deck)
            if not self.deck:
                break   # every other card is in someone's hand
            got.append(self.deck.pop())
        self.hands[s] += got
        for c in self.lacks[s]:
            self.lacks[s][c] += len(got)
        if got:
            self.show_hand(s)
        return got

    def draw(self, s: int, n: int, why: str, text: str, **say) -> list[str]:
        """A public draw: everyone sees how many, only the player sees which."""
        got = self.take(s, n)
        self.public("draw", text.format(n=f"{len(got)} card{'s' if len(got) != 1 else ''}"), seat=s, n=len(got), why=why, **say)
        if got:
            self.know[s].append(f"(You drew: {', '.join(got)}.)")
        return got

    def options(self, s: int, cards: list[str] | None = None) -> list[str]:
        """The legal plays as choices; a wild appears once per colour."""
        hand = self.hands[s]
        out = []
        for c in sorted(set(hand if cards is None else cards), key=hand_order):
            if not playable(c, self.pile[-1], self.colour):
                continue
            if c == WILD4 and not self.challenge_on and self.holds_colour(s):
                continue
            out += [f"{c} {k}" for k in COLOURS] if is_wild(c) else [c]
        return out

    def holds_colour(self, s: int) -> bool:
        return any(colour_of(c) == self.colour for c in self.hands[s])

    # ── one turn ────────────────────────────────────────────────────
    def take_turn(self, s: int):
        """Plays one turn and moves `self.turn` on to whoever is next."""
        opts = self.options(s)
        said = {}
        if opts:
            d = self.ask(s, *self.question(s, opts, "draw"))
            if d.choice != "draw":
                return self.play(s, d)
            said = {"speech": d.speech, "thought": d.thought}
        else:
            self.lacks[s] = {**self.lacks[s], self.colour: 0}
        got = self.draw(s, 1, "turn", self.L(s) + " draws {n}.", **said)
        opts = self.options(s, got) if got else []
        if opts:
            d = self.ask(s, *self.question(s, opts, "keep"))
            if d.choice != "keep":
                return self.play(s, d)
            if d.speech:
                self.public("talk", f"{self.L(s)} keeps the card.", seat=s, speech=d.speech, thought=d.thought)
        self.turn = self.after(s)

    def question(self, s: int, opts: list[str], other: str) -> tuple[str, list[str], list[str]]:
        human = self.players[s].is_human
        if other == "draw":
            task = "Your turn: play a card, or draw one" + ("." if human else ' ("draw").')
        else:
            task = f"You drew {split_choice(opts[0])[0]}, and it can be played. Play it, or keep it" + ("." if human else ' ("keep").')
        fields = ["thought", "speech", "choice"]
        if len(self.hands[s]) == 2:
            fields.append("uno")
            task += (" Playing leaves you one card: don't forget to call UNO." if human else
                     ' If you play now you will hold one card: "uno" is true if you call UNO, false if you don\'t.')
        if any(o.startswith(WILD4) for o in opts) and self.holds_colour(s):
            task += f" You hold {self.colour}, so a wild+4 now would be a bluff: caught, you draw four."
        if not human:
            task += ' "speech" is table talk: one short line when you feel like it, else "".'
        return task, fields, opts + [other]

    def play(self, s: int, d: Decision):
        card, named = split_choice(d.choice)
        hand = self.hands[s]
        bluff = card == WILD4 and self.holds_colour(s)
        was = self.colour
        hand.remove(card)
        self.pile.append(card)
        self.colour = named or colour_of(card)
        self.show_hand(s)
        uno = len(hand) == 1 and bool(d.data.get("uno") or "uno" in d.speech.lower())
        text = f"{self.L(s)} plays {card}" + (f" and names {named}" if named else "") + (". UNO!" if uno else ".")
        face = face_of(card)
        if face == "reverse":
            self.dir = -self.dir
        self.public("play", text, seat=s, speech=d.speech, thought=d.thought, card=card, uno=uno)
        if len(hand) == 1 and not uno:
            self.draw(s, 2, "uno", f"{self.L(s)} forgot to call UNO and draws {{n}}.")

        nxt = self.after(s)
        if face == "skip" or (face == "reverse" and self.n == 2):
            self.public("skip", f"{self.L(nxt)} is skipped.", seat=nxt)
            nxt = self.after(nxt)
        elif face == "+2":
            self.draw(nxt, 2, "+2", f"{self.L(nxt)} draws {{n}} and is skipped.")
            nxt = self.after(nxt)
        elif card == WILD4:
            nxt = self.after(nxt) if self.four(s, nxt, was, bluff) else nxt
        self.turn = nxt

    def four(self, s: int, victim: int, was: str, bluff: bool) -> bool:
        """The answer to a wild+4. True when the victim loses their turn."""
        d = None
        if self.challenge_on:
            self.accused = (s, was)
            name = self.players[s].name
            task = (f"{name} played +4 on {was}. If they held {was} it was a bluff: challenge, and they draw the four."
                    f" If they held none, you draw six." if self.players[victim].is_human else
                    f"{self.L(s)} played wild+4 while the colour in play was {was}. \"accept\": draw four and lose your turn."
                    f" \"challenge\": if they held a {was} card they draw the four instead and you play on; if they did not,"
                    " you draw six and lose your turn. \"speech\" is one short line of table talk, or \"\".")
            d = self.ask(victim, task,
                         ["thought", "speech", "choice"], ["accept", "challenge"], doing="weighing a challenge")
        if not d or d.choice == "accept":
            say = {"speech": d.speech, "thought": d.thought} if d else {}
            self.draw(victim, 4, "+4", f"{self.L(victim)} draws {{n}} and is skipped.", **say)
            return True
        self.public("challenge", f"{self.L(victim)} challenges the wild+4: " + (f"{self.L(s)} did hold {was}. The bluff is caught."
                    if bluff else f"{self.L(s)} held no {was}. It was honest."),
                    seat=victim, speech=d.speech, thought=d.thought, target=s, guilty=bluff)
        self.know[victim].append(f"({self.L(s)} showed you their hand: {', '.join(self.hands[s]) or 'empty'}.)")
        if bluff:
            self.draw(s, 4, "bluff", f"{self.L(s)} draws {{n}}.")
            return False
        self.lacks[s] = {**self.lacks[s], was: 0}
        self.draw(victim, 6, "challenge", f"{self.L(victim)} draws {{n}} and is skipped.")
        return True

    # ── a round, and the match ──────────────────────────────────────
    def deal(self):
        self.clear()
        self.deck = full_deck()
        self.rng.shuffle(self.deck)
        dealer = self.order[(self.round - 2) % self.n]   # so Seat 1 opens the first round
        for s in self.order:
            self.hands[s] = [self.deck.pop() for _ in range(HAND)]
            self.show_hand(s)
        while self.deck[-1] == WILD4:   # a wild+4 may not start the pile
            self.rng.shuffle(self.deck)
        top = self.deck.pop()
        self.pile = [top]
        self.colour = colour_of(top) or ""
        first, face = self.after(dealer), face_of(top)
        if face == "reverse":
            self.dir = -1
            first = self.after(dealer) if self.n > 2 else dealer
        self.turn = first
        self.public("deal", f"Seven cards each. The first card is {top}.", card=top)
        if is_wild(top):
            d = self.ask(first, "The first card is a wild: name the colour to start with.", ["thought", "speech", "choice"],
                         list(COLOURS), doing="naming a colour")
            self.colour = d.choice
            self.public("name", f"{self.L(first)} names {d.choice}.", seat=first, speech=d.speech, thought=d.thought)
        elif face == "skip":
            self.turn = self.after(first)
            self.public("skip", f"{self.L(first)} is skipped.", seat=first)
        elif face == "+2":
            self.turn = self.after(first)
            self.draw(first, 2, "+2", f"{self.L(first)} draws {{n}} and is skipped.")

    def play_round(self) -> int | None:
        """The seat that went out, or None when nobody could."""
        self.round += 1
        self.narr.heading(f"Round {self.round}", "day")
        self.deal()
        for _ in range(self.max_turns):
            s = self.turn
            self.take_turn(s)
            if not self.hands[s]:
                got = sum(points(c) for x in self.order for c in self.hands[x])
                self.scores[s] += got
                self.public("round", f"{self.L(s)} goes out and scores {got} points.", seat=s, points=got,
                            hands={x: list(self.hands[x]) for x in self.order})
                return s
        return None

    def run(self) -> dict:
        while True:
            out = self.play_round()
            if out is None:
                winner, name, why = None, "draw", f"nobody went out in {self.max_turns} turns"
                break
            if self.scores[out] >= self.target:
                winner, name = out, self.players[out].name
                why = (f"first to {self.target} points, with {self.scores[out]}, after {self.round} rounds" if self.target
                       else f"out of cards first, for {self.scores[out]} points")
                break
        self.narr.heading("Game over", "day")
        winners = [winner] if winner else []
        self.narr.event("end", {"winner": name, "reason": why, "winners": winners, "scores": self.scores},
                        f"{'Draw' if winner is None else self.L(winner) + ' wins'}: {why}.")
        return {"winner": name, "reason": why, "winners": winners, "rounds": self.round, "share": 1 / self.n,
                "scores": dict(self.scores), "names": {s: p.name for s, p in self.players.items()}}
