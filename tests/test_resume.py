"""A stopped or cut-off game goes on as if it had never stopped."""

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from boardgame import config, session
from boardgame.providers import Mock
from boardgame.web import server

SEATS = [{"profile": p} for p in ("ada", "bram", "cleo", "dov", "eli", "faye", "gus", "hana")]
GAMES = {"werewolf": {"game": "werewolf", "language": "en", "default_provider": "mock", "intelligence": 5,
                      "options": {"preset": "std8", "sheriff": True}, "seats": SEATS},
         "uno": {"game": "uno", "language": "en", "default_provider": "mock", "intelligence": 3, "options": {}, "seats": SEATS[:4]},
         "undercover": {"game": "undercover", "language": "en", "default_provider": "mock", "intelligence": 5,
                        "options": {"blank": True, "last_guess": True}, "seats": SEATS}}


def answer(self, req):
    """The mock player, answering each question the same way however often and in whatever order it is asked."""
    self.rng.seed(req.prompt.partition("# Your aids")[0] + req.prompt.partition("# Now")[2] + req.system)
    ans = json.loads(PLAIN(self, req))
    if "claim" in ans and self.rng.random() < .5:
        ans["claim"] = {"role": "seer", "checks": {str(self.rng.randint(1, 8)): self.rng.choice(["wolf", "good"])}}
    return json.dumps(ans)


PLAIN = Mock.complete


def plain(path):
    drop = ("t", "aids")
    ev = [{k: v for k, v in e.items() if k not in drop} for e in session.read_log(path) if e["kind"] not in ("start", "stop", "resume")]
    out, votes = [], []   # votes come in whichever thread is first
    for e in ev + [{"kind": "last"}]:
        if e["kind"] == "decision":
            votes.append(e)
            continue
        out += sorted(votes, key=lambda d: (d["task"], d["seat"])) + [e]
        votes = []
    return out


class ResumeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.logs = Path(tmp.name)
        for patch in (mock.patch.object(session, "LOGS", self.logs), mock.patch.object(Mock, "complete", answer),
                      mock.patch.dict(server.SESSIONS, clear=True)):
            patch.start()
            self.addCleanup(patch.stop)

    def play(self, game, seed):
        s = session.create(game, lineup=json.loads(json.dumps(GAMES[game])), seed=seed, quiet=True)
        s.run()
        return s

    def test_cut_anywhere_it_ends_the_same(self):
        for game, seed in (("werewolf", 5), ("uno", 2), ("undercover", 3)):
            s = self.play(game, seed)
            self.assertTrue(game != "werewolf" or any(e.get("claim") for e in session.read_log(s.log_path)))
            whole, lines = plain(s.log_path), s.log_path.read_bytes().splitlines(keepends=True)
            steps = [round(1 + (len(lines) - 3) * k / 7) for k in range(1, 7)]
            for n in steps:
                with self.subTest(game=game, cut=n):
                    s.log_path.write_bytes(b"".join(lines[:n]) + lines[n][:9])   # the server died in the middle of a line
                    r = session.resume(s.id)
                    r.run()
                    self.assertEqual(r.error, "")
                    self.assertEqual(plain(s.log_path), whole)

    def test_a_log_that_no_longer_fits_the_rules_is_left_alone(self):
        s = self.play("werewolf", 5)
        lines = s.log_path.read_text().splitlines(keepends=True)[:40]
        k = next(i for i, l in enumerate(lines) if '"kind": "night"' in l)
        lines[k] = lines[k].replace("Night falls", "Darkness falls")
        s.log_path.write_text("".join(lines))
        r = session.resume(s.id)
        r.run()
        self.assertIn("can't be continued", r.error)
        self.assertEqual(s.log_path.read_text(), "".join(lines))

    def test_a_finished_game_does_not_go_on(self):
        s = self.play("uno", 2)
        with self.assertRaises(ValueError):
            session.resume(s.id)
        with self.assertRaises(ValueError):
            session.finish(s.id)

    def test_stopping_hides_what_it_hid_until_the_game_is_ended(self):
        lineup = {**GAMES["uno"], "seats": [{"human": True, "name": "You"}, {"human": True, "name": "Sam"}, {"profile": "dov"}]}
        with mock.patch.object(config, "load_lineup", lambda name: json.loads(json.dumps(lineup))), \
             mock.patch.object(server, "open_guest_door"):
            gid = server.start_game({"lineup": "two", "seed": 7})
            live = server.SESSIONS[gid]
            self.until(lambda: live.desks[1].pending)
            asked = {k: live.desks[1].pending[k] for k in ("task", "choices", "view")}
            token = live.desks[2].token
            live.stop()
            self.until(lambda: live.s.done)
            v = server.game_view(gid, 0)
            self.assertTrue(v["paused"] and v["filtered"])
            self.assertEqual({e["seat"] for e in v["events"] if e["kind"] == "hand"}, {1})
            server.continue_game(gid)
            live = server.SESSIONS[gid]
            self.addCleanup(live.stop)
            self.until(lambda: live.desks[1].pending)
            self.assertEqual({k: live.desks[1].pending[k] for k in asked}, asked)   # the same question again
            self.assertEqual(live.desks[2].token, token)
            with self.assertRaises(ValueError):
                server.continue_game(gid)
            live.stop()
            self.until(lambda: live.s.done)
            session.finish(gid)
            v = server.game_view(gid, 0)
            self.assertFalse(v["filtered"] or v.get("paused"))

    def until(self, get):
        end = time.monotonic() + 5
        while time.monotonic() < end:
            if get():
                return
            time.sleep(.02)
        self.fail("waited too long")


if __name__ == "__main__":
    unittest.main()
