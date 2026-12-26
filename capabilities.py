"""Setup uses the same file choices as the readers and the loaded account snapshot."""
from typing import NamedTuple

from addonsource import installed
import companion
import gathering
import gearsets

PAGES = {
    "Altoholic": companion.ALTOHOLIC_PAGE,
    "QuestieDB": "https://www.curseforge.com/wow/addons/questie/files/all",
    "AtlasLootClassic": "https://www.curseforge.com/wow/addons/atlaslootclassic/files/all",
    "ForeverDungeonJournal": "https://foreverjournal.pro/",
    "Auctionator": "https://www.curseforge.com/wow/addons/auctionator/files/all",
}


# What the Setup check lists: (name, AddOns folder, saved file or None,
# how much it matters, what it gives the window). The first is required;
# "Older" rows are listed only when that addon is installed.
ADDONS = (
    ("Altoholic", "Altoholic", "DataStore_Characters.lua", "Required",
     "Characters, gear, quests, mail, professions, reputations, bags and bank"),
    ("Forever Alt Status", "ForeverAltStatus", "ForeverAltStatus.lua", "Recommended",
     "Completed quests, weapon skills, recipe names and reagents, and what vendors charge "
     "(the addon folder of this download)"),
    ("Questie", "Questie", "Questie.lua", "Optional",
     "How long your quests took, and fallback completion history"),
    ("QuestieDB", "QuestieDB", None, "Optional",
     "Used ahead of the bundled quest data: adds quest text, vendors, item types and monster levels"),
    ("AtlasLoot Classic", "AtlasLootClassic", None, "For upgrades",
     "Dungeon and raid drops"),
    ("Dungeon Journal", "ForeverDungeonJournal", None, "For Dungeons",
     "Each dungeon's bosses, loot, quests and maps"),
    ("SkillUp Forever", "SkillUpForever", None, "Optional",
     "When Forever's recipes can be learned, from a trainer or a recipe item"),
    ("Skillet", "Skillet", "Skillet.lua", "Optional",
     "Which reagents vendors sell, and recipe names for characters the companion "
     "addon hasn't seen yet"),
    ("AltsForever", "AltsForever", "AltsForever.lua", "Optional",
     "Another source of professions, recipes, reputations and weapon skills"),
    ("Baganator", "Baganator", "Syndicator.lua", "Optional",
     "Which bag items are soulbound, and more item names"),
    ("Auctionator", "Auctionator", "Auctionator.lua", "Optional",
     "Auction house prices"),
    ("VendorPrices", "VendorPrices", "VendorPrices.lua", "Older",
     "Replaced by the Forever Alt Status addon (its prices are still read; "
     "you can remove it)"),
)


class Row(NamedTuple):
    title: str
    state: str
    source: str
    hint: str
    action: str
    gaps: tuple


def earlier(name, live):
    return name if live else name + " · saved data from an earlier install"


class Features:
    """What each feature can work from: the addons that are there, and what they have saved."""

    def __init__(self, addons, data, people, training, required):
        self.data, self.people, self.training, self.required = data, people, training, required
        self.has = lambda name: installed(addons, name)
        self.companion = self.has("ForeverAltStatus")
        self.ask_companion = "" if self.companion else "companion"
        self.rows = []

    def add(self, title, available, source, hint="", action="", missing=None, partial=False):
        gaps = tuple(sorted((row.get("account", ""), name)
                            for name, row in self.people.items() if missing and missing(name, row)))
        state = "Partial" if available and (partial or gaps) else "Ready" if available else "Missing"
        self.rows.append(Row(title, state, source, hint if state != "Ready" else "",
                             action if state != "Ready" else "", gaps))

    def characters(self):
        state = self.required["state"]
        current = state == "installed"
        source = {"partial": "Altoholic · missing modules",
                  "missing": earlier("Altoholic", False)}.get(state, "Altoholic")
        self.add("Characters and gear", bool(self.people), source if self.people else "Altoholic",
                 "Log out with DataStore Inventory enabled." if current else "Check Altoholic modules.",
                 "" if current else "Altoholic",
                 lambda n, r: not self.data["equipment"].get(n, {}).get("slots"), not current)

    def quests(self):
        origin = "QuestieDB" if self.has("QuestieDB") else "Bundled quest data"
        atlas, journal = self.has("AtlasLootClassic"), self.has("ForeverDungeonJournal")
        completed = self.data.get("completed", {})
        self.add("What next", True, origin, "Record quest history and log out.", self.ask_companion,
                 lambda n, r: n not in completed)
        self.add("Upgrades", True, origin + (" + AtlasLoot" if atlas else " · quest rewards only"),
                 "Add AtlasLoot for drops.", "AtlasLootClassic", partial=not atlas)
        drops = " + ".join(x for x in ("Journal" if journal else "", "AtlasLoot" if atlas else "") if x)
        self.add("Dungeon loot", bool(drops), drops or "Needs Dungeon Journal or AtlasLoot",
                 "Install Dungeon Journal or AtlasLoot.", "ForeverDungeonJournal")
        self.add("Gear sets", bool(gearsets.catalogue()), "Bundled data", "Restore the bundled set catalogue.")

    def lessons(self):
        training = self.training
        self.add("Train now", bool(training), "What's Training" if training.get("installed") else "Bundled lessons",
                 "Open the class spellbook with DataStore Spells and log out." if training else "Restore lesson data.",
                 "Altoholic" if training and not self.has("DataStore_Spells") else "",
                 lambda n, r: not r.get("known_spells"))

    def belongings(self):
        data = self.data
        banks = sorted({r.get("source") for r in data.get("items", ()) if r.get("where") == "bank" and r.get("source")})
        self.add("Bank", bool(self.people), " + ".join(banks) or "Altoholic / Baganator", "Open the bank and log out.",
                 missing=lambda n, r: data.get("bags", {}).get(n, {}).get("bank_slots") is None)
        self.add("Professions", any(data.get("prof_rows", {}).values()),
                 "Companion / saved profession ranks" if self.companion else "Saved profession ranks",
                 "Open each profession and log out.", self.ask_companion,
                 lambda n, r: not data.get("prof_rows", {}).get(n) or not data.get("recipes", {}).get(n))
        auction = self.has("Auctionator")
        prices = any(r.get("m") is not None for r in data.get("market", {}).values())
        self.add("Market prices", prices, earlier("Auctionator", auction) if prices else "Needs an Auctionator scan",
                 "Run a full scan and log out." if auction else "Install Auctionator and scan.",
                 "" if auction else "Auctionator", partial=not auction)

    def history(self):
        data = self.data
        legacy = data.get("legacies") or {}
        recorded = bool(data.get("legacy") or any(legacy.values()))
        live = self.companion
        source = earlier("Companion", live) if recorded else "Needs companion data"
        self.add("Legacy", recorded, source,
                 "Open Legacy and log out.", self.ask_companion,
                 lambda n, r: bool(legacy) and not legacy.get(r.get("account")), not self.companion)
        saved, bundled = data.get("gathering"), bool(gathering.bundled()[0])
        self.add("Gathering", bool(bundled or saved),
                 " + ".join(x for x in ("Bundled nodes" if bundled else "", "VoidGather" if saved else "") if x)
                 or "No nodes", "Restore bundled nodes or gather with VoidGather.")
        sources = {key for counts in data.get("completion_sources", {}).values() for key in counts}
        live = (self.companion and "Companion" in sources) or ("Questie" in sources and self.has("Questie"))
        completed = data.get("completed", {})
        self.add("Completed quests", bool(sources), earlier(" + ".join(sorted(sources)), live) if sources
                 else "Needs companion or Questie history", "Log in with the companion and /reload.",
                 self.ask_companion, lambda n, r: n not in completed, not live)


def rows(addons, data, people, training, required):
    """Return one row per feature. A retained snapshot can still be useful."""
    features = Features(addons, data, people, training, required)
    features.characters()
    features.quests()
    features.lessons()
    features.belongings()
    features.history()
    return features.rows
