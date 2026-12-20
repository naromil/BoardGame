"""AI player profiles: who a player is, independent of game and model.

A profile is one TOML file in config/profiles/. Every attribute except `id`
and `name` is optional. The 1-5 personality scales are turned into plain words
in the system prompt (see `describe`), so any model can act them out.

`intelligence` is not personality and is never put in the prompt: it sets the
model's thinking effort and which helper tools the player gets (see
intelligence.py). To make a player think worse in character, write `flaws`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

SCALES = {
    # attribute: (meaning, words for 1..5)
    "aggression": ("how hard you push", [
        "You almost never accuse anyone directly.",
        "You accuse only when the evidence is clear.",
        "You press suspects when you have a reason.",
        "You accuse readily and push your reads hard.",
        "You attack constantly and try to dominate the discussion.",
    ]),
    "deception": ("how well you lie when your side needs it", [
        "You are a poor liar: when you must lie, you hesitate and over-explain.",
        "You lie clumsily and avoid bold fake claims.",
        "You can hold a simple cover story.",
        "You lie smoothly and can fake a role claim convincingly.",
        "You are a master deceiver: your lies are consistent, timely and hard to catch.",
    ]),
    "trust": ("how readily you believe others", [
        "You trust no one and assume every claim may be a lie.",
        "You are suspicious by default.",
        "You weigh claims fairly.",
        "You tend to believe confident speakers.",
        "You believe what people tell you unless it is plainly false.",
    ]),
    "risk": ("how bold your plays are", [
        "You always play it safe.",
        "You prefer careful, conventional plays.",
        "You take risks when they are clearly worth it.",
        "You like bold plays and gambles.",
        "You love dramatic, high-risk plays.",
    ]),
    "verbosity": ("how long you talk", [
        "Speak in one short sentence.",
        "Speak in two or three sentences.",
        "Speak in a short paragraph.",
        "Speak at length, laying out your reasoning.",
        "Speak at great length and with flourish.",
    ]),
}


@dataclass
class Profile:
    id: str
    name: str
    title: str = ""
    persona: str = ""
    style: str = ""
    quirks: list[str] = field(default_factory=list)
    flaws: list[str] = field(default_factory=list)   # reasoning habits that cost them, played honestly
    intelligence: int = 3   # capability: thinking effort + helper tools, never described in the prompt
    effort: str | None = None   # pins thinking effort (low..max) instead of deriving it from intelligence
    aggression: int = 3
    deception: int = 3
    trust: int = 3
    risk: int = 3
    verbosity: int = 2
    provider: str | None = None   # default provider for this profile
    model: str | None = None      # overrides the provider's model
    temperature: float | None = None

    @classmethod
    def from_dict(cls, d: dict) -> "Profile":
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        p = cls(**known)
        for attr in ("intelligence", *SCALES):
            v = getattr(p, attr)
            if not (isinstance(v, int) and 1 <= v <= 5):
                raise ValueError(f"profile {p.id}: {attr} must be an integer 1-5, got {v!r}")
        from .intelligence import EFFORTS
        if p.effort is not None and p.effort not in EFFORTS:
            raise ValueError(f"profile {p.id}: effort must be one of {', '.join(EFFORTS)}, got {p.effort!r}")
        return p

    def describe(self) -> str:
        lines = [f"Your name is {self.name}" + (f", {self.title}." if self.title else ".")]
        if self.persona:
            lines.append(self.persona.strip())
        if self.style:
            lines.append("How you talk: " + self.style.strip())
        for q in self.quirks:
            lines.append("Quirk: " + q)
        if self.flaws:
            lines.append("Your flaws. They are part of who you are: let them shape your reasoning even when"
                         " they cost your side, and never mention them:")
            lines += [f"- {f}" for f in self.flaws]
        for attr, (_, words) in SCALES.items():
            lines.append(words[getattr(self, attr) - 1])
        lines.append("Stay in character in everything you say, but play to win for your side.")
        return "\n".join(lines)
