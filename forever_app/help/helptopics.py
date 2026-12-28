"""What each page is for and what you can do there. Words only: helppanel.py shows them.

A task is (label, kind, target, note). Every kind ends in something real, and
tests/test_help.py runs them all, so help can't describe what has gone:

    do      runs a command, by its id in commands.Registry
    call    calls a method of the window, by its path from MainWindow
    page    opens a page of the Dungeons or Raids tab
    view    picks what the Market tab shows
    show    points at a control or list, by its path from MainWindow
"""
from dataclasses import dataclass

KINDS = "do", "call", "page", "view", "show"
MAPS = {"world", "large-map", "zones.open_selected_zone", "dungeons.open_entrance"}      # drawn as map buttons


@dataclass(frozen=True)
class Topic:
    about: str
    tasks: tuple


def _instances(kind):
    """The pages Dungeons and Raids share. `kind` is dungeon or raid."""
    first = "Readiness" if kind == "raid" else "Overview"
    choose = ("Choose a " + kind, "show", "dungeons.index.dungeon_tab.tree",
              "The list is on the left. " + ("Its colours show whether the character is in range." if kind == "raid"
                                             else "Advice says whether a run beats questing."))
    who = ("Choose who it is for", "show", "who.button",
           "At the top of the window. Tick Compare everyone shown to see them all.")
    entrance = ("Find the way there", "call", "dungeons.open_entrance",
                "Opens the entrance map, with directions for the selected character.")
    return {
        first: Topic(
            "Who is ready for this %s, where it is, and the best upgrades in it." % kind, (
                choose, who, entrance,
                ("See every upgrade here", "page", "Upgrades", "Drops and quest rewards that beat what they wear."),
                ("See the bosses and their loot", "page", "Loot", "Each boss, with who could use each drop."),
                ("Get ready to go", "page", "Preparation", "What to finish or bring before you set off."))),
        "Upgrades": Topic(
            "Everything in this %s that would be an upgrade, for one character or for everyone shown." % kind, (
                ("Look at an upgrade", "show", "dungeons.loot.dj_up.tree", "Click a row for the item's details."),
                who,
                ("See which boss drops it", "page", "Loot", "The same items, listed by boss."))),
        "Strategy": Topic(
            "Notes for the run and for each boss. The Default set is ready to read. Your own sets can be changed.", (
                ("Read the run notes", "show", "dungeons.strategy.run_notes.notes_button", "The way through and the trash."),
                ("Choose a set of notes", "show", "dungeons.strategy.strategy_bar.pick", "Switch between Default and your own."),
                ("Share your notes and route", "show", "dungeons.export_button", "Import, beside it, brings someone else's in."),
                ("See the floor map", "page", "Map", "The route is changed there."))),
        "Loot": Topic(
            "Each boss in order, what it drops, and who each drop would be an upgrade for.", (
                ("Choose a boss", "show", "dungeons.loot.dj_boss_tab.tree", "Its drops are listed beside it."),
                ("Look at a drop", "show", "dungeons.loot.dj_loot_tab.tree", "Click one for its details and who can use it."),
                ("Plan for these bosses", "page", "Strategy", "Notes and roles for the same bosses."))),
        "Preparation": Topic(
            "What to finish, collect or bring before this %s." % kind, (
                who,
                ("See this %s's quests" % kind, "page", "Quests", "Pick these up before you go."),
                entrance)),
        "Quests": Topic(
            "This %s's quests: where each starts and ends, and how far the character is." % kind, (
                ("Look at a quest", "show", "dungeons.quests.dj_quest_tab.tree", "Click one for its steps, rewards and progress."),
                who, entrance)),
        "Map": Topic(
            "The map of each floor, with the entrance in green, numbered bosses in red and a suggested route.", (
                ("Make the map bigger", "do", "large-map", "Fills the window, to zoom and drag."),
                ("Change floor", "show", "dungeons.routes.dj_floor_pick", "For a %s with more than one floor." % kind),
                ("Draw your own route", "show", "dungeons.routes.new_route",
                 "Name it, tick Draw my own route, then click the map to add stops."),
                ("Switch to another route", "show", "dungeons.routes.variant_pick", "Default is the suggested one."),
                ("Change the style of map", "show", "dungeons.routes.map_source_pick", "The game's own map, the Journal's or the Atlas."),
                ("Find the way there", "call", "dungeons.open_entrance", "This one shows the outdoor way in, not the floors."))),
    }


_MARKET_CHOICE = ("See another list", "show", "market.market_box", "Six lists: crafting, selling, three kinds of bargain, and gear to disenchant.")
_MARKET_LIST = ("Open your shopping list", "do", "shopping", "Things to buy, with a line to paste into Auctionator.")
_MARKET_ROW = ("Look at an item", "show", "market.market_tab.tree", "Click a row for its prices over time.")

TOPICS = {
    "Characters": {"": Topic(
        "All your characters at a glance, as they were when each last logged out.", (
            ("See what a character should do next", "do", "next", "A route of quests, for the selected character."),
            ("Open a character's summary", "show", "characters.chars_tab.tree",
             "Click one. Double-click for their equipment, or right-click for more."),
            ("See what needs your attention", "show", "characters.alert_text",
             "Alerts, such as mail about to run out. Click one to go to it."),
            ("See what to do next on every character", "show", "characters.todo.table.tree",
             "The most pressing first. Click a line to go there. Only, at the top, keeps to the character you picked."),
            ("Find anything by name", "do", "search", "Items, quests, recipes, dungeons and characters. Enter opens what has that name, "
             "and the pages you looked at last while nothing is typed."),
            ("See the list in the game", "do", "gamelist", "Type /fas there, and click a line to tick it off.")))},
    "Equipment": {"": Topic(
        "What a character is wearing, and where to find something better.", (
            ("Choose a character", "show", "who.button", "At the top of the window. The tabs that are about one character follow it."),
            ("Find better gear", "show", "equipment.upgrade_button",
             "Press this to check quest rewards and dungeon loot."),
            ("Choose their role", "show", "equipment.role_pick", "Upgrades are scored for this role. A second one is under More."),
            ("See where to go for upgrades", "show", "equipment.places_tab.tree",
             "Places with the most to gain first. Double-click to open one."),
            ("Plan a set of gear", "do", "gear-sets", "Sets from the game, and what is still missing."),
            ("Set what they may wear", "do", "gear-preferences", "Such as the heaviest armour, or a shield.")))},
    "Zones": {"": Topic(
        "Where to quest: how much XP each zone still has for a character, and which rewards are upgrades.", (
            ("See what to do next", "do", "next", "A route of quest stops for the time you have. Tick stops off or skip them as you go."),
            ("Open the selected zone's map", "call", "zones.open_selected_zone", "Its places, flight points and entrances."),
            ("Open the world map", "do", "world", "The continents, with each zone's quest levels."),
            ("See a zone's quests", "show", "zones.zone_tab.tree", "Click a zone and its quests are listed below. Double-click it for its map."),
            ("See their quest log or a levelling route", "show", "zones.more_button",
             "More also has the zones far below them, and how far above them quests may be."),
            ("Reuse a journey you saved", "do", "saved-journeys", "Walks and hazards you kept from a map.")))},
    "Dungeons": _instances("dungeon"),
    "Raids": _instances("raid"),
    "Professions": {"": Topic(
        "Every character's profession ranks, the recipes they know, and a plan for levelling one.", (
            ("See a character's recipes", "show", "professions.prof_tab.tree",
             "Click a rank and the recipes are listed below, where Find looks for one. ▲ marks a rank they can train now."),
            ("Look at a recipe", "show", "professions.recipe_tab.tree", "Click one for its materials, who has them, and the profit."),
            ("See what they could learn now", "show", "professions.learn.switch",
             "Can learn now lists the recipes they have the skill for, with where to get each and the cost."),
            ("Make a levelling plan", "show", "professions.show_plan",
             "Choose the character at the top and a profession here first. It counts what your other characters can send."),
            ("Level by making bags, or anything else", "call", "professions.preferred.open_picked",
             "Choose the crafts you prefer, and the plan uses them while they give skill points. "
             "You can also right-click a recipe."),
            ("See what is worth making", "view", "Crafting profit", "Opens the Market tab.")))},
    "Reputation & skills": {"": Topic(
        "Each character's standing with every faction, and their weapon skills.", (
            ("Show one character", "show", "reputation.everyone_box", "Untick this. It adds how far the next standing is, and what it unlocks."),
            ("See what is nearly there", "show", "reputation.closest_box", "Tick this for the factions closest to their next standing."),
            ("See what a faction sells", "show", "reputation.rep_canvas", "Click a faction's name for its rewards."),
            ("Find a weapon trainer", "show", "reputation.skill_tab.tree",
             "Click a character for the skills they can still learn, and where.")))},
    "Bags & Mail": {"": Topic(
        "What each character carries, banks and has waiting in the mail.", (
            ("Open a character's bags", "show", "bags.bag_canvas", "Click a character. A red Mail count is about to run out."),
            ("Search their bags", "show", "bags.bag_search", "By item, or by who sent the mail."),
            ("Make room in full bags", "do", "make-room", "What to sell, send, bank or keep, and why."),
            ("Find things you can destroy", "show", "bags.bag_filter_box", "Choose Safe to destroy only."),
            ("See who could have bigger bags", "do", "bigger-bags", "The slots each would gain, and the cheapest way.")))},
    "Items": {"": Topic(
        "Every item on every character, with what it is worth.", (
            ("Find an item", "show", "items.box", "Type part of its name."),
            ("Show only bags, bank or mail", "show", "items.where_box", "Mail also shows the days left."),
            ("Show one character's things", "show", "items.whose_box", "Or leave it on Everyone."),
            ("See what is kept in several places", "show", "items.spread_box", "Tick Spread out for the slots one place would free."),
            ("Look at an item", "show", "items.items_tab.tree",
             "Click a row for its details, and whether it is worth keeping. Right-click to see it in the Market or in their bags."),
            ("See what would sell", "view", "Selling", "Opens the Market tab.")))},
    "Market": {
        "Crafting profit": Topic(
            "What your characters could make and sell, with the profit after materials and the auction cut.", (
                _MARKET_CHOICE, _MARKET_ROW,
                ("Show only what makes money", "show", "market.market_tick", "Hides anything made at a loss."),
                ("Search the list", "show", "market.market_find", "Try a profession, an item or a character."),
                ("See what you could sell now", "view", "Selling", "Things already in bags, bank and mail."), _MARKET_LIST)),
        "Selling": Topic(
            "What your characters already hold that sells at the auction house, most valuable first.", (
                _MARKET_CHOICE, _MARKET_ROW,
                ("Search the list", "show", "market.market_find", "By item name."),
                ("See what is worth making", "view", "Crafting profit", "From the recipes your characters know."))),
        "Below sell-to-vendor price": Topic(
            "Auctions that cost less than a vendor pays: buy them, then sell them to any vendor.", (
                _MARKET_ROW, _MARKET_CHOICE,
                ("See what vendors sell for less", "view", "Above vendor price", "The other way round."))),
        "Below buy-from-vendor price": Topic(
            "Things a vendor sells that were cheaper at the auction house at the last scan.", (
                _MARKET_ROW, _MARKET_CHOICE,
                ("See auctions to sell to a vendor", "view", "Below sell-to-vendor price", "Auctions priced too low."))),
        "Above vendor price": Topic(
            "Things to buy from a vendor and sell at the auction house for more.", (
                _MARKET_ROW,
                ("Include items with no price yet", "show", "market.market_unpriced_tick", "Shows which vendors to visit."),
                ("Change the smallest profit shown", "do", "settings", "In Settings, under the Market heading."),
                _MARKET_CHOICE)),
        "Sell or disenchant": Topic(
            "Green and blue gear nobody would wear: what it sells for, against the materials it gives.", (
                _MARKET_ROW, _MARKET_CHOICE,
                ("Search the list", "show", "market.market_find", "By item or character."),
                ("See everything you could sell", "view", "Selling", "Things already in bags, bank and mail.")))},
    "Legacy": {"": Topic(
        "Your account's Legacy challenges: what is done, and what gives points soonest.", (
            ("See the quickest points", "show", "legacy.legacy_page.quick", "The open challenges closest to done."),
            ("Look at a challenge", "show", "legacy.legacy_page.tree", "Click one to see what remains."),
            ("Follow one character", "show", "legacy.legacy_page.choice", "Or leave it on All characters."),
            ("Search the challenges", "show", "legacy.legacy_page.find", "By name.")))},
}

# One line at the top of each tab until it is closed, and what "What's this?" says about the tab.
VISITS = {
    "Characters": "All your characters as they last logged out, with what needs attention.",
    "Equipment": "What a character wears, and where to find something better.",
    "Zones": "Where a character should quest next, by the XP and upgrades each zone still has.",
    "Dungeons": "Which dungeon to run and whether it beats questing, with loot, boss notes, quests and maps.",
    "Raids": "The same for raids: who is ready, what drops, how to fight each boss and what to prepare.",
    "Professions": "Every character's professions and recipes, and the cheapest way to level one.",
    "Reputation & skills": "Everyone's standing with each faction, and their weapon skills.",
    "Bags & Mail": "What each character carries, banks and has in the mail, and what is about to expire.",
    "Items": "Every item on every character in one list, with what it is worth.",
    "Market": "What to craft, sell or buy, from your own auction house scans.",
    "Legacy": "The account's Legacy challenges, and which give points soonest.",
}

KEYS = (("F1", "open or close this help"), ("Shift+F1", "ask what something is"), ("Ctrl+K", "search everything"), ("Ctrl+1 to 9", "switch tabs"),
        ("F6", "go into this panel, or back to the list"), ("Alt+Left", "go back in this panel"), ("Escape", "clear a Find box, or close this panel"),
        ("F5", "read the saved files again"), ("Ctrl+F", "search items"), ("Ctrl+C", "copy the selected rows"))


def find(tab, page=""):
    """The topic for a page. The first page answers for one without its own, such as before anything is picked."""
    pages = TOPICS[tab]
    return pages.get(page) or next(iter(pages.values()))


def tasks():
    """Every task once, in the order of the tabs: [(tab, page, task)]."""
    seen, out = set(), []
    for tab, pages in TOPICS.items():
        for page, topic in pages.items():
            for task in topic.tasks:
                same = task[0], task[2] if tab == "Raids" else (tab, task[2])
                if same in seen or tab == "Raids" and any(t[2][2] == task[2] for t in out if t[0] == "Dungeons"):
                    continue            # Raids repeats what Dungeons has
                seen.add(same)
                out.append((tab, page, task))
    return out
