import random
import unittest
from collections import Counter

from boardgame.games.uno import cards, tools
from boardgame.games.uno.game import Uno
from boardgame.narrator import Narrator
from boardgame.players import Decision, Player


class Script(Player):
    """Answers from a list, then with the first legal choice that isn't drawing."""

    def __init__(self, seat, answers=(), intelligence=None, human=False):
        self.seat, self.name, self.answers, self.intelligence, self.is_human = seat, f"P{seat}", list(answers), intelligence, human
        self.asked = []

    def decide(self, rules, view, task, fields, choices):
        self.asked.append({"view": view, "task": task, "fields": fields, "choices": choices})
        a = self.answers.pop(0) if self.answers else {"choice": choices[0]}
        assert a["choice"] in choices, (a["choice"], choices)
        return Decision(choice=a["choice"], speech=a.get("speech", ""), data={"uno": a.get("uno", True)})


class Recorder(Narrator):
    def __init__(self):
        super().__init__(None, reveal=False, thoughts=False, quiet=True)
        self.events = []

    def event(self, kind, data, text=None, secret=False):
        self.events.append({"kind": kind, "secret": secret, **data})
        super().event(kind, data, text, secret)


def table(hands, top, colour=None, answers=None, deck=None, **options):
    """A game stopped in mid-round, with these hands and this card on the pile. Seat 1 is to play."""
    ps = [Script(i, (answers or {}).get(i, ())) for i in range(1, len(hands) + 1)]
    g = Uno(ps, options, Recorder(), seed=1)
    g.hands = {i: list(h) for i, h in enumerate(hands, start=1)}
    g.pile, g.colour = [top], colour or cards.colour_of(top)
    g.deck = list(deck or ["green 1"] * 20)
    return g


def ch(c, **kw):
    return {"choice": c, **kw}


class CardsTest(unittest.TestCase):
    def test_deck(self):
        deck = cards.full_deck()
        self.assertEqual(len(deck), 108)
        self.assertEqual(sum(cards.points(c) for c in deck), 1240)
        self.assertEqual(Counter(deck)["red 0"], 1)
        self.assertEqual(Counter(deck)["blue +2"], 2)

    def test_matching(self):
        self.assertTrue(cards.playable("red 5", "red 9", "red"))
        self.assertTrue(cards.playable("blue skip", "red skip", "red"))
        self.assertTrue(cards.playable("wild", "red 9", "red"))
        self.assertFalse(cards.playable("blue 5", "red 9", "red"))
        self.assertTrue(cards.playable("blue 5", "wild", "blue"))   # the named colour counts, not the wild's face
        self.assertFalse(cards.playable("green 5", "wild", "blue"))


class TurnTest(unittest.TestCase):
    def test_number_skip_reverse_and_draw_two(self):
        for card, nxt, extra in (("red 5", 2, 0), ("red skip", 3, 0), ("red reverse", 4, 0), ("red +2", 3, 2)):
            g = table([[card, "blue 1", "blue 2"], ["blue 1"], ["blue 1"], ["blue 1"]], "red 9", answers={1: [ch(card)]})
            g.take_turn(1)
            self.assertEqual((g.turn, len(g.hands[2])), (nxt, 1 + extra), card)

    def test_reverse_is_a_skip_for_two(self):
        g = table([["red reverse", "blue 1", "blue 2"], ["blue 1"]], "red 9")
        g.take_turn(1)
        self.assertEqual(g.turn, 1)

    def test_no_playable_card_draws_without_asking_and_may_play_the_card(self):
        g = table([["blue 1", "blue 2"], ["blue 1"]], "red 9", deck=["red 3"], answers={1: [ch("red 3")]})
        g.take_turn(1)
        self.assertEqual(g.pile[-1], "red 3")
        self.assertEqual(g.players[1].asked[0]["choices"], ["red 3", "keep"])
        g = table([["blue 1", "blue 2"], ["blue 1"]], "red 9", deck=["green 3"])
        g.take_turn(1)
        self.assertEqual((g.players[1].asked, len(g.hands[1]), g.turn), ([], 3, 2))
        self.assertEqual(g.lacks[1], {"red": 1})

    def test_forgetting_uno_costs_two(self):
        for said, left in (({"uno": True}, 1), ({"uno": False}, 3), ({"uno": False, "speech": "UNO, friends"}, 1)):
            g = table([["red 5", "blue 1"], ["blue 1"]], "red 9", answers={1: [ch("red 5", **said)]})
            g.take_turn(1)
            self.assertEqual(len(g.hands[1]), left, said)

    def test_wild_draw_four_and_the_challenge(self):
        honest, bluff = ["wild+4", "blue 1", "blue 2"], ["wild+4", "red 1", "blue 2"]
        for hand, reply, mine, theirs, nxt in ((honest, "accept", 2, 5, 3), (bluff, "accept", 2, 5, 3),
                                               (honest, "challenge", 2, 7, 3), (bluff, "challenge", 6, 1, 2)):
            g = table([hand, ["blue 1"], ["blue 1"]], "red 9", answers={1: [ch("wild+4 blue")], 2: [ch(reply)]})
            g.take_turn(1)
            self.assertEqual((len(g.hands[1]), len(g.hands[2]), g.turn, g.colour), (mine, theirs, nxt, "blue"), (hand, reply))

    def test_without_challenges_the_four_must_be_honest(self):
        g = table([["wild+4", "red 1"], ["blue 1"]], "red 9", challenge=False)
        self.assertEqual(g.options(1), ["red 1"])

    def test_a_wild_four_as_the_last_card_is_always_honest(self):
        g = table([["wild+4"], ["blue 1"]], "red 9", answers={1: [ch("wild+4 red")], 2: [ch("challenge")]})
        g.take_turn(1)
        self.assertEqual(g.hands[1], [])
        self.assertEqual(len(g.hands[2]), 7)

    def test_the_pile_is_shuffled_back_and_cards_can_run_out(self):
        g = table([["blue 1"], ["blue 1"]], "red 9", deck=["green 1"])
        g.pile = ["red 1", "red 2", "red 9"]
        self.assertEqual(len(g.take(1, 5)), 3)
        self.assertEqual((g.pile, g.deck), (["red 9"], []))


class GameTest(unittest.TestCase):
    def play(self, n, seed, **options):
        rng = random.Random(seed)
        ps = [Script(i) for i in range(1, n + 1)]
        for p in ps:
            p.decide = lambda r, v, t, f, c: Decision(choice=rng.choice(c[:-1] if c[-1] in ("draw", "keep") else c),
                                                      data={"uno": rng.random() < .8})
        g = Uno(ps, options, Recorder(), seed=seed)
        turn = g.take_turn

        def checked(s):
            turn(s)
            self.assertEqual(Counter(g.deck + g.pile + sum(g.hands.values(), [])), Counter(cards.full_deck()))
        g.take_turn = checked
        return g, g.run()

    def test_whole_games_keep_every_card_and_have_a_winner(self):
        for n in (2, 3, 6, 10):
            for seed in range(8):
                g, r = self.play(n, seed)
                self.assertEqual(len(r["winners"]), 1)
                self.assertFalse(g.hands[r["winners"][0]])
                self.assertEqual(r["share"], 1 / n)

    def test_a_match_runs_to_its_target(self):
        g, r = self.play(4, 3, target=300)
        self.assertGreaterEqual(r["scores"][r["winners"][0]], 300)
        self.assertGreater(r["rounds"], 1)

    def test_hands_are_only_ever_logged_to_their_owner(self):
        g, _ = self.play(4, 5)
        for e in g.narr.events:
            if e["kind"] == "hand":
                self.assertTrue(e["secret"])
                self.assertEqual(e["to"], [e["seat"]])
            elif not e["secret"] and e["kind"] != "round":
                self.assertNotIn("hands", e)
                self.assertNotIn("You drew", e.get("text", ""))

    def test_seat_count(self):
        with self.assertRaises(ValueError):
            Uno([Script(1)], {}, Recorder())


class ToolsTest(unittest.TestCase):
    def test_levels(self):
        g = table([["red 5", "blue 9", "wild"], ["blue 1"] * 4, ["green 2"] * 4], "red 9")
        g.lacks[2] = {"red": 1}
        g.asked = g.options(1) + ["draw"]
        from boardgame.intelligence import run_tools
        out = {i: run_tools(tools.TOOLS, g, 1, i, random.Random(1)) for i in (1, 2, 3, 4, 5)}
        self.assertEqual(out[1], "")
        self.assertNotIn("could not play on red", out[2])
        self.assertIn("Seat 2 (P2) could not play on red; has drawn 1 card since.", out[3])
        self.assertNotIn("Move rater", out[3])
        self.assertIn("Roughly", out[4])
        self.assertNotIn("Roughly", out[5])

    def test_no_tool_reads_a_hidden_hand(self):
        a = table([["red 5", "blue 9"], ["blue 1"] * 3], "red 9")
        b = table([["red 5", "blue 9"], ["wild"] * 3], "red 9")
        for g in (a, b):
            g.asked = g.options(1) + ["draw"]
        self.assertEqual(*[[t.run(g, 1, 5, random.Random(4)) for t in tools.TOOLS] for g in (a, b)])

    def test_deals_respect_what_players_were_seen_to_lack(self):
        g = table([["red 5"], ["blue 1"] * 5, ["blue 2"] * 5], "red 9")
        g.lacks[2] = {"red": 1, "green": 3}
        rng = random.Random(2)
        for _ in range(50):
            hands, deck = tools.deal_unseen(g, 1, tools.unseen(g, 1), rng)
            self.assertLessEqual(sum(cards.colour_of(c) == "red" for c in hands[2]), 1)
            self.assertEqual((len(hands[2]), len(hands[3])), (5, 5))
            self.assertEqual(len(deck) + 10 + 1 + 1, 108)

    def test_the_rater_sees_a_win_and_a_sure_bluff(self):
        g = table([["red 5"], ["blue 1"] * 3], "red 9")
        self.assertEqual(tools.rate_moves(g, 1, ["red 5", "draw"], random.Random(1), 20, 5)["red 5"], 1)
        g.lacks[2] = {"red": 0}
        self.assertEqual(tools.bluff_odds(g, 1, 2, "red"), 0)


if __name__ == "__main__":
    unittest.main()
