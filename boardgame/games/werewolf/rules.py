"""Roles, presets and the rules text every AI player reads (Chinese-style 狼人杀)."""

WOLF, VILLAGER, SEER, WITCH, HUNTER, GUARD = "wolf", "villager", "seer", "witch", "hunter", "guard"
GODS = {SEER, WITCH, HUNTER, GUARD}

ROLE_NAMES = {
    WOLF: "Werewolf (狼人)",
    VILLAGER: "Villager (平民)",
    SEER: "Seer (预言家)",
    WITCH: "Witch (女巫)",
    HUNTER: "Hunter (猎人)",
    GUARD: "Guard (守卫)",
}

PRESETS = {
    # 8 players: the all-AI table with the eight starting profiles
    "std8": [WOLF] * 2 + [VILLAGER] * 3 + [SEER, WITCH, HUNTER],
    # 9 players: 预女猎 board, 3 wolves
    "std9": [WOLF] * 3 + [VILLAGER] * 3 + [SEER, WITCH, HUNTER],
    # 12 players: 预女猎守 standard board
    "std12": [WOLF] * 4 + [VILLAGER] * 4 + [SEER, WITCH, HUNTER, GUARD],
}

ROLE_RULES = {
    WOLF: "Each night the werewolves wake together, whisper, and pick one player to kill (or none). They know each other.",
    SEER: "Each night the Seer checks one living player and learns whether they are a werewolf or good.",
    WITCH: ("The Witch has one antidote and one poison for the whole game. At night she is told who the wolves "
            "attacked and may save them with the antidote (never herself); once the antidote is used she is no "
            "longer told. She may instead poison one player. Never both on the same night."),
    HUNTER: "When the Hunter dies, except by poison, they may shoot one living player, who dies too.",
    GUARD: ("Each night the Guard protects one player (may be themself) from the wolves, but not the same player "
            "two nights running. If the Guard and the Witch's antidote land on the same player, that player dies "
            "(同守同救). The guard does not stop poison."),
    VILLAGER: "Villagers have no power; they win by reasoning and voting.",
}


def rules_text(roles: list[str], sheriff: bool) -> str:
    counts = {r: roles.count(r) for r in ROLE_NAMES if r in roles}
    comp = ", ".join(f"{n} {ROLE_NAMES[r]}" for r, n in counts.items())
    lines = [
        "# The game: 狼人杀 (Chinese-style Werewolf)",
        f"{len(roles)} players sit in numbered seats. Roles in play: {comp}.",
        "Good side: villagers and gods (Seer, Witch, Hunter" + (", Guard" if GUARD in roles else "") + "). Evil side: werewolves.",
        "",
        "## Roles",
        *[f"- {ROLE_NAMES[r]}: {ROLE_RULES[r]}" for r in counts],
        "",
        "## Flow",
        "- Night: wolves kill, gods use their powers, in secret.",
        "- Day: deaths are announced without causes. Only players killed on the first night give last words (遗言);"
        " a player voted out always gives last words.",
        "- Then every living player speaks once in seat order, then everyone votes to exile one player (or abstains)."
        " Most votes is exiled. On a tie, the tied players speak again (PK) and the others revote among them;"
        " a second tie exiles no one.",
    ]
    if sheriff:
        lines += [
            "- Sheriff (警长): before deaths are announced on Day 1, players may run for sheriff. Candidates speak,"
            " the non-candidates vote. The sheriff's vote counts 1.5 and the sheriff speaks last each day"
            " (归票: they usually say who everyone should vote). A dying sheriff passes the badge or tears it up.",
        ]
    lines += [
        "",
        "## Winning (屠边)",
        "- Good wins when every werewolf is dead.",
        "- Werewolves win when all villagers are dead, or all gods are dead.",
        "",
        "## Table conventions",
        "- A Seer usually claims and reports checks: 金水 (checked good) or 查杀 (checked wolf). Wolves often fake-claim Seer"
        " (悍跳) and give fake checks. A Witch may reveal 银水 (the player she saved).",
        "- Anyone can lie. Werewolves must lie to survive. Good players should not lie about their role unless it clearly helps.",
        "- Refer to players by seat number, e.g. 3号.",
    ]
    return "\n".join(lines)
