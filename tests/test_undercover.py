import json
import random
import re
import unittest

from boardgame.games.undercover import OPTIONS, check, tools, words
from boardgame.games.undercover.game import BLANK, CIVILIAN, UNDERCOVER, Undercover, mask, parts
from boardgame.narrator import Narrator
from boardgame.players import Decision, Player
from boardgame.web import server


class Script(Player):
    """Answers from a list, then says something new each time. A vote that isn't possible goes to the first who can have it."""

    def __init__(self, seat, answers=(), intelligence=None, human=False):
        self.seat, self.name, self.answers, self.intelligence, self.is_human = seat, f"P{seat}", list(answers), intelligence, human
        self.asked = []

    def decide(self, rules, view, task, fields, choices):
        self.asked.append({"view": view, "task": task, "fields": fields, "choices": choices})
        a = self.answers.pop(0) if self.answers else {}
        choice = (a["choice"] if a.get("choice") in choices else choices[0]) if choices else None
        return Decision(choice=choice, speech=a.get("speech", f"clue {self.seat}-{len(self.asked)}"), data={"guess": a.get("guess")},
                        fallback=a.get("fallback", False))


class Recorder(Narrator):
    def __init__(self):
        super().__init__(None, reveal=False, thoughts=False, quiet=True)
        self.events = []

    def event(self, kind, data, text=None, secret=False):
        self.events.append({"kind": kind, "secret": secret, **json.loads(json.dumps(data))})
        super().event(kind, data, text, secret)

    def of(self, kind):
        return [e for e in self.events if e["kind"] == kind]


def table(camps, answers=None, intelligence=None, **options):
    """A game with these camps by seat, over 牛奶 and 豆浆."""
    camps = [{"c": CIVILIAN, "u": UNDERCOVER, "b": BLANK}[c] for c in camps]
    ps = [Script(i, (answers or {}).get(i, ()), intelligence) for i in range(1, len(camps) + 1)]
    g = Undercover(ps, {"undercovers": camps.count(UNDERCOVER), "blank": BLANK in camps, **options}, Recorder(), seed=1)
    g.parallel = False
    g.words = {CIVILIAN: "牛奶", UNDERCOVER: "豆浆", BLANK: None}
    g.camp = dict(enumerate(camps, start=1))
    return g


def rounds(*votes):
    """One seat's answers: a description and a vote for each round."""
    return [x for k, v in enumerate(votes) for x in ({"speech": f"{random.random()}"}, {"choice": v, "speech": f"why {k}"})]


class WordsTest(unittest.TestCase):
    def test_every_word_stands_once_and_can_be_told_apart(self):
        for lang, least in (("zh", 120), ("en", 60)):
            gs = words.groups(lang)
            all_ = [w for g in gs for w in g]
            self.assertGreaterEqual(len(gs), least)
            self.assertEqual(sorted({w for w in all_ if all_.count(w) > 1}), [])
            for g in gs:
                self.assertGreaterEqual(len(g), 3, g)
                self.assertEqual([(a, b) for a in g for b in g if a != b and a in b], [])

    def test_the_word_and_its_pieces_may_not_be_said(self):
        self.assertEqual(parts("牛奶"), ["牛", "奶"])
        self.assertEqual(parts("饺子"), ["饺"])
        self.assertEqual(parts("hot air balloon"), ["balloon"])
        self.assertEqual(mask("牛奶很白，奶味重", "牛奶"), ("□□很白，□味重", ["牛奶", "奶"]))
        self.assertEqual(mask("孩子爱吃", "饺子"), ("孩子爱吃", []))
        self.assertEqual(mask("Two Tigers, no tigerish", "tiger"), ("Two □□□□□, no tigerish", ["tiger"]))
        self.assertEqual(mask("我爱玩minecraft的", "Minecraft")[1], ["Minecraft"])
        self.assertEqual(mask("anything", None), ("anything", []))


class RoundTest(unittest.TestCase):
    def test_the_civilians_find_the_undercover(self):
        g = table("ccuc", {1: rounds(3), 2: rounds(3), 3: rounds(1), 4: rounds(3)})
        r = g.run()
        self.assertEqual((r["winner"], r["winners"], r["rounds"]), (CIVILIAN, [1, 2, 4], 1))
        self.assertIn("牛奶", g.narr.of("end")[0]["more"])
        self.assertEqual(g.narr.of("death")[0]["camp"], UNDERCOVER)
        self.assertEqual(g.narr.of("speech")[0]["round"], 1)

    def test_the_undercover_lasts_to_the_last_three(self):
        g = table("ccucc", {1: rounds(5, 4), 2: rounds(5, 4), 3: rounds(5, 4), 4: rounds(5, 1), 5: rounds(1)})
        r = g.run()
        self.assertEqual((r["winner"], r["winners"], r["rounds"]), (UNDERCOVER, [3], 2))
        self.assertEqual([len(p.asked) for p in g.players.values()], [4, 4, 4, 4, 2])   # whoever is out is not asked again

    def test_two_undercovers_win_with_half_the_table(self):
        g = table("ccccuu", {s: rounds(1, 2, 3) for s in (2, 3, 4, 5, 6)} | {1: rounds(2)}, undercovers=2)
        r = g.run()
        self.assertEqual((r["winner"], r["winners"], r["rounds"]), (UNDERCOVER, [5, 6], 2))   # 2 of 4 are left
        self.assertIn("majority", r["reason"])

    def test_a_tie_is_described_again_and_a_second_tie_keeps_everyone(self):
        g = table("ccuc", {1: [{"speech": "x"}, {"choice": 2}, {"speech": "y"}], 2: [{"speech": "z"}, {"choice": 1}, {"speech": "w"}],
                           3: [{"speech": "q"}, {"choice": 1}, {"choice": 1}], 4: [{"speech": "p"}, {"choice": 2}, {"choice": 2}]})
        self.assertIsNone(g.play_round(1))
        self.assertEqual([e["label"] for e in g.narr.of("speech")], [""] * 4 + ["(PK)"] * 2)
        self.assertEqual(g.players[3].asked[-1]["choices"], [1, 2])
        self.assertEqual(len(g.alive), 4)
        self.assertEqual([v["label"] for v in g.vote_log], ["Round 1", "Round 1 (PK)"])

    def test_a_table_that_never_agrees_ends(self):
        g = table("ccuc", {s: rounds(*[s % 4 + 1] * 40) for s in (1, 2, 3, 4)}, max_rounds=3)
        r = g.run()
        self.assertEqual((r["winner"], r["rounds"]), (UNDERCOVER, 3))

    def test_the_next_round_opens_after_the_seat_that_left(self):
        g = table("cccccu", {s: rounds(4) for s in (1, 2, 3, 5, 6)})
        order = []
        g.play_round, play = (lambda first: order.append(first) or play(first)), g.play_round
        g.max_rounds = 2
        g.run()
        self.assertEqual(order[1], 5)


class DescribingTest(unittest.TestCase):
    def say(self, *speeches, camp="ccuc", **kw):
        g = table(camp, {1: [{"speech": s} if isinstance(s, str) else s for s in speeches]}, **kw)
        g.round = 1
        g.said[2] = [(1, "白色的，早上喝")]
        g.describe(1)
        return g

    def test_a_description_that_breaks_the_rules_is_asked_for_again(self):
        for bad, why in (("一种奶", "奶"), ("白色的, 早上喝!", "already said"), ("  ", "Say something"), ("很长" * 40, "too long")):
            g = self.say(bad, "能长高")
            self.assertEqual(g.said[1], [(1, "能长高")])
            self.assertIn(why, g.players[1].asked[1]["task"])
            self.assertEqual(sum(bad in l for k in g.know.values() for l in k if bad.strip()), 0)

    def test_after_three_tries_the_word_is_blacked_out(self):
        g = self.say("牛奶", "牛奶", "是牛奶")
        self.assertEqual(g.said[1], [(1, "是□□")])
        self.assertFalse(any("牛奶" in line for k in g.know.values() for line in k))

    def test_an_absent_player_is_not_asked_again(self):
        g = self.say({"speech": "", "fallback": True})
        self.assertEqual((g.said[1], len(g.players[1].asked)), ([(1, "……")], 1))

    def test_reasons_are_said_without_the_word(self):
        g = table("ccuc", {1: [{"choice": 3, "speech": "不像牛奶"}]})
        g.round = 1
        g.vote([1, 2, 3, 4], [1, 2, 3, 4])
        self.assertEqual(g.narr.of("info")[0]["said"]["1"], "不像□□")


class SecretsTest(unittest.TestCase):
    def test_nobody_is_told_their_camp_or_another_word(self):
        for reveal in (True, False):
            g = table("ccucccc", {s: rounds(1 if s != 1 else 2, 2, 4, 5) for s in range(1, 8)}, reveal=reveal, intelligence=3)
            g.run()
            for s, p in g.players.items():
                for q in p.asked:
                    self.assertNotIn("豆浆" if g.camp[s] == CIVILIAN else "牛奶", q["view"] + q["task"])
                    self.assertNotIn("You are an undercover", q["view"])
                    self.assertEqual("a civilian" in q["view"], reveal and "is voted out" in q["view"])
            for e in g.narr.events:
                if e["kind"] in ("setup", "card", "guess", "decision"):
                    self.assertTrue(e["secret"])
                elif e["kind"] != "end":
                    self.assertFalse(e["secret"])
                    self.assertEqual("camp" in e, e["kind"] == "death" and reveal)

    def test_a_seat_sees_its_own_card_and_nothing_hidden(self):
        g = table("ccuc")
        g.play_round(1)
        g.narr.events.insert(0, {"kind": "setup", "secret": True, "words": g.words})
        for s in g.players:
            g.narr.event("card", {"to": [s], "seat": s, "word": g.word(s)}, secret=True)
        seen = server.visible(g.narr.events, 3)
        self.assertEqual([(e["seat"], e["word"]) for e in seen if e["kind"] == "card"], [(3, "豆浆")])
        self.assertFalse(any("thought" in e or "牛奶" in json.dumps(e, ensure_ascii=False) for e in seen))

    def test_a_person_reads_plain_words(self):
        g = table("ccuc")
        g.players[1].is_human = True
        g.round = 1
        g.describe(1)
        g.vote([1, 2, 3, 4], [1, 2, 3, 4])
        for q in g.players[1].asked:
            self.assertNotIn('"speech"', q["task"])
        self.assertIn("牛奶", g.players[1].asked[0]["task"])


class BlankAndGuessTest(unittest.TestCase):
    def play(self, camps, guess, **kw):
        out = camps.index("b" if "b" in camps else "u") + 1
        a = {s: rounds(out if s != out else 1) for s in range(1, len(camps) + 1)}
        a[out].append({"guess": guess})
        return table(camps, a, **kw)

    def test_the_blank_wins_alone_with_the_word(self):
        g = self.play("cbucccc", " 牛奶。")
        r = g.run()
        self.assertEqual((r["winner"], r["winners"], r["rounds"]), (BLANK, [2], 1))
        self.assertIn("empty", g.players[2].asked[0]["task"])

    def test_a_wrong_guess_is_known_to_be_wrong_and_the_game_goes_on(self):
        g = self.play("cbucccc", "豆浆")
        self.assertIsNone(g.play_round(1))
        self.assertFalse(g.narr.of("guessed")[0]["right"])
        self.assertNotIn("豆浆", g.narr.of("guessed")[0]["text"])

    def test_without_reveal_a_blank_leaves_like_anyone(self):
        g = self.play("cbucccc", "豆浆", reveal=False)
        waits, waiting = [], g.narr.waiting
        g.narr.waiting = lambda s, doing, secret=False: waits.append((doing, secret)) or waiting(s, doing, secret)
        g.play_round(1)
        self.assertEqual(g.narr.of("guessed"), [])
        self.assertEqual(waits[-1], ("guessing the word", True))

    def test_a_caught_undercover_guesses_only_if_the_lineup_says_so(self):
        g = self.play("cucc", "牛奶")
        self.assertEqual(g.run()["winner"], CIVILIAN)
        g = self.play("cucc", "牛奶", last_guess=True)
        self.assertEqual((g.run()["winner"], len(g.gone)), (UNDERCOVER, 1))

    def test_the_blank_lasts_beside_the_undercover(self):
        g = table("cbuc" + "ccc", {s: rounds(1, 4, 5) for s in range(1, 8)} | {1: rounds(2)})
        r = g.run()
        self.assertEqual((r["winner"], r["winners"]), (UNDERCOVER, [2, 3]))


class SetupTest(unittest.TestCase):
    def test_how_many_play(self):
        self.assertEqual([check(n, {})[0] for n in range(4, 11)], [1, 1, 1, 1, 2, 2, 2])
        for n, o in ((3, {}), (11, {}), (4, {"undercovers": 2}), (4, {"blank": True}), (6, {"undercovers": -1})):
            with self.assertRaises(ValueError):
                check(n, o)
        self.assertEqual({o["key"] for o in OPTIONS}, {"undercovers", "blank", "reveal", "last_guess"})

    def test_a_pair_of_your_own(self):
        g = Undercover([Script(i) for i in range(1, 6)], {"words": ["Go", "Rust"]}, Recorder(), seed=2)
        self.assertEqual({g.words[CIVILIAN], g.words[UNDERCOVER]}, {"Go", "Rust"})
        with self.assertRaises(ValueError):
            Undercover([Script(i) for i in range(1, 6)], {"words": ["Go", "go"]}, Recorder(), seed=2)


    def test_the_editor_refuses_a_table_that_cannot_play(self):
        seats = [{"profile": p} for p in ("ada", "bram", "cleo", "dov")]
        with self.assertRaisesRegex(ValueError, "more than half"):
            server.save_lineup("never-written", {"game": "undercover", "default_provider": "mock", "options": {"undercovers": 2}, "seats": seats})

    def test_guests_are_served_every_script_of_the_page(self):
        page = (server.STATIC / "index.html").read_text()
        self.assertLessEqual(set(re.findall(r'src="/([\w.]+)"', page)), server.GUEST_FILES)


class ToolsTest(unittest.TestCase):
    def view(self, level, camps="ccucc", seat=1, **kw):
        g = table(camps, {s: rounds(5 if s != 5 else 1) for s in range(1, 6)}, **kw)
        g.play_round(1)
        g.players[seat].intelligence = level
        g.put(seat, "?", ["speech"])
        return g.players[seat].asked[-1]["view"]

    def test_each_level_adds_its_aids(self):
        heads = [t.name for t in tools.TOOLS]
        for level, n in ((1, 0), (2, 1), (3, 3), (4, 4), (5, 4)):
            self.assertEqual([h for h in heads if f"## {h}" in self.view(level)], heads[:n])

    def test_close_words(self):
        self.assertIn("The other word is 椰汁 or 豆浆 or 酸奶.", self.view(5))
        rough = self.view(4)
        self.assertIn("豆浆", rough)
        self.assertIn("可乐", rough)
        self.assertNotIn("Words close", self.view(5, "cbuccccc", seat=2))

    def test_the_count(self):
        self.assertIn("once 1 more civilian is voted out", self.view(3))
        self.assertIn("yours 25% of the time", self.view(3))   # one civilian of five is out and known


if __name__ == "__main__":
    unittest.main()
