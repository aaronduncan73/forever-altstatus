"""Class quests that unlock what a character plays with from then on: poisons, a pet, a stance, a totem, a form.

The spells that quests teach in WoW Forever are listed in data/whatstraining. Which quest teaches which is in no data file,
so it is here. Each was matched on 2 January 2027 with the quests of VoidQuest's Forever rules (level, class, race and
faction) and with a guide to Forever's class quests. The steps, the people and the places come from the quest data."""
from collections.abc import Callable, Collection, Iterable, Mapping
from typing import NamedTuple

from forever_altstatus.quests import eligibility


class Need(NamedTuple):
    """Something to have before setting out."""
    text: str
    spell: int = 0                  # known: it is ticked off


class Unlock(NamedTuple):
    key: str
    cls: str
    level: int
    what: str                       # "Poisons"
    why: str
    ends: tuple[int, ...]           # the last quest of each way to it: one for each race or side, or at each trainer
    spells: tuple[int, ...] = ()    # knowing any of them, or a higher rank, means that it is done
    also: tuple[int, ...] = ()      # other spells that the same quests teach
    first: bool = True              # worth doing as soon as it is open, so the to-do list asks for it
    needs: tuple[Need, ...] = ()
    then: str = ""                  # what to do right after


def _racial(key: str, level: int, ways: Iterable[tuple[int, str, str, tuple[int, ...]]]) -> tuple[Unlock, ...]:
    """The priest spells that only one race has."""
    return tuple(Unlock(f"priest-{key}-{spell}", "Priest", level, what, why, ends, (spell,), first=level == 10)
                 for spell, what, why, ends in ways)


UNLOCKS: tuple[Unlock, ...] = (
    Unlock("warrior-defensive", "Warrior", 10, "Defensive Stance", "The stance for taking hits, with Taunt and Sunder Armor.",
           (1665, 1678, 1683, 1498, 1819, 94003), (71,), (355, 7386)),
    Unlock("warrior-berserker", "Warrior", 30, "Berserker Stance", "The stance for doing damage, with Intercept.",
           (1719,), (2458,), (20252,)),
    Unlock("warrior-whirlwind", "Warrior", 30, "Whirlwind weapon", "An axe, a sword or a mace that lasts for many levels.",
           (1792,), first=False),
    Unlock("paladin-redemption", "Paladin", 12, "Redemption", "Brings dead players back to life. Groups count on it.",
           (1788, 1785, 94441), (7328,)),
    Unlock("paladin-sense", "Paladin", 20, "Sense Undead", "Shows undead on the minimap. A shield comes with it, and the quest for Verigan's Fist.",
           (1652,), (5502,), first=False),
    Unlock("paladin-verigan", "Paladin", 20, "Verigan's Fist", "A two-handed mace that lasts for many levels.", (1806,), first=False),
    Unlock("paladin-warhorse", "Paladin", 40, "Warhorse", "A mount and the riding skill, for nothing.",
           (1661, 4485, 4486, 94971), (13819,)),
    Unlock("paladin-charger", "Paladin", 60, "Charger", "The fast mount of the paladin.", (7647, 97185), (23214,), first=False),
    Unlock("hunter-pet", "Hunter", 10, "A pet", "A beast that fights beside you, and the spells to call, feed and revive it.",
           (6081, 6086, 6089, 6103, 94050, 94793), (5149,), (883, 982, 1515, 2641, 6991)),
    Unlock("rogue-lockpicking", "Rogue", 16, "Lockpicking practice", "Shows a place with boxes to practise Lockpicking on. The quest for Poisons needs the skill.",
           (2282, 2381, 1999), first=False, needs=(Need("Pick Lock, from a rogue trainer", 1804),)),
    Unlock("rogue-poisons", "Rogue", 20, "Poisons", "Instant Poison adds damage to the hits of both weapons, and Crippling Poison slows whoever runs away.",
           (2359, 2479), (2842,), needs=(
               Need("Lockpicking 80, for a locked chest on the way. Guides say 70 to 80, and your skill isn't recorded"),
               Need("Pick Lock", 1804), Need("Pick Pocket, for a key", 921), Need("Sap", 6770),
               Need("An Anti-Venom. The chest poisons you, and that gives you away while you stealth")),
           then="Learn Crippling Poison from a rogue trainer, and buy what Instant Poison is made from at a poison vendor."),
    *_racial("first", 10, (
        (1277370, "Divine Grace", "An instant heal for somebody else who is badly hurt.", tuple(range(94773, 94780))),
        (13908, "Desperate Prayer", "An instant heal for yourself.", tuple(range(5634, 5641))),
        (1277455, "Confounding Flash", "Confuses the enemies around you for a moment.", (94817, *range(94821, 94827))),
        (10797, "Starshards", "Arcane damage over a few seconds.", (5627,)),
        (9035, "Hex of Weakness", "Makes an enemy hit and heal for less.", (5652, 5654, 5655, 5656, 5657)),
        (2652, "Touch of Weakness", "Hurts and weakens whoever hits you next.", (5658, 5660, 5661, 5662, 5663)))),
    *_racial("second", 20, (
        (13896, "Feedback", "Burns the mana of whoever casts on you.", (5676, 5677, 5678)),
        (1277331, "Chastise", "Holy damage that also holds a humanoid in place.", (5641, 5645, 5647)),
        (1277462, "Contingency Plan", "A ward that heals and shields somebody when they are badly hurt.", (94818, 94819, 94820)),
        (2651, "Elune's Grace", "Makes you much harder to hit for a moment.", (5672, 5673, 5674, 5675)),
        (18137, "Shadowguard", "Hurts whoever hits you.", (5642, 5643, 5680)),
        (1277324, "Dark Sacrifice", "Turns some of your health into mana.", (5644, 5646, 5679)))),
    Unlock("shaman-earth", "Shaman", 4, "Earth Totem", "Earth totems can't be placed without it.", (1518, 1521, 94375), (8071,)),
    Unlock("shaman-fire", "Shaman", 10, "Fire Totem", "Fire totems can't be placed without it.", (1527, 94468, 97257), (3599,)),
    Unlock("shaman-water", "Shaman", 20, "Water Totem", "Water totems can't be placed without it.", (96, 94505), (5394,),
           needs=(Need("Time: it takes a lot of travel"),)),
    Unlock("shaman-air", "Shaman", 30, "Air Totem", "Air totems can't be placed without it, such as Windfury at level 32.", (1531, 1532, 94789, 96136)),
    Unlock("mage-water", "Mage", 60, "Conjure Water, rank 7", "The best water that mages can make.", (7463,), (10140,), first=False,
           needs=(Need("A group for Dire Maul"),)),
    Unlock("warlock-imp", "Warlock", 1, "An imp", "The first demon, which fights beside you.", (1598, 1599, 1470, 1499), (688,)),
    Unlock("warlock-voidwalker", "Warlock", 10, "A voidwalker", "The demon that takes the hits for you.", (1689, 1504, 1471), (697,)),
    Unlock("warlock-succubus", "Warlock", 20, "A succubus or an incubus", "The demon that does the most damage and charms humanoids.",
           (1739, 65603, 1513, 65604, 1474, 65597), (712, 713)),
    Unlock("warlock-felhunter", "Warlock", 30, "A felhunter", "The demon against spell casters.", (1795,), (691,)),
    Unlock("warlock-felsteed", "Warlock", 40, "Felsteed", "A mount and the riding skill, for nothing.", (4490,), (5784,)),
    Unlock("warlock-inferno", "Warlock", 50, "Inferno", "Summons an infernal.", (7603,), (1122,), first=False),
    Unlock("warlock-doom", "Warlock", 60, "Ritual of Doom", "Summons a doomguard, with the help of a group.", (7583,), (18540,), first=False),
    Unlock("warlock-dreadsteed", "Warlock", 60, "Dreadsteed", "The fast mount of the warlock.", (7631,), (23161,), first=False),
    Unlock("druid-bear", "Druid", 10, "Bear Form", "The form for taking hits. Teleport to Moonglade comes on the way.",
           (6001, 6002, 94638), (5487,), (18960,)),
    Unlock("druid-poison", "Druid", 14, "Cure Poison", "Takes poison off you and others.", (6125, 6130), (8946,), first=False),
    Unlock("druid-aquatic", "Druid", 16, "Aquatic Form", "Swims fast and breathes under water.", (5061, 31), (1066,), first=False),
    Unlock("druid-cat", "Druid", 20, "Cat Form", "The form for doing damage and for stealth.", (98362, 98397), (768,)),
    *(Unlock(f"{cls.lower()}-temple", cls, 50, "Temple of Atal'Hakkar", "A lot of XP and a choice of rare items.", ends, first=False,
             needs=(Need("A group for the last step"),)) for cls, ends in (
        ("Warrior", (8425,)), ("Paladin", (8418,)), ("Hunter", (8232,)), ("Rogue", (8236,)), ("Priest", (8257,)), ("Shaman", (8413,)),
        ("Mage", (8253,)), ("Warlock", (8422,)), ("Druid", (9053,)))),
)
# Taught by quests as well, and left out: a paladin starts with Holy Light, and Polymorph: Pig only looks different.
LEFT_OUT = {635, 28272}

# The Islander: warrior trainers of both sides give it. The quest data that comes with the program names only one, in Ironforge.
BOTH_SIDES = {1718}

DONE, OPEN, STARTED, LATER = "done", "open", "started", "later"


class Hero(NamedTuple):
    """What the quest data and the saved files say about one character."""
    cls: str
    level: int
    record: Callable[[int], Mapping | None]     # a quest's eligibility
    fits: Callable[[int], bool]                 # whether their class, race and faction can take it
    done: Collection[int]                       # quests
    log: Collection[int]
    spells: Collection[int]                     # with the lower ranks of what they know


class Way(NamedTuple):
    unlock: Unlock
    state: str                      # DONE, OPEN, STARTED or LATER
    steps: tuple[int, ...] = ()     # still to do, in order
    total: int = 0                  # with those already done

    @property
    def now(self) -> int:
        return self.steps[0] if self.steps else 0

    @property
    def waiting(self) -> bool:
        """Whether it can be done today."""
        return self.state in (OPEN, STARTED)


def fits(hero: Hero, quest: int) -> bool:
    return quest in BOTH_SIDES or hero.fits(quest)


def line(hero: Hero, end: int) -> list[int]:
    """Every quest that comes before this one, in order, with itself. Of several that each open a step, the one they have done
    or started, or else the first that fits them."""
    steps: list[int] = []

    def add(quest, seen):
        record = hero.record(quest)
        if record is None or quest in steps or quest in seen:
            return
        needed, either = eligibility.requirements(record)
        ways = [q for q in either if fits(hero, q)]
        if ways:
            needed.append(next((q for known in (hero.done, hero.log) for q in ways if q in known), ways[0]))
        for other in needed:
            add(other, (*seen, quest))
        steps.append(quest)
    add(end, ())
    return steps


def _way(hero: Hero, unlock: Unlock, end: int) -> Way | None:
    steps = line(hero, end)
    # What comes after a finished quest was open to them, whatever the data says about the quests before.
    last = max((n for n, quest in enumerate(steps) if quest in hero.done or quest in hero.log), default=-1)
    left = steps[last:] if last >= 0 and steps[last] in hero.log else steps[last + 1:]
    if not left:
        return None
    record = hero.record(left[0]) or {}
    state = eligibility.status(left[0], record, hero.level, hero.done, hero.log, fits=fits(hero, left[0]))
    if state not in ("log", "open", "level", "locked"):
        return None
    if state == "level" or hero.level < unlock.level:
        answer = LATER
    elif state == "log" or last >= 0:
        answer = STARTED
    elif state == "open":
        answer = OPEN
    else:
        return None
    return Way(unlock, answer, tuple(left), len(steps))


def ways(hero: Hero, unlock: Unlock) -> list[Way]:
    """How they can get it, the ones with the fewest steps left first: several when one is as good as another."""
    if any(spell in hero.spells for spell in unlock.spells) or any(end in hero.done for end in unlock.ends):
        return [Way(unlock, DONE)]
    found = [way for end in unlock.ends if hero.record(end) and fits(hero, end) and (way := _way(hero, unlock, end))]
    started = [way for way in found if way.state == STARTED]
    least = min((len(way.steps) for way in started or found), default=0)
    return [way for way in started or found if len(way.steps) == least]


def of(hero: Hero) -> list[list[Way]]:
    """The ways to each unlock of their class, by level. Those that their race or side has no quest for are left out."""
    mine = sorted((u for u in UNLOCKS if u.cls == hero.cls), key=lambda u: u.level)
    return [found for unlock in mine if (found := ways(hero, unlock))]
