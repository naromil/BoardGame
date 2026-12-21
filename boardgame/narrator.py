"""Prints the game for the people watching and writes a JSONL log.

`reveal` is the god view (roles, night actions, private thoughts). It is on
when no human sits at the table, and forced off when one does.
"""

from __future__ import annotations

import json
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

DIM, BOLD, RESET = "\033[2m", "\033[1m", "\033[0m"
COLORS = {"night": "\033[38;5;61m", "day": "\033[38;5;179m", "death": "\033[38;5;131m",
          "wolf": "\033[38;5;131m", "good": "\033[38;5;108m", "info": "\033[38;5;245m", "speech": ""}


class GameStopped(Exception):
    """Raised inside a running game when someone stops it."""


class Narrator:
    def __init__(self, log_path: Path | None, reveal: bool, thoughts: bool, color: bool | None = None, quiet=False):
        self.stop = threading.Event()
        self.asking: dict[int, dict] = {}   # seat → what they are being asked right now (not logged)
        self.reveal = reveal
        self.thoughts = thoughts and reveal
        self.color = sys.stdout.isatty() if color is None else color
        self.quiet = quiet
        self.log = open(log_path, "w", encoding="utf-8") if log_path else None
        self.log_path = log_path

    def _c(self, kind: str, text: str) -> str:
        return f"{COLORS.get(kind, '')}{text}{RESET}" if self.color and COLORS.get(kind) else text

    def event(self, kind: str, data: dict, text: str | None = None, secret: bool = False):
        """Record an event. Secret events (night actions, roles) print only in god view; all are logged."""
        if self.stop.is_set() and kind != "end":
            raise GameStopped()
        if self.log:
            self.log.write(json.dumps({"t": round(time.time(), 2), "kind": kind, "secret": secret, **data},
                                      ensure_ascii=False) + "\n")
            self.log.flush()
        if text is None or self.quiet or (secret and not self.reveal):
            return
        print(self._c(kind, text), flush=True)

    @contextmanager
    def waiting(self, seat: int, doing: str, secret: bool = False):
        """Marks a seat as thinking for as long as the block runs, for whoever is watching live."""
        self.asking[seat] = {"seat": seat, "doing": doing, "since": time.time(), "secret": secret}
        try:
            yield
        finally:
            self.asking.pop(seat, None)

    def say(self, who: str, speech: str, thought: str = "", label: str = ""):
        if self.quiet:
            return
        head = f"{BOLD}{who}{RESET}" if self.color else who
        print(f"\n{head}{(' ' + label) if label else ''}: {speech}", flush=True)
        if self.thoughts and thought:
            print(self._c("info", f"   ⟨{thought}⟩") if self.color else f"   <{thought}>", flush=True)

    def heading(self, text: str, kind: str = "info"):
        self.event("phase", {"text": text, "tone": kind})
        if not self.quiet:
            bar = "─" * max(4, 40 - len(text))
            print("\n" + self._c(kind, f"── {text} {bar}"), flush=True)

    def close(self):
        if self.log:
            self.log.close()
