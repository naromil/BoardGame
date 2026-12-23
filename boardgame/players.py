"""Seats at the table: an AI (profile + provider) or a human at the terminal.

A game never talks to a model directly. It asks a Player to `decide`, passing
what that player is allowed to know (`view`), what to do now (`task`), the
JSON fields wanted and, if there is a choice, the allowed values. Every player
returns a Decision, so games don't care who sits in the seat.
"""

from __future__ import annotations

import json
import random
import re
from collections import deque
from dataclasses import dataclass, field

from .intelligence import DEFAULT_EFFORT, DEFAULT_INTELLIGENCE
from .profiles import Profile
from .providers import Provider, ProviderError, Request


@dataclass
class Decision:
    speech: str = ""
    choice: object = None
    thought: str = ""
    raw: str = ""
    fallback: bool = False   # True when the answer was unusable and a random legal one was used
    error: str = ""
    data: dict = field(default_factory=dict)   # the whole answer, for fields beyond speech/choice/thought
    again: bool = False      # read back from the log of a game being continued

    def record(self, seat: int, task: str, fields: list[str], aids: str) -> dict:
        """What the log keeps of it: enough to play the same game again (`Replayed`)."""
        out = {"seat": seat, "task": task, "aids": aids, "choice": self.choice, "speech": self.speech,
               "thought": self.thought, "fallback": self.fallback, "error": self.error}
        more = {f: self.data[f] for f in fields if f not in ("speech", "choice", "thought") and self.data.get(f)}
        return {**out, **({"data": more} if more else {}), **({"again": True} if self.again else {})}


class Player:
    seat: int
    name: str
    is_human: bool = False
    intelligence: int | None = None   # unlocks a game's helper tools; None = no aids
    auto: bool = False                # intelligence followed the human's results (difficulty.py)
    language: str = "zh"              # what the table speaks (the lineup's `language`)
    concurrent: bool = True           # may be asked while others are asked; a terminal takes one at a time

    def decide(self, rules: str, view: str, task: str, fields: list[str], choices: list | None) -> Decision:
        raise NotImplementedError


class Replayed:
    """A player whose answers are read back from the log until they run out; then the player itself is asked."""

    def __init__(self, player: Player, answers: list[dict]):
        self.player, self.answers = player, deque(answers)

    def __getattr__(self, name):
        return getattr(self.player, name)

    @property
    def intelligence(self) -> int | None:
        return None if self.answers else self.player.intelligence   # no aids are worked out for an answer already given

    def decide(self, *question) -> Decision:
        if not self.answers:
            return self.player.decide(*question)
        e = self.answers.popleft()
        return Decision(speech=e["speech"], choice=e["choice"], thought=e["thought"], fallback=e["fallback"], error=e["error"],
                        data=e.get("data", {}), again=True)


LANGUAGES = {
    "zh": "Write all speech in Simplified Chinese (简体中文), natural and spoken, as players of this game talk at a real table.",
    "en": "Write all speech in English.",
}


def parse_json_answer(text: str) -> dict:
    """Pull the first JSON object out of a model reply (tolerates code fences and chatter)."""
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if m:
        text = m.group(1)
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON object in reply")
    obj, _ = json.JSONDecoder().raw_decode(text[start:])
    if not isinstance(obj, dict):
        raise ValueError("reply is not a JSON object")
    return obj


def match_choice(value, choices: list):
    """Map a model's answer onto an allowed choice: 3, "3", "Seat 3", "3号" all mean seat 3."""
    if value in choices:
        return value
    s = str(value).strip().lower()
    for c in choices:
        if s == str(c).lower():
            return c
    if s in ("none", "null", "no", "pass", "skip", "abstain", "", "不", "弃票", "跳过"):
        return None if None in choices else _missing
    m = re.search(r"-?\d+", s)
    if m:
        n = int(m.group())
        if n in choices:
            return n
    return _missing


_missing = object()

# Games put the player's current status after this mark, below the running log.
STATUS_MARK = "\n\n# Current state\n"


@dataclass
class AIPlayer(Player):
    seat: int
    profile: Profile
    provider: Provider
    language: str = "zh"
    rng: random.Random = field(default_factory=random.Random)
    is_human: bool = False
    intelligence: int = DEFAULT_INTELLIGENCE   # from the lineup seat (or "auto", resolved before seating)
    effort_pin: str | None = None              # a seat's `effort`, instead of the default (medium)
    auto: bool = False                         # intelligence came from "auto" (difficulty.py)

    @property
    def name(self) -> str:
        return self.profile.name

    @property
    def effort(self) -> str:
        return self.effort_pin or DEFAULT_EFFORT

    def system_prompt(self, rules: str) -> str:
        return "\n\n".join([
            rules.strip(),
            "# Who you are\n" + self.profile.describe(),
            "# Language\n" + LANGUAGES.get(self.language, f"Write all speech in {self.language}."),
            "# Answer format\nReply with exactly one JSON object and nothing else. "
            "\"thought\" is private reasoning no other player sees; keep it to 1-3 sentences. "
            "\"speech\" is said aloud to the table. \"choice\" must be one of the listed values exactly.",
        ])

    def decide(self, rules, view, task, fields, choices) -> Decision:
        keys = ", ".join(f'"{f}"' for f in fields)
        prompt = f"{view}\n\n# Now\n{task}\n\nReply with a JSON object with keys {keys}."
        if choices is not None:
            shown = ["null" if c is None else c for c in choices]
            prompt += f"\nAllowed values for \"choice\": {json.dumps(shown, ensure_ascii=False)}"
        req = Request(system=self.system_prompt(rules), prompt=prompt, fields=fields, choices=choices,
                      temperature=self.profile.temperature, effort=self.effort)
        error = ""
        raw = ""
        for _ in range(2):
            try:
                raw = self.provider.complete(req)
                obj = parse_json_answer(raw)
                d = Decision(speech=str(obj.get("speech") or "").strip(), thought=str(obj.get("thought") or "").strip(),
                             raw=raw, data=obj)
                if choices is not None:
                    c = match_choice(obj.get("choice"), choices)
                    if c is _missing:
                        error = f"illegal choice {obj.get('choice')!r}"
                        req.prompt = prompt + f"\nYour last choice {obj.get('choice')!r} was not allowed. Pick from the list."
                        continue
                    d.choice = c
                return d
            except (ProviderError, ValueError) as e:
                error = str(e)
                if isinstance(e, ProviderError):
                    break
        return Decision(choice=self.rng.choice(choices) if choices else None, raw=raw, fallback=True, error=error)


@dataclass
class HumanPlayer(Player):
    """A person at this terminal. Several people play through The Table instead (web/server.py)."""

    seat: int
    name: str = "You"
    is_human: bool = True
    intelligence: int | None = None   # set in the lineup to give yourself the game's aids
    concurrent: bool = False
    shown: int = 0   # how many lines of the log were already printed

    def decide(self, rules, view, task, fields, choices) -> Decision:
        log, _, status = view.partition(STATUS_MARK)
        lines = log.strip().splitlines()
        for line in lines[self.shown:]:
            print("\033[2m" + line + "\033[0m")
        self.shown = len(lines)
        if status.strip():
            print("\033[36m" + status.strip() + "\033[0m")
        print(f"\n\033[1;33m[{self.name}, seat {self.seat}] {task}\033[0m")
        d = Decision()
        if "speech" in fields:
            d.speech = input("  say> ").strip()
        if "claim" in fields:
            d.data["claim"] = input("  claim (blank = none; e.g. seer 5:wolf 2:good · witch saved 3)> ").strip() or None
        if "uno" in fields:
            d.data["uno"] = input("  call UNO? (y/n)> ").strip().lower().startswith("y")
        if "guess" in fields:
            d.data["guess"] = input("  your guess> ").strip()
        if choices is not None:
            shown = ["none" if c is None else str(c) for c in choices]
            while True:
                raw = input(f"  choose {'/'.join(shown)}> ").strip()
                c = match_choice(raw, choices)
                if c is not _missing:
                    d.choice = c
                    break
                print("  not allowed")
        return d
