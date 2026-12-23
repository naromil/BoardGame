from .game import SEATS, Undercover as Game, check  # noqa: F401

DESCRIPTION = "谁是卧底: everyone describes a secret word, and someone's word is not the same. Nobody knows whose."
OPTIONS = [
    {"key": "undercovers", "label": "Undercovers", "type": "int", "default": 0, "hint": "0 = by seats: one, or two from 8 players"},
    {"key": "blank", "label": "A blank card (白板)", "type": "bool", "default": False},
    {"key": "reveal", "label": "Say what an outed player was", "type": "bool", "default": True},
    {"key": "last_guess", "label": "A caught undercover may guess the word", "type": "bool", "default": False},
]
AIDS = {1: "no aids", 2: "the latest votes", 3: "every vote, everyone's descriptions side by side, and the count",
        4: "the same + a list of words that holds the other one", 5: "the same + the two or three words the other one can be"}
