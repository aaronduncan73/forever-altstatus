"""Setup uses the same file choices as the readers and the loaded account snapshot."""
from typing import NamedTuple

from addonsource import installed
import companion
import gathering
import gearsets

CURSEFORGE = "https://www.curseforge.com/wow/addons/"


class Addon(NamedTuple):
    name: str                   # as its page and the game's list of addons have it
    folder: str                 # in AddOns
    saved: str | None           # the file with what it saved
    need: str                   # "Older" ones are only mentioned when they are there
    gives: str
    page: str = ""              # where to get it. The guides link to the same pages.


# What the Setup check lists. The first is required.
ADDONS = (
    Addon("Altoholic", "Altoholic", "DataStore_Characters.lua", "Required",
          "Characters, gear, quests, mail, professions, reputations, bags and bank.", companion.ALTOHOLIC_PAGE),
    Addon("Forever Alt Status", "ForeverAltStatus", "ForeverAltStatus.lua", "Recommended",
          "This program's companion addon: completed quests, weapon skills, talents, recipes with their reagents, and what vendors charge."),
    Addon("Questie", "Questie", "Questie.lua", "Optional",
          "How long your quests took, and which ones are done if the companion addon hasn't seen them.", CURSEFORGE + "questie"),
    Addon("QuestieDB", "QuestieDB", None, "Optional",
          "Questie needs it. It is read before this program's own quest data, and adds quest text, vendors and monster levels.",
          CURSEFORGE + "questie"),
    Addon("AtlasLoot Forever", "AtlasLootClassic", None, "For upgrades", "Dungeon and raid drops.", CURSEFORGE + "atlasloot-forever"),
    Addon("Dungeon Journal", "ForeverDungeonJournal", None, "For Dungeons",
          "Each dungeon's bosses, loot, quests and maps.", CURSEFORGE + "dungeonjournal"),
    Addon("SkillUp Forever", "SkillUpForever", None, "Optional",
          "When Forever's recipes can be learned, from a trainer or a recipe item.", CURSEFORGE + "skillup-forever"),
    Addon("Skillet", "Skillet", "Skillet.lua", "Optional",
          "Which reagents vendors sell, and recipes of characters the companion addon hasn't seen yet.", CURSEFORGE + "skillet"),
    Addon("Alts Forever", "AltsForever", "AltsForever.lua", "Optional",
          "Another source of professions, recipes, reputations, weapon skills and talents, and everyone's gold for each day.",
          CURSEFORGE + "alts-forever"),
    Addon("Baganator", "Baganator", "Syndicator.lua", "Optional",
          "Which bag items are soulbound, and more item names.", CURSEFORGE + "baganator"),
    Addon("Auctionator", "Auctionator", "Auctionator.lua", "Optional", "Auction house prices.", CURSEFORGE + "auctionator"),
    Addon("VendorPrices", "VendorPrices", "VendorPrices.lua", "Older",
          "Replaced by the companion addon. Its prices are still read, and you can remove it."),
)
# By folder. The spells are a part of Altoholic that can be missing on its own.
BY_FOLDER = {**{addon.folder: addon for addon in ADDONS}, "DataStore_Spells": ADDONS[0]}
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

    def __init__(self, addons, data, people, training, required):
        self.data, self.people, self.training, self.required = data, people, training, required
        self.has = lambda name: installed(addons, name)
        self.companion = self.has("ForeverAltStatus")
        self.ask_companion = "" if self.companion else "ForeverAltStatus"
        self.rows = []

    def add(self, title, available, source, hint="", action="", missing=None, partial=False):
        gaps = tuple(sorted((row.get("account", ""), name)
                            for name, row in self.people.items() if missing and missing(name, row)))
        state = "Partial" if available and (partial or gaps) else "Ready" if available else "Missing"
        self.rows.append(Row(title, state, source, hint if state != "Ready" else "",
                             action if state != "Ready" else "", gaps))

    def characters(self):
        state = self.required["state"]
        whole = state not in ("missing", "partial")
        source = {"partial": "Altoholic · missing modules",
                  "missing": earlier("Altoholic", False)}.get(state, "Altoholic")
        self.add("Characters and gear", bool(self.people), source if self.people else "Altoholic",
                 "Log each character in and out once, with Altoholic on.", "" if whole else "Altoholic",
                 lambda n, r: not self.data["equipment"].get(n, {}).get("slots"), not whole)

    def quests(self):
        origin = "QuestieDB" if self.has("QuestieDB") else "Bundled quest data"
        atlas, journal = self.has("AtlasLootClassic"), self.has("ForeverDungeonJournal")
        completed = self.data.get("completed", {})
        self.add("What next", True, origin, ONCE, self.ask_companion,
                 lambda n, r: n not in completed)
        self.add("Upgrades", True, origin + (" + AtlasLoot" if atlas else " · quest rewards only"),
                 "", "AtlasLootClassic", partial=not atlas)
        drops = " + ".join(x for x in ("Journal" if journal else "", "AtlasLoot" if atlas else "") if x)
        self.add("Dungeon loot", bool(drops), drops or "Needs Dungeon Journal or AtlasLoot",
                 "", "ForeverDungeonJournal")
        self.add("Gear sets", bool(gearsets.catalogue()), "Bundled data", REINSTALL)

    def lessons(self):
        training = self.training
        self.add("Train now", bool(training), "What's Training" if training.get("installed") else "Bundled lessons",
                 "Open each character's spellbook once, and log out." if training else REINSTALL,
                 "DataStore_Spells" if training and not self.has("DataStore_Spells") else "",
                 lambda n, r: not r.get("known_spells"))

    def belongings(self):
        data = self.data
        banks = sorted({r.get("source") for r in data.get("items", ()) if r.get("where") == "bank" and r.get("source")})
        self.add("Bank", bool(self.people), " + ".join(banks) or "Altoholic / Baganator", "Open the bank once with each character, and log out.",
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
    if "Altoholic" in addons:               # one download has them both
        addons["Altoholic"] += addons.pop("DataStore_Spells", [])
    return addons, steps


def rows(addons, data, people, training, required):
    """Return one row per feature. A retained snapshot can still be useful."""
    features = Features(addons, data, people, training, required)
    features.characters()
    features.quests()
    features.lessons()
    features.belongings()
    features.history()
    return features.rows
