"""The UNO deck and the rules text. A card is a short string: "red 5", "blue skip", "green +2", "wild", "wild+4"."""

from __future__ import annotations

COLOURS = ["red", "yellow", "green", "blue"]
WILD, WILD4 = "wild", "wild+4"
ACTIONS = ["skip", "reverse", "+2"]


def full_deck() -> list[str]:
    """108 cards: per colour one 0 and two of each 1-9, skip, reverse and +2; four wilds and four wild+4."""
    faces = ["0"] + [str(n) for n in range(1, 10)] * 2 + ACTIONS * 2
    return [f"{c} {f}" for c in COLOURS for f in faces] + [WILD] * 4 + [WILD4] * 4


def is_wild(card: str) -> bool:
    return card in (WILD, WILD4)


def colour_of(card: str) -> str | None:
    return None if is_wild(card) else card.split(" ")[0]


def face_of(card: str) -> str:
    return card if is_wild(card) else card.split(" ")[1]


def points(card: str) -> int:
    f = face_of(card)
    return 50 if is_wild(card) else 20 if f in ACTIONS else int(f)


def split_choice(choice: str) -> tuple[str, str | None]:
    """"wild red" → ("wild", "red"); "red 5" → ("red 5", None)."""
    head, _, tail = choice.partition(" ")
    return (head, tail) if is_wild(head) else (choice, None)


def hand_order(card: str):
    f = face_of(card)
    rank = int(f) if f.isdigit() else 10 + (ACTIONS + [WILD, WILD4]).index(f)
    return (len(COLOURS) if is_wild(card) else COLOURS.index(colour_of(card)), rank)


def playable(card: str, top: str, colour: str) -> bool:
    return is_wild(card) or colour_of(card) == colour or (not is_wild(top) and face_of(card) == face_of(top))


def rules_text(n: int, target: int, challenge: bool) -> str:
    match = (f"The match goes to the first player with {target} points." if target else "The game is one round.")
    four = ("wild+4 (Wild Draw Four): name the colour; the next player draws four and loses their turn. It is only"
            " honest when you hold no card of the colour in play. You may play it anyway as a bluff: the next player"
            " may challenge. If you did hold that colour, you draw the four cards instead and they play on; if you"
            " did not, they draw six." if challenge else
            "wild+4 (Wild Draw Four): name the colour; the next player draws four and loses their turn. You may play"
            " it only when you hold no card of the colour in play.")
    return f"""# The game: UNO
{n} players, seven cards each. Be the first to get rid of all your cards. {match}

- On your turn play one card that matches the card on the pile by colour, by number or by symbol, or a wild card.
- If you can't or don't want to play, draw one card; if it can be played you may play it at once, else your turn ends.
- skip: the next player loses their turn. reverse: the direction of play turns round{' (with two players it is a skip)' if n == 2 else ''}.
- +2: the next player draws two and loses their turn. Draw cards do not stack.
- wild: name the colour to go on with.
- {four}
- When you play your last card but one you must call UNO; whoever forgets draws two.
- Whoever goes out scores the cards left in the other hands: numbers at face value, skip, reverse and +2 twenty each,
  wild and wild+4 fifty each.

Cards are written "red 5", "blue skip", "green +2", "wild", "wild+4". Playing a wild names its colour too: "wild red".

# At this table
Everyone plays for themself: "your side" is you alone. Talk is free: tease, threaten, complain, plead or lie about your
hand, but nobody has to believe it. Your character shows in how you play: how hard you push is how readily you hit others
with draw cards and skips; how well you lie is how you bluff, in talk and with wild+4; how readily you believe others is
how seldom you challenge; how bold you are is how long you gamble on holding expensive cards."""
