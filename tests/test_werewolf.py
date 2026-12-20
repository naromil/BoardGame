import io
import unittest
from contextlib import redirect_stdout

from boardgame import config
from boardgame.games import get_game
from boardgame.narrator import Narrator
from boardgame.players import AIPlayer, match_choice, parse_json_answer
from boardgame.profiles import Profile
from boardgame.providers import Mock


def table(n, seed):
    return [AIPlayer(seat=i, profile=Profile(id=f"p{i}", name=f"P{i}"), provider=Mock(seed=seed * 100 + i))
            for i in range(1, n + 1)]


def play(n, seed, **opts):
    narr = Narrator(None, reveal=True, thoughts=False, quiet=True)
    game = get_game("werewolf").Game(table(n, seed), opts, narr, seed=seed)
    return game, game.run()


class WerewolfTest(unittest.TestCase):
    def test_many_games_end_with_a_valid_winner(self):
        for n in (8, 9, 12):
            for seed in range(40):
                game, res = play(n, seed)
                self.assertIn(res["winner"], {"good", "wolves", "draw"})
                alive_roles = [game.role[s] for s in game.alive]
                if res["winner"] == "good":
                    self.assertNotIn("wolf", alive_roles)
                if res["winner"] == "wolves":
                    self.assertIn("wolf", alive_roles)

    def test_players_only_see_their_own_secrets(self):
        game, _ = play(9, 3)
        for s, lines in game.know.items():
            text = "\n".join(lines)
            if game.role[s] != "wolf":
                self.assertNotIn("whispered", text)
                self.assertNotIn("The werewolves are", text)
            if game.role[s] != "seer":
                self.assertNotIn("You checked", text)

    def test_witch_uses_each_potion_at_most_once(self):
        for seed in range(30):
            narr = Narrator(None, reveal=True, thoughts=False, quiet=True)
            game = get_game("werewolf").Game(table(9, seed), {}, narr, seed=seed)
            game.run()
            witch = [s for s in game.players if game.role[s] == "witch"][0]
            text = "\n".join(game.know[witch])
            self.assertLessEqual(text.count("You saved"), 1)
            self.assertLessEqual(text.count("You poisoned"), 1)

    def test_preset_size_mismatch_is_rejected(self):
        narr = Narrator(None, reveal=True, thoughts=False, quiet=True)
        with self.assertRaises(ValueError):
            get_game("werewolf").Game(table(9, 0), {"preset": "std8"}, narr)


class ParsingTest(unittest.TestCase):
    def test_parse_json_with_fences_and_chatter(self):
        self.assertEqual(parse_json_answer('Sure!\n```json\n{"choice": 3}\n```'), {"choice": 3})
        self.assertEqual(parse_json_answer('ok {"speech": "我是预言家", "choice": null} done'),
                         {"speech": "我是预言家", "choice": None})

    def test_match_choice(self):
        self.assertEqual(match_choice("3号", [1, 3, None]), 3)
        self.assertEqual(match_choice("Seat 3 (Ada)", [1, 3]), 3)
        self.assertIsNone(match_choice("abstain", [1, None]))
        self.assertEqual(match_choice("SAVE", ["save", "no"]), "save")


class ConfigTest(unittest.TestCase):
    def test_all_lineups_seat_with_mock(self):
        for f in (config.CONFIG / "lineups").glob("*.toml"):
            lineup = config.load_lineup(str(f))
            players = config.seat_players(lineup, provider_override="mock", seed=1)
            self.assertEqual(len(players), len(lineup["seats"]))

    def test_cli_mock_game_runs(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        from boardgame import session
        from boardgame.cli import main
        buf = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(session, "LOGS", Path(tmp)), redirect_stdout(buf):
            self.assertEqual(main(["play", "watch8", "--provider", "mock", "--seed", "5", "--lang", "en"]), 0)
        self.assertIn("Game over", buf.getvalue())


if __name__ == "__main__":
    unittest.main()


class IntelligenceTest(unittest.TestCase):
    def test_effort_follows_intelligence_unless_pinned(self):
        from boardgame.intelligence import effort_for
        self.assertEqual([effort_for(i) for i in range(1, 6)], ["low", "medium", "high", "xhigh", "max"])
        p = AIPlayer(seat=1, profile=Profile(id="x", name="X", intelligence=2, effort="max"), provider=Mock())
        self.assertEqual(p.effort, "max")

    def test_intelligence_is_not_in_the_prompt_but_flaws_are(self):
        prof = Profile(id="x", name="X", intelligence=5, flaws=["You trust the first seer claim."])
        text = prof.describe()
        self.assertNotIn("master", text)
        self.assertIn("You trust the first seer claim.", text)

    def test_tools_unlock_by_intelligence(self):
        import random
        from boardgame.games.werewolf.tools import TOOLS
        from boardgame.intelligence import run_tools
        game, _ = play(9, 2)
        self.assertEqual(run_tools(TOOLS, game, 1, 1, random.Random(0)), "")
        two = run_tools(TOOLS, game, 1, 2, random.Random(0))
        self.assertIn("Vote ledger", two)
        self.assertNotIn("World solver", two)
        self.assertIn("World solver", run_tools(TOOLS, game, 1, 5, random.Random(0)))

    def test_exact_solver_never_rules_out_the_truth(self):
        import random
        from boardgame.games.werewolf.tools import WorldSolver
        solver = WorldSolver()
        for n in (9, 12):
            for seed in range(5):
                narr = Narrator(None, reveal=True, thoughts=False, quiet=True)
                players = table(n, seed)
                for p in players:
                    p.profile = Profile(id=p.profile.id, name=p.profile.name, intelligence=5)
                game = get_game("werewolf").Game(players, {}, narr, seed=seed)
                checked = []
                orig = game.ask

                def spy(s, *a, _orig=orig, _g=game):
                    out = solver.run(_g, s, 5, random.Random(0))
                    if out:
                        checked.append(1)
                        for line in out.splitlines():
                            if line.startswith("Certainly wolf:"):
                                for tok in line.split(":")[1].split(","):
                                    self.assertEqual(_g.role[int(tok.strip().rstrip("号"))], "wolf")
                            if line.startswith("Certainly not wolves"):
                                for tok in line.split(":")[1].split(","):
                                    self.assertNotEqual(_g.role[int(tok.strip().rstrip("号"))], "wolf")
                    return _orig(s, *a)
                game.ask = spy
                game.run()
                self.assertTrue(checked)
