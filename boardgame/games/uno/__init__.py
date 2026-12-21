from .game import Uno as Game  # noqa: F401

DESCRIPTION = "UNO, the classic rules: match colour or face, bluff with Wild Draw Four and challenge it, call UNO."
SEATS = (2, 10)
OPTIONS = [
    {"key": "target", "label": "Play to (points)", "type": "int", "default": 0,
     "hint": "0 = one round; the classic match is 500"},
    {"key": "challenge", "label": "+4 can be challenged", "type": "bool", "default": True},
]
AIDS = {1: "no aids", 2: "colours left unseen", 3: "full card count + who lacks which colour",
        4: "card count + a few playouts of each move and the odds of a +4 bluff, blurred",
        5: "card count + hundreds of playouts of each move and the exact odds of a +4 bluff"}
