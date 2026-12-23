"""What the games have in common: putting a question to a seat, or the same one to several seats at once."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from ..intelligence import Tool, run_tools
from ..players import STATUS_MARK, Decision


class Table:
    """A game sets `players` (by seat), `narr`, `rules`, `know` (seat → what they have seen, line by line) and
    `tool_rng`, and says what each seat's situation is in `status`."""

    tools: list[Tool] = []
    recent: int | None = None   # how many lines of the past an AI player is shown; None = all
    parallel = True

    def L(self, s: int | None) -> str:
        return "nobody" if s is None else f"Seat {s} ({self.players[s].name})"

    def status(self, s: int) -> str:
        raise NotImplementedError

    def put(self, s: int, task: str, fields: list[str], choices: list | None = None, doing: str = "deciding",
            secret: bool = False) -> Decision:
        """`doing` is what the watchers read while this seat thinks; `secret` when being asked gives something away."""
        p, known = self.players[s], self.know[s]
        if self.recent and not p.is_human and len(known) > self.recent:
            known = ["(earlier turns left out)"] + known[-self.recent:]
        view = "# What you have seen so far\n" + ("\n".join(known) or "(nothing yet)") + STATUS_MARK + self.status(s)
        aids = run_tools(self.tools, self, s, p.intelligence, self.tool_rng)
        if aids:
            view += "\n\n" + aids
        with self.narr.waiting(s, doing, secret):
            d = p.decide(self.rules, view, task, fields, choices)
        self.narr.event("decision", d.record(s, task, fields, aids), secret=True)
        if d.fallback:
            self.narr.event("info", {}, f"   (seat {s}: no usable answer, played at random: {d.error[:120]})", secret=True)
        return d

    def ask_many(self, seats, make, doing: str = "deciding") -> dict[int, Decision]:
        """Ask several players at once (votes). `make(seat)` returns (task, fields, choices)."""
        seats = sorted(seats)
        together = [s for s in seats if self.parallel and self.players[s].concurrent]
        out = {s: self.ask(s, *make(s), doing=doing) for s in seats if s not in together}
        if together:
            with ThreadPoolExecutor(max_workers=len(together)) as ex:
                futs = {s: ex.submit(self.ask, s, *make(s), doing=doing) for s in together}
                out.update({s: f.result() for s, f in futs.items()})
        return out

    ask = put   # a game may word its questions first


class VoteLedger(Tool):
    """Reads `vote_log`: [{"label", "ballots": {seat: seat or None}}]."""

    name = "Vote ledger"
    summary = "every ballot so far, by round"
    min_intelligence = 2

    def run(self, game, seat, intelligence, rng):
        rounds = game.vote_log if intelligence >= 3 else game.vote_log[-1:]
        if not rounds:
            return None
        lines = []
        for r in rounds:
            ballots = " ".join(f"{v}→{'弃' if c is None else c}" for v, c in sorted(r["ballots"].items()))
            lines.append(f"- {r['label']}: {ballots}")
        if intelligence < 3 and len(game.vote_log) > 1:
            lines.append("(only the latest round; you lose track of older ones)")
        return "\n".join(lines)
