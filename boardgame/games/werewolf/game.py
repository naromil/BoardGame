"""The 狼人杀 engine. Each player sees only their own knowledge log; the narrator sees all."""

from __future__ import annotations

import random
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from ...intelligence import run_tools
from ...players import STATUS_MARK, Decision, Player
from .tools import TOOLS, describe_claim, parse_claim
from .rules import GODS, GUARD, HUNTER, PRESETS, ROLE_NAMES, SEER, VILLAGER, WITCH, WOLF, rules_text

CLAIM_HINT = (' "claim": the role you claim aloud in this speech and any results you announce, e.g.'
              ' {"role": "seer", "checks": {"5": "wolf", "2": "good"}} or {"role": "witch", "saved": 3};'
              ' null if you claim nothing new. The table sees it as what you claimed; it may be a lie.')


class Exploded(Exception):
    """A werewolf self-destructed (自爆) during a day speech: the day ends at once."""

    def __init__(self, seat: int):
        super().__init__(seat)
        self.seat = seat


class GameOver(Exception):
    def __init__(self, winner: str, reason: str):
        super().__init__(reason)
        self.winner, self.reason = winner, reason


class Werewolf:
    def __init__(self, players: list[Player], options: dict, narrator, seed: int | None = None):
        self.players = {p.seat: p for p in players}
        self.n = len(players)
        self.rng = random.Random(seed)
        self.narr = narrator
        roles = list(options.get("roles") or PRESETS[options.get("preset") or self._default_preset()])
        if len(roles) != self.n:
            raise ValueError(f"{self.n} seats but {len(roles)} roles ({options.get('preset')})")
        self.sheriff_on = options.get("sheriff", True)
        self.self_destruct = options.get("self_destruct", True)
        self.max_days = options.get("max_days", 20)
        self.parallel = options.get("parallel", True)
        self.rules = rules_text(roles, self.sheriff_on, self.self_destruct)
        self.role_counts = {r: roles.count(r) for r in set(roles)}   # the public composition
        self.rng.shuffle(roles)
        self.role = {s: roles[s - 1] for s in self.players}
        self.alive = set(self.players)
        self.know: dict[int, list[str]] = {s: [] for s in self.players}
        self.antidote = self.poison = True
        self.guard_last: int | None = None
        self.sheriff: int | None = None
        self.election_day: int | None = 1 if self.sheriff_on else None   # moves to Day 2 once if a wolf 自爆s
        self.election_moved = False
        self.day = 0
        self.dark = False                        # night: whoever is asked now must stay unknown to the table
        self.checks: dict[int, list[str]] = {}   # seer's results, for the status block
        # facts for the helper tools (tools.py)
        self.seer_facts: dict[int, dict[int, bool]] = {}   # seer → {checked seat: is wolf}
        self.revealed: dict[int, str] = {}                 # publicly proven roles (hunter shots, 自爆)
        self.death_day: dict[int, int] = {}                # seat → the day they died (alive on that night)
        self.claims: dict[int, dict] = {}                  # seat → what they claimed aloud (tools.parse_claim)
        self.vote_log: list[dict] = []
        self.confirmed_alive = set(self.players)           # alive at the last check that the game goes on
        self.tool_rng = random.Random(None if seed is None else seed + 1)

    def _default_preset(self):
        for name, roles in PRESETS.items():
            if len(roles) == self.n:
                return name
        raise ValueError(f"no preset for {self.n} players; set `roles` in the lineup")

    # ── who knows what ──────────────────────────────────────────────
    def L(self, s: int | None) -> str:
        return "nobody" if s is None else f"Seat {s} ({self.players[s].name})"

    def tag(self, s: int) -> str:
        """Label with role, for the god view only."""
        return f"{self.L(s)} [{ROLE_NAMES[self.role[s]].split(' ')[0]}]"

    def public(self, text: str, kind="info", **data):
        for s in self.players:
            self.know[s].append(text)
        self.narr.event(kind, {"text": text, **data}, text)

    def private(self, seats, text: str, kind="info", shown: str | None = None, **data):
        for s in seats:
            self.know[s].append(text)
        self.narr.event(kind, {"to": list(seats), "text": text, **data}, shown or text, secret=True)

    def status(self, s: int) -> str:
        r = self.role[s]
        lines = [f"You are {self.L(s)}. Your role: {ROLE_NAMES[r]}." + ("" if s in self.alive else " You are dead.")]
        if r == WOLF:
            mates = [self.L(w) for w in self.players if self.role[w] == WOLF and w != s]
            lines.append("Your fellow werewolves: " + (", ".join(mates) or "none") + ".")
        if r == WITCH:
            lines.append(f"Antidote: {'unused' if self.antidote else 'used'}. Poison: {'unused' if self.poison else 'used'}.")
        if r == SEER and self.checks.get(s):
            lines.append("Your checks: " + "; ".join(self.checks[s]) + ".")
        if r == GUARD and self.guard_last:
            lines.append(f"You protected {self.L(self.guard_last)} last night, so not them tonight.")
        lines.append("Alive: " + ", ".join(self.L(a) for a in sorted(self.alive)) + ".")
        dead = sorted(set(self.players) - self.alive)
        if dead:
            lines.append("Dead: " + ", ".join(self.L(d) for d in dead) + ".")
        if self.sheriff:
            lines.append(f"Sheriff: {self.L(self.sheriff)}.")
        return "\n".join(lines)

    def ask(self, s: int, task: str, fields: list[str], choices: list | None = None, doing: str = "deciding",
            secret: bool = False) -> Decision:
        """`doing` is what the watchers read while this seat thinks; `secret` when being asked gives a role away."""
        if self.players[s].is_human:   # the tasks are worded for a JSON answer: "or null to abstain" → "or abstain"
            task = re.sub(r"\bnull (to|for|=) ", "", task.replace("(null", "(or null")).replace('hear "speech"', "hear it")
        view = "# What you have seen so far\n" + ("\n".join(self.know[s]) or "(nothing yet)")
        view += STATUS_MARK + self.status(s)
        aids = run_tools(TOOLS, self, s, self.players[s].intelligence, self.tool_rng)
        if aids:
            view += "\n\n" + aids
        with self.narr.waiting(s, doing, secret or self.dark):
            d = self.players[s].decide(self.rules, view, task, fields, choices)
        self.narr.event("decision", {"seat": s, "task": task, "aids": aids, "choice": d.choice, "speech": d.speech,
                                     "thought": d.thought, "fallback": d.fallback, "error": d.error}, secret=True)
        if d.fallback:
            self.narr.event("info", {}, f"   (seat {s}: no usable answer, played at random: {d.error[:120]})",
                            secret=True)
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

    def speak(self, s: int, task: str, label: str = "", explode: bool = False, campaign: bool = False) -> Decision:
        """A speech heard by everyone. Speeches may carry a role claim; a living wolf's day speech may end in 自爆."""
        fields, choices = ["thought", "speech", "claim"], None
        human = self.players[s].is_human
        task += " If you claim a role or announce results, write them in the claim box too." if human else CLAIM_HINT
        if explode and self.self_destruct and self.role[s] == WOLF and s in self.alive:
            fields.append("choice")
            choices = ["speak", "explode"]
            what = ("self-destruct (自爆) after this speech: you reveal yourself as a werewolf and die at once, with no"
                    " last words; the day ends with no vote and night falls."
                    + (" During the campaign it also stops the sheriff election (moved to tomorrow the first time,"
                       " lost the second time)." if campaign else ""))
            task += f" You may {what}" if human else f' "choice": "speak", or "explode" to {what}'

        d = self.ask(s, task, fields, choices, doing="speaking")
        speech = d.speech or "(过。)"
        claim = parse_claim(d.data.get("claim"), set(self.players))
        if claim:
            self.record_claim(s, claim)
        said = describe_claim(claim) if claim else ""
        line = (f"[{self.when()}] {self.L(s)}{(' ' + label) if label else ''} said: {speech}"
                + (f" [claims {said}]" if said else ""))
        for p in self.players:
            self.know[p].append(line)
        self.narr.event("speech", {"seat": s, "label": label, "speech": speech, "thought": d.thought,
                                   "claim": said or None})
        self.narr.say(self.tag(s) if self.narr.reveal else self.L(s), speech + (f"  [claims {said}]" if said else ""),
                      d.thought, label)
        if choices and d.choice == "explode":
            raise Exploded(s)
        return d

    def record_claim(self, s: int, claim: dict):
        c = self.claims.setdefault(s, {"role": None, "roles": [], "checks": {}, "saved": {}})
        if claim.get("role") and claim["role"] != c["role"]:
            c["role"] = claim["role"]
            c["roles"].append((claim["role"], self.day))
        for t, res in claim.get("checks", {}).items():
            old = c["checks"].get(t)
            if old and old[0] != res:
                c.setdefault("flips", []).append((t, old[0], res, self.day))
            if not old or old[0] != res:
                c["checks"][t] = (res, self.day)
        for t in claim.get("saved", []):
            c["saved"].setdefault(t, self.day)

    def kill(self, s: int):
        self.alive.discard(s)
        self.death_day.setdefault(s, self.day)

    def when(self) -> str:
        return f"Day {self.day}"

    # ── game ────────────────────────────────────────────────────────
    def run(self) -> dict:
        self.narr.event("setup", {"roles": {s: self.role[s] for s in self.players},
                                  "names": {s: self.players[s].name for s in self.players}},
                        "Roles: " + ", ".join(self.tag(s) for s in sorted(self.players)), secret=True)
        wolves = [s for s in self.players if self.role[s] == WOLF]
        for s in self.players:
            self.know[s].append(f"[Setup] You are {self.L(s)}; your role is {ROLE_NAMES[self.role[s]]}.")
            self.narr.event("role", {"to": [s], "seat": s, "role": self.role[s],
                                     "mates": [w for w in wolves if w != s] if s in wolves else []}, secret=True)
        for w in wolves:
            self.know[w].append("[Setup] The werewolves are: " + ", ".join(self.L(x) for x in wolves) + ".")
        try:
            while True:
                self.day += 1
                if self.day > self.max_days:
                    raise GameOver("draw", f"no result after {self.max_days} days")
                deaths = self.night()
                self.daytime(deaths)
        except GameOver as g:
            self.narr.heading("Game over", "day")
            msg = {"good": "Good wins", "wolves": "The werewolves win", "draw": "Draw"}[g.winner]
            self.narr.event("end", {"winner": g.winner, "reason": g.reason}, f"{msg}: {g.reason}.")
            self.narr.event("info", {}, "Roles: " + ", ".join(self.tag(s) for s in sorted(self.players)))
            winners = [s for s in self.players if g.winner != "draw"
                       and (self.role[s] == WOLF) == (g.winner == "wolves")]
            return {"winner": g.winner, "reason": g.reason, "days": self.day, "winners": winners,
                    "roles": {s: self.role[s] for s in self.players},
                    "names": {s: self.players[s].name for s in self.players}}

    def check_win(self):
        alive_roles = [self.role[s] for s in self.alive]
        wolves = alive_roles.count(WOLF)
        villagers = alive_roles.count(VILLAGER)
        gods = sum(r in GODS for r in alive_roles)
        if wolves == 0:
            raise GameOver("good", "every werewolf is dead")
        has_villagers = VILLAGER in self.role.values()
        if has_villagers and villagers == 0:
            raise GameOver("wolves", "every villager is dead (屠边)")
        if gods == 0:
            raise GameOver("wolves", "every god is dead (屠边)")
        self.confirmed_alive = set(self.alive)

    # ── night ───────────────────────────────────────────────────────
    def night(self) -> list[tuple[int, str]]:
        n = self.day
        self.dark = True
        self.narr.heading(f"Night {n}", "night")
        self.public(f"[Night {n}] Night falls.", "night")
        alive = sorted(self.alive)
        protected = None

        guard = self.living(GUARD)
        if guard:
            opts = [s for s in alive if s != self.guard_last] + [None]
            d = self.ask(guard, f"Night {n}. Choose a player to protect tonight, or null for no one.",
                         ["thought", "choice"], opts)
            protected = d.choice
            self.guard_last = protected
            self.private([guard], f"[Night {n}] You protected {self.L(protected)}.", "night",
                         shown=f"Guard {self.L(guard)} protects {self.L(protected)}.  ⟨{d.thought}⟩",
                         act={"do": "guard", "by": [guard], "target": protected})

        target = self.wolf_kill(n, alive)

        saved = poisoned = None
        witch = self.living(WITCH)
        if witch:
            if self.antidote and target is not None and target != witch:
                self.private([witch], f"[Night {n}] The wolves attacked {self.L(target)}.", "night",
                             shown=f"Witch is told: attacked {self.L(target)}")
                d = self.ask(witch, f"Night {n}. The werewolves attacked {self.L(target)}. Use your antidote to save them?",
                             ["thought", "choice"], ["save", "no"])
                if d.choice == "save":
                    saved, self.antidote = target, False
                    self.private([witch], f"[Night {n}] You saved {self.L(target)} with your antidote.", "night",
                                 shown=f"Witch saves {self.L(target)}.  ⟨{d.thought}⟩",
                                 act={"do": "save", "by": [witch], "target": target})
            elif self.antidote and target == witch:
                self.private([witch], f"[Night {n}] The wolves attacked you; the antidote cannot save yourself.", "night")
            if self.poison and saved is None:
                opts = [s for s in alive if s != witch] + [None]
                d = self.ask(witch, f"Night {n}. Poison someone tonight? Choose a player, or null to keep the poison.",
                             ["thought", "choice"], opts)
                if d.choice is not None:
                    poisoned, self.poison = d.choice, False
                    self.private([witch], f"[Night {n}] You poisoned {self.L(poisoned)}.", "night",
                                 shown=f"Witch poisons {self.tag(poisoned)}.  ⟨{d.thought}⟩",
                                 act={"do": "poison", "by": [witch], "target": poisoned})

        seer = self.living(SEER)
        if seer:
            opts = [s for s in alive if s != seer]
            d = self.ask(seer, f"Night {n}. Choose a player to check.", ["thought", "choice"], opts)
            c = d.choice
            result = "a werewolf" if self.role[c] == WOLF else "good"
            self.checks.setdefault(seer, []).append(f"{self.L(c)} is {result}")
            self.seer_facts.setdefault(seer, {})[c] = self.role[c] == WOLF
            self.private([seer], f"[Night {n}] You checked {self.L(c)}: {result}.", "night",
                         shown=f"Seer checks {self.L(c)}: {result}.  ⟨{d.thought}⟩",
                         act={"do": "check", "by": [seer], "target": c, "wolf": self.role[c] == WOLF})

        deaths: list[tuple[int, str]] = []
        if target is not None:
            g, sv = target == protected, target == saved
            if g == sv:   # neither, or both (同守同救)
                deaths.append((target, "wolves"))
        if poisoned is not None and poisoned not in [d for d, _ in deaths]:
            deaths.append((poisoned, "poison"))
        return sorted(deaths)

    def wolf_kill(self, n: int, alive: list[int]) -> int | None:
        wolves = [s for s in alive if self.role[s] == WOLF]
        if not wolves:
            return None
        opts = alive + [None]
        proposals: dict[int, int | None] = {}
        for w in wolves:
            d = self.ask(w, f"Night {n}. Werewolves are choosing a kill. Whisper to your fellow wolves (only they hear"
                            " \"speech\") and propose a target (null = kill no one).", ["thought", "speech", "choice"], opts,
                         doing="whispering")
            proposals[w] = d.choice
            line = f"[Night {n}] Wolf {self.L(w)} whispered: {d.speech or '...'} (proposes {self.L(d.choice)})"
            self.private(wolves, line, "wolf", shown=f"{self.L(w)} whispers: {d.speech}  → {self.L(d.choice)}",
                         whisper={"seat": w, "speech": d.speech, "target": d.choice})
        tally = Counter(proposals.values())
        top = max(tally.values())
        tied = [t for t, c in tally.items() if c == top]
        if len(tied) > 1 and len(wolves) > 1:
            fin = self.ask_many(wolves, lambda w: (f"Night {n}. The wolves disagree. Final vote among: "
                                                    + ", ".join(self.L(t) for t in tied) + ".",
                                                    ["thought", "choice"], tied))
            tally = Counter(d.choice for d in fin.values())
            top = max(tally.values())
            tied = [t for t, c in tally.items() if c == top]
        target = self.rng.choice(tied)
        self.private(wolves, f"[Night {n}] The wolves kill {self.L(target)}.", "wolf",
                     shown=f"Wolves kill {self.tag(target) if target else 'nobody'}.",
                     act={"do": "kill", "by": wolves, "target": target})
        return target

    def living(self, role: str) -> int | None:
        for s in sorted(self.alive):
            if self.role[s] == role:
                return s
        return None

    # ── day ─────────────────────────────────────────────────────────
    def daytime(self, deaths: list[tuple[int, str]]):
        n = self.day
        self.dark = False
        self.narr.heading(f"Day {n}", "day")
        blew_up = False
        if self.election_day == n:
            try:
                self.election()
            except Exploded as x:
                blew_up = True
                self.explode(x.seat)
                if self.election_moved:
                    self.election_day = None
                    self.public(f"[Day {n}] The sheriff election is called off for good: there will be no sheriff.", "day")
                else:
                    self.election_moved, self.election_day = True, n + 1
                    self.public(f"[Day {n}] The sheriff election stops and moves to tomorrow.", "day")
        if deaths:
            self.public(f"[Day {n}] Last night, {' and '.join(self.L(s) for s, _ in deaths)} died.", "death",
                        dead=[s for s, _ in deaths])
        else:
            self.public(f"[Day {n}] Last night was peaceful (平安夜): no one died.", "day")
        for s, _ in deaths:
            self.kill(s)
        # last words and hunter shots come before the win check is final: a hunter can still shoot
        for s, cause in deaths:
            if n == 1:
                self.speak(s, "You died last night. Give your last words (遗言).", "(last words)")
            self.on_death(s, cause)
        self.check_win()
        if blew_up:
            self.public(f"[Day {n}] The day ends after the 自爆: no discussion, no vote. Night falls.", "day")
            return

        try:
            order = self.speaking_order()
            self.public(f"[Day {n}] Discussion begins. Speaking order: " + ", ".join(str(s) for s in order) + ".", "day")
            for s in order:
                if s in self.alive:
                    extra = " As sheriff you speak last: sum up and tell the table who to vote (归票)." if s == self.sheriff else ""
                    self.speak(s, f"Day {n} discussion: it is your turn to speak.{extra}", explode=True)
            out = self.vote(sorted(self.alive), sorted(self.alive), f"Day {n} exile vote")
        except Exploded as x:
            self.explode(x.seat)
            self.check_win()
            self.public(f"[Day {n}] The day ends after the 自爆: no vote. Night falls.", "day")
            return
        if out is None:
            self.public(f"[Day {n}] No one is exiled today.", "day")
            return
        self.public(f"[Day {n}] {self.L(out)} is exiled.", "death", dead=[out])
        self.kill(out)
        self.speak(out, "You have been voted out. Give your last words (遗言).", "(last words)")
        self.on_death(out, "exile")
        self.check_win()

    def explode(self, s: int):
        """自爆: the wolf is revealed and dies, with no last words; a sheriff's badge goes with them."""
        self.kill(s)
        self.revealed[s] = WOLF
        self.public(f"[Day {self.day}] {self.L(s)} self-destructs (自爆): a werewolf. No last words.", "death",
                    dead=[s], exploded=s)
        if s == self.sheriff:
            self.sheriff = None
            self.public(f"[Day {self.day}] The badge goes with them: there is no sheriff now.", "day", sheriff=None)

    def speaking_order(self) -> list[int]:
        alive = sorted(self.alive)
        if self.sheriff in self.alive:
            i = alive.index(self.sheriff)
            up = alive[i + 1:] + alive[:i]
            if len(up) < 2:
                return up + [self.sheriff]
            down = up[::-1]
            d = self.ask(self.sheriff, f"Day {self.day}. As sheriff you choose the speaking order, and you speak last."
                                       f" \"up\" starts with {up[0]}号 (the seat after yours) and goes up;"
                                       f" \"down\" starts with {down[0]}号 (the seat before yours) and goes down.",
                         ["thought", "choice"], ["up", "down"], doing="choosing the speaking order")
            order = down if d.choice == "down" else up
            self.public(f"[Day {self.day}] Sheriff {self.L(self.sheriff)} starts the speeches at {order[0]}号"
                        f" and goes {'down' if d.choice == 'down' else 'up'}.", "day")
            return order + [self.sheriff]
        start = self.rng.randrange(len(alive))
        return alive[start:] + alive[:start]

    def vote(self, voters: list[int], candidates: list[int], label: str, pk: bool = False) -> int | None:
        def make(s):
            opts = [c for c in candidates if c != s] + [None]
            return (f"{label}{' (PK revote)' if pk else ''}: vote for one player, or null to abstain.",
                    ["thought", "choice"], opts)
        ballots = self.ask_many(voters, make, doing="voting")
        weight = {s: (1.5 if s == self.sheriff else 1.0) for s in voters}
        tally: Counter = Counter()
        for s, d in ballots.items():
            if d.choice is not None:
                tally[d.choice] += weight[s]
        lines = [f"{s}→{d.choice if d.choice is not None else '弃'}" for s, d in sorted(ballots.items())]
        self.vote_log.append({"label": label + (" (PK)" if pk else ""),
                              "ballots": {s: d.choice for s, d in ballots.items()}})
        self.public(f"[{self.when()}] {label}{' (PK)' if pk else ''} votes: " + ", ".join(lines), "day",
                    ballots={s: d.choice for s, d in ballots.items()})
        for s, d in ballots.items():
            if self.narr.thoughts and d.thought:
                self.narr.event("info", {}, f"   {s}: ⟨{d.thought}⟩", secret=True)
        if not tally:
            return None
        top = max(tally.values())
        tied = sorted(c for c, v in tally.items() if v == top)
        if len(tied) == 1:
            return tied[0]
        if pk:
            self.public(f"[{self.when()}] Tied again between {', '.join(map(str, tied))}.", "day")
            return None
        self.public(f"[{self.when()}] Tie between {', '.join(self.L(t) for t in tied)}: PK speeches.", "day")
        for t in tied:
            self.speak(t, "You are tied in the vote. Make your PK speech to avoid being voted.", "(PK)", explode=True,
                       campaign="sheriff" in label)
        others = [v for v in voters if v not in tied]
        if not others:
            return None
        return self.vote(others, tied, label, pk=True)

    def election(self):
        n = self.day
        alive = sorted(self.alive)
        self.public(f"[Day {n}] Sheriff election (警长竞选). Who runs?", "day")
        runs = self.ask_many(alive, lambda s: ("Do you run for sheriff? (Last night's deaths are announced after the election.) Running lets you speak first and claim "
                                               "a role early; the badge gives a 1.5 vote.", ["thought", "choice"],
                                               ["run", "stay"]), doing="deciding whether to run")
        cands = [s for s, d in sorted(runs.items()) if d.choice == "run"]
        if not cands:
            self.public(f"[Day {n}] No one runs. There is no sheriff.", "day")
            return
        self.public(f"[Day {n}] Running for sheriff: " + ", ".join(self.L(c) for c in cands) + ".", "day")
        for c in cands:
            self.speak(c, "Give your sheriff campaign speech (警上发言). Last night's deaths are not announced yet: "
                           "the table only knows what has been said aloud.", "(campaign)", explode=True, campaign=True)
        voters = [s for s in alive if s not in cands]
        if len(cands) == 1:
            winner = cands[0]
        elif not voters:
            self.public(f"[Day {n}] Everyone ran, so no one can vote. There is no sheriff.", "day")
            return
        else:
            winner = self.vote(voters, cands, f"Day {n} sheriff vote")
        if winner is None:
            self.public(f"[Day {n}] The badge is lost (no sheriff).", "day")
            return
        self.sheriff = winner
        self.public(f"[Day {n}] {self.L(winner)} becomes sheriff.", "day", sheriff=winner)

    def on_death(self, s: int, cause: str):
        if self.role[s] == HUNTER and cause != "poison":
            opts = sorted(self.alive) + [None]
            d = self.ask(s, "You are the Hunter and you have died. Shoot someone (they die too), or null to hold fire.",
                         ["thought", "speech", "choice"], opts, doing="choosing whether to shoot", secret=True)
            if d.choice is not None:
                self.revealed[s] = HUNTER
                if d.speech:
                    self.narr.say(self.tag(s) if self.narr.reveal else self.L(s), d.speech, d.thought, "(hunter)")
                self.public(f"[{self.when()}] {self.L(s)} reveals Hunter and shoots {self.L(d.choice)}."
                            + (f" They said: {d.speech}" if d.speech else ""), "death", dead=[d.choice],
                            act={"do": "shoot", "by": [s], "target": d.choice})
                self.kill(d.choice)
                self.speak(d.choice, "The Hunter shot you. Give your last words (遗言).", "(last words)")
                self.on_death(d.choice, "shot")
        if s == self.sheriff:
            opts = sorted(self.alive) + [None]
            d = self.ask(s, "You were sheriff and you have died. Pass the badge to a living player, or null to tear it up.",
                         ["thought", "choice"], opts, doing="passing the badge")
            self.sheriff = d.choice
            self.public(f"[{self.when()}] {self.L(s)} " + (f"passes the badge to {self.L(d.choice)}."
                                                            if d.choice else "tears up the badge."), "day",
                        sheriff=d.choice)
