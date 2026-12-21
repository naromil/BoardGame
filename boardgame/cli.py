"""Command line: list what is configured, and play a lineup."""

from __future__ import annotations

import argparse
import json

from . import config
from .games import GAMES, get_game


def cmd_list(_args) -> int:
    config.load_env()
    import os

    print("Games:")
    for g in GAMES:
        print(f"  {g:10} {get_game(g).DESCRIPTION}")
    print("\nProviders (config/providers.toml):")
    for name, spec in config.load_providers().items():
        env = spec.get("api_key_env")
        state = "" if not env else (" key set" if os.environ.get(env) else f" needs {env}")
        print(f"  {name:12} {spec.get('type'):10} {spec.get('model', '')}{state}")
    print("\nProfiles (config/profiles/):")
    for p in config.load_profiles().values():
        stats = " ".join(f"{a[:3]}{getattr(p, a)}" for a in ("aggression", "deception", "trust", "risk"))
        print(f"  {p.id:8} {p.name:6} {p.title:26} {stats}  → {p.provider or '-'}")
    print("\nLineups (config/lineups/):")
    for f in sorted((config.CONFIG / "lineups").glob("*.toml")):
        d = config.load_lineup(str(f))
        print(f"  {f.stem:14} {d.get('game')} · {len(d.get('seats', []))} seats · {d.get('description', '')}")
    from . import difficulty
    auto = difficulty.summary()
    if auto:
        print("\nAuto intelligence (state/difficulty.json):")
        for g, a in auto.items():
            print(f"  {g:10} level {a['level']:g} → plays at {a['intelligence']} · you won {a['human_wins']} of {a['games']}")
    return 0


def cmd_play(args) -> int:
    from . import session

    if sum(bool(x.get("human")) for x in config.load_lineup(args.lineup).get("seats", [])) > 1:
        print("Several human seats would share this terminal and see each other's secrets; ./gui gives each their own page.")
    s = session.create(args.lineup, provider=args.provider, seed=args.seed, lang=args.lang,
                       thoughts=args.thoughts, quiet=args.quiet)
    result = s.run()
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    return 0


def cmd_gui(args) -> int:
    from .web.server import serve

    return serve(port=args.port, guest_port=args.guest_port, open_browser=not args.no_open, idle_timeout=args.idle_timeout)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="bg", description="Board games played by AI player profiles.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="show games, providers, profiles and lineups").set_defaults(fn=cmd_list)
    p = sub.add_parser("play", help="play a saved lineup")
    p.add_argument("lineup", help="lineup name in config/lineups/ or a path")
    p.add_argument("--provider", help="seat every AI on this provider (e.g. mock for a free dry run)")
    p.add_argument("--seed", type=int, help="seed for roles and random fallbacks")
    p.add_argument("--lang", help="speech language: zh or en (overrides the lineup)")
    p.add_argument("--thoughts", action="store_true", help="show AI private thoughts (only with no human seated)")
    p.add_argument("--quiet", action="store_true", help="print nothing; still writes the log")
    p.add_argument("--json", action="store_true", help="print the result as JSON at the end")
    p.set_defaults(fn=cmd_play)
    g = sub.add_parser("gui", help="open the table in your browser (local server)")
    g.add_argument("--port", type=int, default=8767)
    g.add_argument("--guest-port", type=int, help="where other players join from the network (default: port + 1);"
                   " opened only by a game with more than one human seat")
    g.add_argument("--no-open", action="store_true", help="don't open a browser")
    g.add_argument("--idle-timeout", type=float, default=300,
                   help="stop after this many seconds with no requests and no game running (0 = never)")
    g.set_defaults(fn=cmd_gui)
    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except (KeyError, ValueError, FileNotFoundError) as e:
        ap.exit(2, f"bg: {e}\n")
    except KeyboardInterrupt:
        print("\nstopped")
        return 130
