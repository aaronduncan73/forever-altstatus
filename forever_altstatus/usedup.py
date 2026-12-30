"""Food, potions, scrolls and the like: who is at the right level for one, and can use it. Read from its tooltip."""
from collections.abc import Mapping, Sequence
import re

OUTGROWN = 15                   # levels below the character at which food and potions are too weak
NO_MANA = {"Warrior", "Rogue"}
CASTERS = {"Mage", "Priest", "Warlock"}

_USED_UP = re.compile(r"\b(Restores|Heals|[Ii]ncreases?|[Ii]mbiber)\b")
_FOR_ANYONE = re.compile(r"\b(health|Stamina|Armor)\b")
_FOR_MANA = re.compile(r"\b(mana|Intellect|Spirit|[Ss]pells?)\b")
_FOR_FIGHTERS = re.compile(r"\b(Strength|Agility|[Aa]ttack [Pp]ower)\b")
_CLASSES = re.compile(r"Classes: ([A-Z][A-Za-z, ]+)")
_SKILL = re.compile(r"Requires ([A-Z][A-Za-z ]+) \((\d+)\)$")


def outgrown(requires: int, level: int) -> bool:
    """Too weak for a character of this level. Never for what has no level of its own."""
    return bool(requires) and requires <= level - OUTGROWN


def effect(lines: Sequence[str]) -> str:
    """What using it does, without the bonus of a meal. "" for what isn't used up, or can't be sent."""
    use = next((line for line in lines if line.startswith("Use:")), "").partition(" If you spend")[0]
    return use if _USED_UP.search(use) and "Conjured Item" not in lines else ""


def suits(lines: Sequence[str], cls: str, skills: Mapping[str, Sequence[int]]) -> bool:
    """Whether this class gets anything out of it, and has the profession it asks for."""
    use = effect(lines)
    if not use:
        return False
    classes = next((m[1] for line in lines if (m := _CLASSES.search(line))), "")
    if classes and cls not in classes.split(", "):
        return False
    if any((skills.get(m[1]) or (0,))[0] < int(m[2]) for line in lines if (m := _SKILL.match(line))):
        return False
    if _FOR_ANYONE.search(use):
        return True
    if _FOR_MANA.search(use):
        return cls not in NO_MANA
    return not (_FOR_FIGHTERS.search(use) and cls in CASTERS)
