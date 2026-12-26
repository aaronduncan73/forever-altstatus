"""Recipes a character has the skill for and doesn't know yet."""
from __future__ import annotations

from dataclasses import dataclass
import re

from forever_altstatus.professions.recipes import colour_at

TRAINER, UNKNOWN = "trainer", "unknown"
# With the skill to learn it missing, the catalogue says 1. A true beginner's recipe turns yellow long before this.
BEGINNER = 100
FOREVER = 1_000_000                       # spells from here on are new in Forever
RANK = 75                                 # skill points from one rank to the next
GREY = 3                                  # gives no more skill


@dataclass(frozen=True)
class Lesson:
    """One recipe to learn. `scroll` is the item that teaches it, and `craft` its name at a trainer."""
    name: str
    skill: int
    colour: int | None
    source: str
    item: int | None = None
    scroll: int | None = None
    fee: int | None = None
    craft: str = ""


def plain(name):
    """Without the "Pattern: " that a recipe item's name starts with."""
    return re.sub(r"^(Recipe|Pattern|Plans|Formula|Schematic|Manual|Design): *", "", name or "")


def beginner_by_mistake(facts):
    levels = facts["levels"]
    return facts["skill"] <= 1 and bool(levels) and levels[1] >= BEGINNER


def moved(catalogue):
    """Classic spells whose item another profession makes in Forever: healing potions are First Aid there."""
    now = {facts["item"]: facts["profession"] for spell, facts in catalogue.items() if spell >= FOREVER}
    return {spell for spell, facts in catalogue.items()
            if spell < FOREVER and now.get(facts["item"], facts["profession"]) != facts["profession"]}


def offered(name, taught):
    """What a trainer asks for it. Trainers call a Bronze Bar "Smelt Bronze"."""
    key = name.casefold()
    return taught.get(key) or taught.get("smelt " + key.removesuffix(" bar")) or {}


def unknown(profession, skill, known, catalogue):
    """(spell, facts) of the recipes that take at most this skill to learn and aren't among the `known` ones."""
    items, spells = {r.get("item") for r in known} - {None}, {r.get("spell") for r in known} - {None} | moved(catalogue)
    for spell, facts in catalogue.items():
        if (facts["profession"] == profession and facts["skill"] <= skill and spell not in spells and facts["item"] not in items
                and not beginner_by_mistake(facts)):
            yield spell, facts


def books(catalogue):
    """{profession: its part of the catalogue}, without the recipes that another profession has in Forever."""
    gone, out = moved(catalogue), {}
    for spell, facts in catalogue.items():
        if spell not in gone:
            out.setdefault(facts["profession"], {})[spell] = facts
    return out


def coming(profession, skill, known, book):
    """What they could learn by the end of the next rank and still gives skill: {material: [(skill needed, what it makes)]}."""
    found = {}
    for _spell, facts in unknown(profession, skill + RANK, known, book):
        if colour_at(facts["levels"], skill) != GREY:
            for material, _count in facts["reagents"]:
                found.setdefault(material, set()).add((facts["skill"], facts["item"]))
    return {material: sorted(makes) for material, makes in found.items()}


def lessons(profession, person, known, catalogue, taught, item_name):
    """`person`: (skill, level). `known`: their recipes. `catalogue`: spell -> facts. `taught`: name -> what SkillUp's
    list of trainers says, which has the enchants too."""
    skill, level = person
    names = {plain(r["name"]).casefold() for r in known if r.get("name")}
    found = {}

    def add(lesson):
        """Trainers first, where two recipes make the same."""
        key = lesson.name.casefold()
        if not names & {key, lesson.craft.casefold()} and (key not in found or found[key].source != TRAINER):
            found[key] = lesson

    for _spell, facts in unknown(profession, skill, known, catalogue):
        name = plain(facts["recipe_name"]) or item_name(facts["item"])
        offer = offered(name, taught)
        fee = offer.get("fee") if facts["fee"] is None else facts["fee"]
        source = TRAINER if "fee" in offer else UNKNOWN if facts["source"] == TRAINER and fee is None else facts["source"]
        if (offer.get("level") or 0) <= level:
            add(Lesson(name, facts["skill"], colour_at(facts["levels"], skill), source, facts["item"], facts["recipe_item"],
                       fee, offer.get("name", "")))
    listed = {lesson.craft for lesson in found.values()}
    for offer in taught.values():
        if "fee" in offer and offer["name"] not in listed and offer["skill"] <= skill and (offer.get("level") or 0) <= level:
            add(Lesson(offer["name"], offer["skill"], None, TRAINER, fee=offer["fee"], craft=offer["name"]))
    return sorted(found.values(), key=lambda r: (r.colour is None, r.colour or 0, r.name.casefold()))
