"""What Help says about the Dungeons and Raids tabs."""


def add(book, dungeons, raids):
    book.add(dungeons, "Dungeons",
             "Every dungeon, lowest first, with its recommended levels and how it fits: "
             "green when the character is within them, yellow (\"can enter\") when they can "
             "go in but are below them, grey when above them, red when too low to enter. "
             "Advice says whether a run is worth more to the character than questing: Go now for good "
             "upgrades, With quests when its quests make the trip, At 24 when it is better left until "
             "that level, and Quest instead when neither is much use to them. The Overview gives the "
             "reasons. A dungeon below its recommended level is never Go now. Runs differ too much to "
             "count XP from kills. Compare everyone shown lists who fits instead. "
             "Pick one to see it on "
             "the pages on the right. With the Dungeon Journal addon installed, its "
             "bosses, loot, quests and maps are used (read from your AddOns folder each "
             "time, nothing is copied); without it, AtlasLoot's drops and the quest data's "
             "quests. Select a character from the roster. Overview previews three upgrades "
             "and Upgrades lists all scored drops and rewards.")
    book.add(dungeons, "Upgrades",
             "Every drop and quest reward in the dungeon that would be an upgrade, for the "
             "selected character or everyone shown, scored as Find upgrades does. Sort by "
             "any column; click a row for the item's details.")
    book.add(dungeons, "Loot",
             "Each boss in the order the journal lists them, with its loot. Upgrade for "
             "names the characters a drop would be an upgrade for, scored as Find "
             "upgrades does (each one's role and stat weights), with the gain in points; "
             "\"later: Ada at 19\" is one they can only wear from that level (beyond "
             "the levels-ahead setting on the Equipment tab). "
             "The first time a dungeon is opened its drops are checked (item stats come "
             "from the Wowhead cache, fetched if automatic downloads are on). Click a drop "
             "for its details. Switch to Strategy to plan for the same boss.")
    book.add(dungeons, "Quests",
             "The dungeon's quests, with where each is picked up and handed in. Status is "
             "for the selected character or group. Choose a quest to see the journal lead-in, "
             "Quest requirements, rewards and progress.")
    book.add(dungeons, "Map",
             "The Dungeon Journal's map of each floor: the entrance in green, bosses "
             "numbered in red (rare spawns in grey), the ways between floors in yellow. "
             "Default follows the journal's steps where available and estimates a path elsewhere. "
             "Choose New route to draw named stops. Right-click undoes a stop while editing. "
             "Select Default at any time to return to the suggested path. Import route and "
             "Export route exchange a single named route across all its floors.")
    for tab in (dungeons, raids):
        book.add(tab, "Strategy",
                 "A dungeon opens on Map & bosses, with the strategy you last picked. Where that one is "
                 "empty or missing, one you have written is shown, or else Default. "
                 "Run notes shows The way through and Trash. Jump to Trash appears on long plans. "
                 "Choose a boss link for Learn, or Map & bosses for the route and cards. "
                 "Add run notes starts an empty plan. Edit notes changes an existing one. "
                 "Gold names have notes. Change the route on Map. Choose a role to see its tasks. "
                 "Edit card shows all fields. A card source takes priority over the set source. "
                 "Lead shows the four roles and assignments. Slots travel with the set. "
                 "Names stay local for five nights but are included when you copy a Brief. "
                 "Strategy switches the general, trash and boss notes together. Use New set "
                 "for an empty set, or copy a read-only Default. Editable notes save as you "
                 "type. Export shares the active set and any selected personal main-map route. "
                 "Import offers to add a new set or replace one. Routes remain separate.")

    book.add(raids, "Raids",
             "Forever's raids from the Dungeon Journal (Barrow Deeps, Hyjal Summit, "
             "Onyxia's Lair), shown with the same pages as the Dungeons tab. Readiness "
             "lists each character's level and, for Onyxia, whether the Drakefire Amulet "
             "was seen worn, in the bags or in the bank. A short guide with its source is "
             "shown where one has been reviewed. Raid loot appears only where AtlasLoot "
             "has Forever raid loot.")
    book.add(raids, "Loot",
             "Choose a boss for its drops and upgrade scores. Strategy keeps the same selection.")
