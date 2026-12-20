"""Model providers: anything that turns (system, prompt) into text.

A provider is built from one table in config/providers.toml. Three kinds:
  openai      any OpenAI-compatible chat endpoint (DeepSeek, OpenRouter, ...)
  claude-cli  headless Claude Code (`claude -p`), using your Claude login
  mock        offline random player, for tests and dry runs
"""

from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field


@dataclass
class Request:
    """One decision asked of a model.

    `choices` lists the allowed values of the answer's "choice" field (None when
    the task has no choice); `fields` names the JSON keys the answer must hold.
    Real providers only see `system` and `prompt`; the mock reads the rest.
    """

    system: str
    prompt: str
    fields: list[str]
    choices: list | None = None
    temperature: float | None = None
    effort: str | None = None   # low | medium | high | xhigh | max (from intelligence.EFFORTS)


class ProviderError(RuntimeError):
    pass


class Provider:
    name: str
    thinking: list[str] | None = None   # intelligence 1-5 → thinking level, from providers.toml

    def effort_for(self, intelligence: int | None) -> str | None:
        from .intelligence import effort_for
        return effort_for(intelligence, self.thinking)

    def complete(self, req: Request) -> str:  # pragma: no cover - interface
        raise NotImplementedError


@dataclass
class OpenAICompatible(Provider):
    name: str
    base_url: str
    model: str
    api_key_env: str | None = None
    temperature: float = 0.8
    max_tokens: int = 800
    timeout: float = 120
    extra_headers: dict = field(default_factory=dict)
    # How this endpoint takes thinking effort:
    #   "none"        ignored (e.g. deepseek-chat)
    #   "openrouter"  body.reasoning.effort, clamped to low/medium/high
    #   "openai"      body.reasoning_effort, clamped to low/medium/high
    effort_style: str = "none"
    # Optional effort → model switch, e.g. {low = "deepseek-chat", xhigh = "deepseek-reasoner"};
    # an effort with no entry uses the nearest lower one that has one.
    model_by_effort: dict = field(default_factory=dict)

    def model_for(self, effort: str | None) -> str:
        if not effort or not self.model_by_effort:
            return self.model
        from .intelligence import EFFORTS
        for e in reversed(EFFORTS[: EFFORTS.index(effort) + 1]):
            if e in self.model_by_effort:
                return self.model_by_effort[e]
        return self.model

    def complete(self, req: Request) -> str:
        key = os.environ.get(self.api_key_env or "", "")
        if self.api_key_env and not key:
            raise ProviderError(f"{self.name}: environment variable {self.api_key_env} is not set (put it in .env)")
        body = {
            "model": self.model_for(req.effort),
            "messages": [
                {"role": "system", "content": req.system},
                {"role": "user", "content": req.prompt},
            ],
            "temperature": req.temperature if req.temperature is not None else self.temperature,
            "max_tokens": self.max_tokens,
        }
        if req.effort and self.effort_style in ("openrouter", "openai"):
            e = {"xhigh": "high", "max": "high"}.get(req.effort, req.effort)
            if self.effort_style == "openrouter":
                body["reasoning"] = {"effort": e}
            else:
                body["reasoning_effort"] = e
        headers = {"Content-Type": "application/json", **self.extra_headers}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        url = self.base_url.rstrip("/") + "/chat/completions"
        data = json.dumps(body).encode()
        for attempt in range(3):
            try:
                r = urllib.request.Request(url, data=data, headers=headers, method="POST")
                with urllib.request.urlopen(r, timeout=self.timeout) as resp:
                    out = json.load(resp)
                return out["choices"][0]["message"]["content"] or ""
            except urllib.error.HTTPError as e:
                detail = e.read().decode(errors="replace")[:300]
                if e.code in (429, 500, 502, 503, 504) and attempt < 2:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise ProviderError(f"{self.name}: HTTP {e.code}: {detail}") from e
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt < 2:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise ProviderError(f"{self.name}: {e}") from e
        raise ProviderError(f"{self.name}: no answer")


@dataclass
class ClaudeCLI(Provider):
    """Headless Claude Code. No tools, no session saved, no user settings or MCP."""

    name: str
    model: str = "sonnet"
    binary: str = "claude"
    timeout: float = 300

    def complete(self, req: Request) -> str:
        exe = shutil.which(self.binary)
        if not exe:
            raise ProviderError(f"{self.name}: `{self.binary}` not found on PATH")
        cmd = [
            exe, "-p",
            "--model", self.model,
            "--system-prompt", req.system,
            "--tools", "",
            "--no-session-persistence",
            "--setting-sources", "",
            "--strict-mcp-config",
            "--output-format", "json",
        ]
        if req.effort:
            cmd += ["--effort", req.effort]
        try:
            p = subprocess.run(cmd, input=req.prompt, capture_output=True, text=True, timeout=self.timeout)
        except subprocess.TimeoutExpired as e:
            raise ProviderError(f"{self.name}: timed out") from e
        if p.returncode != 0:
            raise ProviderError(f"{self.name}: exit {p.returncode}: {(p.stderr or p.stdout)[:300]}")
        try:
            out = json.loads(p.stdout)
        except json.JSONDecodeError as e:
            raise ProviderError(f"{self.name}: unreadable output: {p.stdout[:300]}") from e
        if out.get("is_error"):
            raise ProviderError(f"{self.name}: {out.get('result', '')[:300]}")
        return out.get("result", "")


@dataclass
class Mock(Provider):
    """Answers at random from the allowed choices. Deterministic given a seed."""

    name: str = "mock"
    seed: int | None = None

    def __post_init__(self):
        self.rng = random.Random(self.seed)

    def complete(self, req: Request) -> str:
        ans: dict = {}
        for f in req.fields:
            if f == "choice" and req.choices == ["speak", "explode"]:
                ans[f] = "explode" if self.rng.random() < 0.05 else "speak"   # a rare 自爆, so dry runs last
            elif f == "choice":
                ans[f] = self.rng.choice(req.choices) if req.choices else None
            elif f == "claim":
                ans[f] = None
            elif f == "thought":
                ans[f] = "(mock thought)"
            else:
                ans[f] = f"(mock {f} #{self.rng.randint(100, 999)})"
        return json.dumps(ans, ensure_ascii=False)


def build_provider(name: str, spec: dict) -> Provider:
    from .intelligence import check_thinking
    thinking = check_thinking(spec.get("thinking"), f"provider {name!r}")
    p = _build(name, spec)
    p.thinking = thinking
    return p


def _build(name: str, spec: dict) -> Provider:
    kind = spec.get("type")
    if kind == "openai":
        return OpenAICompatible(
            name=name,
            base_url=spec["base_url"],
            model=spec["model"],
            api_key_env=spec.get("api_key_env"),
            temperature=spec.get("temperature", 0.8),
            max_tokens=spec.get("max_tokens", 800),
            timeout=spec.get("timeout", 120),
            extra_headers=spec.get("headers", {}),
            effort_style=spec.get("effort_style", "none"),
            model_by_effort=spec.get("model_by_effort", {}),
        )
    if kind == "claude-cli":
        return ClaudeCLI(name=name, model=spec.get("model", "sonnet"), binary=spec.get("binary", "claude"),
                         timeout=spec.get("timeout", 300))
    if kind == "mock":
        return Mock(name=name, seed=spec.get("seed"))
    raise ValueError(f"provider {name!r}: unknown type {kind!r} (openai | claude-cli | mock)")
