"""Command line: list what is configured, and play a lineup."""

from __future__ import annotations

import argparse
import json
import time

from . import config
from .games import GAMES, get_game
from .narrator import Narrator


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
        stats = " ".join(f"{a[:3]}{getattr(p, a)}" for a in ("intelligence", "aggression", "deception", "trust", "risk"))
        print(f"  {p.id:8} {p.name:6} {p.title:26} {stats}  → {p.provider or '-'}")
    print("\nLineups (config/lineups/):")
    for f in sorted((config.CONFIG / "lineups").glob("*.toml")):
        d = config.load_lineup(str(f))
        print(f"  {f.stem:14} {d.get('game')} · {len(d.get('seats', []))} seats · {d.get('description', '')}")
    return 0


def cmd_play(args) -> int:
    lineup = config.load_lineup(args.lineup)
    if args.lang:
        lineup["language"] = args.lang
    seed = args.seed if args.seed is not None else int(time.time())
    players = config.seat_players(lineup, provider_override=args.provider, seed=seed)
    has_human = any(p.is_human for p in players)
    log_dir = config.ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    log_path = log_dir / f"{stamp}-{lineup.get('game')}-{seed}.jsonl"
    narr = Narrator(log_path, reveal=not has_human, thoughts=args.thoughts, quiet=args.quiet)
    narr.event("start", {"lineup": args.lineup, "seed": seed, "options": lineup.get("options", {}),
                         "seats": [{"seat": p.seat, "name": p.name, "human": p.is_human,
                                    "provider": getattr(getattr(p, "provider", None), "name", None)}
                                   for p in players]},
               f"Seed {seed} · log {log_path.relative_to(config.ROOT)}")
    game = get_game(lineup["game"]).Game(players, lineup.get("options", {}), narr, seed=seed)
    try:
        result = game.run()
    finally:
        narr.close()
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    return 0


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
    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except (KeyError, ValueError, FileNotFoundError) as e:
        ap.exit(2, f"bg: {e}\n")
    except KeyboardInterrupt:
        print("\nstopped")
        return 130
