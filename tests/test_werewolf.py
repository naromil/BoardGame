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



class IntelligenceTest(unittest.TestCase):
    def test_effort_follows_the_providers_thinking_table_unless_pinned(self):
        from boardgame.intelligence import effort_for
        from boardgame.providers import build_provider
        self.assertEqual([effort_for(i) for i in range(1, 6)], ["low", "medium", "high", "xhigh", "max"])
        prov = build_provider("m", {"type": "mock", "thinking": ["none", "low", "low", "high", "max"]})
        mk = lambda i, pin=None: AIPlayer(seat=1, profile=Profile(id="x", name="X"), provider=prov, intelligence=i,
                                          effort_pin=pin)
        self.assertEqual([mk(i).effort for i in range(1, 6)], [None, "low", "low", "high", "max"])
        self.assertEqual(mk(1, "max").effort, "max")
        with self.assertRaises(ValueError):
            build_provider("m", {"type": "mock", "thinking": ["low", "high"]})

    def test_intelligence_is_a_seat_setting_not_a_profile_one(self):
        prof = Profile.from_dict({"id": "x", "name": "X", "intelligence": 5, "flaws": ["You trust the first seer claim."]})
        self.assertFalse(hasattr(prof, "intelligence"))
        self.assertIn("You trust the first seer claim.", prof.describe())
        lineup = {"game": "werewolf", "intelligence": 2,
                  "seats": [{"profile": "ada", "intelligence": 5}, {"profile": "bram"}, {"profile": "cleo", "effort": "low"}]}
        ps = config.seat_players(lineup, provider_override="mock", seed=1)
        self.assertEqual([p.intelligence for p in ps], [5, 2, 2])
        self.assertEqual(ps[2].effort, "low")
        with self.assertRaises(ValueError):
            config.seat_players({**lineup, "intelligence": 7}, provider_override="mock", seed=1)

    def test_auto_intelligence_follows_the_human(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        from boardgame import difficulty
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(difficulty, "STATE", Path(tmp) / "d.json"):
            self.assertEqual(difficulty.intelligence("werewolf"), 3)
            lineup = {"game": "werewolf", "intelligence": "auto", "seats": [{"profile": "ada"}, {"human": True}]}
            ps = config.seat_players(lineup, provider_override="mock", seed=1)
            self.assertEqual((ps[0].intelligence, ps[0].auto), (3, True))
            difficulty.record("werewolf", True)        # 3.5 → plays at 4
            self.assertEqual(config.seat_players(lineup, provider_override="mock", seed=1)[0].intelligence, 4)
            for _ in range(9):
                difficulty.record("werewolf", False)
            self.assertEqual(difficulty.level("werewolf"), 1.0)
            self.assertEqual(difficulty.summary()["werewolf"]["games"], 10)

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
                    p.intelligence = 5
                game = get_game("werewolf").Game(players, {}, narr, seed=seed)
                checked = []
                orig = game.ask

                def spy(s, *a, _orig=orig, _g=game, **kw):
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
                    return _orig(s, *a, **kw)
                game.ask = spy
                game.run()
                self.assertTrue(checked)


# ── scripted players, for rules that random play rarely reaches ──────
class Scripted(Mock):
    """Answers `choice` with `pick(req)` when it returns something, else at random; `claim` with `claim(req)`."""

    def __init__(self, pick=None, claim=None, seed=0):
        super().__init__(seed=seed)
        self.pick, self.claim = pick or (lambda r: None), claim or (lambda r: None)

    def complete(self, req):
        import json
        ans = json.loads(super().complete(req))
        if "choice" in req.fields:
            c = self.pick(req)
            if c is not None:
                ans["choice"] = c
            elif req.choices and "explode" in req.choices:
                ans["choice"] = "speak"
        if "claim" in req.fields:
            ans["claim"] = self.claim(req)
        return json.dumps(ans, ensure_ascii=False)


def scripted_game(n, seed, pick=None, claim=None, **opts):
    players = [AIPlayer(seat=i, profile=Profile(id=f"p{i}", name=f"P{i}"), provider=Scripted(pick, claim, seed * 100 + i))
               for i in range(1, n + 1)]
    narr = Narrator(None, reveal=True, thoughts=False, quiet=True)
    return get_game("werewolf").Game(players, opts, narr, seed=seed)


class SelfDestructTest(unittest.TestCase):
    def test_a_wolf_self_destructs_in_discussion_and_the_day_ends(self):
        for seed in range(6):
            fired = []

            def pick(req, fired=fired):
                if req.choices == ["speak", "explode"] and "discussion" in req.prompt and not fired:
                    fired.append(1)
                    return "explode"
                return None
            game = scripted_game(9, seed, pick, sheriff=False)
            res = game.run()
            if not fired:
                continue
            log = [line for line in game.know[1]]
            i = next(k for k, l in enumerate(log) if "self-destructs" in l)
            boom = log[i]
            self.assertIn("(自爆)", boom)
            seat = int(boom.split("Seat ")[1].split(" ")[0])
            self.assertEqual(game.role[seat], "wolf")
            self.assertEqual(game.revealed[seat], "wolf")
            after = "\n".join(log[i:])
            next_night = after.split("Night falls.", 1)[0]
            self.assertNotIn("exile vote", next_night)
            self.assertIn(res["winner"], {"good", "wolves", "draw"})
            return
        self.fail("no game reached a wolf's discussion speech")

    def test_self_destruct_in_the_campaign_moves_then_cancels_the_election(self):
        for seed in range(10):
            def pick(req):
                if req.choices == ["run", "stay"]:
                    return "run" if "wolf" in req.prompt.split("Your role:")[1][:40].lower() else "stay"
                if req.choices == ["speak", "explode"] and "campaign" in req.prompt:
                    return "explode"
                return None
            game = scripted_game(12, seed, pick)
            try:
                game.run()
            except Exception:
                raise
            text = "\n".join(game.know[1])
            if "moves to tomorrow" in text and "called off for good" in text:
                self.assertIsNone(game.sheriff)
                self.assertGreaterEqual(sum(game.role[s] == "wolf" for s in game.revealed), 2)
                return
        self.fail("no game had two campaign self-destructs")

    def test_off_by_option(self):
        seen = []
        game = scripted_game(9, 1, lambda r: seen.append(r.choices) or None, self_destruct=False)
        game.run()
        self.assertNotIn(["speak", "explode"], seen)
        self.assertNotIn("自爆", game.rules)


class SheriffDirectionTest(unittest.TestCase):
    def test_sheriff_picks_up_or_down(self):
        for direction in ("up", "down"):
            for seed in range(10):
                game = scripted_game(9, seed, lambda r, d=direction: d if r.choices == ["up", "down"] else None)
                game.run()
                text = "\n".join(game.know[1])
                if f"and goes {direction}" not in text:
                    continue
                line = next(l for l in game.know[1] if "Speaking order:" in l)
                order = [int(x) for x in line.split("Speaking order: ")[1].rstrip(".").split(", ")]
                seats = sorted(order)
                i = seats.index(order[-1])           # the sheriff speaks last
                up = seats[i + 1:] + seats[:i]
                self.assertEqual(order[:-1], up if direction == "up" else up[::-1])
                return
        self.fail("no sheriff chose a direction")


class ClaimTest(unittest.TestCase):
    def test_parse_claims(self):
        from boardgame.games.werewolf.tools import parse_claim
        seats = set(range(1, 10))
        self.assertEqual(parse_claim({"role": "seer", "checks": {"5": "wolf", "2号": "good"}}, seats),
                         {"role": "seer", "checks": {5: "wolf", 2: "good"}, "saved": []})
        self.assertEqual(parse_claim("预言家 5号查杀 2金水", seats)["checks"], {5: "wolf", 2: "good"})
        self.assertEqual(parse_claim("seer 5:wolf 12:good", seats)["checks"], {5: "wolf"})
        self.assertEqual(parse_claim({"role": "witch", "saved": 3}, seats)["saved"], [3])
        self.assertEqual(parse_claim("witch saved 4", seats)["role"], "witch")
        self.assertEqual(parse_claim({"checks": {"5": "wolf"}}, seats)["role"], "seer")
        self.assertIsNone(parse_claim(None, seats))
        self.assertIsNone(parse_claim({"role": "wizard"}, seats))
        self.assertIsNone(parse_claim("(mock claim #123)", seats))

    def test_claims_reach_the_table_and_the_tracker(self):
        import random
        from boardgame.games.werewolf.tools import ClaimTracker

        def claim(req):
            if "discussion" in req.prompt and "Your role: Seer" in req.prompt:
                return {"role": "seer", "checks": {"1": "good"}}
            if "discussion" in req.prompt and "Your role: Werewolf" in req.prompt:
                return {"role": "seer", "checks": {"2": "wolf", "3": "wolf", "4": "wolf", "5": "wolf"}}
            return None
        game = scripted_game(9, 4, claim=claim, sheriff=False)
        game.run()
        self.assertTrue(any("[claims Seer:" in l for l in game.know[1]))
        seer = next(s for s in game.players if game.role[s] == "seer")
        report = ClaimTracker().run(game, seer, 4, random.Random(0)) or ""
        self.assertIn("claim Seer", report)            # counter-claim
        self.assertIn("more than the nights allow", report)
        self.assertIn("claims your role", report)
        self.assertNotIn("Contradictions", ClaimTracker().run(game, seer, 3, random.Random(0)))

    def test_a_good_player_knows_a_false_check_on_themself(self):
        import random
        from boardgame.games.werewolf.tools import ClaimTracker
        game = scripted_game(9, 2, sheriff=False)
        good = next(s for s in game.players if game.role[s] == "villager")
        liar = next(s for s in game.players if game.role[s] == "wolf")
        game.day = 1
        game.record_claim(liar, {"role": "seer", "checks": {good: "wolf"}, "saved": []})
        issues = ClaimTracker.contradictions(game, good)
        self.assertTrue(any("called you 查杀" in i for i in issues))
        mate = next(s for s in game.players if game.role[s] == "wolf" and s != liar)
        self.assertTrue(any("teammate's fake claim" in i for i in ClaimTracker.contradictions(game, mate)))


class WatchingTest(unittest.TestCase):
    """What the board shows live: structured night actions, and who is being asked."""

    def events(self, seed):
        narr = Narrator(None, reveal=True, thoughts=False, quiet=True)
        seen, waits = [], []
        orig = narr.event
        narr.event = lambda kind, data, text=None, secret=False: (seen.append((kind, data, secret)), orig(kind, data, text, secret))
        players = table(9, seed)
        for p in players:
            real = p.decide
            p.decide = lambda *a, _r=real, _s=p.seat: (waits.append((game.dark, dict(narr.asking[_s]))), _r(*a))[1]
        game = get_game("werewolf").Game(players, {}, narr, seed=seed)
        game.run()
        return game, narr, seen, waits

    def test_night_actions_are_structured_and_secret(self):
        kinds = set()
        for seed in range(6):
            game, _, seen, _ = self.events(seed)
            for _, data, secret in seen:
                act = data.get("act")
                if not act:
                    continue
                kinds.add(act["do"])
                self.assertEqual(secret, act["do"] != "shoot")
                role = {"kill": "wolf", "check": "seer", "save": "witch", "poison": "witch", "shoot": "hunter"}[act["do"]]
                self.assertTrue(all(game.role[s] == role for s in act["by"]))
                if act["do"] == "check":
                    self.assertEqual(act["wolf"], game.role[act["target"]] == "wolf")
        self.assertLessEqual({"kill", "check"}, kinds)

    def test_asking_is_secret_whenever_it_would_give_a_role_away(self):
        for seed in range(6):
            _, narr, _, waits = self.events(seed)
            self.assertEqual(narr.asking, {})   # nobody is left thinking
            self.assertTrue(waits)
            for dark, a in waits:
                if dark or "shoot" in a["doing"]:
                    self.assertTrue(a["secret"], a)

    def test_a_seated_human_is_not_told_who_is_asked_in_secret(self):
        from types import SimpleNamespace as NS
        from boardgame.web.server import asking
        now = {3: {"seat": 3, "secret": True}, 1: {"seat": 1, "secret": False}}
        live = lambda human: NS(s=NS(done=False, narrator=NS(asking=now), players=[NS(is_human=human)]))
        self.assertEqual([a["seat"] for a in asking(live(False))], [1, 3])
        self.assertEqual([a["seat"] for a in asking(live(True))], [1])


class ResultTest(unittest.TestCase):
    def test_winners_are_the_winning_side(self):
        for seed in range(10):
            game, res = play(9, seed)
            if res["winner"] == "draw":
                continue
            for s in game.players:
                self.assertEqual(s in res["winners"], (game.role[s] == "wolf") == (res["winner"] == "wolves"))


if __name__ == "__main__":
    unittest.main()
