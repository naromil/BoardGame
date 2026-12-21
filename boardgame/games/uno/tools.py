"""Helper tools for UNO: what a player could count and calculate with perfect patience.

They read only what this player has seen: their own hand, the face-up pile, how many cards each hand holds, and who
had to draw on which colour. The move rater deals the unseen cards out at random in every way that fits those facts,
plays each deal to the end with simple players, and reports how often each move wins.
"""

from __future__ import annotations

import random
import time
from collections import Counter
from math import comb

from ...intelligence import Tool
from .cards import ACTIONS, COLOURS, WILD, WILD4, colour_of, full_deck, playable, split_choice

# ── the simulator: cards as small ints, colour * 13 + face; 52 = wild, 53 = wild+4 ──
FACES = [str(n) for n in range(10)] + ACTIONS
SKIP, REVERSE, PLUS2, W, W4 = 10, 11, 12, 52, 53
CODE = {f"{c} {f}": i * 13 + j for i, c in enumerate(COLOURS) for j, f in enumerate(FACES)} | {WILD: W, WILD4: W4}
WEIGHT = [f if f < 10 else 20 for f in range(13)]   # simple players shed their expensive cards first


def playout(hands: list[list[int]], deck: list[int], pile: list[int], top: int, colour: int, turn: int, d: int,
            rng: random.Random, limit: int = 400) -> int:
    """Plays on with simple players until someone goes out; returns their index (-1 = nobody)."""
    n, rnd = len(hands), rng.random

    def give(i, k):
        for _ in range(k):
            if not deck:
                deck.extend(pile)
                pile.clear()
                rng.shuffle(deck)
                if not deck:
                    return
            hands[i].append(deck.pop())

    for _ in range(limit):
        hand = hands[turn]
        face = top % 13 if top < W else -1
        best, score = -1, -1.0
        for c in hand:
            if c >= W:
                v = 1 + rnd() if c == W else .5 + rnd()   # wilds are kept for when nothing else fits
            elif c // 13 == colour or c % 13 == face:
                v = 3 + WEIGHT[c % 13] + 6 * rnd()
            else:
                continue
            if v > score:
                best, score = c, v
        if best < 0:
            give(turn, 1)
            c = hand[-1] if hand else -1
            if c >= 0 and (c >= W or c // 13 == colour or c % 13 == face):
                best = c
            else:
                turn = (turn + d) % n
                continue
        hand.remove(best)
        pile.append(top)
        top = best
        if best >= W:
            held = [0, 0, 0, 0]
            for c in hand:
                if c < W:
                    held[c // 13] += 1
            colour = held.index(max(held)) if hand else colour
        else:
            colour = best // 13
        if not hand:
            return turn
        f = best % 13 if best < W else best
        if f == REVERSE:
            d = -d
        nxt = (turn + d) % n
        if f == SKIP or (f == REVERSE and n == 2):
            nxt = (nxt + d) % n
        elif f == PLUS2:
            give(nxt, 2)
            nxt = (nxt + d) % n
        elif f == W4:
            give(nxt, 4)
            nxt = (nxt + d) % n
        turn = nxt
    return -1


def unseen(game, seat: int) -> list[str]:
    left = Counter(full_deck())
    left.subtract(game.hands[seat])
    left.subtract(game.pile)
    return list(left.elements())


def deal_unseen(game, seat: int, cards: list[str], rng: random.Random) -> tuple[dict[int, list[str]], list[str]]:
    """One way the hidden cards may lie: random hands that respect which colours players were seen to lack."""
    cards = list(cards)
    rng.shuffle(cards)
    hands = {}
    for s in sorted((x for x in game.order if x != seat), key=lambda x: -len(game.lacks[x])):
        need, lacks = len(game.hands[s]), game.lacks[s]
        got: list[str] = []
        if lacks:
            fresh = min(need, min(lacks.values()))   # cards drawn since may be anything
            i = len(cards) - 1
            while len(got) < need - fresh and i >= 0:
                if colour_of(cards[i]) not in lacks:
                    got.append(cards.pop(i))
                i -= 1
        while len(got) < need and cards:
            got.append(cards.pop())
        hands[s] = got
    return hands, cards


def rate_moves(game, seat: int, choices: list[str], rng: random.Random, deals: int, budget: float) -> dict[str, float]:
    """The share of playouts this player wins after each choice, every choice tried on the same deals."""
    order, me = game.order, game.order.index(seat)
    pool = unseen(game, seat)
    wins: Counter = Counter()
    done, stop = 0, time.monotonic() + budget
    top, colour = CODE[game.pile[-1]], COLOURS.index(game.colour)
    under = [CODE[c] for c in game.pile[:-1]]
    while done < deals and (done < 8 or time.monotonic() < stop):
        hidden, deck = deal_unseen(game, seat, pool, rng)
        base = [[CODE[c] for c in (game.hands[seat] if s == seat else hidden[s])] for s in order]
        base_deck, seed = [CODE[c] for c in deck], rng.random()
        for ch in choices:
            hands, cards, pile = [list(x) for x in base], list(base_deck), list(under)
            t, col, d, n = top, colour, game.dir, len(order)
            nxt = (me + d) % n
            hits = 0
            if ch == "draw" or ch == "keep":
                if ch == "draw" and cards:
                    hands[me].append(cards.pop())
            else:
                card, named = split_choice(ch)
                code = CODE[card]
                hands[me].remove(code)
                pile.append(t)
                t, col = code, COLOURS.index(named) if named else code // 13
                if not hands[me]:
                    wins[ch] += 1
                    continue
                f = code % 13 if code < W else code
                if f == REVERSE:
                    d = -d
                    nxt = (me + d) % n
                hits = {PLUS2: 2, W4: 4}.get(f, 0)
                if hits or f == SKIP or (f == REVERSE and n == 2):
                    for _ in range(min(hits, len(cards))):
                        hands[nxt].append(cards.pop())
                    nxt = (nxt + d) % n
            wins[ch] += playout(hands, cards, pile, t, col, nxt, d, random.Random(seed)) == me
        done += 1
    return {ch: wins[ch] / done for ch in choices}


def bluff_odds(game, seat: int, accused: int, colour: str) -> float:
    """How likely a random hand of that size, from the cards this player hasn't seen, holds the colour."""
    pool = unseen(game, seat)
    size = len(game.hands[accused])
    lack = game.lacks[accused].get(colour)
    if lack is not None:
        size = min(size, lack)   # only the cards drawn since they were seen to lack it can be of that colour
    has = sum(colour_of(c) == colour for c in pool)
    return 1 - comb(len(pool) - has, size) / comb(len(pool), size) if size <= len(pool) else 1.0


# ── the tools ────────────────────────────────────────────────────────
class CardCount(Tool):
    name = "Card count"
    min_intelligence = 2

    def run(self, game, seat, intelligence, rng):
        if not game.pile:
            return None
        left = unseen(game, seat)
        by = Counter(colour_of(c) or c for c in left)
        lines = ["Cards you have not seen (in other hands or the draw pile): "
                 + ", ".join(f"{by[c]} {c}" for c in COLOURS) + f", {by[WILD]} wild, {by[WILD4]} wild+4."]
        if intelligence >= 3:
            for c in COLOURS:
                faces = Counter(x.split(" ")[1] for x in left if colour_of(x) == c)
                lines.append(f"- {c}: " + (" ".join(f + (f"×{k}" if k > 1 else "") for f in FACES if (k := faces[f])) or "none"))
            for s in game.order:
                for c, since in game.lacks[s].items():
                    if s != seat and since < len(game.hands[s]):
                        lines.append(f"- {game.L(s)} could not play on {c}; has drawn {since} card{'s' if since != 1 else ''} since.")
        return "\n".join(lines)


class MoveRater(Tool):
    name = "Move rater"
    min_intelligence = 4

    def run(self, game, seat, intelligence, rng):
        sharp = intelligence >= 5
        if game.asked == ["accept", "challenge"]:
            who, colour = game.accused
            p = bluff_odds(game, seat, who, colour)
            if not sharp:
                p = min(1, max(0, round((p + rng.uniform(-.15, .15)) * 10) / 10))
            return (f"A random hand like {game.L(who)}'s would hold {colour}, making the wild+4 a bluff, "
                    f"{'about ' if not sharp else ''}{p:.0%} of the time. How they play is for you to judge.")
        if game.asked == COLOURS:
            return None   # only naming the first colour
        rate = rate_moves(game, seat, game.asked, rng, *((800, 2.5) if sharp else (40, 0.6)))
        if not sharp:
            rate = {c: min(1, max(0, round((v + rng.uniform(-.08, .08)) * 20) / 20)) for c, v in rate.items()}
        ranked = sorted(rate.items(), key=lambda kv: -kv[1])
        note = "" if sharp else " Roughly, from few tries."
        return ("How often you go out first after each move, over many random deals that fit what you have seen, if everyone"
                f" then plays simply and no one challenges.{note}\n" + "\n".join(f"- {c}: {v:.0%}" for c, v in ranked))


TOOLS = [CardCount(), MoveRater()]
