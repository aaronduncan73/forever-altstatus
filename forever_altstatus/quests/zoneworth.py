"""Which zone to quest in: the XP there, less what the way takes, and the places where other peoples start last."""

STARTS = {"Elwynn Forest": ("Human",), "Dun Morogh": ("Dwarf", "Gnome"), "Teldrassil": ("Night Elf",),
          "Durotar": ("Orc", "Troll"), "Mulgore": ("Tauren",), "Tirisfal Glades": ("Undead", "Scourge"),
          "Zephras Isle": ("Skyborne",)}
FAR = 10 ** 8           # more than any zone's XP


def foreign(zone, race):
    """Whether another people starts here: a long way to go for quests that are mostly far below the character."""
    return race not in STARTS.get(zone, (race,))


def worth(xp, work, travel, last=False):
    """For ranking alone. `work`: minutes the quests take. `travel`: minutes to get there, or None when there is no way."""
    if travel is None or last:
        return xp - FAR
    return xp * work / (work + travel) if work + travel else xp
