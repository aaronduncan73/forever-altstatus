"""Default strategies: short notes in our own words, drawn from several guides.

Each instance lists the guides it was checked against (label, url). The text is
a summary of the encounter's mechanics, not a copy of any guide.
"""

REVIEWED = "2026-12-14"

EXCAVATION_SOURCES = (
    ("forg.gg", "https://forg.gg/en/forever/dungeons/whelgar-excavation"),
    ("Wowhead", "https://www.wowhead.com/forever/guide/excavation-site-wetlands-dungeon-overview-location-rewards"),
    ("wow.gg", "https://wow.gg/guides/excavation-site-wetlands"),
)

ONYXIA_SOURCES = (
    ("Method", "https://www.method.gg/wow-forever/raids/onyxias-lair/onyxia"),
    ("Wowhead", "https://www.wowhead.com/forever/guide/raids/onyxias-lair-overview"),
    ("Icy Veins", "https://www.icy-veins.com/wow-forever/onyxia-boss-guide"),
    ("Warcraft Tavern", "https://www.warcrafttavern.com/forever/guides/onyxias-lair/"),
    ("MMOEXP", "https://www.mmoexp.com/News/wow-forever-onyxia-raid-guide-mechanics-raid-comp-fire-resistance-loot.html"),
)

STRATEGIES = {
    "Excavation Site: Wetlands": {
        "sources": EXCAVATION_SOURCES,
        "general": (
            "Reach the entrance by the climb near Wetlands 48, 56; the instance door is around 53, 65.\n"
            "Inside, do one loop with no backtracking: Saltspine in the marsh lake, west through the "
            "thicket to Shadetooth, then the old dig site for Highland Horror (optional; Alliance need it "
            "for a quest), and finally the valley path south-east to Relic Guardian. Return to the "
            "entrance from there."),
        "trash": (
            "Lurkers hide in the long grass. Stay on the paths and pull with a ranged attack so hidden "
            "ones don't join.\n"
            "Matriarchs call extra adds when they get low. Kill the rest of the pack first, then burn the "
            "matriarch quickly.\n"
            "Clear the shore before fighting near water, so a boss can be pulled back onto cleared ground."),
        "bosses": {
            "Saltspine": {
                "summary": "A straightforward first boss; keep ranged out of his dust cloud and top up the tank after bites.",
                "abilities": (
                    "Dust Storm: damage around him (about 10 yards). Ranged and healers stay outside it.\n"
                    "Tendon Rip: slows the tank. Don't drag him; tank him where he stands.\n"
                    "Fatal Bite: a heavy bite that heals him. Burst through it."),
                "tank": "Pick him up in the lake and keep him still so the slow doesn't matter.",
                "melee": "Stay behind him; step out if Dust Storm is hurting more than healers can cover.",
                "ranged": "Stand beyond 10 yards.",
                "healer": "Expect damage spikes on the tank after Fatal Bite.",
            },
            "Shadetooth": {
                "summary": "Two hunters join him; control one, dispel the bleed, and save stuns for his enrage at 30%.",
                "abilities": (
                    "Thicket Hunters (2 adds): apply Infected Wound. Crowd-control one, kill the other first.\n"
                    "Terrifying Roar: a 5-second fear. Tremor Totem or Fear Ward help.\n"
                    "Enrage at 30%: stuns, slows and defensive cooldowns go here."),
                "tank": "Pull him back to the cleared crocodile shore; never into the water.",
                "melee": "Mark targets (Skull, then Cross) and follow the marks.",
                "ranged": "Crowd-control one hunter; keep stuns and slows for the enrage.",
                "healer": "Dispel Infected Wound; save mana and cooldowns for the last 30%.",
                "positioning": "The shore, after it is cleared.",
            },
            "Highland Horror": {
                "summary": "An optional elite near the camp hut at the old dig site; interrupt its heal.",
                "abilities": (
                    "Wild Regeneration: a heal. Interrupt every cast.\n"
                    "Entangling Roots: roots melee in range."),
                "melee": "Rotate interrupts; expect roots.",
                "notes": "Alliance need it for a quest. Horde can skip it.",
            },
            "Relic Guardian": {
                "summary": "A long fight; start on full mana, tank against a wall, face him away from the group.",
                "abilities": (
                    "War Stomp: stuns and knocks back nearby players.\n"
                    "Knock Away: throws the tank back.\n"
                    "Arcing Smash: a cone in front of him.\n"
                    "Thunderclap: damage within about 10 yards."),
                "tank": "Keep your back to a wall so Knock Away doesn't move you, and turn him away from the group.",
                "melee": "Stay behind him, out of the cone; step out when Thunderclap stacks up.",
                "ranged": "Stand beyond 10 yards.",
                "healer": "Start full; it is a long fight, so pace your mana.",
                "notes": "Afterwards, click the panel beside him (the Archival Panel) to finish.",
            },
        },
    },
    "Onyxia's Lair": {
        "sources": ONYXIA_SOURCES,
        "general": (
            "Preparation: every raider needs their own Drakefire Amulet in their bags (not the bank). "
            "Bring fire resistance gear and Greater Fire Protection Potions; in Forever the potion lasts "
            "only 2 minutes, so drink it for the air phase and again on landing. World buffs drop off "
            "when you enter.\n"
            "Agree before the pull: main tank, second tank, whelp tanks, two whelp groups (one per side, "
            "each with a healer), and a fear-protection rotation for the main tank in the last phase. A "
            "typical first-week raid is about 3 tanks, 8 to 9 healers and the rest DPS.\n"
            "The cave is in the Wyrmbog, southern Dustwallow Marsh (around 56, 71)."),
        "trash": (
            "Four Onyxian Warders guard the path. Pull them one at a time; the tank holds the Warder "
            "while melee wait for its first Fire Nova, then move in.\n"
            "Whelp eggs line the edges of Onyxia's room. Anyone knocked or walking into them hatches more "
            "whelps, so stay clear of the walls during the fight."),
        "bosses": {
            "Onyxia": {
                "summary": "Three phases (ground, air from 65%, ground from 40%); stand at her sides, spread and dodge Deep Breath in the air, and let the tank re-establish threat when she lands.",
                "abilities": (
                    "Flame Breath: a fire cone in front, on the tank.\n"
                    "Cleave and Wing Buffet: hit and knock back anyone in front.\n"
                    "Tail Sweep: hits and throws anyone behind her, possibly into whelp eggs.\n"
                    "Knock Away: throws the tank and cuts their threat by a quarter.\n"
                    "Fireball (air): hits a target and those near them, and wipes that target's threat.\n"
                    "Deep Breath (air): after the emote, she flies across the room breathing fire. Get well out of her path.\n"
                    "Bellowing Roar (last phase): fears the raid; then fire erupts from the floor cracks."),
                "phases": (
                    "Phase 1, 100 to 65%: ground. Turn her slowly; build threat before DPS opens.\n"
                    "Phase 2, 65 to 40%: she flies. Whelps hatch from both sides, and Forever adds elite guards from the entrance. Ranged keep damaging her.\n"
                    "Phase 3, below 40%: she lands. Everyone stops damage until the tank has her back in place.\n"
                    "Forever adds an enrage timer (reported as about 12 minutes), so damage matters."),
                "positioning": (
                    "She faces the back wall with her tail to the entrance, the tank close to the wall. The raid "
                    "stands at her sides, never in front or behind. In the air phase, spread 8 to 10 yards apart "
                    "along the sides. In the last phase, stand on solid ground between the floor cracks."),
                "tank": (
                    "Main tank: hold her against the back wall; keep fear protection ready for the last phase "
                    "(Fear Ward, Tremor Totem, Berserker Rage).\n"
                    "Second tank: stay second on threat so a Knock Away doesn't turn her onto the raid.\n"
                    "Whelp and guard tanks: one or two per side in the air phase. Don't build top threat on her "
                    "before she lands."),
                "melee": "Attack from her sides only. In the air phase, kill whelps and the elite guards. When she lands, wait for the tank before resuming.",
                "ranged": "Start at her side; in the air phase, spread out and focus her, saving cooldowns for it. Hunters can track her flight and call out Deep Breath direction. Stop when she lands.",
                "healer": "Expect a hard start to the first and last phases while positions settle. In the air phase, spread out and heal Fireball targets; don't pre-heal tanks, or whelps will chase you. Priests and Shamans cover the main tank's fear in the last phase.",
                "notes": (
                    "Guides disagree on two Forever details: whether she can be taunted (Icy Veins says no, "
                    "Warcraft Tavern says yes), and the elite guards (in some guides but not others). Unlike "
                    "Classic, Forever raid bosses have no damage immunities, so fire damage works on her."),
            },
        },
    },
}


def strategy(instance):
    """A fresh Default strategy set for the instance, or None."""
    data = STRATEGIES.get(instance)
    if not data:
        return None
    sources = data["sources"]
    names = [label for label, _ in sources]
    label = ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]
    listing = "Based on: " + "; ".join(f"{name} {url}" for name, url in sources)
    bosses = {}
    for boss, card in data["bosses"].items():
        card = dict(card)
        card["notes"] = (card["notes"] + "\n\n" + listing) if card.get("notes") else listing
        bosses[boss] = card
    return {"source": {"label": label + " guides (summarised)", "url": sources[0][1]},
            "general": data["general"], "trash": data["trash"], "bosses": bosses}
