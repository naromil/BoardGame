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


def append_to(path: Path):
    """Opens a log to write on, dropping a last line that was cut off while it was being written."""
    data = path.read_bytes()
    with open(path, "r+b") as f:
        f.truncate(data.rfind(b"\n") + 1)
    return open(path, "a", encoding="utf-8")


class GameStopped(Exception):
    """Raised inside a running game when someone stops it."""


class Diverged(Exception):
    """A game being continued did not repeat what its log says: its rules changed since."""


class Narrator:
    """`past` is for a game being continued: the events its log already holds. The game plays them again from its logged
    answers; nothing is written until it does something new, and from there on the same log goes on."""

    def __init__(self, log_path: Path | None, reveal: bool, thoughts: bool, color: bool | None = None, quiet=False,
                 past: list[dict] | None = None):
        self.stop = threading.Event()
        self.asking: dict[int, dict] = {}   # seat → what they are being asked right now (not logged)
        self.reveal = reveal
        self.thoughts = thoughts and reveal
        self.color = sys.stdout.isatty() if color is None else color
        self.quiet = quiet
        self.past = [self._plain(e) for e in past or []]
        self.lock = threading.Lock()        # votes are asked for in several threads
        self.log = open(log_path, "w", encoding="utf-8") if log_path and past is None else None
        self.log_path = log_path

    def _c(self, kind: str, text: str) -> str:
        return f"{COLORS.get(kind, '')}{text}{RESET}" if self.color and COLORS.get(kind) else text

    def event(self, kind: str, data: dict, text: str | None = None, secret: bool = False):
        """Record an event. Secret events (night actions, roles) print only in god view; all are logged."""
        if self.stop.is_set() and kind not in ("end", "stop"):
            raise GameStopped()
        with self.lock:
            again = data.pop("again", False)
            if self.past:
                e = self._plain({"kind": kind, "secret": secret, **data})
                if e in self.past:
                    self.past.remove(e)
                    return
                # only the votes still missing when the game stopped may come among those it had
                if again or kind not in ("decision", "info", "stop"):
                    raise Diverged()
            if self.log is None and self.log_path:
                self.log = append_to(self.log_path)
                self._write("resume", {})
            self._write(kind, {"secret": secret, **data})
        if text is None or self.quiet or (secret and not self.reveal):
            return
        print(self._c(kind, text), flush=True)

    def _write(self, kind: str, data: dict):
        if self.log:
            self.log.write(json.dumps({"t": round(time.time(), 2), "kind": kind, **data}, ensure_ascii=False) + "\n")
            self.log.flush()

    @staticmethod
    def _plain(e: dict) -> dict:
        """An event as the log gives it back, without what differs between two plays of the same game."""
        return {k: v for k, v in json.loads(json.dumps(e)).items() if k not in ("t", "aids")}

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
