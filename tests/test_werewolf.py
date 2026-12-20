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
        from boardgame.cli import main
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["play", "watch8", "--provider", "mock", "--seed", "5", "--lang", "en"]), 0)
        self.assertIn("Game over", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
