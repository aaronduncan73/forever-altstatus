"""Setup uses the same file choices as the readers and the loaded account snapshot."""
from typing import NamedTuple

from forever_app.saved.addonsource import installed
from forever_app.start import companion
from forever_altstatus.saved import people as saved_people
from forever_app.equipment import gearsets
from forever_app.maps import gathering

CURSEFORGE = "https://www.curseforge.com/wow/addons/"


class Addon(NamedTuple):
    name: str                   # as its page and the game's list of addons have it
    folder: str                 # in AddOns
    saved: str | None           # the file with what it saved
    need: str                   # "Older" ones are only mentioned when they are there
    gives: str
    page: str = ""              # where to get it. The guides link to the same pages.


# What the Setup check lists. The first is enough: the others add to it.
ADDONS = (
    Addon("Forever Alt Status", companion.NAME, "ForeverAltStatus.lua", "Recommended",
          "This program's companion addon: everything about your characters, from gear, bags, bank and mail to quests, recipes, "
          "reputations, talents and what vendors charge."),
    Addon("Questie", "Questie", "Questie.lua", "Optional",
          "How long your quests took, and which ones are done if the companion addon hasn't seen them.", CURSEFORGE + "questie"),
    Addon("QuestieDB", "QuestieDB", None, "Optional",
          "Questie needs it. It is read before this program's own quest data, and adds quest text, vendors and monster levels.",
          CURSEFORGE + "questie"),
    Addon("AtlasLoot Forever", "AtlasLootClassic", None, "Optional",
          "Dungeon and raid drops. It is read before this program's own list, and may be newer.", CURSEFORGE + "atlasloot-forever"),
    Addon("Dungeon Journal", "ForeverDungeonJournal", None, "Optional",
          "More about each dungeon: what its bosses do, their portraits, where its quests lead and more detailed maps.",
          CURSEFORGE + "dungeonjournal"),
    Addon("SkillUp Forever", "SkillUpForever", None, "Optional",
          "When Forever's recipes can be learned, from a trainer or a recipe item.", CURSEFORGE + "skillup-forever"),
    Addon("Skillet", "Skillet", "Skillet.lua", "Optional",
          "Which reagents vendors sell, and recipes of characters the companion addon hasn't seen yet.", CURSEFORGE + "skillet"),
    Addon("Altoholic", "Altoholic", "DataStore_Characters.lua", "Optional",
          "Another source of characters, gear, bags, bank, mail, professions and reputations. The newest one counts.",
          companion.ALTOHOLIC_PAGE),
    Addon("Alts Forever", "AltsForever", "AltsForever.lua", "Optional",
          "One more source of the same, and everyone's gold for each day.", CURSEFORGE + "alts-forever"),
    Addon("Baganator", "Baganator", "Syndicator.lua", "Optional",
          "One more source of bags, bank and mail, with more item names.", CURSEFORGE + "baganator"),
    Addon("Auctionator", "Auctionator", "Auctionator.lua", "Optional", "Auction house prices.", CURSEFORGE + "auctionator"),
    Addon("VendorPrices", "VendorPrices", "VendorPrices.lua", "Older",
          "Replaced by the companion addon. Its prices are still read, and you can remove it."),
)
BY_FOLDER = {addon.folder: addon for addon in ADDONS}
ONCE = "Log each character in and out once, with the companion addon on."
REINSTALL = "Install this program again: some of its own data is missing."


class Row(NamedTuple):
    title: str
    state: str
    source: str
    hint: str           # what to do in the game, or with this program
    action: str         # the folder of the addon that helps, where one is missing
    gaps: tuple         # (account, character) for whoever nothing is known of


def earlier(name, live):
    return name if live else name + " · saved data from an earlier install"


class Features:
    """What each feature can work from: the addons that are there, and what they have saved."""

    def __init__(self, addons, data, people, training):
        self.data, self.people, self.training = data, people, training
        self.has = lambda name: installed(addons, name)
        self.companion = self.has(companion.NAME)
        self.ask_companion = "" if self.companion else companion.NAME
        self.rows = []

    def add(self, title, available, source, hint="", action="", missing=None, partial=False):
        gaps = tuple(sorted((row.get("account", ""), name)
                            for name, row in self.people.items() if missing and missing(name, row)))
        state = "Partial" if available and (partial or gaps) else "Ready" if available else "Missing"
        self.rows.append(Row(title, state, source, hint if state != "Ready" else "",
                             action if state != "Ready" else "", gaps))

    def characters(self):
        """Any of the three addons will do, as long as it is still there."""
        sources = {row.get("source", saved_people.ALTOHOLIC) for row in self.people.values()}
        live = self.companion or any(self.has(folder) for source, folder in (
            (saved_people.ALTOHOLIC, "Altoholic"), (saved_people.ALTS_FOREVER, "AltsForever")) if source in sources)
        self.add("Characters and gear", bool(self.people), earlier(" + ".join(sorted(sources)), live) if sources else "Companion",
                 ONCE, "" if live else companion.NAME, lambda n, r: not self.data["equipment"].get(n, {}).get("slots"), not live)

    def quests(self):
        origin = "QuestieDB" if self.has("QuestieDB") else "Bundled quest data"
        atlas, journal = self.has("AtlasLootClassic"), self.has("ForeverDungeonJournal")
        completed = self.data.get("completed", {})
        self.add("What next", True, origin, ONCE, self.ask_companion,
                 lambda n, r: n not in completed)
        self.add("Upgrades", True, origin + (" + AtlasLoot" if atlas else " + bundled drops"), "")
        self.add("Dungeon loot", True, " + ".join(x for x in ("Journal" if journal else "", "AtlasLoot" if atlas else "") if x) or "Bundled drops", "")
        self.add("Gear sets", bool(gearsets.catalogue()), "Bundled data", REINSTALL)

    def lessons(self):
        training = self.training
        self.add("Train now", bool(training), "What's Training" if training.get("installed") else "Bundled lessons",
                 ONCE if training else REINSTALL, self.ask_companion if training else "", lambda n, r: not r.get("known_spells"))

    def belongings(self):
        data = self.data
        banks = sorted({r.get("source") for r in data.get("items", ()) if r.get("where") == "bank" and r.get("source")})
        self.add("Bank", bool(self.people), " + ".join(banks) or "Companion / Baganator", "Open the bank once with each character, and log out.",
                 missing=lambda n, r: data.get("bags", {}).get(n, {}).get("bank_slots") is None)
        self.add("Professions", any(data.get("prof_rows", {}).values()),
                 "Companion / saved profession ranks" if self.companion else "Saved profession ranks",
                 "Open each profession window once, and log out.", self.ask_companion,
                 lambda n, r: not data.get("prof_rows", {}).get(n) or not data.get("recipes", {}).get(n))
        auction = self.has("Auctionator")
        prices = any(data.get("markets", {}).values())
        self.add("Market prices", prices, earlier("Auctionator", auction) if prices else "Needs an Auctionator scan",
                 "Do a full scan at the auction house, and log out or type /reload.",
                 "" if auction else "Auctionator", partial=not auction)

    def history(self):
        data = self.data
        legacy = data.get("legacies") or {}
        recorded = bool(data.get("legacy") or any(legacy.values()))
        live = self.companion
        source = earlier("Companion", live) if recorded else "Needs companion data"
        self.add("Legacy", recorded, source,
                 ONCE, self.ask_companion,
                 lambda n, r: bool(legacy) and not legacy.get(r.get("account")), not self.companion)
        saved, bundled = data.get("gathering"), bool(gathering.bundled()[0])
        self.add("Gathering", bool(bundled or saved),
                 " + ".join(x for x in ("Bundled nodes" if bundled else "", "VoidGather" if saved else "") if x)
                 or "No nodes", REINSTALL)
        sources = {key for counts in data.get("completion_sources", {}).values() for key in counts}
        live = (self.companion and "Companion" in sources) or ("Questie" in sources and self.has("Questie"))
        completed = data.get("completed", {})
        self.add("Completed quests", bool(sources), earlier(" + ".join(sorted(sources)), live) if sources
                 else "Needs companion or Questie history", ONCE,
                 self.ask_companion, lambda n, r: n not in completed, not live)


def to_do(rows):
    """({folder of an addon that isn't there: what it is for}, {what to do in the game: what that is for})"""
    addons, steps = {}, {}
    for row in rows:
        if row.state != "Ready" and (row.action or row.hint):
            (addons if row.action else steps).setdefault(row.action or row.hint, []).append(row.title)
    return addons, steps


def rows(addons, data, people, training):
    """Return one row per feature. A retained snapshot can still be useful."""
    features = Features(addons, data, people, training)
    features.characters()
    features.quests()
    features.lessons()
    features.belongings()
    features.history()
    return features.rows
