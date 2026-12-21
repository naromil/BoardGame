from .game import Werewolf as Game  # noqa: F401
from .rules import PRESETS  # noqa: F401

DESCRIPTION = "狼人杀, Chinese-style Werewolf: Seer, Witch, Hunter (+Guard), sheriff election, 屠边 win rule."
OPTIONS = [
    {"key": "max_days", "label": "Max days", "type": "int", "default": 20},
    {"key": "sheriff", "label": "Sheriff election", "type": "bool", "default": True},
    {"key": "self_destruct", "label": "自爆 allowed", "type": "bool", "default": True},
]
AIDS = {1: "no aids", 2: "vote ledger, latest round", 3: "full vote ledger + claim tracker",
        4: "ledger + claim contradictions + world solver, blurred", 5: "ledger + claim contradictions + exact world solver"}
