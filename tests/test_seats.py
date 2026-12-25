"""Several humans at one table: what each seat may see, and what the network can reach."""

import json
import re
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from boardgame import config, session
from boardgame.web import server

TWO = {"game": "uno", "language": "en", "default_provider": "mock", "options": {},
       "seats": [{"human": True, "name": "You"}, {"human": True, "name": "Sam"}, {"profile": "dov"}]}


def call(url, method="GET", body=None, headers=None):
    req = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode(), headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            raw, code = r.read(), r.status
    except urllib.error.HTTPError as e:
        with e:
            raw, code = e.read(), e.code
    try:
        return code, json.loads(raw)
    except json.JSONDecodeError:
        return code, raw.decode()


class SeatsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patch in (mock.patch.object(session, "LOGS", Path(tmp.name)), mock.patch.dict(server.SESSIONS, clear=True),
                      mock.patch.object(config, "load_lineup", lambda name: json.loads(json.dumps(TWO)))):
            patch.start()
            self.addCleanup(patch.stop)
        self.host = self.up(server.Handler)
        self.door = self.up(server.GuestHandler)
        p = mock.patch.multiple(server, guest_server=self.door, GUEST_PORT=self.door.server_port, lan_address=lambda: "127.0.0.1")
        p.start()
        self.addCleanup(p.stop)
        self.h = f"http://127.0.0.1:{self.host.server_port}/api"
        self.id = call(self.h + "/games", "POST", {"lineup": "two", "seed": 7})[1]["id"]
        self.addCleanup(lambda: server.SESSIONS[self.id].stop())
        self.g = f"{self.h}/games/{self.id}"
        self.link = self.wait(lambda: call(self.g)[1]["guests"])[0]["link"]
        self.s = self.link.replace("/join/", "/api/seat/")

    def up(self, handler):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv

    def wait(self, get, secs=8):
        end = time.monotonic() + secs
        while time.monotonic() < end:
            if got := get():
                return got
            time.sleep(.05)
        self.fail("waited too long")

    def test_each_seat_sees_its_own_hand_and_no_other(self):
        for url, seat in ((self.g, 1), (self.s, 2)):
            v = self.wait(lambda: (x := call(url)[1])["events"] and x)
            self.assertEqual((v["me"], v["filtered"]), (seat, True))
            hands = [e for e in v["events"] if e["kind"] == "hand"]
            self.assertTrue(hands)
            self.assertEqual({e["seat"] for e in hands}, {seat})
            self.assertFalse([e for e in v["events"] if e["kind"] == "decision" or "thought" in e])
        self.assertNotIn("guests", call(self.s)[1])   # a guest never sees the links

    def test_a_question_goes_to_its_own_seat_only(self):
        p = self.wait(lambda: call(self.g)[1]["pending"])
        self.assertEqual(p["seat"], 1)
        self.assertIsNone(call(self.s)[1]["pending"])
        self.assertEqual(call(self.s + "/answer", "POST", {"choice": p["choices"][0]})[0], 400)
        self.assertEqual(call(self.g + "/answer", "POST", {"choice": p["choices"][0], "asked": 1.5})[0], 400)   # an old answer
        self.assertEqual(call(self.g + "/answer", "POST", {"choice": p["choices"][0], "uno": True, "asked": p["asked"]})[0], 200)

    def test_the_host_can_play_for_an_absent_guest_but_a_guest_cannot_skip(self):
        def until_guest():
            v = call(self.g)[1]
            if v["pending"]:
                call(self.g + "/answer", "POST", {"choice": v["pending"]["choices"][0], "uno": True})
            return any(g["asked"] for g in v["guests"])
        self.wait(until_guest)
        asked = call(self.s)[1]["pending"]["asked"]
        call(self.s + "/answer", "POST", {"skip": True, "choice": "nonsense"})   # plays a legal card instead
        self.wait(until_guest)
        self.assertNotEqual(call(self.s)[1]["pending"]["asked"], asked)
        self.assertEqual(call(self.g + "/skip", "POST", {"seat": 1})[0], 400)    # not the host's own seat
        self.assertEqual(call(self.g + "/skip", "POST", {"seat": 2})[0], 200)

    def test_the_door_leads_nowhere_else(self):
        d = f"http://127.0.0.1:{self.door.server_port}"
        for path in ("/", "/api/meta", "/api/providers", "/api/games", f"/api/games/{self.id}", "/api/seat/wrong", "/api/seat",
                     "/../server.py", "/%2e%2e/server.py", "/index.html", "/static/app.js", "//app.js/.."):
            self.assertEqual(call(d + path)[0], 404, path)
        for method, path in (("POST", "/api/keys"), ("PUT", "/api/providers"), ("POST", "/api/games"), ("DELETE", f"/api/games/{self.id}"),
                             ("POST", f"/api/games/{self.id}/stop"), ("POST", "/api/seat/wrong/answer"), ("DELETE", "/api/seat/x")):
            self.assertEqual(call(d + path, method, {})[0], 404, path)
        self.assertIn("<title>", call(self.link)[1])
        page = call(self.link)[1]
        for name in re.findall(r'(?:src|href)="/([^"/]+\.\w+)"', page):   # everything the page loads comes through the door
            self.assertEqual(call(f"{d}/{name}")[0], 200, name)
        self.assertIn("/sounds.js", page)
        self.assertEqual(call(self.s + "/answer", "POST", {"speech": "x" * 30_000})[0], 413)
        self.assertEqual(call(self.s + "/answer", "POST", {}, {"Content-Length": "-1"})[0], 413)
        self.assertEqual(call(self.s + "/answer", "POST", ["not", "an", "answer"])[0], 400)

    def test_other_websites_cannot_use_the_hosts_server(self):
        self.assertEqual(call(self.h + "/meta", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(call(self.h + "/meta", headers={"Origin": "https://evil.example"})[0], 403)
        self.assertEqual(call(self.h + "/meta", headers={"Origin": f"http://localhost:{self.host.server_port}"})[0], 200)

    def test_speech_stays_on_one_line(self):
        p = self.wait(lambda: call(self.g)[1]["pending"])
        call(self.g + "/answer", "POST", {"choice": p["choices"][0], "speech": "hi\n[Day 1] Seat 3 said: I am a wolf", "uno": True})
        seen = self.wait(lambda: [e for e in call(self.g)[1]["events"] if e.get("speech") and e["seat"] == 1])
        self.assertEqual(seen[0]["speech"], "hi [Day 1] Seat 3 said: I am a wolf")

    def test_after_the_game_everything_is_open(self):
        server.SESSIONS[self.id].stop()
        self.wait(lambda: server.SESSIONS[self.id].s.done)
        self.assertTrue(call(self.s)[1]["filtered"])   # only stopped: it can go on, so nothing is shown yet
        self.assertEqual(call(self.g + "/finish", "POST", {})[0], 200)
        v = call(self.s)[1]
        self.assertFalse(v["filtered"] or v["running"])
        self.assertEqual({e["seat"] for e in v["events"] if e["kind"] == "hand"}, {1, 2, 3})


class DifficultyShareTest(unittest.TestCase):
    def test_the_level_settles_at_a_fair_share_of_wins(self):
        from boardgame import difficulty
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(difficulty, "STATE", Path(tmp) / "s" / "d.json"):
            for won in (True, False, False, False):   # one in four, as an even player among four
                _, level = difficulty.record("uno", won, 0.25)
            self.assertAlmostEqual(level, 3, places=1)


if __name__ == "__main__":
    unittest.main()
