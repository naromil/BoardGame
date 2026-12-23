"""Helper tools for 谁是卧底: a perfect memory, some counting, and a feeling for which words are close.

They read what was said and voted aloud and the player's own card. Whether a description fits a word is left to the model.
"""

from __future__ import annotations

from ...intelligence import Tool
from ..table import VoteLedger
from .words import groups


class Notebook(Tool):
    name = "Everything each player said"
    min_intelligence = 3

    def run(self, game, seat, intelligence, rng):
        lines = [f"- {game.L(s)}{'' if s in game.alive else ', out'}: " + " · ".join(f"R{r} {text}" for r, text in said)
                 for s, said in game.said.items() if said and s != seat]
        return "\n".join(lines) or None


class Count(Tool):
    name = "The count"
    min_intelligence = 3

    def run(self, game, seat, intelligence, rng):
        lines = []
        blank = game.word(seat) is None
        if game.reveal:
            under, blanks, n = game.left("undercover"), game.left("blank"), len(game.alive)
            miss, civilians = 0, n - under - blanks
            while civilians - miss + under + blanks > 3 and civilians - miss > under + blanks:
                miss += 1
            lines.append(f"The undercover side has won once {miss} more civilian{'s are' if miss != 1 else ' is'} voted out.")
        else:
            under, blanks, n = game.under, game.blanks, game.n
        if not blank and seat in game.alive:
            lines.append(f"Going by numbers alone, the odd word is yours {under / (n - blanks):.0%} of the time."
                         " What the others said should move that up or down.")
        return "\n".join(lines) or None


USE = (" You may be holding the odd one, so the safe clue is one that is true of your word and of these as well; a clue only"
       " your word fits gives you away.")


class CloseWords(Tool):
    name = "Words close to yours"
    min_intelligence = 4

    def run(self, game, seat, intelligence, rng):
        mine, all_ = game.word(seat), groups(game.language)
        i = next((k for k, g in enumerate(all_) if mine in g), None)
        if i is None:
            return None   # a blank, or a pair from the lineup's file
        if intelligence >= 5:
            near = sorted(w for w in all_[i] if w != mine)
            return "The other word is " + " or ".join(near) + "." + USE
        near = sorted(w for g in all_[max(0, i - 1):i + 2] for w in g if w != mine)
        return "The other word is probably among these: " + ", ".join(near) + "." + USE


TOOLS = [VoteLedger(), Notebook(), Count(), CloseWords()]
