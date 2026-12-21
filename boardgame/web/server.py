"""The table: a local web GUI for watching, replaying and playing games, and for
editing profiles, lineups, providers and keys. Standard library only.

Stops after `idle_timeout` seconds with no requests and no game running.
"""

from __future__ import annotations

import json
import os
import queue
import re
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .. import config, session, tomlw
from ..games import GAMES, get_game
from .. import difficulty
from ..intelligence import EFFORTS, THINKING
from ..narrator import GameStopped
from ..players import Decision, Player
from ..profiles import SCALES, Profile
from ..providers import build_provider

STATIC = Path(__file__).resolve().parent / "static"
NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")
GAME_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]{0,60}$")

SESSIONS: dict[str, "Live"] = {}
LOCK = threading.Lock()
last_activity = time.monotonic()


# ── a human seat answered from the browser ───────────────────────────
class Desk:
    """Where a running game leaves its question for the human and waits for the answer."""

    def __init__(self):
        self.pending: dict | None = None
        self.answers: queue.Queue = queue.Queue()
        self.stop = threading.Event()


class WebHuman(Player):
    is_human = True

    def __init__(self, desk: Desk, seat: int, name: str = "You", intelligence: int | None = None):
        self.desk, self.seat, self.name, self.intelligence = desk, seat, name, intelligence

    def decide(self, rules, view, task, fields, choices) -> Decision:
        self.desk.pending = {"seat": self.seat, "task": task, "fields": fields, "choices": choices, "view": view,
                             "asked": time.time()}
        try:
            while True:
                if self.desk.stop.is_set():
                    raise GameStopped()
                try:
                    ans = self.desk.answers.get(timeout=0.5)
                    break
                except queue.Empty:
                    continue
        finally:
            self.desk.pending = None
        d = Decision(speech=str(ans.get("speech") or "").strip(), data={"claim": ans.get("claim") or None})
        if choices is not None:
            c = ans.get("choice")
            d.choice = c if c in choices else (None if None in choices else choices[0])
        return d


class Live:
    def __init__(self, s: session.Session, desk: Desk):
        self.s, self.desk = s, desk
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        try:
            self.s.run()
        except Exception:
            traceback.print_exc()

    def stop(self):
        self.desk.stop.set()
        self.s.narrator.stop.set()


def start_game(body: dict) -> str:
    desk = Desk()
    s = session.create(body["lineup"], provider=body.get("provider") or None,
                       seed=int(body["seed"]) if str(body.get("seed") or "").strip() else None,
                       lang=body.get("lang") or None, quiet=True,
                       human_factory=lambda **kw: WebHuman(desk, **kw))
    live = Live(s, desk)
    with LOCK:
        SESSIONS[s.id] = live
    live.thread.start()
    return s.id


def running() -> bool:
    return any(not l.s.done for l in SESSIONS.values())


# ── reading games back ───────────────────────────────────────────────
def visible(events: list[dict], live: Live | None) -> list[dict]:
    """While a human is seated and the game runs, hide what their seat must not see."""
    start = next((e for e in events if e["kind"] == "start"), {})
    has_human = any(x.get("human") for x in start.get("seats", []))
    ended = any(e["kind"] == "end" for e in events)
    if not has_human or ended:
        return events
    out = []
    for e in events:
        if e.get("secret") or e["kind"] == "decision":
            continue
        out.append({k: v for k, v in e.items() if k != "thought"})
    return out


def asking(live: Live | None) -> list[dict]:
    """Seats a running game is waiting on. A seated human never learns who is asked in secret."""
    if not live or live.s.done:
        return []
    now = sorted(live.s.narrator.asking.copy().values(), key=lambda a: a["seat"])
    if any(p.is_human for p in live.s.players):
        now = [a for a in now if not a["secret"]]
    return now


def game_summary(path: Path) -> dict:
    ev = session.read_log(path)
    start = next((e for e in ev if e["kind"] == "start"), {})
    end = next((e for e in ev if e["kind"] == "end"), None)
    sid = path.stem
    live = SESSIONS.get(sid)
    return {"id": sid, "lineup": start.get("lineup"), "game": start.get("game"), "seed": start.get("seed"),
            "started": start.get("t") or (ev[0]["t"] if ev else path.stat().st_mtime),
            "seats": start.get("seats", []), "winner": end and end.get("winner"), "reason": end and end.get("reason"),
            "running": bool(live and not live.s.done), "events": len(ev),
            "phase": next((e["text"] for e in reversed(ev) if e["kind"] == "phase"), "")}


# ── config files ─────────────────────────────────────────────────────
def profiles_doc() -> list[dict]:
    out = []
    for f in sorted((config.CONFIG / "profiles").glob("*.toml")):
        import tomllib
        d = tomllib.loads(f.read_text())
        d["id"] = f.stem
        out.append(d)
    return out


def lineups_doc() -> dict:
    import tomllib
    return {f.stem: tomllib.loads(f.read_text()) for f in sorted((config.CONFIG / "lineups").glob("*.toml"))}


def clean(d: dict) -> dict:
    """Drop empty strings and empty lists, so files keep only what was set."""
    out = {}
    for k, v in d.items():
        if v is None or v == "" or v == []:
            continue
        if isinstance(v, dict):
            v = clean(v)
            if not v and k not in ("options",):
                continue
        if isinstance(v, list):
            v = [clean(x) if isinstance(x, dict) else x for x in v if x not in ("", None)]
        out[k] = v
    return out


PROFILE_ORDER = ["name", "title", "persona", "style", "quirks", "flaws", *SCALES.keys(), "provider", "model",
                 "temperature"]


def save_profile(pid: str, body: dict):
    body = clean({k: body.get(k) for k in PROFILE_ORDER})
    Profile.from_dict({"id": pid, **body})   # validates
    providers = config.load_providers()
    if body.get("provider") and body["provider"] not in providers:
        raise ValueError(f"unknown provider {body['provider']!r}")
    (config.CONFIG / "profiles" / f"{pid}.toml").write_text(tomlw.dumps(body))


def save_lineup(name: str, body: dict):
    body = clean({k: body.get(k) for k in ("description", "game", "language", "default_provider", "intelligence", "options",
                                          "seats")})
    get_game(body.get("game", ""))
    seats = body.get("seats") or []
    if not seats:
        raise ValueError("a lineup needs at least one seat")
    for s in seats:
        if s.get("human"):
            s.pop("profile", None)
            s.pop("provider", None)
    providers = config.load_providers()
    for k in [body.get("default_provider")] + [s.get("provider") for s in seats]:
        if k and k not in providers:
            raise ValueError(f"unknown provider {k!r}")
    config.seat_players(body, provider_override="mock", seed=1)   # validates profiles, names
    if not any(s.get("provider") for s in seats if not s.get("human")) and not body.get("default_provider"):
        profiles = config.load_profiles()
        if any(not profiles[s["profile"]].provider for s in seats if not s.get("human")):
            raise ValueError("set a default provider, or a provider on every AI seat")
    mod = get_game(body["game"])
    n = len(seats)
    opts = body.get("options", {})
    if hasattr(mod, "PRESETS"):
        roles = opts.get("roles") or mod.PRESETS.get(opts.get("preset") or "", None)
        if roles is None:
            roles = next((r for r in mod.PRESETS.values() if len(r) == n), None)
        if roles is None or len(roles) != n:
            raise ValueError(f"{n} seats do not fit the chosen preset")
    (config.CONFIG / "lineups" / f"{name}.toml").write_text(tomlw.dumps(body))


PROVIDERS_HEADER = """Model providers. A profile or a lineup seat names one of these tables.
Keys are never stored here: they live in .env (git-ignored), set from the GUI's Providers page.
  type = "openai"      any OpenAI-compatible endpoint
  type = "claude-cli"  headless Claude Code (`claude -p`) on your Claude login
  type = "mock"        free random player, for dry runs and tests
Thinking comes from each seat's intelligence (1-5) through the provider's `thinking` list
  (default low, medium, high, xhigh, max; "none" sends nothing).
  effort_style = "openrouter" | "openai" | "none"   how an openai endpoint takes it
  model_by_effort = { low = "...", xhigh = "..." }  switch model by effort (nearest lower entry wins)
Saved by the GUI."""


def save_providers(body: dict):
    out = {}
    for name, spec in body.items():
        if not NAME.match(name):
            raise ValueError(f"bad provider name {name!r} (lowercase letters, digits, - and _)")
        spec = clean(dict(spec))
        if spec.get("api_key_env") and not ENV_NAME.match(spec["api_key_env"]):
            raise ValueError(f"{name}: key variable must look like DEEPSEEK_API_KEY")
        build_provider(name, spec)   # validates the type and required fields
        out[name] = spec
    (config.CONFIG / "providers.toml").write_text(tomlw.dumps(out, PROVIDERS_HEADER))


def set_key(env: str, value: str):
    if not ENV_NAME.match(env):
        raise ValueError("bad variable name")
    path = config.ROOT / ".env"
    lines = path.read_text().splitlines() if path.exists() else []
    lines = [l for l in lines if not l.split("=", 1)[0].strip() == env]
    if value:
        lines.append(f"{env}={value.strip()}")
        os.environ[env] = value.strip()
    else:
        os.environ.pop(env, None)
    path.write_text("\n".join(lines) + "\n")
    os.chmod(path, 0o600)


def key_status() -> dict:
    config.load_env()
    envs = {spec.get("api_key_env") for spec in config.load_providers().values() if spec.get("api_key_env")}
    return {e: bool(os.environ.get(e)) for e in sorted(envs)}


def meta() -> dict:
    games = {}
    for g in GAMES:
        mod = get_game(g)
        games[g] = {"description": mod.DESCRIPTION, "presets": getattr(mod, "PRESETS", {})}
    return {"games": games, "efforts": EFFORTS, "thinking": THINKING, "difficulty": difficulty.summary(),
            "scales": {k: v[0] for k, v in SCALES.items()},
            "scale_words": {k: v[1] for k, v in SCALES.items()}}


# ── HTTP ─────────────────────────────────────────────────────────────
class Handler(BaseHTTPRequestHandler):
    server_version = "BoardGame"

    def log_message(self, *a):
        pass

    def send_json(self, code: int, obj):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def handle_one(self, method: str):
        global last_activity
        last_activity = time.monotonic()
        url = urlparse(self.path)
        parts = [p for p in url.path.split("/") if p]
        try:
            if parts[:1] != ["api"]:
                if method != "GET":
                    return self.send_json(405, {"error": "method"})
                return self.static(url.path)
            return self.api(method, parts[1:], parse_qs(url.query))
        except (ValueError, KeyError, FileNotFoundError, TypeError) as e:
            msg = e.args[0] if isinstance(e, KeyError) and e.args else str(e)
            return self.send_json(400, {"error": str(msg)})
        except Exception as e:
            traceback.print_exc()
            return self.send_json(500, {"error": f"{type(e).__name__}: {e}"})

    def do_GET(self):
        self.handle_one("GET")

    def do_POST(self):
        self.handle_one("POST")

    def do_PUT(self):
        self.handle_one("PUT")

    def do_DELETE(self):
        self.handle_one("DELETE")

    def static(self, path: str):
        rel = path.lstrip("/") or "index.html"
        f = (STATIC / rel).resolve()
        if STATIC not in f.parents or not f.is_file():
            f = STATIC / "index.html"
        types = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}
        data = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", types.get(f.suffix, "application/octet-stream") + "; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def api(self, method, p, q):
        if p == ["meta"]:
            return self.send_json(200, meta())

        if p == ["profiles"] and method == "GET":
            return self.send_json(200, profiles_doc())
        if len(p) == 2 and p[0] == "profiles":
            pid = p[1]
            if not NAME.match(pid):
                raise ValueError("profile id: lowercase letters, digits, - and _")
            path = config.CONFIG / "profiles" / f"{pid}.toml"
            if method == "PUT":
                save_profile(pid, self.body())
                return self.send_json(200, {"ok": True})
            if method == "DELETE":
                users = [n for n, l in lineups_doc().items() if any(s.get("profile") == pid for s in l.get("seats", []))]
                if users:
                    raise ValueError("used by lineups: " + ", ".join(users))
                path.unlink(missing_ok=True)
                return self.send_json(200, {"ok": True})

        if p == ["lineups"] and method == "GET":
            return self.send_json(200, lineups_doc())
        if len(p) == 2 and p[0] == "lineups":
            name = p[1]
            if not NAME.match(name):
                raise ValueError("lineup name: lowercase letters, digits, - and _")
            if method == "PUT":
                save_lineup(name, self.body())
                return self.send_json(200, {"ok": True})
            if method == "DELETE":
                (config.CONFIG / "lineups" / f"{name}.toml").unlink(missing_ok=True)
                return self.send_json(200, {"ok": True})

        if p == ["providers"]:
            if method == "GET":
                return self.send_json(200, {"providers": config.load_providers(), "keys": key_status()})
            if method == "PUT":
                save_providers(self.body())
                return self.send_json(200, {"ok": True})
        if p == ["keys"] and method == "POST":
            b = self.body()
            set_key(b.get("env", ""), b.get("value", ""))
            return self.send_json(200, {"ok": True, "keys": key_status()})

        if p == ["games"]:
            if method == "GET":
                session.LOGS.mkdir(exist_ok=True)
                files = sorted(session.LOGS.glob("*.jsonl"), key=lambda f: f.stat().st_mtime, reverse=True)
                return self.send_json(200, [game_summary(f) for f in files[:200]])
            if method == "POST":
                return self.send_json(200, {"id": start_game(self.body())})
        if len(p) >= 2 and p[0] == "games":
            gid = p[1]
            if not GAME_ID.match(gid):
                raise ValueError("bad game id")
            path = session.LOGS / f"{gid}.jsonl"
            live = SESSIONS.get(gid)
            if len(p) == 2 and method == "GET":
                if not path.exists():
                    return self.send_json(404, {"error": "no such game"})
                since = int((q.get("since") or ["0"])[0])
                log = session.read_log(path)
                ev = visible(log, live)
                pending = live.desk.pending if live and not live.s.done else None
                return self.send_json(200, {"events": ev[since:], "total": len(ev), "filtered": ev is not log,
                                            "running": bool(live and not live.s.done), "pending": pending,
                                            "asking": asking(live),
                                            "error": live.s.error if live else ""})
            if len(p) == 2 and method == "DELETE":
                if live and not live.s.done:
                    raise ValueError("stop the game first")
                path.unlink(missing_ok=True)
                SESSIONS.pop(gid, None)
                return self.send_json(200, {"ok": True})
            if p[2:] == ["answer"] and method == "POST":
                if not live or not live.desk.pending:
                    raise ValueError("nothing is waiting for an answer")
                live.desk.answers.put(self.body())
                return self.send_json(200, {"ok": True})
            if p[2:] == ["stop"] and method == "POST":
                if live:
                    live.stop()
                return self.send_json(200, {"ok": True})

        return self.send_json(404, {"error": "not found"})


def watch_idle(server, timeout: float):
    while True:
        time.sleep(5)
        if running():
            continue
        if time.monotonic() - last_activity >= timeout:
            print(f"No requests for {timeout:g}s and no game running; stopping.", flush=True)
            server.shutdown()
            return


def serve(port: int = 8767, open_browser: bool = True, idle_timeout: float = 300) -> int:
    global last_activity
    config.load_env()
    url = f"http://127.0.0.1:{port}/"
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError:
        print(f"Already running: {url}")
        if open_browser:
            webbrowser.open(url)
        return 0
    print(f"The table is open on {url}  (Ctrl+C to stop)", flush=True)
    last_activity = time.monotonic()
    if open_browser:
        threading.Timer(0.3, webbrowser.open, (url,)).start()
    if idle_timeout > 0:
        threading.Thread(target=watch_idle, args=(server, idle_timeout), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    for l in SESSIONS.values():
        l.stop()
    return 0
