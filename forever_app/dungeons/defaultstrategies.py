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


BARROW_SOURCES = (
    ("Method", "https://www.method.gg/wow-forever/raids"),
    ("ConquestCapped", "https://conquestcapped.com/guides/wow-forever/khalith-the-dreadspinner/"),
    ("Kami Labs", "https://kami-labs.fr/en/wow-forever/profondeurs-des-saisons-wow-forever-guide-5-boss/"),
    ("Warcraft Tavern", "https://www.warcrafttavern.com/forever/guides/barrow-deeps/"),
    ("Icy Veins", "https://www.icy-veins.com/wow-forever/dellynar-songwood-boss-guide"),
)

HYJAL_SOURCES = (
    ("Method", "https://www.method.gg/wow-forever/raids"),
    ("ConquestCapped", "https://conquestcapped.com/guides/wow-forever/the-wild-king/"),
    ("Warcraft Tavern", "https://www.warcrafttavern.com/forever/guides/hyjal-summit/"),
    ("Dving", "https://dving.net/guides/wow-forever-hyjal-summit-raid-guide"),
)

STRATEGIES.update({
    "Barrow Deeps": {
        "sources": BARROW_SOURCES,
        "general": (
            "A 10-player raid: about 2 tanks, 2 to 3 healers and 5 to 6 DPS. Entrances are in Mount Hyjal "
            "(around 70, 62), Winterspring at the Ruins of Kel'Theril (around 51, 47) and a portal behind the "
            "last boss of Blackmaw Hold.\n"
            "Entering from Winterspring puts the easiest boss first; the Hyjal side leads to a harder fight "
            "first.\n"
            "The first five bosses are open. Del'lynar Songwood, Ravus and Darlissa, and Sonya Darkhallow sit "
            "behind a door that needs the Brooch of the Wardens, built from shards those five bosses drop plus "
            "pieces that need Honored with The Watchers. Nobody has beaten those three yet, so their cards list "
            "abilities only."),
        "trash": (
            "The packs outside the raid hit harder than those inside. Pull carefully on the way in.\n"
            "A December hotfix cut enemy melee damage here by a quarter."),
        "bosses": {
            "Chillhowl": {
                "summary": "Stay spread 5 yards apart, swap tanks on Bitter Cold stacks, and be 20 yards out when the Blizzard ends.",
                "abilities": (
                    "Rime Slam: a heavy tank hit that stacks Bitter Cold (more damage from later slams).\n"
                    "Snowlder Toss: a snowball that knocks back and hurts everyone within 5 yards of the target.\n"
                    "Stalagmite Upheaval: two stalagmites travel under the ground to players and erupt (5 yards).\n"
                    "Blizzard and Frigid Squall: damage over a wide area, then a 10-second pull inward.\n"
                    "Furious Smash: when the Squall ends, hits everyone within 20 yards and leaves a frost puddle."),
                "tank": "Swap when your Bitter Cold stacks get high and use defensives on later slams. After each Furious Smash, move him so the puddles stay near the room's edge.",
                "melee": "Spread 5 yards apart. Run 20 yards out before the Squall ends.",
                "ranged": "Spread 5 yards apart and be 20 yards from him as the Squall ends.",
                "healer": "Spot-heal each Rime Slam; top up anyone a stalagmite is heading for; heal the raid through the Blizzard.",
                "positioning": "Spread out; keep the boss near the walls so puddles don't fill the middle.",
            },
            "Elder Tangleclaw": {
                "summary": "Kill his totems in priority order and save cooldowns for 30%, when all four totems appear.",
                "abilities": (
                    "Chain Lightning: bounces up to 5 times. Stand 5 yards apart.\n"
                    "Earth Totem: brings small adds; they die with the totem.\n"
                    "Fire Totem: pulses Flame Nova, which stacks more damage each time.\n"
                    "Water Totem: traps a player in a bubble that hurts until broken.\n"
                    "Wind Totem: his attacks speed up while it stands.\n"
                    "At 30%: all four totems at once (an existing one heals to full)."),
                "tank": "Pick up the Earth adds. Use defensives when the Wind Totem has him attacking fast.",
                "melee": "Break bubbles on melee and healers, then the Fire Totem, then the Wind Totem, then the rest. Totems take only single-target damage.",
                "ranged": "Hit each totem as it appears, in the same order. Stand 5 yards apart for Chain Lightning.",
                "healer": "Keep the raid topped up against Flame Nova and the tank up against the Wind Totem. Save cooldowns for 30%.",
                "notes": "One tank can be enough, which frees a DPS for totems.",
            },
            "Khalith the Dreadspinner": {
                "summary": "Two spiders: tank Arrax in place, kite a slowed Khalith around him, cleave both down together.",
                "abilities": (
                    "Fixate: Khalith chases one player. Keep it slowed.\n"
                    "Coiled Gallows: leaves web traps. Walk around them and free webbed players at once.\n"
                    "Dreadful Pierce (Arrax): a big tank hit about every 15 seconds.\n"
                    "Ruinous Blight (Arrax): raid damage, then a poison. Cleanse it.\n"
                    "Berserk: if the fight runs long, Arrax hits much harder."),
                "tank": "Hold Arrax still. Use a defensive or shield for each Dreadful Pierce, especially when Blight lands too. Don't chase Khalith.",
                "melee": "Keep Khalith slowed (Hamstring, Crippling Poison, Frost Shock, Earthbind). Break webs, then return to Arrax and let cleave hit both.",
                "ranged": "Keep the slow on Khalith, free webbed players, and focus Arrax.",
                "healer": "Keep the tank high for Pierce. Split the poison cleansing so one healer stays on the tank. Nature resistance helps.",
                "positioning": "Arrax in one spot; the fixated player walks circles around him so cleave catches both.",
            },
            "Well of Sorrow": {
                "summary": "A damage race with a 4-minute enrage; keep someone in melee range and clear stacks in the green puddles.",
                "abilities": (
                    "Power Overwhelming: three players get free spells and haste, but growing damage that splashes 8 yards. Clear it in a green puddle when it gets high.\n"
                    "Summon Tears: three elite adds. Dead Tears leave the green puddles.\n"
                    "Merciless Flood: raid-wide frost damage.\n"
                    "Hydraulic Press: an instant heavy hit on the tank.\n"
                    "Violent Swell: rapid raid damage if nobody is in melee range."),
                "phases": "No phases. At 4 minutes he enrages, which is almost always a wipe.",
                "tank": "Pick up the Tears fast and always stay in melee range. Use a potion if a Press leaves you low.",
                "melee": "Cleave the Tears near the boss, spreading the kills so puddles don't overlap. Stay 8 yards from others when you carry Power Overwhelming.",
                "ranged": "Push damage hard, especially while empowered; hold the buff as long as you safely can.",
                "healer": "Top the raid before each Flood and spot-heal the tank after Press. Frost resistance helps.",
            },
            "Amethrax": {
                "summary": "Two tanks swap on every Crystal Breaker against a wall; the raid stays behind him and moves clockwise away from each amethyst.",
                "abilities": (
                    "Crystal Breaker (3 per cycle): a frontal cone, knockback and threat reset, with a stacking wound.\n"
                    "Geode Pulse (2 in a row): arcane raid damage, then a short damage over time.\n"
                    "Amethyst Attunement and Expulsion: each leaves an Unstable Amethyst that hurts anyone nearby."),
                "phases": "One repeating cycle. The room slowly fills with amethysts, so the fight is a soft damage check.",
                "tank": "Back to the wall. Swap after every Crystal Breaker (taunt straight after the cast); the first tank takes the 1st and 3rd. Defensives on the 3rd.",
                "melee": "Stay behind him and move with the raid.",
                "ranged": "Stay behind him and move clockwise with the raid after each amethyst.",
                "healer": "Top the raid before each pair of pulses and spot-heal the tank on each Breaker.",
                "positioning": "Tank at the room's edge; everyone else behind him, moving clockwise away from each new amethyst.",
            },
            # The three Brooch-gated bosses: abilities only (no published tactics yet).
            "Del'lynar Songwood": {
                "summary": "Unbeaten so far: abilities only. Spread out, never get hit twice by the orb, and stay out of arcane pools.",
                "abilities": (
                    "Runic Tempest: marks a player; arcane damage to everyone within 5 yards of them for 12 seconds.\n"
                    "Arcane Orb: a homing orb with 4 charges. Each player it touches gets Arcane Vulnerability (500% more "
                    "orb damage for 30 seconds) and removes a charge; it explodes on its target for each charge left.\n"
                    "Inexorable Advance: damage-immune images flank him, then he teleports across the room; blasts hit "
                    "within 10 yards of him and each image and leave Overflowing Mana pools for 6 seconds.\n"
                    "Time Stop: stuns everyone for 12 seconds.\n"
                    "Open Portal: no details yet."),
                "positioning": (
                    "Our reading, untested: spread more than 5 yards apart; plan who soaks the orb so no one is hit "
                    "twice within 30 seconds; keep 10 yards from him and his images during Inexorable Advance."),
                "healer": "Our reading, untested: top everyone before Time Stop, since nobody can act for 12 seconds.",
            },
            "Ravus and Darlissa": {
                "summary": "Unbeaten so far: abilities only. Two linked bosses who share health; keep either from reaching 7 followers.",
                "abilities": (
                    "Primal Attraction: players are pulled towards their soulmate until it's cancelled; meeting them "
                    "makes both Love Crazed.\n"
                    "Ravus Reverer / Darlissa Devotee: players become followers of one boss, who grows stronger with each.\n"
                    "Subjects: at 7 followers that boss enrages.\n"
                    "Eternal Bondage: the two share health."),
                "positioning": "Our reading, untested: keep paired players apart and stop the pull before they meet.",
            },
            "Sonya Darkhallow": {
                "summary": "Unbeaten so far: abilities only. Heavy area damage around her and lasting shadow pools.",
                "abilities": (
                    "Fan of Knives: 4 seconds of physical damage to everyone around her.\n"
                    "Enveloping Shadows: shadow damage every second to everyone; she ambushes a player's spot with knives.\n"
                    "Shadow Barrage: shadow damage around her that leaves a pool until it's cancelled.\n"
                    "Shadow Wave: a shadow channel; no details yet."),
                "positioning": "Our reading, untested: move off an ambushed spot and keep fighting away from old pools.",
                "healer": "Our reading, untested: expect steady raid damage during Enveloping Shadows.",
            },
        },
    },
    "Hyjal Summit": {
        "sources": HYJAL_SOURCES,
        "general": (
            "A 20-player raid. Bandalar guards the way up; after him the raid splits into three wings, and all "
            "three must be cleared before the final run to Nythus the Dreambound and The Wild King.\n"
            "Before you go: get the Shroud of the Winter Wilds potion from Evie Whirlbrew's quest in Everlook "
            "for Darkwhisper Gorge, learn both Mount Hyjal flight points, and bring mana and healing potions, "
            "nature and shadow protection, and food. Agree dispel and decurse assignments before Kathris and "
            "Elder Minderel."),
        "trash": (
            "The Darkwhisper Gorge elites on the approach overwhelm lone travellers. Use the Shroud potion, and "
            "have Hunters and Warlocks dismiss pets first.\n"
            "A December hotfix cut enemy melee damage here by a quarter."),
        "bosses": {
            "Bandalar": {
                "summary": "Face him away, tank his treants near him for cleave, dispel roots before Heaven's Wrath lands.",
                "abilities": (
                    "Force of Nature: seven treants at about 20 seconds, then every minute.\n"
                    "Wild Slash: a frontal tank hit about every 20 seconds.\n"
                    "Entangling Roots: roots a player shortly before Heaven's Wrath. Dispel at once.\n"
                    "Heaven's Wrath: three players take heavy damage that splashes 10 yards. Spread within 5 seconds.\n"
                    "Thorns Aura: melee take damage for hitting him."),
                "tank": "Main tank faces him away and uses a cooldown for Wild Slash. Two add tanks gather the treants next to him.",
                "melee": "Stay behind him. If you get Heaven's Wrath, move away within 5 seconds. Watch your health against Thorns.",
                "ranged": "Spread 10 yards apart. Switch to treants once the tanks have them.",
                "healer": "Two to three on the main tank, two on the add tanks. Dispel roots fast. Treants may come for you at first, so be ready with Blessing of Protection.",
            },
            "Time-Lost Battalion": {
                "summary": "Three bosses in turn (Vaelorian, Basaltus, Astraea); the next wakes at 50% of the current one, twice round.",
                "abilities": (
                    "Vaelorian, Chaos Brand: the tank leaves fire under them for 8 seconds. Keep moving.\n"
                    "Vaelorian, Fel Kindling: four players burn. Dispel quickly.\n"
                    "Vaelorian, Metamorphosis: random hits that splash 10 yards for 10 seconds; taunt him back after.\n"
                    "Basaltus, Boulder Toss: often lethal in the line he faces.\n"
                    "Basaltus, Curse of the Mountain: roots and hurts a player before a Boulder Toss. Decurse at once.\n"
                    "Astraea, Phasic Rend: tank damage that bursts on the raid when it ends.\n"
                    "Astraea, Prismatic Aegis: a big shield that pulses raid damage. Break it fast; avoid the orbs.\n"
                    "Astraea, Arcane Bloom: explodes and knocks back when dispelled. Move away first."),
                "phases": "The next boss activates at 50% of the current one, and the current one goes idle at 40%. In the second round the next wakes at 10%. All three must reach 0.",
                "tank": "The spare tank grabs adds and the next boss. Put your strongest tank on Basaltus both times.",
                "melee": "Cleave adds at the boss once tanks have them. Don't switch to a new boss until the old one is idle.",
                "ranged": "Kill adds quickly. Spread 10 yards during Metamorphosis. Get out of Boulder Toss lines.",
                "healer": "Dispel Fel Kindling, decurse Curse of the Mountain, move Bloom targets out before dispelling, and heal through Aegis pulses.",
            },
            "Old Gloomlurker": {
                "summary": "In thick mist, hunt down and kill each Mist-Forgotten Horror fast, away from the boss.",
                "abilities": (
                    "Unnerving Mist: you can't see beyond about 23 yards for the whole fight.\n"
                    "Beseech the Mists: a Horror appears within 50 yards at about 30 seconds, then about every 45. It heals near the boss and damages the raid while alive.\n"
                    "Gruesome Wail: physical damage to everyone within 30 yards every 15 to 20 seconds.\n"
                    "Mournful Blow: knocks the tank back and wipes their threat."),
                "tank": "Tank him in the middle and drag him away from each Horror. The off tank taunts after every Mournful Blow.",
                "melee": "Help find and kill each Horror.",
                "ranged": "Find the Horror and focus it completely.",
                "healer": "Two go with the Horror hunters, two stay on the tanks. Heal through each Wail.",
                "positioning": "Place raid markers round the edge before the pull to find your way in the mist.",
            },
            "Kathris the Haunted": {
                "summary": "Interrupt Shriek, decurse seven players in time, and kill every ghost before it reaches her at 30, 20 and 10%.",
                "abilities": (
                    "Haunt: pulsing shadow damage on the raid.\n"
                    "Shriek: must be interrupted, or the raid takes heavy damage and a 6-second silence.\n"
                    "Tortured Mind: seven players cursed. Decurse within 12 seconds or they are mind-controlled.\n"
                    "Shrouding Bolt: a heavy tank hit that makes the next one stronger. Swap after each.\n"
                    "Soul Tether (30, 20, 10%): Soul Rip on 5, 8, then 10 players; each leaves a ghost that walks to her.\n"
                    "Aura of Fear: anyone standing on her during Soul Tether is feared."),
                "phases": "Intermissions at 30%, 20% and 10%. Each ghost spawned makes her shadow damage stronger, and each ghost that reaches her hurts the raid more.",
                "tank": "Swap after every Shrouding Bolt. The off tank helps kill ghosts.",
                "melee": "Interrupt Shriek. In intermissions, run far out with Soul Rip, stun ghosts and kill them.",
                "ranged": "With Soul Rip, run far from her and loosely stack with other targets so the ghosts can be cleaved. Ghosts can be stunned but not slowed.",
                "healer": "Decurse all seven Tortured Mind targets inside 12 seconds. Heal through Haunt and Soul Rip.",
                "notes": "At 10% (10 ghosts) some raids prefer to burn her with the ghosts placed far away.",
            },
            "Elder Minderel": {
                "summary": "Heal Ala'ro to full first, then dodge Cyclone, cleanse Bloom and burst him while Crystallized.",
                "abilities": (
                    "Phase 1, Thorns Aura: he takes almost no damage and reflects it until Ala'ro is healed.\n"
                    "Cyclone: goes out in the direction he faces and back; stuns and cuts healing taken.\n"
                    "Moonfire: arcane damage spread across the raid.\n"
                    "Faerie Fire: cuts the tank's armour and resistances. Swap tanks.\n"
                    "Enfeeble: a curse that hits after 10 seconds. Remove it.\n"
                    "Bloom: a heavy nature poison. Cure it immediately.\n"
                    "Wither: a disease that slows. Cure it.\n"
                    "Crystallize: he is stunned for 10 seconds and takes more fire damage."),
                "phases": "Phase 1: heal Ala'ro while adds keep arriving. Phase 2 starts when Ala'ro is full and Minderel's Thorns Aura drops.",
                "tank": "One tank on each Huntress, kept apart; a third gathers the Sentinels and Talon druids. Swap on Faerie Fire and turn him so Cyclone misses the raid.",
                "melee": "Kill Druids of the Claw first. Step away from a Huntress while she channels Lunar Rage. Save cooldowns for Crystallize.",
                "ranged": "Handle adds on the ice platforms. Fire casters hold cooldowns for Crystallize.",
                "healer": "Heal Ala'ro first. Then remove Enfeeble, cure Bloom and Wither, and top up before each Cyclone.",
                "positioning": "Fight on the snow in the middle; keep adds out of the water or they reset.",
            },
            "Council of Thorns": {
                "summary": "Four druids share one health pool: one tank each, kept 20 yards apart, interrupt Tranquility and switch off Barkskin.",
                "abilities": (
                    "Hurricane (Sendariel): nature damage and a slow within 40 yards. Leave it at once.\n"
                    "Enfeeble: a curse; remove it within 10 seconds.\n"
                    "Bloom: a nature poison; cure it quickly.\n"
                    "Barkskin: that druid takes 75% less damage. Hit another.\n"
                    "Berserk (melee druid): attacks much faster and harder until removed.\n"
                    "Tranquility (healer druid): heals the council. Interrupt every cast.\n"
                    "Shared buffs: druids within 20 yards of each other strengthen each other.\n"
                    "Treants: keep coming throughout."),
                "phases": "No phases. All four die together when the shared bar empties.",
                "tank": "Four tanks, one per druid, kept over 20 yards apart. Cooldowns on the melee druid's Berserk. Spare tanks collect treants.",
                "melee": "Interrupt Tranquility and leave Hurricane right away. Stay out of 20 yards of Starsong.",
                "ranged": "Hit the skull-marked druid; spread damage over time on the others; switch off Barkskin. Hunters can Tranquilizing Shot the Berserk.",
                "healer": "Split by tank, one or two on the raid; send the strongest single-target healer with Sendariel. Cure Bloom and remove Enfeeble in time.",
                "positioning": "Sendariel and his tank far from the raid; the other three up the ramp, more than 20 yards apart.",
            },
            "The Wild King": {
                "summary": "The last boss: break tombs, kill Wild Spirits before they arrive, swap tanks on each bleed, and stay out of green pools.",
                "abilities": (
                    "Dire Laceration: a bleed that halves the tank's healing. Swap each time.\n"
                    "Dreamfall: damage over time on the raid. Top up first.\n"
                    "Silken Tomb (spider): webs about five players. Stack and break them together.\n"
                    "Charge (thunder lizard): charges a player and slams. Don't clump at the boss.\n"
                    "Fear (raven): fears four or five players. Tremor Totem helps.\n"
                    "Convoke the Spirits: spirits fixate players and explode on arrival (20 yards).\n"
                    "Assimilation: green pools that hurt players and heal him.\n"
                    "Chain Lightning (Wild Form): from the tank to nearby players."),
                "phases": "Phase 1: animal forms. Phase 2: Wild Spirits join. Phase 3 at about 45%: Wild Form with pools, Chain Lightning and a poison to dispel.",
                "tank": "Swap on every Dire Laceration. In Wild Form, hold him far from the raid and out of pools; a Grounding Totem helps.",
                "melee": "Break tombs first; kill spirits; avoid pools. Save cooldowns for Wild Form.",
                "ranged": "Kill spirits before they reach their target; break tombs; don't stand close together during charges.",
                "healer": "Top up before Dreamfall, heavy heals on the bleeding tank, dispel the poison fast in the last phase.",
                "notes": "Shamans: Tremor, Grounding and Nature Resistance totems all help here.",
            },
            "Ancient of Decay": {
                "summary": "Face the breath away and swap at 2 stacks; dispel Mycosis only in the agreed spot, and stay off mushroom patches.",
                "abilities": (
                    "Rotting Breath: a frontal cone that cuts healing taken; it stacks.\n"
                    "Putrid Strike: a tank hit, dangerous with high Breath stacks.\n"
                    "Mycosis: two players take nature damage until dispelled; dispelling leaves a mushroom patch.\n"
                    "Spore-Scarred: standing on a patch stacks nature damage taken and re-applies Mycosis.\n"
                    "Putrefaction: every 30 to 40 seconds, exploding mushrooms grow under players."),
                "tank": "Two or three tanks; swap every 1 or 2 Breath stacks. Move him away from the dispel side as patches build up.",
                "melee": "Stack behind him. Move as little as possible during Putrefaction.",
                "ranged": "Stack as agreed. With Mycosis, go to the dispel side first.",
                "healer": "Dispel Mycosis only in the agreed spot. Expect lower healing on high-stack tanks.",
            },
            "Sylvestris Dusksong": {
                "summary": "She and her Stormwraith share health; spread for Ricochet, dodge arrows, switch to the bird during Elune's Grace.",
                "abilities": (
                    "Charged Shot: a big hit on her target. Shield or cooldown.\n"
                    "Ricochet: an arrow that bounces to up to 20 players. Ranged spread out.\n"
                    "Rain of Arrows: damage where arrows fall. Move out.\n"
                    "Elune's Grace: she takes almost no damage. Hit the Stormwraith.\n"
                    "Stormwraith charges: debuffs on random players. Dispel what you can."),
                "phases": "To about 75%: her alone. About 75%: the Stormwraith lands. About 50%: she mounts it; one target to burn.",
                "tank": "Main tank holds her through Charged Shot. Off tank takes the bird when it lands and keeps it beside her.",
                "melee": "Stack on the target and cleave once she mounts. Switch to the bird during Elune's Grace.",
                "ranged": "Spread for Ricochet, leave Rain of Arrows, damage the bird during Elune's Grace.",
                "healer": "Pre-heal the tank before Charged Shot; group heals for Ricochet and the lightning; dispel charge debuffs.",
            },
            "Gharalis the Abyssal": {
                "summary": "Collect four Pearls of Elune underwater to start; swap tanks on Vicious Bite and clear Miasma in the water.",
                "abilities": (
                    "Vicious Bite: a huge tank hit and bleed about every 20 seconds. Swap each time.\n"
                    "Boiling Scream: raid damage and a 30-second damage over time; heal through it.\n"
                    "Rotting Spit: three players leave acid pools. Spread and move out.\n"
                    "Reeking Miasma: three players get a damage over time and a slow; step into the water to clear it."),
                "phases": "One guide describes a second enemy rising for 30 seconds when he dies; if it isn't pushed to 40% in time he returns at full health and stronger. Check this on the night.",
                "tank": "Swap on every Vicious Bite. Keep him near the water so Miasma is easy to clear.",
                "melee": "Stay near the water and don't stack Rotting Spit pools.",
                "ranged": "Stay near the water and spread for Rotting Spit.",
                "healer": "Heal through Boiling Scream; prioritise players with Miasma.",
                "notes": "Water Breathing, Unending Breath or Aquatic Form help with the pearls. Avoid the packs guarding them.",
            },
            "Anara Chillwind": {
                "summary": "Take marks behind the raid before dispelling, move as a clockwise stack for Starfall, and kill her before Singularity.",
                "abilities": (
                    "Lunar Mark: six players take arcane damage until dispelled; dispel them behind the raid, which leaves a slowing star.\n"
                    "Starfall: stars land where players stood. Move a little clockwise together.\n"
                    "Lunar and Umbral Fire: tank debuffs that hurt nearby players when dispelled. Swap, run across the ring, then dispel.\n"
                    "Lunar Cascade (about 50%): three knockback waves; heal through or stand under the bridge.\n"
                    "Umbral Mark: like Lunar Mark, but dispelling leaves a mass that pulls players and stars in.\n"
                    "Singularity (about 2:30 into phase 2): a 15-second pull that kills anyone dragged in."),
                "phases": "Phase 1: arcane, to about 50%. Phase 2: shadow, until she dies. Many raids kill her before Singularity.",
                "tank": "Hold her outside the inner ring, right of the bridge. Swap on Lunar or Umbral Fire and run across the ring before it's dispelled.",
                "melee": "Stay loosely stacked behind her; move with the raid for Starfall.",
                "ranged": "Stack loosely behind her; with a mark, step to the back edge before the dispel. Spread far out before Singularity.",
                "healer": "Dispel marks once the target is clear of the raid, not later. Heal through the Cascade.",
            },
            "Tracker Stillwind": {
                "summary": "Tank him in the middle of the plateau; walk away from new traps, stand close to narrow Multi-Shot, and stop for Howling Wind.",
                "abilities": (
                    "Multi-Shot: a 4-second cone at a player. Step out; standing close keeps it narrow.\n"
                    "Freezing Arrow: traps arm after 3 seconds and last all fight. Walk away from yours and never step on one.\n"
                    "Howling Wind: pushes the raid; being blown off the plateau kills. He's immune while it blows.\n"
                    "Serrated Barb: a heavy bleed on a random player.\n"
                    "Pierce Armor: cuts the tank's armour. Swap.\n"
                    "Biting Chill: light frost damage and a slow."),
                "phases": "No phases. The last 20% is a damage check once traps cover most of the plateau; save cooldowns and potions.",
                "tank": "Hold him mid-plateau, far from edges and the entrance. Swap on every Pierce Armor and don't drag him onto traps.",
                "melee": "Stay at his side and step out of Multi-Shot with the group.",
                "ranged": "Stand closer than usual. Stop attacking and walk into the wind during Howling Wind.",
                "healer": "Keep the Barb target up and top up frozen players before the next Multi-Shot.",
            },
            "Nythus the Dreambound": {
                "summary": "Spread in small groups for Emerald Lightning, kill brambles fast, and burn him in the stun after Unstable Dream.",
                "abilities": (
                    "Breath of Decay: a stacking frontal breath on the tank. Face it away; swap at two stacks.\n"
                    "Emerald Lightning: a chain that grows with each jump. Spread in small groups with wide gaps.\n"
                    "Crushing Brambles: brambles trap players and kill them if the cast finishes. Kill or stun them.\n"
                    "Unstable Dream: heavy raid damage, but healers get haste and mana.\n"
                    "After the Dream: he is stunned for about 10 seconds and takes double damage."),
                "phases": "Phase 1: lightning and brambles while his energy fills. Phase 2 at full energy: the Dream, then the stun. Usually once per kill.",
                "tank": "Hold him at the side of the room, facing away. Swap every two Breath stacks.",
                "melee": "Kill or stun brambles first. Save cooldowns for the stun window. Don't stand between two groups.",
                "ranged": "Kill brambles first, then the boss. Use cooldowns and potions in the stun window.",
                "healer": "Keep everyone topped before each Emerald Lightning. Spend freely during the Dream.",
            },
        },
    },
})


def _m(slug):
    return (("Method", "https://www.method.gg/wow-forever/dungeons/" + slug),)


def _c(summary, abilities="", **roles):
    card = {"summary": summary}
    if abilities:
        card["abilities"] = abilities
    card.update({k: v for k, v in roles.items() if v})
    return card


STRATEGIES.update({
    "Ragefire Chasm": {
        "sources": _m("ragefire-chasm"),
        "general": ("Horde only: the Cleft of Shadow in Orgrimmar. One short map with four bosses in order: "
                    "Oggleflint, Taragaman the Hungerer, Jergosh the Invoker, Bazzalan."),
        "trash": ("Trogg shamans: pull them round a corner, interrupt or stun Healing Wave.\n"
                  "Molten Elementals reflect fire damage.\n"
                  "Searing Blade Enforcers stun with Shield Slam and several chain-stun: don't pull too many.\n"
                  "Searing Blade Warlocks spam Shadow Bolt and bring a Voidwalker; pull them out of line of sight."),
        "bosses": {
            "Oggleflint": _c("A simple cleaving trogg; pull a few troggs first and face him away.",
                             "Cleave: hits the tank and anyone beside them.",
                             tank="Face him away from the group."),
            "Taragaman the Hungerer": _c("Tank him in the middle of the platform, away from the lava; melee watch Fire Nova.",
                                         "Fire Nova: instant fire damage around him.\nUppercut: knocks the tank up and back.",
                                         tank="Clear the patrols first and keep him mid-platform so Uppercut can't throw you into lava.",
                                         melee="Back off when health is low; Fire Nova hits everyone in melee."),
            "Jergosh the Invoker": _c("Kill him before his two adds; he is the strongest of the three.",
                                      "Curse of Weakness and Immolate on his target.",
                                      healer="Decurse if you can; heal through Immolate."),
            "Bazzalan": _c("Burn him down quickly, then his two adds.",
                           "Poison on his target and Sinister Strike.",
                           healer="Cure the poison on the tank."),
        },
    },
    "Hall of Thanes": {
        "sources": _m("hall-of-thanes"),
        "general": ("Old Ironforge, beneath the High Seat in Dun Morogh; Horde must cross Alliance land to reach it. "
                    "Linear, four bosses in order: Faldrim Anvilmar, Magmatus, Plunder, Durgen Dirgehammer."),
        "trash": ("Dark Iron Engineers throw bombs where the tank stood when the cast began: step out.\n"
                  "Dark Iron Looters hit hard with poisoned daggers.\n"
                  "Dark Iron Summoners cast strong fireballs and call a fire elemental: interrupt, stun or crowd-control, and pull them round corners.\n"
                  "Lesser Stone Golems hit hard and fast. The last pack before Durgen has a golem, a Looter and a Summoner: Polymorph the Summoner."),
        "bosses": {
            "Faldrim Anvilmar": _c("He patrols his tomb with undead; clear a safe spot and pull him alone.",
                                   "Mind Blast and Anvilmar's Curse."),
            "Magmatus": _c("Kill the patrolling Summoner first; the tank kites Magmatus away while the group kills any Summoner left.",
                           "Fire Nova: instant fire damage to everyone close.\nCombust: fire on a random player.",
                           tank="Drag him away from the group so Fire Nova only hits you.",
                           melee="Stay off him while he's being kited; kill the Summoner."),
            "Plunder": _c("Pull it into a corner away from other packs so Knock Away can't throw anyone into trash.",
                          "Knock Away: throws its target back.",
                          tank="Back into a corner, clear of other packs."),
            "Durgen Dirgehammer": _c("Clear the Looters first, then kill Durgen quickly before his two golems.",
                                     "Fear: 8 seconds.\nRend: a bleed on the tank.",
                                     tank="Expect heavy damage from the boss and golems together.",
                                     healer="Keep the tank up through Rend and the golems; Fear Ward or Tremor Totem help."),
        },
    },
    "Wailing Caverns": {
        "sources": _m("wailing-caverns"),
        "general": ("The cave at the Forgotten Pools in The Barrens. Not linear: clear the four Fang lords "
                    "(Anacondra, Cobrahn, Pythas, Serpentis) and the others, then escort the Disciple of Naralex "
                    "to summon Mutanus the Devourer. Clearing first makes the escort easier."),
        "trash": ("Druids of the Fang cast Lightning Bolt, Healing Touch and Druid's Slumber, and turn into serpents when low.\n"
                  "Deviate Vipers apply a poison that can be dispelled.\n"
                  "Deviate Shamblers cast Wild Regeneration: interrupt.\n"
                  "Deviate Dreadfangs fear with Terrify."),
        "bosses": {
            "Lady Anacondra": _c("Pull her away from her patrol; interrupt heals and sleep, and stop melee when Thorns is up.",
                                 "Lightning Bolt on the tank, Healing Touch, Sleep, Thorns Aura."),
            "Kresh": _c("Tank and spank; his armour is high, so physical damage is lower.",
                        "Bite: a hard hit on the tank."),
            "Lord Cobrahn": _c("Interrupt Druid's Slumber before Healing Touch; he turns into a serpent when low.",
                               "Druid's Slumber (can target the healer), Healing Touch, Lightning Bolt; python adds.",
                               healer="Expect to be slept; others interrupt it."),
            "Lord Pythas": _c("Kill or stun his Druid and Shambler adds first.",
                              "Thunderclap: slows movement and attack speed nearby."),
            "Skum": _c("Spread out against his chained bolt.", "Chained Bolt: jumps between players."),
            "Lord Serpentis": _c("Kill his two Druid adds, then him.",
                                 "Lightning Bolt, Healing Touch and Druid's Slumber."),
            "Verdan the Everliving": _c("Hits very hard; healers keep the tank topped up.",
                                        "Grasping Vines: damage to everyone and a root.",
                                        healer="Focus the tank."),
            "Mutanus the Devourer": _c("After the Naralex escort and two add waves; spread for his stun and be ready for fear and sleep.",
                                       "Thundercrack: stuns nearby.\nTerrify: fear.\nNaralex's Nightmare: sleeps or controls a player."),
            "Deviate Faerie Dragon": _c("A rare; kill the Druids with it first and watch for Druid's Slumber."),
        },
    },
    "Ruins of Lordaeron": {
        "sources": _m("ruins-of-lordaeron"),
        "general": ("Above the Undercity in Tirisfal Glades; Alliance travel from Southshore. Order: Witherfang, "
                    "The Baron, Viktor the Vile and The Abandoned (optional wave events), Bjork, Rath'mael."),
        "trash": ("Spider packs in Kings Alley patrol fast: pull back to avoid extra packs.\n"
                  "Flesh Golems hit hard and knock back: don't get thrown into other packs.\n"
                  "Living Monstrosities hit hard: kill quickly and alone.\n"
                  "Ghoul packs sit close together: kill Ragged Ghouls first."),
        "bosses": {
            "Witherfang": _c("Clear his patrol path, pull him alone, and kill him before his two adds.",
                             "Leech Poison on the tank."),
            "The Baron": _c("Keep the tank near full health; Knockout takes about half and stuns.",
                            "Knockout: a huge hit and stun on the tank.",
                            healer="Keep the tank topped up at all times.", melee="Stun him when you can."),
            "Viktor the Vile": _c("Optional: click the chimney south-west of Lordamere Overlook; five add waves, then Viktor.",
                                  "Leech Poison; little time between waves.",
                                  healer="Pace your mana across six waves."),
            "The Abandoned": _c("Optional: starts when the Market Square statue quakes; three waves, then him. Stun Life Drain.",
                                "Frost Nova, a chill on melee attackers, Life Drain on the tank.",
                                melee="Stun at the start of Life Drain."),
            "Bjork": _c("Easy, but don't pull him with the nearby ghouls.",
                        "Anti-Magic Shield: 3 seconds of magic immunity."),
            "Rath'mael": _c("The last boss; move out of Flamestrike and stun his casts.",
                            "Flamestrike: fire on the ground."),
        },
    },
    "The Deadmines": {
        "sources": _m("the-deadmines"),
        "general": ("A hidden cave in Moonbrook, Westfall. Order: Rhahk'Zor, Miner Johnson (rare), Sneed's "
                    "Shredder and Sneed, Gilnid, Mr. Smite, Captain Greenskin, Edwin VanCleef; Cookie patrols the "
                    "ship and is often left until after VanCleef."),
        "trash": ("Packs are tight and numerous.\n"
                  "Defias Evokers cast Flamestrike on the tank: interrupt or move.\n"
                  "Goblin Woodcarvers stun with Axe Toss and cleave.\n"
                  "Goblin Engineers summon golems; Squallshapers chill and Fire Blast the tank."),
        "bosses": {
            "Rhahk'Zor": _c("Pull him alone or crowd-control his two Watchmen.", "Slam: a 3-second stun."),
            "Miner Johnson": _c("A rare; kill him before the miners around him.", "Pierce Armor on the tank."),
            "Sneed's Shredder": _c("Clear the room first; kill the Shredder to bring Sneed out.",
                                   "Terrify (fear) and Distracting Pain."),
            "Sneed": _c("Comes out of the Shredder; expect a disarm on the top-threat player.", "Disarm."),
            "Gilnid": _c("Kill him first, then the goblin workers; Blessing of Freedom clears his slow.",
                         "Molten Metal: fire damage and a 50% slow."),
            "Mr. Smite": _c("Kill his two Blackguards first; a stun while they live can be lethal.",
                            "Smite Stomp: stuns as he swaps weapons (twice).\nThrash."),
            "Captain Greenskin": _c("Kill the low-health Companion, then Greenskin, then the other adds.",
                                    "Cleave and Poisoned Harpoon on the tank."),
            "Edwin VanCleef": _c("Kill his first two Blackguards fast; stun him as he drops below 50% to stop two more.",
                                 "Thrash; more adds at 50%.",
                                 notes="Loot An Unsent Letter to start the Stockade quests."),
            "Cookie": _c("Don't pull him unprepared or with trash.",
                         "Acid Splash: nature damage over time on the tank.\nCookie's Cooking: heals himself."),
        },
    },
    "Shadowfang Keep": {
        "sources": _m("shadowfang-keep"),
        "general": ("In Silverpine Forest. Order: Rethilgore, Razorclaw the Butcher, Baron Silverlaine, Commander "
                    "Springvale, Odo the Blindwatcher, Deathsworn Captain (rare), Fenrus the Devourer, Wolf Master "
                    "Nandos, Archmage Arugal."),
        "trash": ("Fel Steeds stun nearby players.\n"
                  "Wailing Guardsmen silence everyone in melee range: kill early.\n"
                  "Lupine Horrors summon delusions: kill fast.\n"
                  "Shadowfang Moonwalkers become immune to magic for 10 seconds."),
        "bosses": {
            "Rethilgore": _c("Kill the adds, then him; use stuns.", "Soul Drain: stuns and drains health."),
            "Razorclaw the Butcher": _c("Kill the adds, then him.", "Butcher Drain: drains resources."),
            "Baron Silverlaine": _c("Avoid extra adds; healers cover the tank through Veil of Shadow.",
                                    "Veil of Shadow: cuts healing on the tank by 75% for 15 seconds.",
                                    healer="Keep the tank high before each Veil."),
            "Commander Springvale": _c("Kill the Wailing Guardsman first; interrupt Holy Light.",
                                       "Hammer of Justice, Holy Light, Divine Shield (10 seconds immune)."),
            "Odo the Blindwatcher": _c("Kill his two bats first and don't let the fight drag on.",
                                       "Bats disarm and cleave.\nHowling Rage: grows stronger over time.",
                                       tank="Face the bats away from the group."),
            "Deathsworn Captain": _c("A rare after Odo; don't pull him with trash.", "Cleave and Hamstring."),
            "Fenrus the Devourer": _c("Easy; cleanse the poison.", "Toxic Saliva: a damaging poison."),
            "Wolf Master Nandos": _c("Killing his four wolves brings him; kill his summons, then him.",
                                     "Summons a Bleak Worg or Lupine Horror."),
            "Archmage Arugal": _c("Break line of sight on Void Bolt; control the player he mind-controls.",
                                  "Void Bolt: a big tank hit.\nArugal's Curse: mind-controls a player for 10 seconds.\nShadow Port: teleports.\nThundershock: damage around him.",
                                  tank="Use line of sight against Void Bolt."),
        },
    },
    "Blackfathom Deeps": {
        "sources": _m("blackfathom-deeps"),
        "general": ("Northern Zoram Strand, Ashenvale. Linear: Ghamoo-ra, Lady Sarevess, Gelihast, Old Serra'kis, "
                    "Twilight Lord Kelris, then Aku'mai behind Kelris. About 25 to 35 minutes."),
        "trash": ("Fallenroot Hellcallers Mana Burn: interrupt or stun.\n"
                  "Twilight Shadowmages Dominate Mind players: kill first.\n"
                  "Twilight Acolytes heal: interrupt.\n"
                  "Shadowstalkers are stealthed until they attack."),
        "bosses": {
            "Ghamoo-ra": _c("High armour; use Sunder Armor or Faerie Fire.", "Trample: damage around him."),
            "Lady Sarevess": _c("Crowd-control or kill her two adds first; face her away from the group.",
                                "Forked Lightning: hits everyone in front.\nFrost Nova, Slow, Shoot.",
                                tank="Face her away from the group."),
            "Gelihast": _c("Clear the murlocs in small pulls before the boss.", "Net: roots for 10 seconds."),
            "Old Serra'kis": _c("No special abilities; watch your breath underwater."),
            "Twilight Lord Kelris": _c("Clear the room; use the entrance wall to pull casters; expect Sleep on the healer.",
                                       "Mind Blast on the tank; Sleep on random players."),
            "Aku'mai": _c("Light the braziers one at a time; move out of Poison Cloud and heal the tank through Frenzied Rage.",
                          "Poison Cloud: heavy damage over time on the ground.\nFrenzied Rage: 75% faster attacks.",
                          healer="Focus the tank during Frenzied Rage."),
        },
    },
    "The Stockade": {
        "sources": _m("the-stockade"),
        "general": ("Alliance only: the Mage Quarter of Stormwind. Bosses: Targorr the Dread in the first hall; "
                    "Dextren Ward and Bruegal Ironknuckle (rare) to the left; Kam Deepfury and Hamhock to the right; "
                    "Bazil Thredd last."),
        "trash": ("Inmates and captives wound and bleed the tank, and the two stack.\n"
                  "Convicts stun with Backhand.\n"
                  "Insurgents buff nearby Defias and lower your attack power."),
        "bosses": {
            "Targorr the Dread": _c("May come with prisoners; he enrages at 20%.", "Thrash; Enrage at 20%."),
            "Dextren Ward": _c("Pull him where a fear won't run you into other cells; Tremor Totem helps.",
                               "Intimidating Shout: fear around him."),
            "Kam Deepfury": _c("A tough prisoner; expect the tank to be stunned.",
                               "Shield Slam (2-second stun) and Improved Blocking."),
            "Hamhock": _c("Stun and slow him; Bloodlust speeds him and his adds.",
                          "Chain Lightning; Bloodlust (+30% attack and cast speed)."),
            "Bazil Thredd": _c("Ranged stay back from Smoke Bomb; if the tank is stunned he turns to the next player.",
                               "Smoke Bomb: stuns everyone nearby for 4 seconds."),
            "Bruegal Ironknuckle": _c("A rare with no special abilities."),
        },
    },
    "City of Dalaran": {
        "sources": _m("city-of-dalaran"),
        "general": ("North-west of the city in the Alterac Mountains; you need the Dalaran Sewers Key (Alliance: a "
                    "quest in Southshore; Horde: a chain from Tarren Mill). Sewers first, then the city. Most damage "
                    "is arcane, so shields block little. Shade of the Archmage is last: speak to Archmage Modela for "
                    "the portal."),
        "trash": ("Mana Phantoms Mana Burn: interrupt; casters bring water.\n"
                  "Fallen Mages: pull them round corners.\n"
                  "Kirin Tor Necromancers raise skeletons.\n"
                  "Seeking Remnants see through stealth; Phantasms reflect spells."),
        "bosses": {
            "Atrexis the Grave Knight": _c("Clear the nearby necromancers, kill his first adds, then him.",
                                           "Disarm, Raise Dead, Thrash, Strike."),
            "Arcane Anomaly": _c("Survive the sweeping beam and keep damaging it.",
                                 "Arcane Bolt on the tank.\nFocal Blast: a beam that sweeps round the room."),
            "Fel Ancient": _c("Talk to Grindle Firespark to drop the barriers; leave pools and free rooted players.",
                              "Entangle: roots for 10 seconds.\nFel Timbers: damaging pools.",
                              notes="Blessing of Freedom breaks the root."),
            "Unstable Sentinel": _c("Face it away, ranged stay 25 yards out of Malfunction, stun its casts.",
                                    "Arcing Smash: a frontal cleave.\nMalfunction: hits everyone within 25 yards.",
                                    healer="Expect heavy tank damage."),
            "Mana Devourer": _c("Clear the room near the Violet Hold first; kill it quickly.",
                                "Drain Vitality on the tank; Debilitate hits everyone and drains mana."),
            "Arcanic Enigma": _c("Kill or stun the Mana Phantoms at once; dispel Polymorph.",
                                 "Manamorph: polymorphs players (dispellable).\nSilence around it; Manalings."),
            "Lyn the Ignored": _c("A secret boss needing the Tome of Dalaran; decurse Curse of Thorns.",
                                  "Raise Dead, Shadow Bolt Volley, Curse of Thorns on the tank."),
            "Shade of the Archmage": _c("Move off the Bounding Mana spot; when he runs out of mana he polymorphs everyone and restarts.",
                                        "Arcane Bolt on the tank.\nBounding Mana: a sphere that travels outward.\nArcane Explosion: 20 yards.\nAt 0 mana: Mass Polymorph, then Evocation."),
        },
    },
})


def _w(slug):
    return (("Warcraft Tavern", "https://www.warcrafttavern.com/forever/guides/" + slug + "/"),)


STRATEGIES.update({
    "Gnomeregan": {
        "sources": _w("gnomeregan"),
        "general": ("North-west Dun Morogh (about 24, 40): Alliance by the elevator from Ironforge; Horde through "
                    "the Booty Bay transponder. A back door needs the Workshop Key from Electrocutioner 6000. Order: "
                    "Grubbis, Viscous Fallout, Electrocutioner 6000, Crowd Pummeler 9-60, Dark Iron Ambassador "
                    "(rare), Mekgineer Thermaplugg."),
        "trash": ("Narrow halls over several levels: don't jump down if the group goes the other way.\n"
                  "Mobs on lower paths can be pulled from above, which means a long run round."),
        "bosses": {
            "Grubbis": _c("Tank him and his pet Chomper; kill the pet first.", tank="Hold both Grubbis and Chomper."),
            "Viscous Fallout": _c("Tank and spank; immune to frost."),
            "Electrocutioner 6000": _c("Tank at the edge of melee range and spread out so Chain Bolt doesn't jump.",
                                       "Megavolt and Chain Bolt: can't be interrupted.",
                                       healer="Top everyone up after each Chain Bolt."),
            "Crowd Pummeler 9-60": _c("Tank against a wall, away from the healer; casters at maximum range.",
                                      "Arcing Smash: hits and tramples anyone close."),
            "Dark Iron Ambassador": _c("A rare: tank him away, kill each Burning Servant as it appears, interrupt Fireball."),
            "Mekgineer Thermaplugg": _c("Kill walking bombs, re-taunt after each Knock Away, and have a ranged player press the pillar buttons.",
                                        "Walking Bombs: more often at 50% and 20%.\nKnock Away: resets his threat.",
                                        tank="Taunt straight after each knockback and pull him back to the middle.",
                                        ranged="One player presses the pillar buttons to pause bomb spawns."),
        },
    },
    "Razorfen Kraul": {
        "sources": _w("razorfen-kraul"),
        "general": ("South-west Barrens (about 43, 90). A bramble maze with paths over and under each other. Order: "
                    "Roogug, Aggem Thorncurse, Death Speaker Jargba, Overlord Ramtusk, Earthcaller Halmgar (rare), "
                    "Agathelos the Raging (behind a seal held by a Seer and two Ward Guardians), Blind Hunter (rare), "
                    "Charlga Razorflank."),
        "trash": ("Death's Head Seers and Acolytes are priority targets in several fights.\n"
                  "Razorfen Spearhides spin with Whirling Barrage: melee step away."),
        "bosses": {
            "Roogug": _c("Kill the skull-marked Seer first; healers wait a moment before healing.", "Summons a Stone Rumbler."),
            "Aggem Thorncurse": _c("Switch to his boar spirits as they appear; the tank taunts them off healers.",
                                   "Summons low-health boar spirits again and again."),
            "Death Speaker Jargba": _c("Kill the Acolyte, then the Groundshaker, then Jargba; stay in melee and dispel Dominate Mind.",
                                       "Shadow Bolt (harder if no one is in melee), Dominate Mind, Mana Burn; the Groundshaker stuns around it.",
                                       tank="Stay in melee so Shadow Bolt stays weak.",
                                       healer="Keep away from Jargba and the Groundshaker."),
            "Overlord Ramtusk": _c("Skull Ramtusk; pull his two Spearhides away from casters and step out when they spin.",
                                   "Spearhides: Whirling Barrage."),
            "Earthcaller Halmgar": _c("A rare: interrupt Lightning Bolt, kill totems fast, banish the Rumbler.",
                                      "Lightning Bolt, totems, a Stone Rumbler."),
            "Agathelos the Raging": _c("Kill the seal guards first; stay in melee range and keep hitting him when he feigns death.",
                                       "Rushing Charge; feigns death.",
                                       healer="Focus the tank; he hits very hard."),
            "Blind Hunter": _c("A rare: kill nearby bats first; casters stay away from his silence.",
                               "Sonic Burst: silences for about 10 seconds; stuns the tank.",
                               healer="Stay far back and dispel silences."),
            "Charlga Razorflank": _c("Tank her mid-ramp outside her hut, spread for Chain Bolt, and don't waste damage over time.",
                                     "Chain Bolt; teleports back to her hut; Purity removes debuffs and makes her immune briefly.",
                                     tank="Be ready to pick her up again after a teleport."),
        },
    },
    "Scarlet Monastery: Graveyard": {
        "sources": _w("scarlet-monastery-graveyard"),
        "general": ("Scarlet Monastery is in north-east Tirisfal Glades; the Graveyard is the far-left wing. Interrogator "
                    "Vishas in the torture room, then the graveyard, then the crypt with Bloodmage Thalnos at the "
                    "bottom. Of the three rares, only some appear each run."),
        "trash": "The graveyard is crowded with undead: don't get feared into extra packs.",
        "bosses": {
            "Interrogator Vishas": _c("Kill his Crusaders first, then him."),
            "Ironspine": _c("A rare: pull him away from his poison clouds; decurse Curse of Weakness."),
            "Fallen Champion": _c("A rare: face him away so Cleave only hits the tank."),
            "Azshir the Sleepless": _c("A rare: clear adds first; interrupt Soul Siphon and watch Call of the Grave.",
                                       "Fear; Call of the Grave hurts when it ends; Soul Siphon."),
            "Bloodmage Thalnos": _c("Clear the crypt; everyone but the tank stays back and runs from Flame Spike.",
                                    "Shadow Bolt, Flame Shock, Flame Spike; can't be interrupted.",
                                    melee="Step away when he starts Flame Spike."),
        },
    },
    "Scarlet Monastery: Library": {
        "sources": _w("scarlet-monastery-library"),
        "general": ("The far-right wing. Hallway, courtyard, then Houndmaster Loksey in a small south courtyard; "
                    "halls lead to Arcanist Doan's round room, with the Scarlet Key chest behind him."),
        "trash": "Side rooms off the halls hold extra enemies and chests.",
        "bosses": {
            "Houndmaster Loksey": _c("Kill his three hounds first; purge or dispel Bloodlust.",
                                     "Bloodlust on him and the hounds.",
                                     healer="A long fight: watch your mana."),
            "Arcanist Doan": _c("Leave the room and hug the walls when he starts Detonation; stay 30 yards out to avoid Polymorph.",
                                "Detonation: big damage around him.\nSilence; Polymorph; casts can't be interrupted.",
                                notes="Mana drain can stop him casting."),
        },
    },
    "Scarlet Monastery: Armory": {
        "sources": _w("scarlet-monastery-armory"),
        "general": ("Behind the door on the right of the main hall; needs the Scarlet Key from the Library. Hallways "
                    "full of Crusaders lead to Herod's round chamber."),
        "trash": "Every hall is packed with Crusaders; a full clear is needed.",
        "bosses": {
            "Herod": _c("Step back during Whirlwind; after he dies, gather at the entrance for the flood of acolytes.",
                        "Whirlwind: immune and hitting everyone nearby.\nAfter death: dozens of Scarlet acolytes rush in.",
                        tank="Gather the acolytes at the entrance and hold them with area threat.",
                        healer="Give the tank a moment on the acolytes before healing."),
        },
    },
    "Scarlet Monastery: Cathedral": {
        "sources": _w("scarlet-monastery-cathedral"),
        "general": ("Behind the left door of the main hall; needs the Scarlet Key. Clear one side of the courtyard "
                    "(watch the walkways) to the cathedral. Fairbanks is in a hidden room on the right; Mograine and "
                    "Whitemane are at the altar."),
        "trash": "Extra groups on the outer walkways and dense packs inside the cathedral: pull carefully.",
        "bosses": {
            "High Inquisitor Fairbanks": _c("Interrupt his heal and other casts; all of them can be interrupted.",
                                            "A self-heal when low; frequent Dispel Magic on the tank."),
            "Scarlet Commander Mograine": _c("He fights alone first; Whitemane joins and raises him, so save mana for phase two."),
            "High Inquisitor Whitemane": _c("She joins after Mograine falls; be ready to grab threat fast.",
                                            healer="Two phases: pace your mana."),
        },
    },
    "Razorfen Downs": {
        "sources": _w("razorfen-downs"),
        "general": ("South-east Barrens (about 49, 95), through a bramble maze with elite quilboars. Order: Tuten'kash, "
                    "Plaguemaw the Rotting (the Belnistrasz escort), Mordresh Fire Eye, Ragglesnout (rare), Glutton, "
                    "Amnennar the Coldbringer."),
        "trash": "Elite quilboars outside and in the maze; waves of Scourge inside. Glutton patrols below the Spiral of Thorns.",
        "bosses": {
            "Tuten'kash": _c("Ring the gong three times (two spider waves, then him); face him away for Web Spray.",
                             "Web Spray; Curse of Tuten'kash; Virulent Poison."),
            "Plaguemaw the Rotting": _c("End of the Belnistrasz escort: keep adds off the NPC (he can't be healed), then burn Plaguemaw."),
            "Mordresh Fire Eye": _c("Gather his skeletons with area damage, then focus him and interrupt Fireball.",
                                    "Fireball; Fire Nova.", healer="Wait until the tank has threat."),
            "Ragglesnout": _c("A rare: interrupt Heal and Shadow Bolt; control anyone he mind-controls.",
                              "Shadow Bolt, Heal, Dominate Mind."),
            "Glutton": _c("Tank and spank facing away; stay out of Disease Cloud.", "Disease Cloud; enrages.",
                          healer="Focus the tank when he enrages."),
            "Amnennar the Coldbringer": _c("Face him toward his tent, stack behind him, and let ranged kill the Frost Spectres.",
                                           "Frost spells, Frost Nova, a knockback, Amnennar's Wrath; Frost Spectres."),
        },
    },
    "The Drowned City": {
        "sources": _w("the-drowned-city"),
        "general": ("Underwater off Stranglethorn Vale (about 21, 28), in the Sunken Hollow near the water-elemental "
                    "island. Zul'Alai opens the dungeon; then left to the naga and Var'Taka (a Glowing Pearl), "
                    "clockwise round the pool to Captain Dreadrise (a second pearl under his ship). Both pearls open "
                    "the western barrier to Deathless Marrow and Min'loth the Serpent."),
        "trash": ("Fears and fleeing mobs pull extra packs: bring Tremor Totem or other fear protection.\n"
                  "Unstable Crystals explode and knock back when hit.\n"
                  "Don't fall into the shark pool."),
        "bosses": {
            "Zul'Alai": _c("Move out when Monstrous Slam is cast, dispel Rotted Strike, and burn him from 30%.",
                           "Monstrous Slam: stuns nearby for 3 seconds.\nRotted Strike: slows.\nUndying Oath at 30%: regeneration and faster attacks."),
            "Var'Taka": _c("Interrupt or control his two Priestesses; only the tank in front.",
                           "Cleave; Harpoon pulls a player to him (run out of the cleave)."),
            "Captain Dreadrise": _c("Break the bubble on trapped players; interrupt Waterbolt Volley.",
                                    "Embrine: drowns a player in a bubble.\nWaterbolt Volley."),
            "Deathless Marrow": _c("Each add killed raises your damage to it by 20%: kill several adds (Guardians first), then burn it.",
                                   "Waves of three naga adds; Bloodbolt.",
                                   melee="Kill Guardians first; they stun."),
            "Gill": _c("A rare: spread out for his dynamite."),
            "Umbra": _c("A rare with five murlocs that cause bleeds."),
            "Min'loth the Serpent": _c("Burn the troll form; in serpent form, cleanse or heal through the poison volley and expect fear.",
                                       "Phase 2 (serpent): Poison Bolt Volley and Fear."),
        },
    },
    "Krol'dok Stronghold": {
        "sources": _w("kroldok-stronghold"),
        "general": ("A cave west of the fortress gates (about 37, 37) in Riverglades. Follow the cobbled road; you can "
                    "ride inside. Order: Slavecrusher Grox, Twilight Commander Zarmok, War Handler Ashka, Nar'gurk, "
                    "Bossman Toof, Overlord Mugg."),
        "trash": ("Twilight Grunts Bladestorm: melee keep away.\n"
                  "Outriders root; Lieutenants disarm; Centurions' Mortal Strike cuts healing.\n"
                  "Peons run for help: slow and kill them."),
        "bosses": {
            "Slavecrusher Grox": _c("Clear the area first; he calls prisoners and sometimes stuns the tank."),
            "Twilight Commander Zarmok": _c("Pull him when he's apart from others; watch Rending Whirl and random charges.",
                                            "Rending Whirl: physical damage over time around him."),
            "War Handler Ashka": _c("Clear the peons, kill her wolves Snarlfang and Terrorhowl first, and be ready for fear.",
                                    "Command: Kill! sends wolves at random players; Fear."),
            "Nar'gurk": _c("Kill or control his casters first; break Convert on charmed players.",
                           "Area damage; Convert charms a player."),
            "Bossman Toof": _c("An endurance run from the first bridge: brutes keep arriving; move quickly and save mana."),
            "Overlord Mugg": _c("Control or kill his two Centurions; spread for his jumps and kill him fast.",
                                "Leaps onto random players; stronger weapons as his health drops."),
        },
    },
    "Uldaman": {
        "sources": _w("uldaman"),
        "general": ("Northern Badlands (about 44, 12) through tunnels of elites; a back door is in Dustwind Gulch "
                    "(about 66, 43). Ironaya needs the Shaft of Tsol (from Revelosh) and the Gni'kiv Medallion (from "
                    "the Lost Dwarves' chest) combined. Archaedas is last."),
        "trash": "Troggs and stone guardians throughout.",
        "bosses": {
            "Revelosh": _c("Kill his two adds, interrupt Chain Lightning, then him; healers spread.",
                           notes="Drops the Shaft of Tsol."),
            "The Lost Dwarves": _c("Kill Eric, then Olaf, then Baelog; control Baelog.",
                                   "Baelog shoots; Eric charges; Olaf Shield Slams.",
                                   notes="Their chest holds the Gni'kiv Medallion."),
            "Ironaya": _c("Combine the Shaft and Medallion to summon her; face her away and don't bother with damage over time.",
                          "Arcing Smash; knockback; immune to damage over time."),
            "Obsidian Sentinel": _c("Kill the shards it summons at 66% and 33%, then return to it.", "Immune to damage over time."),
            "Ancient Stone Keeper": _c("Healers and ranged at maximum range to avoid the silence.",
                                       "Sand Storms: slow and silence; immune to damage over time."),
            "Galgann Firehammer": _c("A second tank takes a Geologist away; kill the adds first; dispel Amplify Flames.",
                                     "Amplify Flames; two Geologists."),
            "Grimlok": _c("Control his adds (or kill the Basilisk first) and tank him against a wall.",
                          "Basilisk stun is a danger to healers."),
            "Archaedas": _c("Kite him up the ramps; kill his guardians before him; at 20% four elites appear that die with him.",
                            "Ground Tremor: stuns nearby; summons Earthen Guardians and Vault Warders.",
                            healer="Use cooldowns and potions to save mana."),
        },
    },
})


_TROLL = "One of the six altar trolls; all must die before Jammal'an. Low health and stunnable: tank and spank, interrupt casts."

STRATEGIES.update({
    "Zul'Farrak": {
        "sources": _w("zulfarrak"),
        "general": ("North-west Tanaris (about 39, 20). Rough order: Zerillis (rare), Theka the Martyr, Antu'sul through "
                    "the cracked wall, Witch Doctor Zum'rah, Dustwraith (rare), the stairs event with Nekrum and "
                    "Sezz'ziz, Sergeant Bly, Chief Ukorz Sandscalp behind the door Weegli blasts, Hydromancer "
                    "Velratha, Gahz'rilla (ring the gong with the Mallet of Zul'Farrak), Sandarr Dunereaver on the "
                    "way out. Talk to Weegli Blastfuse before Bly, or you lose the way to Ukorz."),
        "trash": ("Patrolling elites round Antu'sul's cave: clear them first.\n"
                  "Shadowpriests circle the altar near Zerillis."),
        "bosses": {
            "Theka the Martyr": _c("Dispel Fevered Plague; stun him near 30% to stop his transform.",
                                   "Theka Transform: immune to physical and shadow damage for 30 seconds."),
            "Antu'sul": _c("Pull him out of his cave; interrupt his heals and kill the adds and totems.",
                           "Summons broodlings and servants; two heals; totems."),
            "Witch Doctor Zum'rah": _c("Kill zombies first, a physical DPS on the totems, interrupt Shadow Bolt.",
                                       healer="Stay at the top of the stairs."),
            "Nekrum Gutchewer": _c("Kill him first; interrupt Sezz'ziz's heals on him."),
            "Shadowpriest Sezz'ziz": _c("Switch to him after Nekrum; stun and interrupt his heals.",
                                        "Psychic Scream.", healer="Stay at maximum range."),
            "Sergeant Bly": _c("Talk to Weegli first. Kill Murta (healer), then Oro (caster), then Raven, then Bly."),
            "Hydromancer Velratha": _c("Clear the area, interrupt her and kill totems as they appear."),
            "Gahz'rilla": _c("Ring the gong; tank in the pool or wedge the group under the ruin so the slam can't throw you far.",
                             "Gahz'rilla Slam: knocks everyone back (fall damage).",
                             healer="Keep everyone topped up; he has lots of health."),
            "Zerillis": _c("A rare: pull him round a corner to a safe spot."),
            "Sandarr Dunereaver": _c("Pull him alone; tank and spank."),
            "Dustwraith": _c("A rare: control his adds and focus him."),
            "Ruuzlu": _c("Kill him before Ukorz."),
            "Chief Ukorz Sandscalp": _c("Tank him facing a wall; melee stay out of the front, healers out of melee.",
                                        "Cleave."),
        },
    },
    "Alcaz Prison": {
        "sources": _w("alcaz-island-prison"),
        "general": ("The basement of a large building on Alcaz Island (about 75, 15); take the hill path left from the "
                    "dock. Order: Tidemistress Ca'zass straight ahead; Overseer Wrex to the left (his keyring opens "
                    "the right side); Katerina the Cleaner down the lower corridor; Zarla Ober (Blazeroar) in the big "
                    "chamber; The Questioner behind the barred door on the way out."),
        "trash": ("Strashaz Soldiers charge distant players.\n"
                  "Strashaz Enchantresses Polymorph: interrupt.\n"
                  "Slavering Hounds stack a disease: bring a dispel."),
        "bosses": {
            "Tidemistress Ca'zass": _c("Kill her two Enchantresses first, interrupt Frostbolt Volley and Polymorph, move out of Blizzard."),
            "Overseer Wrex": _c("Let him patrol away, clear the cells round him, then pull him alone.",
                                notes="He drops the keyring for the right side."),
            "Katerina the Cleaner": _c("Kill her two Chaplain priests first; she backstabs random players but hits lightly."),
            "Blazeroar": _c("Zarla Ober casts fire, then becomes Blazeroar: face the breath away and bring fear protection.",
                            "Fireball and Flamestrike, then fire breath and fear.",
                            tank="Turn the breath away from the group."),
            "The Questioner": _c("Kill the adds round him; interrupt Drain Life."),
        },
    },
    "Maraudon": {
        "sources": _w("maraudon"),
        "general": ("Through the Stone Door in the Valley of Spears, Desolace (about 38, 58). Purple wing (left, "
                    "crystals purple): Tinkerer Gizlock, Lord Vyletongue. Orange wing (right): Noxxion, Razorlash. "
                    "Poison Falls: Celebras the Cursed, Meshlok (rare). Earth Song Falls (the Scepter of Celebras "
                    "teleports you): Landslide, Rotgrip, Princess Theradras."),
        "trash": ("Level 40+ elites in the outer caves.\n"
                  "Clear the hydras in Rotgrip's pool first."),
        "bosses": {
            "Noxxion": _c("Pull it onto land; kill each split one at a time, then the boss."),
            "Razorlash": _c("Face it away; healers watch the Puncture bleed.", "Puncture and Cleave."),
            "Lord Vyletongue": _c("Stack on the tank, kill him first, control his two adds; restack after Blink.",
                                  "Smoke Bomb (stun), Blink, Multi-Shot."),
            "Meshlok the Harvester": _c("A rare: face it away; ranged spread at maximum range.", "War Stomp."),
            "Celebras the Cursed": _c("Focus Celebras (killing adds brings more) and interrupt.",
                                      "Summons adds; Entangling Roots; Twisted Tranquility."),
            "Landslide": _c("Tank against a wall and focus Landslide; his Shardlings vanish when he dies.",
                            "Heavy hits, knockback, stuns; summons Shardlings.",
                            healer="Heal from maximum range."),
            "Tinkerer Gizlock": _c("Face him away; healers and melee stand in melee range so he can't Shoot.",
                                   "Shoot, Goblin Dragon Gun, Bomb."),
            "Rotgrip": _c("Pull him to the surface; tank uses cooldowns on Fatal Bite; nobody pulls threat.",
                          "Fatal Bite: a bleed; heavy melee.",
                          notes="Unending Breath or Water Breathing help."),
            "Princess Theradras": _c("Tank at the back of the platform; break her fear; healers and ranged at maximum range.",
                                     "Repulsive Gaze (fear), Dust Field (push back), Boulder."),
        },
    },
    "Sunken Temple": {
        "sources": _w("sunken-temple"),
        "general": ("In the lake in the Swamp of Sorrows. Through the Broken Hall, Hall of Masks, Den of the Caller, Hall "
                    "of Ritual and Hall of Bones to the portal. Inside: summon Atal'alarion at the six shrines; kill the "
                    "six altar trolls to open Jammal'an and Ogom; then Dreamscythe and Weaver, Morphaz and Hazzas, and "
                    "the Shade of Eranikus. Avatar of Hakkar needs the Ancient Egg quest chain."),
        "trash": ("Dragonkin and Atal'ai Deathwalkers: clear the dragonkin before Jammal'an and the Shade, or they join.\n"
                  "Don't jump into the Pit of Refuse from above: the fall can kill."),
        "bosses": {
            "Altar Bosses": _c("Six trolls on the top ring must die before Jammal'an; all low health and stunnable."),
            "Gasher": _c(_TROLL, "Dual wield, fast attacks."),
            "Hukku": _c(_TROLL, "Shadow Bolt; summons pets."),
            "Loro": _c(_TROLL, "Shield Spike."),
            "Mijan": _c(_TROLL, "Healing Ward totem: kill it."),
            "Zolo": _c(_TROLL, "Chain Lightning; skeleton totems."),
            "Zul'Lor": _c(_TROLL, "Frailty lowers your stats."),
            "Atal'alarion": _c("Click the shrines South, North, South-west, South-east, North-west, North-east; tank him facing a wall.",
                               "Sweeping Slam: a frontal cone with knockback (fall damage).",
                               ranged="Stay far back."),
            "Morphaz & Hazzas": _c("They come together after Weaver and Dreamscythe: tank against a wall and stay out of the front."),
            "Jammal'an the Prophet": _c("Kill Ogom first; spread for Flamestrike and the Hex; dispel and decurse.",
                                        "Flamestrike; Hex of Jammal'an turns a player berserk; Shadow Word: Pain; Curse of Weakness."),
            "Ogom the Wretched": _c("Kill him before Jammal'an; a strong physical DPS or off tank on him."),
            "Dreamscythe & Weaver": _c("They patrol together after Jammal'an: pull one at a time, tank against a wall facing away."),
            "Shade of Eranikus": _c("Clear all dragonkin; face him away; Deep Slumber hits the top-threat player.",
                                    "Corrosive Acid Breath (frontal), Deep Slumber, War Stomp.",
                                    tank="Let a pet or second tank take the first Slumber; Grounding Totem blocks it."),
            "Avatar of Hakkar": _c("Kill four Bloodkeepers and use their blood on the braziers; stack on the wall before the last one; control mind-controlled players.",
                                   "Cause Insanity (mind control); Shadow Word: Pain; Curse of Tongues.",
                                   healer="Dispel and decurse."),
        },
    },
    "Blackmaw Hold": {
        "sources": _w("blackmaw-hold"),
        "general": ("A furbolg tunnel in Azshara (about 39, 33); the portal is deep inside. Outside: Impaan at Defiled "
                    "Peak (Mopes may follow), Withermaw in Festering Grotto (Tunnelweb Matriarch may lurk), Bonesnout "
                    "in his thicket (Moontouched Wanderer may be south-east). Inside: Unbound Spirit, Elder Shaman "
                    "Bloodmane, Gortek (possible), Blackmaw Behemoth with Clawbert, then Varrox Bleakhoof in the pool "
                    "behind. A Barrow Deeps portal is behind Varrox."),
        "trash": ("Nets root and fears break positioning; expect diseases and damage over time.\n"
                  "Bloated Grizzlies explode with disease: kill them away from the group.\n"
                  "Legashi Plaguebringers summon rat swarms that can't be interrupted: kill fast or hard-control."),
        "bosses": {
            "Impaan the Imprisoner": _c("Kill his imps as they appear."),
            "Bonesnout the Unbroken": _c("Kill the four Ritualists first (each gives him 25% resistance); his stomp stuns everyone close."),
            "Withermaw": _c("The tank grabs the Flesh Maggots; bring fear and disease counters.",
                            "Flesh Maggots; Fear; diseases."),
            "Elder Shaman Bloodmane": _c("Kill the Devotees first; interrupt Chain Lightning.",
                                         "Two Feral Spirits; Chain Lightning; Purge."),
            "Blackmaw Behemoth": _c("Kill Clawbert first (he heals the Behemoth); interrupt Bestial Roar and Thunder Roar.",
                                    "Spins Clawbert for area damage; Thunder Roar stuns."),
            "Unbound Spirit": _c("Talk to Elder Bramblesnap; kill the spiders, wolves and bears while breaking the three totems, then the boss."),
            "Varrox Bleakhoof": _c("Crimson Wrest pulls a player in to explode: the tank places him so the blast and void zone hit few.",
                                   "Crimson Wrest: the pulled player explodes and leaves a void zone."),
        },
    },
    "Shaper's Terrace": {
        "sources": _w("shapers-terrace"),
        "general": ("Un'Goro Crater, on the hill above Marshal's Refuge (about 48, 6). One clockwise loop from the pond: "
                    "Cinder, Titanosaur, Snowtalon, Tor'Rel and Izha'Rel, Vitrix, Direhorn Matriarch, Thunderhoof, "
                    "Venomridge, Bolt, then Nanaya at the Pillar of Assimilation."),
        "trash": ("Fire elementals on the path to Cinder; raptors on the way to the twins.\n"
                  "A narrow ledge by the lake: falling off exits the dungeon.\n"
                  "Stone Guardians at the Pillar."),
        "bosses": {
            "Titanosaur": _c("Clear the arena first; Tremor Totem makes its fear easy.", "Periodic fear."),
            "Venomridge": _c("Poison Cleansing Totem, dispels, or heal through it.", "Poisons the whole party."),
            "Thunderhoof": _c("Interrupt its lightning; nature resistance helps otherwise."),
            "Direhorn Matriarch": _c("Clear adds; group near her but never behind her.", "Tail sweep behind; charges random players."),
            "Cinder": _c("Clear the fire elementals; fire resistance helps."),
            "Bolt": _c("Ranged and healers spread so Chain Lightning can't jump.", "Instant Chain Lightning."),
            "Snowtalon": _c("Pull it out of the panel cave and face it away.", "Frost Nova and Cone of Cold."),
            "Vitrix": _c("Can one-shot groups early on; placing the crystals is enough to go on, so it can be skipped."),
            "Izha'Rel and Tor'Rel": _c("Kill Tor'Rel (fire) first; Izha'Rel has Frost Armor. Raptor adds come at low health."),
            "Nanaya": _c("She takes on crystal powers: Blizzard from blue, Chain Lightning from yellow; stuns around her.",
                         "Energize: changes damage type; area stun."),
        },
    },
})


STRATEGIES.update({
    "Scholomance": {
        "sources": _w("scholomance"),
        "general": ("Caer Darrow in Western Plaguelands; the door needs the Skeleton Key from its quest chain. "
                    "Rattlegore drops the Viewing Room Key, which you need to go deeper. The six Barov wing bosses "
                    "in the last hall must all die before Darkmaster Gandling appears."),
        "trash": ("Clear each room fully: knockbacks throw people into uncleared packs.\n"
                  "Some trash drops Enchanting, Leatherworking and First Aid recipes."),
        "bosses": {
            "Kirtonos the Herald": _c("Summoned on the patio with Blood of Innocents; switches between gargoyle and human form.",
                                      "Curses in human form; Wing Flap and Swoop in gargoyle form.",
                                      tank="Back to a wall for the knockback; retake threat after each form change.",
                                      melee="Keep away from his front in gargoyle form.",
                                      healer="Decurse in human form."),
            "Jandice Barov": _c("Optional; makes copies of herself: mark the real one and hit only her.",
                                "Illusions; Dark Plague; Curse of Blood.",
                                healer="Cure Dark Plague and remove Curse of Blood from the back."),
            "Rattlegore": _c("Mandatory: drops the Viewing Room Key. Kill his add first.",
                             "Knock Away; War Stomp.",
                             tank="Pull both to the foot of the stairs, back to a wall.",
                             ranged="Stay out of War Stomp range."),
            "Marduk Blackpool": _c("Only there if someone has his questline. Tank him facing away.",
                                   "Shadow Shield hurts melee; Defiling Aura; Cleave; Shadow Bolt Volley.",
                                   melee="Stand behind; ease off while the shield is up.",
                                   ranged="Stay back from the aura."),
            "Vectus": _c("Same questline as Marduk. Spread out and move out of fire.",
                         "Flamestrike; Blast Wave.",
                         ranged="Keep clear of Blast Wave range.", healer="Keep clear of Blast Wave range."),
            "Ras Frostwhisper": _c("Clear the adds first; fear is the danger.",
                                   "Fear; Chill Nova; Frostbolt.",
                                   tank="Tank at the back but keep line of sight to the healer.",
                                   melee="Take turns interrupting.", ranged="Stay at maximum range.",
                                   healer="Maximum range; dispel the fear."),
            "Doctor Theolen Krastinov": _c("Enrages at half health and can one-shot cloth: burn him fast.",
                                           tank="Save defensive cooldowns for after 50%."),
            "Lorekeeper Polkelt": _c("Low health, but brings zombies that explode when they die: back away from dying adds."),
            "The Ravenian": _c("Tank and spank; clear the room first because Knock Away throws people into packs."),
            "Lord Alexei Barov": _c("One of the harder fights: burn Barov, then his two adds.",
                                    "Unholy Aura hurts everyone and slows casting; Veil of Shadow curse.",
                                    healer="Decurse Veil of Shadow constantly."),
            "Lady Illucia Barov": _c("Simple apart from mind control: crowd-control the controlled player and interrupt her.",
                                     "Dominate Mind."),
            "Instructor Malicia": _c("Clear her adds, then interrupt her casts; she hits lightly."),
            "Darkmaster Gandling": _c("Appears after the six wing bosses. He teleports players into the side rooms: kill the "
                                      "small mobs there and rejoin.",
                                      "Teleports players into the chambers.",
                                      tank="Hold him in the centre; expect to be teleported.",
                                      ranged="Stand on the stairs at maximum range."),
            "Death Knight Darkreaver": _c("Paladin mount quest. Judge each spirit with the matching seal (Banal: Wisdom, "
                                          "Malicious: Justice, Corrupted: Righteousness, Shadowed: Light), then tank and spank him."),
            "Kormok": _c("Summoned with the Brazier of Beckoning in Ras's room. Tank him in the middle and area-kill the skeletons.",
                         "Bone Shield reflects damage to melee; summons skeletons.",
                         melee="Stop hitting while Bone Shield is up."),
        },
    },
    "Dire Maul: East": {
        "sources": _w("dire-maul-east"),
        "general": ("Feralas. Chase Pusillin through the upper halls for the Crescent Key (needed for West and North). "
                    "Then Lethtendris, Hydrospawn, Zevrim Thornhoof (opens the way after talking to Old Ironbark) "
                    "and Alzzin the Wildshaper."),
        "trash": ("Clear the Warpwood Crushers on the ramp down to Alzzin, or they join that fight.\n"
                  "Mine the Rich Thorium Veins in the tunnel behind Alzzin before you leave."),
        "bosses": {
            "Pusillin": _c("Talk to him and chase him to his room; he drops the Crescent Key. Kill his four imps.",
                           "Fireball; Blast Wave; can reflect spells.",
                           melee="Interrupt Fireball and Blast Wave."),
            "Lethtendris": _c("Kill her imp Plimgib first, then her.",
                              "Void Bolt; Shadow Bolt Volley; Immolate; curses.",
                              tank="Taunt the imp off healers.", melee="Interrupt Void Bolt first, then the volley.",
                              healer="Dispel Immolate; decurse."),
            "Hydrospawn": _c("Clear the pool area first. His Hydrolings hit hard: area-kill them or burn the boss, as your group suits.",
                             healer="Spread heals, then focus the tank when adds come."),
            "Zevrim Thornhoof": _c("He sacrifices a player on his altar: heal that player hard.",
                                   "Sacrifice; Intense Pain.",
                                   ranged="Stay at maximum range.", healer="Dispel Intense Pain."),
            "Alzzin the Wildshaper": _c("Shifts between satyr, wolf and treant forms, dropping threat each time; adds join at 35%.",
                                        tank="Retake threat after every shift; wolf form hits hardest.",
                                        melee="Use area damage on the adds; apply armour debuffs in treant form."),
            "Isalien": _c("Summoned where Alzzin died with the Brazier of Beckoning. Kill her hippogryph when it appears; interrupt her heals."),
        },
    },
    "Dire Maul: West": {
        "sources": _w("dire-maul-west"),
        "general": ("Feralas, west side of the courtyard; needs the Crescent Key. Shut down the five pylons (kill the "
                    "aberrations and remnants at each) to open Immol'thar's prison, then Prince Tortheldrin lies "
                    "through the tunnel in the Athenaeum."),
        "trash": "The arcane mobs around each pylon must die for it to shut down.",
        "bosses": {
            "Tendris Warpwood": _c("Kill the wandering Ancients in the courtyard first; he calls them in.",
                                   "Trample; Entangle (can't be dispelled).",
                                   tank="Keep him away from ranged and healers."),
            "Tsu'zee": _c("Rare. Hits hard; keep the tank topped up.",
                          "Backstab; Gouge can swap her target; Blind."),
            "Magister Kalendris": _c("Pull him away and interrupt his casts.",
                                     "Mind Blast; Mind Flay; Dominate Mind; Shadow Word: Pain.",
                                     tank="Retake threat after a mind control.",
                                     healer="Shadow protection; dispel the damage over time."),
            "Illyanna Ravenoak": _c("Comes with her bear Ferra: kill Illyanna, then the bear. Standing in melee stops her ranged attacks.",
                                    "Immolation Trap; Volley."),
            "Immol'thar": _c("Assign someone to kill the Eyes. If he teleports the tank, everyone stops until threat is back.",
                             "Summons Eyes; teleports players; Infected Bite; enrages at 50%.",
                             tank="Save cooldowns for the enrage."),
            "Prince Tortheldrin": _c("Tank him in a corner to limit the knockback; retake threat after each Arcane Blast.",
                                     "Arcane Blast knockback; Whirlwind; Counterspell.",
                                     melee="Back off during Whirlwind."),
            "Lord Hel'nurath": _c("Warlock mount quest: demon waves, then him. Keep the warlock alive and AoE the adds.",
                                  healer="It's long: pace your mana."),
        },
    },
    "Dire Maul: North": {
        "sources": _w("dire-maul-north"),
        "general": ("Feralas, north side of the courtyard; needs the Crescent Key. For a tribute run, leave the "
                    "guards alive: lure Fengus away for his key, freeze Slip'kik with a fixed trap (Thorium Widget "
                    "and Frost Oil), wear the Gordok Ogre Suit to send Kromcrush away, and keep Cho'Rush alive."),
        "trash": "Wait for Stomper Kreeg to fall asleep if you want to slip past him.",
        "bosses": {
            "Guard Mol'dar": _c("Drops the Inner Door Key.", "Knock Away; Shield Charge; Enrage.",
                                tank="Back to a wall.", ranged="Maximum range."),
            "Stomper Kreeg": _c("Optional; skip him for a tribute run.", "Booze Spit; Whirlwind; War Stomp; Enrage.",
                                ranged="Maximum range."),
            "Guard Fengus": _c("Lure him from his chest to take the courtyard key for a tribute run.",
                               "Knock Away; Shield Charge; Enrage.", tank="Back to a wall."),
            "Guard Slip'kik": _c("Tribute run: freeze him with the repaired trap.", "Knock Away; Shield Charge; Enrage.",
                                 tank="Back to a wall."),
            "Captain Kromcrush": _c("Tribute run: wear the ogre suit and talk him away. If fought, Reavers join at about half health.",
                                    "Mortal Cleave; Intimidating Shout.",
                                    melee="Stay behind; control the Reavers."),
            "Cho'Rush the Observer": _c("Normal run: interrupt his Healing Wave and kill him first. Tribute run: keep him alive.",
                                        "Healing Wave; Mind Blast; Psychic Scream."),
            "King Gordok": _c("Hits the tank very hard: kill him fast. Tribute run: one player keeps interrupting Cho'Rush.",
                              "War Stomp.", healer="Fear Ward or Tremor Totem for Cho'Rush's scream."),
        },
    },
    "Stratholme: Living": {
        "sources": _w("stratholme-living"),
        "general": ("Eastern Plaguelands, north-west gate. The Scarlet Bastion needs the Scarlet Key from Scarlet "
                    "Monastery. Postbox keys drop from the Courier; opening the third postbox brings Postmaster "
                    "Malown. Ends with Balnazzar."),
        "trash": ("Clear the Scarlet mobs in the courtyard to bring out Timmy.\n"
                  "Don't click the floor pattern mid-pull: it calls the Crimson Hammersmith."),
        "bosses": {
            "Skul": _c("Rare near the gates; interrupt him."),
            "Hearthsinger Forresten": _c("Rare. Tank him away from patrols and spread out.", "Lullaby sleeps players; Multi-Shot."),
            "The Unforgiven": _c("Kill his adds first, then tank and spank."),
            "Timmy the Cruel": _c("Appears after the courtyard is clear. Tank and spank; heal through his enrage."),
            "Postmaster Malown": _c("Comes with three postmen: only Turn or Shackle Undead control them. Kill the adds, then him.",
                                    healer="Dispel the fear, mostly from the tank; decurse."),
            "Crimson Hammersmith": _c("Called by the floor pattern; announce before clicking it."),
            "Cannon Master Willey": _c("Control or burn his adds; pick up cannonballs and fire the cannons at them.",
                                       ranged="Stand back behind a cannon."),
            "Archivist Galford": _c("Spread out; Burning Winds can make him change target until the tank retakes him."),
            "Balnazzar": _c("Grand Crusader Dathrohan first, then he becomes Balnazzar. Tank in the middle and spread out.",
                            "Deep Sleep; Psychic Scream.", healer="Dispel Deep Sleep; outrange the scream."),
            "Jarien and Sothos": _c("Summoned in Balnazzar's room with the Brazier of Beckoning. Tank and spank; watch Mortal Strike."),
        },
    },
    "Stratholme: Undead": {
        "sources": _w("stratholme-undead"),
        "general": ("Eastern Plaguelands, east gate (Key to the City from Barthilas). Clear the three ziggurats "
                    "(Nerub'enkan, Baroness Anastari, Maleki, and the Acolytes inside each), then Slaughter Square "
                    "for Ramstein, the Black Guard, and Baron Rivendare. The Gauntlet gate starts a 45-minute timer "
                    "that only matters for the Tier 0.5 quest."),
        "trash": ("Kill the Belchers and Spewers in Slaughter Square to draw out Ramstein.\n"
                  "Don't click the floor pattern mid-pull: it calls the Black Guard Swordsmith."),
        "bosses": {
            "Stonespine": _c("Rare patrol between ziggurats. Pull away from others; heal through the bleed.", "Vicious Rend."),
            "Nerub'enkan": _c("Clear around him first; tank him at the top of the ramp and AoE the scarabs.",
                              "Encasing Webs; scarab adds."),
            "Baroness Anastari": _c("She possesses a player: damage them to half to break it, then heal them up.",
                                    "Possess; Silence; Banshee Curse.", healer="Decurse."),
            "Black Guard Swordsmith": _c("Called by the floor pattern; announce before clicking it."),
            "Maleki the Pallid": _c("Hits hard. Ice Tomb freezes the tank for about 6 seconds, so the second on threat takes him.",
                                    "Ice Tomb; Drain Life; Frostbolt.", melee="Interrupt his casts."),
            "Magistrate Barthilas": _c("Drops the Key to the City. Face him to a wall.", "Mighty Blow; Crowd Pummel."),
            "Ramstein the Gorger": _c("Knockout swaps him to the second on threat: have a plate or kiting player there.",
                                      tank="Taunt back after each Knockout."),
            "Baron Rivendare": _c("The door shuts on engage, so enter together. Tank him in the back-right corner.",
                                  "Mortal Strike; Unholy Aura; Cleave; skeletons.",
                                  melee="Kill the skeletons, then stay behind him.",
                                  ranged="Left side at maximum range.", healer="Left side with ranged; heal melee through the aura."),
        },
    },
    "Blackrock Depths": {
        "sources": _w("blackrock-depths"),
        "general": ("Blackrock Mountain. Gerstahn drops the Prison Cell Key; the Shadowforge Key (Dark Iron Legacy) "
                    "opens the gates. The Ring of Law gives a random fight (Theldren with the Banner of Provocation). "
                    "Mandatory: Flamelash, The Seven, then the Lyceum braziers (torches from the Flame Keepers), Magmus "
                    "and the Emperor."),
        "trash": ("Bael'Gar's area has wandering packs of four or five.\n"
                  "In the Grim Guzzler, attacking Plugger makes the whole bar hostile."),
        "bosses": {
            "High Interrogator Gerstahn": _c("Pull into a cleared hallway. Drops the Prison Cell Key.",
                                             "Mana Burn; Psychic Scream; Shadow Word: Pain.",
                                             healer="Fear Ward or Tremor Totem; dispel."),
            "Lord Roccor": _c("Patrols the ring; high armour, a damage race.", "Ground Tremor silences briefly."),
            "Houndmaster Grebmar": _c("Clear both dog packs first, then tank and spank."),
            "Hedrum the Creeper": _c("Ring of Law.", "Baneful Poison; Web Explosion.", healer="Cure poison."),
            "Gorosh the Dervish": _c("Ring of Law.", "Mortal Strike; Bloodlust; Whirlwind.", ranged="Stay out of Whirlwind."),
            "Grizzle": _c("Ring of Law; tank and spank.", "Ground Tremor.", ranged="Maximum range."),
            "Eviscerator": _c("Ring of Law.", "Vicious Rend; Shadow Bolt Volley; Anti-Magic Shield.",
                              ranged="Casters stop while the shield is up."),
            "Ok'thor the Breaker": _c("Ring of Law.", "Arcane Explosion; Polymorph.", healer="Dispel Polymorph."),
            "Anub'shiah": _c("Ring of Law.", "Enveloping Web; Curse of Tongues.", healer="Decurse."),
            "Theldren": _c("Banner of Provocation. Mark a kill order: his four gladiators, then him."),
            "Pyromancer Loregrain": _c("Kill his Scorching Totem.", "Fire Ward.", ranged="Fire casters use another school."),
            "Fineous Darkvire": _c("Clear adds and pull him down the ramps; interrupt Holy Light."),
            "Warder Stilgiss": _c("Kill him before Verek; interrupt Frostbolt.", "Frost Nova; Frost Ward.",
                                  ranged="Don't use frost on him."),
            "Lord Incendius": _c("Tank him in the centre: Mighty Blow can knock you off the platform for good.",
                                 "Mighty Blow; Curse of the Elemental Lord.", healer="Decurse."),
            "Bael'Gar": _c("Kill his adds first; tank him facing the wall.", "Magma Splash.", melee="Stay behind."),
            "General Angerforge": _c("Pull from the top of the ramp; AoE his adds near the end.", "Sunder Armor stacks."),
            "Golem Lord Argelmach": _c("Kill his two constructs first.", "Lightning Shield hurts melee."),
            "Hurley Blackbreath": _c("Break the three lager kegs to call him; control his four adds and avoid neutral patrons."),
            "Ribbly Screwspigot": _c("Optional; three cronies: AoE threat."),
            "Plugger Spazzring": _c("Attacking him turns the bar hostile; he can't be interrupted or stunned.",
                                    "Immolate; Curse of Tongues."),
            "Phalanx": _c("Six ales to Rocknot opens the way. Mighty Blow on the tank; Thunderclap hits melee.",
                          "Fireball Volley hits everyone."),
            "Ambassador Flamelash": _c("Kill the adds from the corners before they reach and empower him."),
            "Panzor the Invincible": _c("Rare. Casters stop during Spell Reflection."),
            "The Seven": _c("Seven spirits one at a time; Doom'rel summons demons. Use interrupts and stuns."),
            "Magmus": _c("Fire sweeps the room: stack behind him with the tank in a corner.", "War Stomp."),
            "Princess Moira Bronzebeard": _c("Optional: killing her first is easier; saving her is harder and gives no loot.",
                                             melee="An interrupter off-tanks her."),
            "Emperor Dagran Thaurissan": _c("Burn him once Moira is dead, or focus him if you are saving her."),
        },
    },
    "Lower Blackrock Spire": {
        "sources": _w("lower-blackrock-spire"),
        "general": ("Blackrock Mountain. Enter by the door beside the meeting stone, or climb the chain to Bodley's "
                    "balcony and drop down. Omokk, Vosh'gajin, Voone, Smolderweb, the Urok event, Zigris, Halycon "
                    "and Gizrul, then Overlord Wyrmthalak. The upstairs-left door is Upper Spire."),
        "trash": "Packs before Omokk may hold a rare (Butcher, Battle Lord or Lord Magus): kill it first.",
        "bosses": {
            "Spirestone Butcher": _c("Rare in the pack before Omokk: control the rest and focus him."),
            "Spirestone Battle Lord": _c("Rare: control the casters, then focus him."),
            "Spirestone Lord Magus": _c("Rare: interrupt him and dispel his Polymorph."),
            "Highlord Omokk": _c("Control one or both adds, or kill him before control breaks.", "Knock Away; Enrage.",
                                 tank="Back to a wall.", melee="Keep out of his front."),
            "Shadow Hunter Vosh'gajin": _c("Control both priests and focus her; with one control, kill the other priest first.",
                                           "Hex; Curse of Blood.", healer="Decurse."),
            "War Master Voone": _c("Hits very hard; tank against a wall away from the group.", "Cleave.",
                                   melee="Don't stand in front."),
            "Mor Grayhoof": _c("Brazier of Beckoning in Voone's room. Interrupt Healing Touch; stay out of Hurricane.",
                               "Shifts forms; reflects in faerie dragon form."),
            "Bannok Grimaxe": _c("Rare in the orc tents; tank and spank."),
            "Mother Smolderweb": _c("Face her away; her stuns catch anyone in front.", "Crystallize; Mother's Milk.",
                                    healer="Maximum range; Venom Sacs cure the poison."),
            "Crystal Fang": _c("Rare; four small adds spawn when it dies."),
            "Urok Doomhowl": _c("Event at the tribute pile: ogre waves, use the pike every 30 seconds to kill one. "
                                "Then let the tank take Urok.", "Intimidating Roar fears."),
            "Quartermaster Zigris": _c("Spread out for Stun Bomb."),
            "Halycon": _c("Kill the pups first. Gizrul comes straight after, so be ready."),
            "Gizrul the Slavener": _c("Eat and drink before him if you can.", "Enrage; Infected Bite.",
                                      tank="Defensive cooldowns for the enrage."),
            "Ghok Bashguud": _c("Rare; control his two adds and burn him."),
            "Burning Felguard": _c("Rare from a warlock's portal; tank and spank."),
            "Overlord Wyrmthalak": _c("Tank him against the wall behind his spot; adds at 50%: control them or taunt them.",
                                      "Cleave; Sweeping Slam.", melee="Stay behind him."),
        },
    },
    "Upper Blackrock Spire": {
        "sources": _w("upper-blackrock-spire"),
        "general": ("10-player. The door left of the Lower Spire portal needs one Seal of Ascension. Emberseer, "
                    "Solakar's hatchery, Rend and Gyth, The Beast, then General Drakkisath."),
        "trash": "Stealthed Blackhand Assassins may lurk near The Beast.",
        "bosses": {
            "Pyroguard Emberseer": _c("Three or more click the altar; AoE the Incarcerators, then him.", "Fire Nova.",
                                      ranged="Stay out of Fire Nova."),
            "Solakar Flamewreath": _c("Hatchery event: kill the adds, then him.", "War Stomp.",
                                      tank="Tank against the spawn wall and grab adds."),
            "Jed Runewatcher": _c("Rare; tank and spank against a wall."),
            "Goraluk Anvilcrack": _c("Optional; Backhand stuns the tank, so an off-tank taunts."),
            "Gyth": _c("Rend's mount: main tank holds Gyth, kill Gyth first.", "Acid Breath; Flame Breath.",
                       melee="Stay behind."),
            "Warchief Rend Blackhand": _c("Off-tank holds him until Gyth dies.", "Whirlwind; Thunderclap."),
            "The Beast": _c("Back to a wall; heal whoever it charges.", "Charge; Flamebreak; Fear.",
                            ranged="Maximum range."),
            "Lord Valthalak": _c("Brazier of Beckoning in The Beast's room. Kill the channeling adds at once.",
                                 "Shadow Bolt Volley from 40%.", tank="Save cooldowns for the last 20%."),
            "General Drakkisath": _c("Hardest fight: one tank per guard, kill the guards, then him. Off-tank taunts after "
                                     "Conflagration, or one player kites him.",
                                     "Flame Breath; Cleave; Conflagration; Thunderclap.", ranged="Maximum range."),
        },
    },
})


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


# Role advice per boss, in our own words from the listed abilities and the
# credited guides. Fills only fields a card above leaves empty.
def _r(tank="", melee="", ranged="", healer="", abilities=""):
    return {k: v for k, v in (("tank", tank), ("melee", melee), ("ranged", ranged),
                              ("healer", healer), ("abilities", abilities)) if v}



ROLE_TIPS = {
    "Excavation Site: Wetlands": {
        "Highland Horror": _r(
            tank="Pull it away from the hut so nothing else joins; keep it facing you.",
            ranged="Save an interrupt or stun for Wild Regeneration if melee are rooted.",
            healer="Light damage; heal the tank through roots and watch for the heal being missed."),
    },
    "Barrow Deeps": {
        "Del'lynar Songwood": _r(
            tank="Untested: keep him still between Inexorable Advance jumps and pick him up quickly after each teleport.",
            melee="Untested: leave him at once when you're marked by Runic Tempest, and step out of every mana pool.",
            ranged="Untested: spread at least 5 yards apart; one player soaks each orb charge, never the same player twice."),
        "Ravus and Darlissa": _r(
            tank="Untested: each tank holds one boss; damage is shared, so keep them apart and even.",
            melee="Untested: split evenly between bosses so neither gains 7 followers; cancel Primal Attraction by moving away.",
            ranged="Untested: watch your follower count and swap targets to keep both sides under 7.",
            healer="Untested: healers split across both sides; Love Crazed players will need extra healing."),
        "Sonya Darkhallow": _r(
            tank="Untested: move her out of Shadow Barrage pools so the floor stays clear.",
            melee="Untested: step back during Fan of Knives and return after.",
            ranged="Untested: stay spread and away from her; move out of ambush spots."),
    },
    "Ragefire Chasm": {
        "Oggleflint": _r(
            melee="Stand behind him, never beside the tank.",
            ranged="Easy fight; kill any troggs that join first.",
            healer="Only the tank takes damage; watch anyone caught by Cleave."),
        "Jergosh the Invoker": _r(
            tank="Pull his two adds to you too; dispel or ignore his curse.",
            melee="Focus Jergosh first, then the adds.",
            ranged="Focus Jergosh; casters may need to remove Curse of Weakness from the tank."),
        "Bazzalan": _r(
            tank="Grab both adds early so they don't run to the healer.",
            melee="All damage on Bazzalan, then clean up the adds.",
            ranged="All damage on Bazzalan; cure poison if you can."),
    },
    "Hall of Thanes": {
        "Faldrim Anvilmar": _r(
            tank="Wait for his patrol to come to the cleared spot, then pull him alone.",
            melee="Interrupt Mind Blast when you can.",
            ranged="Interrupt Mind Blast; remove the curse if you can.",
            healer="Mind Blast hits hard on whoever has threat; keep the tank high."),
        "Plunder": _r(
            melee="Stay behind it so you're never the one knocked back.",
            ranged="Keep your distance and keep damage steady.",
            healer="Knock Away resets the tank; watch threat on yourself after each knock."),
    },
    "Wailing Caverns": {
        "Lady Anacondra": _r(
            tank="Take her away from her patrol; Lightning Bolt hits you, so use defensive cooldowns early.",
            melee="Stop attacking while Thorns Aura is up, or take the damage only if you're healthy.",
            ranged="You do most of the damage; interrupt Healing Touch and Sleep.",
            healer="Sleep can hit you: stand well back and keep the tank topped up."),
        "Kresh": _r(
            tank="Keep him facing away; Bite is his only threat.",
            melee="Spells and nature damage work better than physical hits on his armour.",
            ranged="Easy fight: just keep damage up.",
            healer="Steady healing on the tank only."),
        "Lord Cobrahn": _r(
            tank="Pick up the pythons as they arrive; he hits harder in serpent form.",
            melee="Interrupt Druid's Slumber first, then Healing Touch.",
            ranged="Kill the pythons, then back on Cobrahn; interrupt casts.",
            ),
        "Lord Pythas": _r(
            tank="Pick up the Druid and Shambler adds; move away from the group when he uses Thunderclap.",
            melee="Kill or stun the Druid, then Pythas.",
            ranged="Kill the Druid first; interrupt Healing Touch on the adds.",
            healer="Thunderclap slows everyone nearby; stand out of it."),
        "Skum": _r(
            tank="Tank him on the shore if you can so ranged aren't standing in water.",
            melee="Spread out round him; Chained Bolt jumps between players close together.",
            ranged="Stay spread at least 10 yards apart.",
            healer="Spread out yourself; Chained Bolt hurts everyone it touches."),
        "Lord Serpentis": _r(
            tank="Pick up both Druid adds as they come.",
            melee="Kill the Druids first, then Serpentis; interrupt Healing Touch.",
            ranged="Druids first; keep interrupts ready for heals.",
            healer="Lightning Bolt and Sleep can hit you; stand back and out of line of sight between casts."),
        "Verdan the Everliving": _r(
            tank="Use your defensive cooldowns; he hits very hard.",
            melee="Stand behind him; you can't dodge Grasping Vines.",
            ranged="Stay back; the vines root and damage everyone.",
            ),
        "Mutanus the Devourer": _r(
            tank="Face him away; get back to him quickly after his fear.",
            melee="Spread out so Thundercrack doesn't stun everyone.",
            ranged="Stay spread; break anyone controlled by Naralex's Nightmare.",
            healer="Fear and sleep can stop you healing: stand back, and use fear-immunity if you have it."),
        "Deviate Faerie Dragon": _r(
            abilities="Arcane Explosion around itself; a sleep on a nearby player.",
            tank="Hold it still; nearby Druids join, so pull it alone.",
            melee="Expect arcane damage around it; back off if you're low.",
            ranged="Kill the Druids first; interrupt Druid's Slumber.",
            healer="Sleep can target you; stand back from the dragon."),
    },
    "Ruins of Lordaeron": {
        "Witherfang": _r(
            tank="Wait until his patrol is clear before pulling; pick up his two adds.",
            melee="Witherfang first, then his adds.",
            ranged="Witherfang first; cure poison on the tank if you can.",
            healer="Leech Poison drains the tank; cure it or heal through it."),
        "Viktor the Vile": _r(
            tank="Gather each wave on you; you have little time between waves.",
            melee="Kill each wave fast before the next one comes.",
            ranged="Use area damage on the waves; save cooldowns for Viktor.",
            ),
        "The Abandoned": _r(
            tank="Keep him still; break free of Frost Nova and pick him back up.",
            ranged="Stun or interrupt Life Drain; stay out of Frost Nova range.",
            healer="Life Drain on the tank hurts: be ready for big heals."),
        "Bjork": _r(
            tank="Pull him well away from the ghouls.",
            melee="Easy fight; keep hitting through his shield.",
            ranged="Pause spells for 3 seconds while Anti-Magic Shield is up.",
            healer="Light damage; easy fight."),
        "Rath'mael": _r(
            tank="Move him out of Flamestrike every time; never tank in fire.",
            melee="Stun his casts; leave any fire on the floor.",
            ranged="Interrupt or stun Flamestrike when you can.",
            healer="Fire damage on everyone standing in it; call it out."),
    },
    "The Deadmines": {
        "Rhahk'Zor": _r(
            tank="Pull him to the corridor so his Watchmen come one at a time.",
            melee="Focus Rhahk'Zor; Slam stuns, so don't stand in front.",
            ranged="Crowd-control a Watchman if you can, then help on the boss.",
            healer="Slam stuns the tank; heal through the stun."),
        "Miner Johnson": _r(
            tank="Pull him and keep the miners on you.",
            melee="Kill Johnson first, then the miners.",
            ranged="Kill Johnson first; he's a quick fight.",
            healer="Pierce Armor makes the tank take more damage; heal ahead of it."),
        "Sneed's Shredder": _r(
            tank="Clear the room first; keep the Shredder facing away and stay close after its fear.",
            melee="Use a fear ward or tremor totem if you have one.",
            ranged="Keep steady damage; kill the Shredder to bring Sneed out.",
            healer="Terrify scatters people; don't fear into other packs."),
        "Sneed": _r(
            tank="Pick Sneed up the moment he jumps out of the Shredder.",
            melee="Expect a disarm if you get top threat; keep hitting with what you have.",
            ranged="Easy kill; finish him fast.",
            healer="Light damage; easy fight."),
        "Gilnid": _r(
            tank="Pick up the goblin workers that come in.",
            melee="Gilnid first; Blessing of Freedom clears his slow.",
            ranged="Gilnid first, then the workers.",
            healer="Molten Metal slows and burns; heal the tank and anyone slowed."),
        "Mr. Smite": _r(
            tank="Pick up both Blackguards; expect stuns as he swaps weapons.",
            melee="Kill both Blackguards before him.",
            ranged="Blackguards first, then Smite.",
            healer="Save mana for his weapon swaps: the stun lets the Blackguards hit hard."),
        "Captain Greenskin": _r(
            tank="Pull Greenskin and his adds to you; face him away from the group for Cleave.",
            melee="Stand behind him; kill the Companion first.",
            ranged="Kill the low-health Companion, then Greenskin.",
            healer="Poisoned Harpoon stacks on the tank; cure or heal through it."),
        "Edwin VanCleef": _r(
            tank="Grab both Blackguards; at 50% expect two more.",
            melee="Kill the first two Blackguards fast; save a stun for 50%.",
            ranged="Blackguards first, then VanCleef.",
            healer="Thrash spikes the tank; keep them topped up."),
        "Cookie": _r(
            tank="Clear the trash first; pull Cookie alone.",
            melee="Interrupt Cookie's Cooking.",
            ranged="Interrupt Cookie's Cooking.",
            healer="Acid Splash ticks on the tank; heal or cure it."),
    },
}


def _apply_role_tips():
    for instance, bosses in ROLE_TIPS.items():
        cards = STRATEGIES.get(instance, {}).get("bosses", {})
        for boss, tips in bosses.items():
            card = cards.get(boss)
            if card is None:
                continue
            if isinstance(card, str):
                card = cards[boss] = {"summary": card}
            for field, text in tips.items():
                if not card.get(field):
                    card[field] = text


ROLE_TIPS.update({
    "Shadowfang Keep": {
        "Rethilgore": _r(
            tank="Pick up the adds with him; Soul Drain stuns you, so the healer must keep up.",
            melee="Adds first, then Rethilgore; stun him when you can.",
            ranged="Adds first, then the boss.",
            healer="Soul Drain stuns and drains the tank; heal through it."),
        "Razorclaw the Butcher": _r(
            tank="Gather his adds; Butcher Drain takes your rage or mana.",
            melee="Adds first, then Razorclaw.",
            ranged="Adds first, then the boss.",
            healer="A short fight; keep the tank topped up."),
        "Baron Silverlaine": _r(
            tank="Pull him in his room so no extra adds join; use cooldowns during Veil of Shadow.",
            melee="Burn him; dispel Veil of Shadow if you can.",
            ranged="Dispel Veil of Shadow if you can; otherwise just burn him."),
        "Commander Springvale": _r(
            tank="Pick up the Wailing Guardsman; expect a Hammer of Justice stun.",
            melee="Kill the Guardsman first, then interrupt Holy Light every time.",
            ranged="Interrupt Holy Light; wait out his Divine Shield.",
            healer="Hammer of Justice stuns the tank; heal through it."),
        "Odo the Blindwatcher": _r(
            melee="Kill the two bats first; they disarm and cleave.",
            ranged="Bats first, then burn Odo before Howling Rage builds up.",
            healer="Damage rises the longer he lives; spend mana freely near the end."),
        "Deathsworn Captain": _r(
            tank="Face him away for Cleave; pull him alone.",
            melee="Stand behind him; Hamstring only slows you.",
            ranged="Easy for ranged; keep damage up.",
            healer="Steady damage on the tank; watch anyone caught by Cleave."),
        "Fenrus the Devourer": _r(
            tank="Keep him facing away; cure Toxic Saliva or call for it.",
            melee="Easy fight; keep hitting.",
            ranged="Cure poison if you can.",
            healer="Toxic Saliva is a poison; cure it if you can."),
        "Wolf Master Nandos": _r(
            tank="Pick up each summoned worg or horror as it comes.",
            melee="Kill his summons first, then Nandos.",
            ranged="Summons first, then Nandos.",
            healer="Short fight; adds can turn to you, so stand near the tank."),
        "Archmage Arugal": _r(
            melee="Crowd-control or slow the player he mind-controls; don't kill them.",
            ranged="Stay in line of sight of the tank after each Shadow Port; spread out of Thundershock.",
            healer="Void Bolt hits the tank very hard; break line of sight to it if you can."),
    },
    "Blackfathom Deeps": {
        "Ghamoo-ra": _r(
            tank="Use Sunder Armor or Faerie Fire; keep him still.",
            melee="Stand behind him; Trample hits around him.",
            ranged="Spells do better than physical hits on his armour.",
            healer="Light damage; heal melee hit by Trample."),
        "Lady Sarevess": _r(
            melee="Crowd-control or kill her adds first; stay behind her.",
            ranged="Stay out of her front; Frost Nova and Slow hit close players.",
            healer="Forked Lightning hits everyone in front of her; stand to the side."),
        "Gelihast": _r(
            tank="Clear the murlocs in small pulls first; Net roots you, so taunt after.",
            melee="Netted players can still hit; keep damage up.",
            ranged="Easy fight once the murlocs are gone.",
            healer="Light damage; keep the tank topped up."),
        "Old Serra'kis": _r(
            abilities="Nothing special; a melee hitter you fight underwater.",
            tank="Pull it to where your group can breathe or has water breathing.",
            melee="Watch your breath bar.",
            ranged="Watch your breath bar.",
            healer="Easy fight; watch everyone's breath."),
        "Twilight Lord Kelris": _r(
            tank="Clear the room, then pull him to you; Mind Blast hits hard.",
            melee="Interrupt Mind Blast.",
            ranged="Interrupt Mind Blast; break Sleep on the healer if you can.",
            healer="Sleep often targets you; stand back and have someone ready to wake you."),
        "Aku'mai": _r(
            tank="Move her out of Poison Cloud; use cooldowns during Frenzied Rage.",
            melee="Move out of Poison Cloud at once.",
            ranged="Light the braziers one at a time; stay out of Poison Cloud."),
    },
    "The Stockade": {
        "Targorr the Dread": _r(
            tank="Use a cooldown when he enrages at 20%.",
            melee="Save burst for the last 20%.",
            ranged="Save burst for the last 20%.",
            healer="Big damage after 20%; save mana for it."),
        "Dextren Ward": _r(
            tank="Pull him to a spot with no other cells nearby; Tremor Totem helps.",
            melee="Fear can run you into other cells; stand back when he shouts.",
            ranged="Stay out of his fear range.",
            healer="Stand well back so you aren't feared."),
        "Kam Deepfury": _r(
            tank="Expect Shield Slam stuns; he blocks a lot.",
            melee="Keep steady damage; he blocks hits from the front.",
            ranged="Easy for ranged; keep damage up.",
            healer="Heal through his stuns on the tank."),
        "Hamhock": _r(
            tank="Gather his adds; stun and slow him.",
            melee="Spread out for Chain Lightning; dispel Bloodlust if you can.",
            ranged="Spread out; interrupt Chain Lightning.",
            healer="Chain Lightning hits several players; stay spread."),
        "Bazil Thredd": _r(
            tank="If Smoke Bomb stuns you, taunt him back at once.",
            melee="Expect to be stunned; keep threat low.",
            ranged="Stay back from Smoke Bomb.",
            healer="Stay back; he turns on the next player when the tank is stunned."),
        "Bruegal Ironknuckle": _r(
            abilities="Nothing special; a hard-hitting melee rare.",
            tank="Pull him alone.",
            melee="Easy fight.",
            ranged="Easy fight.",
            healer="Steady healing on the tank."),
    },
    "City of Dalaran": {
        "Atrexis the Grave Knight": _r(
            tank="Clear the necromancers first; pick up his raised dead.",
            melee="Kill his first adds, then Atrexis.",
            ranged="Adds first, then the boss.",
            healer="Thrash spikes the tank; Disarm lowers their threat."),
        "Arcane Anomaly": _r(
            tank="Hold it still; Arcane Bolt hits you.",
            melee="Watch the Focal Blast beam and step out of its path.",
            ranged="Watch the beam's sweep and keep moving out of it.",
            healer="The beam can catch the whole group; heal anyone it hits."),
        "Fel Ancient": _r(
            tank="Move it out of Fel Timbers pools.",
            melee="Leave pools; free rooted players if you can.",
            ranged="Leave pools; dispel Entangle.",
            healer="Rooted players in pools take heavy damage; heal them first."),
        "Unstable Sentinel": _r(
            tank="Face it away from the group for Arcing Smash.",
            melee="Stun its casts; step out before Malfunction.",
            ranged="Stay 25 yards away for Malfunction."),
        "Mana Devourer": _r(
            tank="Clear the room first; Drain Vitality drains you.",
            melee="Burn it fast.",
            ranged="Burn it fast; Debilitate drains your mana.",
            healer="Debilitate drains your mana; drink before the pull."),
        "Arcanic Enigma": _r(
            tank="Pick up the Manalings as they appear.",
            melee="Kill or stun Mana Phantoms at once.",
            ranged="Dispel Polymorph; stay out of its silence.",
            healer="Dispel Polymorph quickly; stay out of the silence."),
        "Lyn the Ignored": _r(
            tank="Pick up her raised dead.",
            melee="Interrupt Shadow Bolt Volley.",
            ranged="Interrupt the volley; decurse Curse of Thorns.",
            healer="The volley hits everyone; decurse the tank."),
        "Shade of the Archmage": _r(
            tank="Arcane Bolt hits you; move off the Bounding Mana spot.",
            melee="Step back out of Arcane Explosion; burn him during Evocation.",
            ranged="Watch for the sphere; burn during Evocation.",
            healer="Mass Polymorph stops you healing; top everyone up before he runs dry."),
    },
    "Gnomeregan": {
        "Grubbis": _r(
            abilities="Grubbis hits the tank; his pet Chomper attacks alongside him.",
            melee="Kill Chomper first.",
            ranged="Chomper first, then Grubbis.",
            healer="Steady damage on the tank; heal anyone the pet bites."),
        "Viscous Fallout": _r(
            abilities="Nothing special; a radiation ooze that doesn't take frost damage.",
            tank="Tank and spank.",
            melee="Easy fight.",
            ranged="Frost does nothing; use other schools.",
            healer="Easy fight."),
        "Electrocutioner 6000": _r(
            tank="Tank at the edge of melee range.",
            melee="Spread out so Chain Bolt can't jump.",
            ranged="Stay spread 10 yards apart."),
        "Crowd Pummeler 9-60": _r(
            tank="Tank against a wall, away from the healer.",
            melee="Stay behind it; Arcing Smash hits anyone close.",
            ranged="Stay at maximum range.",
            healer="Stand far back from it."),
        "Dark Iron Ambassador": _r(
            abilities="Fireball on the tank; summons Burning Servants.",
            tank="Tank him away from the servants' spawn.",
            melee="Kill each Burning Servant as it appears.",
            ranged="Interrupt Fireball; kill the servants.",
            healer="Fire damage spikes; heal through it."),
    },
    "Razorfen Kraul": {
        "Roogug": _r(
            tank="Gather the adds; pick up the Stone Rumbler.",
            melee="Kill the skull-marked Seer first.",
            ranged="Seer first, then Roogug.",
            healer="Wait a moment before your first heal so the tank builds threat."),
        "Aggem Thorncurse": _r(
            tank="Taunt the boar spirits off the healers.",
            melee="Switch to each boar spirit as it appears.",
            ranged="Kill the boar spirits; they have low health.",
            healer="Boar spirits go for healers; stand near the tank."),
        "Overlord Ramtusk": _r(
            tank="Pull his two Spearhides away from casters.",
            melee="Skull Ramtusk; step out when the Spearhides spin.",
            ranged="Stay back from the Spearhides' Whirling Barrage.",
            healer="Stand away from the Spearhides."),
        "Earthcaller Halmgar": _r(
            tank="Banish or pick up the Rumbler.",
            melee="Kill totems fast.",
            ranged="Interrupt Lightning Bolt.",
            healer="Light damage; heal the tank through Lightning Bolt."),
        "Agathelos the Raging": _r(
            tank="Kill the seal guards first; stay in melee range for Rushing Charge.",
            melee="Keep hitting him when he feigns death.",
            ranged="Stay close enough so his charge doesn't target you."),
        "Blind Hunter": _r(
            tank="Kill nearby bats first; expect stuns.",
            melee="Easy fight; kill the bats first.",
            ranged="Stay away from his Sonic Burst silence."),
        "Charlga Razorflank": _r(
            melee="Stand behind her; her Purity removes your debuffs.",
            ranged="Spread for Chain Bolt; don't waste damage over time.",
            healer="Chain Bolt hits several players; stay spread."),
    },
})


ROLE_TIPS.update({
    "Scarlet Monastery: Graveyard": {
        "Interrogator Vishas": _r(
            abilities="Shadow Word: Pain on his target; Crusaders with him.",
            tank="Pick up his Crusaders as he calls them.",
            melee="Crusaders first, then Vishas.",
            ranged="Crusaders first; dispel Shadow Word: Pain.",
            healer="Dispel Shadow Word: Pain if you can."),
        "Ironspine": _r(
            abilities="Poison Cloud on the ground; Curse of Weakness.",
            tank="Drag him out of his poison clouds.",
            melee="Follow him out of the clouds.",
            ranged="Decurse Curse of Weakness.",
            healer="Heal anyone standing in a cloud; decurse the tank."),
        "Fallen Champion": _r(
            abilities="Cleave on whoever stands in front.",
            tank="Face him away from the group.",
            melee="Stand behind him.",
            ranged="Easy fight.",
            healer="Steady damage on the tank only."),
        "Azshir the Sleepless": _r(
            tank="Clear the adds first; be ready to regain him after his fear.",
            melee="Interrupt Soul Siphon.",
            ranged="Interrupt Soul Siphon; heal or dispel Call of the Grave before it ends.",
            healer="Call of the Grave hurts when it ends; top up whoever has it."),
        "Bloodmage Thalnos": _r(
            tank="Hold him in place; the others stay back.",
            ranged="Stay back and run out of Flame Spike.",
            healer="Flame Shock and Shadow Bolt hit hard; stay back from Flame Spike."),
    },
    "Scarlet Monastery: Library": {
        "Houndmaster Loksey": _r(
            tank="Gather all three hounds on you.",
            melee="Hounds first, then Loksey.",
            ranged="Purge or dispel Bloodlust."),
        "Arcanist Doan": _r(
            tank="Keep him in the middle; when he starts Detonation, run to a wall.",
            melee="Leave him as soon as he starts Detonation.",
            ranged="Stay 30 yards out so his Polymorph can't reach you.",
            healer="Detonation can kill; get everyone away, then heal up."),
    },
    "Scarlet Monastery: Cathedral": {
        "High Inquisitor Fairbanks": _r(
            tank="He dispels your buffs often; re-buff between casts.",
            melee="Interrupt his self-heal when he's low.",
            ranged="Interrupt his casts.",
            healer="Short fight; watch the tank after each Dispel Magic."),
        "Scarlet Commander Mograine": _r(
            abilities="Crusader Strike, Hammer of Justice, Divine Shield and Lay on Hands; Whitemane raises him.",
            tank="Pick him up again the moment Whitemane raises him.",
            melee="Burn him in phase one; interrupt Whitemane after.",
            ranged="Save cooldowns for phase two.",
            healer="Save mana: phase two with both bosses is the hard part."),
        "High Inquisitor Whitemane": _r(
            abilities="Holy Smite, Heal, Power Word: Shield, Deep Sleep (sleeps everyone) and a resurrection of Mograine.",
            tank="Grab threat on her fast as she joins.",
            melee="Interrupt Heal; burn her after Mograine is down again.",
            ranged="Interrupt her heals; dispel her shield."),
    },
    "Razorfen Downs": {
        "Tuten'kash": _r(
            tank="Face him away so Web Spray hits only you.",
            melee="Stand behind him.",
            ranged="Decurse the tank.",
            healer="Cure Virulent Poison; decurse Curse of Tuten'kash."),
        "Plaguemaw the Rotting": _r(
            abilities="A melee boss at the end of the escort; nature damage around him.",
            tank="Keep adds off Belnistrasz; he can't be healed.",
            melee="Kill adds hitting Belnistrasz, then Plaguemaw.",
            ranged="Watch the NPC's health; switch to anything attacking him.",
            healer="Heal the group; Belnistrasz can't be healed."),
        "Mordresh Fire Eye": _r(
            tank="Gather his skeletons; then pick up Mordresh.",
            melee="Use area damage on skeletons, then interrupt Fireball.",
            ranged="Interrupt Fireball; step out of Fire Nova."),
        "Ragglesnout": _r(
            tank="Pull him alone.",
            melee="Interrupt Heal and Shadow Bolt.",
            ranged="Interrupt Heal; control any player under Dominate Mind.",
            healer="Shadow Bolt hits hard; heal the tank."),
        "Glutton": _r(
            tank="Face him away; move him out of Disease Cloud.",
            melee="Stay out of Disease Cloud.",
            ranged="Easy fight; save burst for the enrage."),
        "Amnennar the Coldbringer": _r(
            tank="Face him toward his tent.",
            melee="Stack behind him so the knockback doesn't throw you.",
            ranged="Kill the Frost Spectres when they spawn.",
            healer="Frost Nova roots; heal through Amnennar's Wrath."),
    },
    "The Drowned City": {
        "Zul'Alai": _r(
            tank="Move him out after Monstrous Slam; use cooldowns from 30%.",
            melee="Step out before Monstrous Slam.",
            ranged="Dispel Rotted Strike; burn him from 30%.",
            healer="Undying Oath at 30% makes him hit faster; save mana."),
        "Var'Taka": _r(
            tank="Keep him facing away so only you take Cleave.",
            melee="If Harpoon pulls you in, run out of the cleave.",
            ranged="Interrupt or control his two Priestesses.",
            healer="Harpooned players can be cleaved; heal them first."),
        "Captain Dreadrise": _r(
            tank="Keep him steady; the group breaks bubbles.",
            melee="Break Embrine bubbles on trapped players.",
            ranged="Interrupt Waterbolt Volley; break bubbles.",
            healer="Trapped players drown; heal them as the bubble breaks."),
        "Deathless Marrow": _r(
            tank="Pick up each wave of naga adds, Guardians first.",
            ranged="Kill several adds to build your damage bonus, then burn it.",
            healer="Bloodbolt hits hard; save mana for the burn."),
        "Gill": _r(
            abilities="Throws dynamite at the group.",
            tank="Keep him in place.",
            melee="Spread out round him.",
            ranged="Stay spread.",
            healer="Dynamite hits clumped players; stay spread."),
        "Umbra": _r(
            abilities="Comes with five murlocs whose hits cause bleeds.",
            tank="Gather the murlocs on you.",
            melee="Use area damage on the murlocs.",
            ranged="Murlocs first, then Umbra.",
            healer="Bleeds stack on the tank; heal through them."),
        "Min'loth the Serpent": _r(
            tank="In serpent form, keep him still and ready for fear.",
            melee="Burn the troll form fast.",
            ranged="Cleanse the poison volley in serpent form.",
            healer="Poison Bolt Volley hits everyone; cleanse or heal through it."),
    },
    "Krol'dok Stronghold": {
        "Slavecrusher Grox": _r(
            abilities="Calls prisoners to fight; sometimes stuns the tank.",
            tank="Clear the area first; pick up the prisoners.",
            melee="Prisoners first, then Grox.",
            ranged="Prisoners first, then Grox.",
            healer="Heal the tank through stuns."),
        "Twilight Commander Zarmok": _r(
            tank="Pull him alone; Rending Whirl hurts everyone near him.",
            melee="Step out during Rending Whirl.",
            ranged="Watch for his random charges.",
            healer="Rending Whirl damage builds over time; heal melee."),
        "War Handler Ashka": _r(
            tank="Clear the peons; pick up the wolves when they go for others.",
            melee="Kill Snarlfang and Terrorhowl first.",
            ranged="Wolves first; slow them if they chase you.",
            healer="Command: Kill! sends wolves at random players; be ready for fear."),
        "Nar'gurk": _r(
            tank="Pick up his casters if you can.",
            melee="Kill or control his casters first.",
            ranged="Break Convert on charmed players.",
            healer="Area damage hits everyone; heal charmed players once freed."),
        "Bossman Toof": _r(
            abilities="Brutes keep arriving from the first bridge onward.",
            tank="Keep moving and gather brutes as they come.",
            melee="Area damage on brutes; keep moving.",
            ranged="Area damage on brutes.",
            healer="Save mana: this is an endurance run."),
        "Overlord Mugg": _r(
            tank="Control or kill his two Centurions; pick him up after each leap.",
            melee="Centurions first, then burn Mugg.",
            ranged="Spread out for his leaps.",
            healer="He hits harder as his health drops; save mana for the end."),
    },
})


ROLE_TIPS.update({
    "Uldaman": {
        "Revelosh": _r(
            abilities="Chain Lightning and Lightning Bolt; two adds.",
            tank="Pick up both adds.",
            melee="Adds first, then interrupt Revelosh.",
            ranged="Interrupt Chain Lightning; spread out.",
            healer="Spread out from other healers so the lightning can't jump."),
        "The Lost Dwarves": _r(
            tank="Gather all three; keep Olaf's Shield Slam stun in mind.",
            melee="Kill Eric, then Olaf, then Baelog.",
            ranged="Crowd-control Baelog until last.",
            healer="Eric charges at random; heal whoever he hits."),
        "Ironaya": _r(
            tank="Face her away; Arcing Smash knocks you back, so keep a wall behind you.",
            melee="Stand behind her.",
            ranged="Don't use damage over time; she's immune.",
            healer="Expect knockbacks; stand clear of her front."),
        "Obsidian Sentinel": _r(
            tank="Pick up the shards it summons at 66% and 33%.",
            melee="Kill the shards, then go back to it.",
            ranged="Shards first; damage over time does nothing to it.",
            healer="Shards add damage on the tank; heal through them."),
        "Ancient Stone Keeper": _r(
            tank="Keep it in place; Sand Storms slow and silence.",
            melee="Step out of Sand Storms.",
            ranged="Stay at maximum range; no damage over time.",
            healer="Stay at maximum range to avoid the silence."),
        "Galgann Firehammer": _r(
            tank="A second tank takes one Geologist away.",
            melee="Kill the Geologists first.",
            ranged="Dispel Amplify Flames.",
            healer="Amplify Flames raises fire damage; dispel it."),
        "Grimlok": _r(
            tank="Tank him against a wall.",
            melee="Kill the Basilisk first, or control it.",
            ranged="Control his adds.",
            healer="The Basilisk can stun you; stand back."),
        "Archaedas": _r(
            tank="Kite him up the ramps; pick up guardians as they wake.",
            melee="Kill the guardians before him; step out of Ground Tremor.",
            ranged="At 20% the four elites die with him: burn him."),
    },
    "Zul'Farrak": {
        "Theka the Martyr": _r(
            tank="Keep him still; stun him near 30%.",
            melee="Stop attacking during the transform unless you deal magic damage.",
            ranged="Only spells hurt him while transformed (not shadow).",
            healer="Dispel Fevered Plague."),
        "Antu'sul": _r(
            tank="Pull him out of his cave; pick up the broodlings.",
            melee="Kill totems and adds, then interrupt his heals.",
            ranged="Interrupt his heals.",
            healer="Adds can hit you; stay near the tank."),
        "Witch Doctor Zum'rah": _r(
            abilities="Shadow Bolt, Shadow Bolt Volley, healing totems; raises zombies.",
            tank="Gather the zombies first.",
            melee="One physical damage dealer kills the totems.",
            ranged="Interrupt Shadow Bolt."),
        "Nekrum Gutchewer": _r(
            abilities="A melee hitter; Sezz'ziz heals him.",
            tank="Tank both bosses.",
            melee="Kill Nekrum first.",
            ranged="Interrupt Sezz'ziz's heals on Nekrum.",
            healer="Short burst of damage; keep the tank up."),
        "Shadowpriest Sezz'ziz": _r(
            tank="Pick him up after Nekrum; Psychic Scream fears.",
            melee="Stun and interrupt his heals.",
            ranged="Interrupt his heals."),
        "Sergeant Bly": _r(
            abilities="Bly and his crew: Murta heals, Oro casts, Raven stealths and stabs.",
            tank="Gather the crew on you.",
            melee="Kill Murta, then Oro, then Raven, then Bly.",
            ranged="Interrupt Murta's heals.",
            healer="Many enemies at once; save mana."),
        "Hydromancer Velratha": _r(
            abilities="Frost spells and healing totems.",
            tank="Clear the area first.",
            melee="Kill totems as they appear.",
            ranged="Interrupt her.",
            healer="Frost damage on the tank; easy fight."),
        "Gahz'rilla": _r(
            tank="Tank in the pool or with the group wedged under the ruin.",
            melee="Stand where the slam can't throw you far.",
            ranged="Stand under the ruin to avoid fall damage."),
        "Zerillis": _r(
            abilities="A melee rare with a few adds.",
            tank="Pull him round a corner to a safe spot.",
            melee="Easy fight.",
            ranged="Easy fight.",
            healer="Steady damage on the tank."),
        "Sandarr Dunereaver": _r(
            abilities="A melee rare with a few adds.",
            tank="Pull him alone.",
            melee="Easy fight.",
            ranged="Easy fight.",
            healer="Steady damage on the tank."),
        "Dustwraith": _r(
            abilities="A rare with adds.",
            tank="Pick up his adds.",
            melee="Focus Dustwraith.",
            ranged="Control his adds.",
            healer="Steady damage on the tank."),
        "Ruuzlu": _r(
            abilities="Ukorz's guard; a melee hitter.",
            tank="Pick up Ruuzlu and Ukorz together.",
            melee="Kill Ruuzlu first.",
            ranged="Ruuzlu first.",
            healer="Two bosses on the tank; heal steadily."),
        "Chief Ukorz Sandscalp": _r(
            tank="Face him toward a wall.",
            melee="Stay out of his front.",
            ranged="Easy fight once Ruuzlu is down.",
            healer="Stay out of melee range."),
    },
    "Alcaz Prison": {
        "Tidemistress Ca'zass": _r(
            abilities="Frostbolt Volley, Polymorph and Blizzard; two Enchantresses.",
            tank="Pick up both Enchantresses.",
            melee="Enchantresses first; interrupt Frostbolt Volley.",
            ranged="Interrupt Polymorph; move out of Blizzard.",
            healer="Frostbolt Volley hits everyone; dispel Polymorph."),
        "Overseer Wrex": _r(
            abilities="A melee hitter who patrols.",
            tank="Let him patrol away, clear the cells, then pull him alone.",
            melee="Easy fight once alone.",
            ranged="Easy fight once alone.",
            healer="Steady damage on the tank."),
        "Katerina the Cleaner": _r(
            abilities="Backstabs random players; two Chaplain priests.",
            tank="Pick up her Chaplains.",
            melee="Kill both Chaplains first.",
            ranged="Chaplains first; interrupt their heals.",
            healer="She backstabs random players lightly; heal them up."),
        "Blazeroar": _r(
            melee="Stay behind him once he becomes Blazeroar.",
            ranged="Interrupt Fireball; move out of Flamestrike.",
            healer="Bring fear protection; heal through the breath."),
        "The Questioner": _r(
            abilities="Drain Life; adds round him.",
            tank="Pick up the adds round him.",
            melee="Kill the adds, then interrupt Drain Life.",
            ranged="Interrupt Drain Life.",
            healer="Drain Life heals him; get it interrupted."),
    },
    "Maraudon": {
        "Noxxion": _r(
            abilities="Splits into smaller copies; poison.",
            tank="Pull it onto land; pick up the splits.",
            melee="Kill each split one at a time.",
            ranged="Splits first, then Noxxion.",
            healer="Cure poison if you can."),
        "Razorlash": _r(
            tank="Face it away.",
            melee="Stand behind it.",
            ranged="Easy fight.",
            healer="Puncture bleeds the tank; heal through it."),
        "Lord Vyletongue": _r(
            tank="Gather the group back on you after his Blink.",
            melee="Stack on the tank; kill Vyletongue first.",
            ranged="Control his two adds; restack after Blink.",
            healer="Smoke Bomb stuns; Multi-Shot hits several players."),
        "Meshlok the Harvester": _r(
            tank="Face it away.",
            melee="Expect War Stomp stuns.",
            ranged="Spread at maximum range.",
            healer="Stay at maximum range."),
        "Celebras the Cursed": _r(
            tank="Keep him in place; killing adds brings more.",
            melee="Focus Celebras.",
            ranged="Interrupt Twisted Tranquility.",
            healer="Entangling Roots holds players; heal them."),
        "Landslide": _r(
            tank="Tank against a wall for the knockback.",
            melee="Focus Landslide; Shardlings vanish when he dies.",
            ranged="Ignore the Shardlings."),
        "Tinkerer Gizlock": _r(
            tank="Face him away.",
            melee="Stand in melee range so he can't Shoot.",
            ranged="Stand in melee range when you can.",
            healer="Stand in melee range too; he shoots players at range."),
        "Rotgrip": _r(
            tank="Pull him to the surface; use cooldowns on Fatal Bite.",
            melee="Never pull threat off the tank.",
            ranged="Keep your threat low.",
            healer="Fatal Bite bleeds hard; keep heals going."),
        "Princess Theradras": _r(
            tank="Tank at the back of the platform; break her fear.",
            melee="Expect Dust Field to push you back.",
            ranged="Stay at maximum range.",
            healer="Stay at maximum range; fear protection helps."),
    },
})


_ALTAR = dict(
    tank="Pick each troll up quickly; they have low health and can be stunned.",
    melee="Stun and interrupt; they die fast.",
    ranged="Interrupt casts; each troll dies fast.",
    healer="Light damage; save mana for Jammal'an.")

ROLE_TIPS.update({
    "Sunken Temple": {
        "Altar Bosses": _r(abilities="Six trolls on the top ring, each with one trick (see each card).", **_ALTAR),
        "Gasher": _r(**_ALTAR),
        "Hukku": _r(**dict(_ALTAR, melee="Kill his pets, then him.")),
        "Loro": _r(**_ALTAR),
        "Mijan": _r(**dict(_ALTAR, melee="Kill the Healing Ward totem at once.")),
        "Zolo": _r(**dict(_ALTAR, ranged="Spread for Chain Lightning; kill the skeleton totems.")),
        "Zul'Lor": _r(**_ALTAR),
        "Atal'alarion": _r(
            tank="Tank him facing a wall so Sweeping Slam can't throw anyone off.",
            melee="Stay behind him; never in front.",
            healer="Heal through falls if someone is knocked off."),
        "Morphaz & Hazzas": _r(
            abilities="Two dragons: acid breath in front, tail sweep behind.",
            tank="Tank both against a wall, facing away.",
            melee="Stand at their sides.",
            ranged="Stay out of the front and back.",
            healer="Heal through the breath on the tank."),
        "Jammal'an the Prophet": _r(
            tank="Pick up Jammal'an after Ogom; Hex makes players berserk.",
            melee="Kill Ogom first; spread for Flamestrike.",
            ranged="Spread out; dispel Hex and Shadow Word: Pain.",
            healer="Dispel and decurse; heal anyone hexed."),
        "Ogom the Wretched": _r(
            abilities="Shadow Bolt, Shadow Word: Pain and Curse of Weakness.",
            tank="An off tank or strong damage dealer takes Ogom.",
            melee="Kill Ogom before Jammal'an.",
            ranged="Ogom first; dispel Shadow Word: Pain.",
            healer="Decurse Curse of Weakness."),
        "Dreamscythe & Weaver": _r(
            abilities="Two dragons: acid breath in front and a wing flap.",
            tank="Pull one at a time; tank against a wall facing away.",
            melee="Stand at its side.",
            ranged="Stay out of the front.",
            healer="Heal through the breath."),
        "Shade of Eranikus": _r(
            melee="Stand behind him; War Stomp stuns nearby.",
            ranged="Keep threat low; Deep Slumber hits the top-threat player.",
            healer="Stay back; heal the tank through Acid Breath."),
        "Avatar of Hakkar": _r(
            tank="Stack on the wall before the last brazier; pick him up as he spawns.",
            melee="Control mind-controlled players without killing them.",
            ranged="Dispel Shadow Word: Pain; decurse Curse of Tongues."),
    },
    "Blackmaw Hold": {
        "Impaan the Imprisoner": _r(
            abilities="Summons imps through the fight.",
            tank="Pick up imps as they appear.",
            melee="Kill imps as they appear.",
            ranged="Use area damage on imps.",
            healer="Imps add steady damage; heal through it."),
        "Bonesnout the Unbroken": _r(
            abilities="Four Ritualists each give him 25% resistance; a stomp stuns everyone close.",
            tank="Hold him while the group kills the Ritualists.",
            melee="Kill the Ritualists first; step out before his stomp.",
            ranged="Ritualists first.",
            healer="Stay away from his stomp."),
        "Withermaw": _r(
            tank="Grab the Flesh Maggots.",
            melee="Cure diseases if you can.",
            ranged="Maggots first.",
            healer="Bring fear and disease counters."),
        "Elder Shaman Bloodmane": _r(
            tank="Pick up both Feral Spirits.",
            melee="Kill the Devotees first.",
            ranged="Interrupt Chain Lightning.",
            healer="Purge strips your buffs; re-buff the tank."),
        "Blackmaw Behemoth": _r(
            tank="Pick up Clawbert and keep the Behemoth facing away.",
            melee="Kill Clawbert first.",
            ranged="Interrupt Bestial Roar and Thunder Roar.",
            healer="Thunder Roar stuns; heal through the spin."),
        "Unbound Spirit": _r(
            abilities="Spiders, wolves and bears come while you break three totems.",
            tank="Gather the beasts while totems are broken.",
            melee="Break the totems, then the spirit.",
            ranged="Area damage on the beasts.",
            healer="Long fight; save mana."),
        "Varrox Bleakhoof": _r(
            tank="Place him so the explosion and void zone hit few players.",
            melee="Spread out round him.",
            ranged="Stay spread.",
            healer="Heal the pulled player before it explodes."),
    },
    "Shaper's Terrace": {
        "Titanosaur": _r(
            tank="Clear the arena first; drop Tremor Totem if you can.",
            melee="Expect fear; come back after.",
            ranged="Expect fear; don't run into other packs.",
            healer="Fear protection makes this easy."),
        "Venomridge": _r(
            tank="Keep it still; heal through the poison.",
            melee="Cure poison if you can.",
            ranged="Cure poison if you can.",
            healer="Poison hits the whole party; cleanse or heal."),
        "Thunderhoof": _r(
            abilities="Lightning casts.",
            tank="Hold it in place.",
            melee="Interrupt its lightning.",
            ranged="Interrupt its lightning.",
            healer="Nature resistance helps."),
        "Direhorn Matriarch": _r(
            tank="Clear adds; hold her still.",
            melee="Stand at her side, never behind.",
            ranged="Spread out for her charges.",
            healer="Charges hit random players; heal them."),
        "Cinder": _r(
            abilities="Fire damage; fire elementals.",
            tank="Clear the fire elementals first.",
            melee="Easy fight once the elementals are dead.",
            ranged="Easy fight.",
            healer="Fire resistance helps."),
        "Bolt": _r(
            tank="Hold it in place.",
            melee="Stay spread.",
            ranged="Spread out so Chain Lightning can't jump.",
            healer="Stay spread from other healers."),
        "Snowtalon": _r(
            tank="Pull it out of the panel cave; face it away.",
            melee="Stand behind it; break out of Frost Nova.",
            ranged="Stay out of the front for Cone of Cold.",
            healer="Easy fight."),
        "Vitrix": _r(
            abilities="Very hard hits that can kill a group early on.",
            tank="Skip it if your group isn't geared.",
            melee="Placing the crystals is enough to go on.",
            ranged="Placing the crystals is enough to go on.",
            healer="Skip unless your group is geared."),
        "Izha'Rel and Tor'Rel": _r(
            abilities="Tor'Rel casts fire; Izha'Rel casts frost with Frost Armor; raptors come at low health.",
            tank="Pick up both; raptors join at low health.",
            melee="Kill Tor'Rel first.",
            ranged="Tor'Rel first, then Izha'Rel.",
            healer="Save mana for the raptors."),
        "Nanaya": _r(
            tank="Keep her still; she stuns around her.",
            melee="Step out before her area stun.",
            ranged="Move out of Blizzard; spread for Chain Lightning.",
            healer="Damage changes with each crystal; watch which."),
    },
    "Scholomance": {
        "Jandice Barov": _r(
            tank="Pick up the real Jandice after each illusion.",
            melee="Hit only the marked real one.",
            ranged="Decurse Curse of Blood; hit only the real one."),
        "Doctor Theolen Krastinov": _r(
            abilities="Rend and Backhand; enrages at half health.",
            melee="Save cooldowns for the enrage.",
            ranged="Burn him fast; cloth wearers stay out of melee.",
            healer="He can one-shot cloth: keep threat on the tank."),
        "Lorekeeper Polkelt": _r(
            abilities="Volatile Infection and Corrosive Acid; zombies that explode when they die.",
            tank="Gather the zombies away from the group.",
            melee="Back away from dying zombies.",
            ranged="Back away from dying adds.",
            healer="Cure disease; heal through acid."),
        "The Ravenian": _r(
            abilities="Trample, Cleave, Sunder Armor and Knock Away.",
            tank="Clear the room first; tank him against a wall.",
            melee="Stand behind him.",
            ranged="Easy fight.",
            healer="Knock Away can throw the tank into packs; clear first."),
        "Lord Alexei Barov": _r(
            tank="Hold him still; pick up his two adds.",
            melee="Burn Barov first, then his adds.",
            ranged="Burn Barov; decurse Veil of Shadow."),
        "Lady Illucia Barov": _r(
            tank="Hold her still.",
            melee="Crowd-control the controlled player.",
            ranged="Interrupt her.",
            healer="Easy fight apart from mind control."),
        "Instructor Malicia": _r(
            abilities="Corruption, Call of the Grave and heals.",
            tank="Clear her adds first.",
            melee="Interrupt her heals.",
            ranged="Interrupt her heals.",
            healer="She hits lightly; easy fight."),
        "Death Knight Darkreaver": _r(
            abilities="Four kinds of spirit, then Darkreaver himself: melee hits.",
            tank="Pick up each spirit, then Darkreaver.",
            melee="Help kill spirits once the paladin has judged them.",
            ranged="Tank and spank once the spirits are done.",
            healer="Keep the paladin alive."),
        "Kormok": _r(
            tank="Tank him in the middle; pick up the skeletons.",
            ranged="Area damage on the skeletons.",
            healer="Bone Shield reflects damage to melee; heal them."),
    },
    "Dire Maul: East": {
        "Pusillin": _r(
            tank="Pick up his four imps.",
            ranged="Watch for spell reflect.",
            healer="Blast Wave hits everyone close; stand back."),
        "Hydrospawn": _r(
            abilities="Massive Geyser, Riptide; Hydrolings that hit hard.",
            tank="Clear the pool area first.",
            melee="Area-kill Hydrolings or burn the boss.",
            ranged="Watch for Massive Geyser."),
        "Alzzin the Wildshaper": _r(
            abilities="Shifts between satyr, wolf and treant forms; Wither and Mangle.",
            ranged="Keep threat low after each form change.",
            healer="Adds join at 35%; save mana."),
        "Isalien": _r(
            abilities="Heals and starfall; a hippogryph pet.",
            tank="Pick up the hippogryph when it appears.",
            melee="Kill the hippogryph, then interrupt her heals.",
            ranged="Interrupt her heals.",
            healer="Easy fight; heal the tank."),
    },
    "Dire Maul: West": {
        "Tendris Warpwood": _r(
            melee="Stand behind him for Trample.",
            ranged="Clear the Ancients first.",
            healer="Entangle can't be dispelled; heal rooted players."),
        "Tsu'zee": _r(
            tank="Gouge can swap her target; taunt back quickly.",
            melee="Expect Blind; stay behind her.",
            ranged="Easy for ranged.",
            healer="She hits hard; keep the tank topped up."),
        "Illyanna Ravenoak": _r(
            tank="Pick up her bear Ferra.",
            melee="Stand in melee range to stop her ranged attacks.",
            ranged="Kill Illyanna, then the bear.",
            healer="Volley hits everyone at range; stand in melee if you can."),
        "Immol'thar": _r(
            melee="Stop attacking when he teleports the tank.",
            ranged="Kill the Eyes as they spawn.",
            healer="Infected Bite hurts; heal through the 50% enrage."),
        "Prince Tortheldrin": _r(
            tank="Tank him in a corner; retake threat after each Arcane Blast.",
            ranged="Stay away from his Whirlwind; watch Counterspell.",
            healer="Expect knockbacks on the tank."),
        "Lord Hel'nurath": _r(
            abilities="Demon waves, then Hel'nurath; fear.",
            tank="Gather the demon waves.",
            melee="Area damage on the adds.",
            ranged="Keep the warlock alive."),
    },
    "Dire Maul: North": {
        "Stomper Kreeg": _r(
            tank="Face him away; expect War Stomp.",
            melee="Step out before Whirlwind.",
            healer="Booze Spit hits the front; stand to the side."),
        "Guard Fengus": _r(
            melee="Stand to the side for Shield Charge.",
            ranged="Easy fight.",
            healer="Knock Away throws the tank; watch threat."),
        "Guard Slip'kik": _r(
            melee="Freeze him with the trap if this is a tribute run.",
            ranged="Easy fight.",
            healer="Knock Away throws the tank; watch threat."),
        "Captain Kromcrush": _r(
            tank="Pick up the Reavers that join at half health.",
            ranged="Stay out of his fear.",
            healer="Mortal Cleave cuts healing on the tank; heal ahead."),
        "Cho'Rush the Observer": _r(
            tank="Pick him up with Gordok.",
            melee="Normal run: kill him first and interrupt his Healing Wave.",
            ranged="Interrupt Healing Wave.",
            healer="Psychic Scream fears; Mind Blast hurts."),
        "King Gordok": _r(
            tank="Use your cooldowns; he hits very hard.",
            melee="Expect War Stomp; burn him fast.",
            ranged="Burn him fast."),
    },
})


_RING = dict(
    tank="Pick it up as it enters the Ring of Law.",
    melee="Stay behind it.",
    ranged="Easy for ranged; keep damage up.",
    healer="One elite at a time; easy to heal.")

ROLE_TIPS.update({
    "Stratholme: Living": {
        "Skul": _r(
            abilities="Frostbolt and Arcane Bolt.",
            tank="Pull him to you near the gates.",
            melee="Interrupt his casts.",
            ranged="Interrupt him.",
            healer="Short fight."),
        "Hearthsinger Forresten": _r(
            tank="Tank him away from patrols.",
            melee="Expect Lullaby; spread out.",
            ranged="Spread out for Multi-Shot.",
            healer="Lullaby can sleep you; stand back."),
        "The Unforgiven": _r(
            abilities="Frost Nova and Cone of Cold; ghost adds.",
            tank="Pick up his ghost adds.",
            melee="Adds first, then him.",
            ranged="Stay out of his front.",
            healer="Easy fight once the adds are dead."),
        "Timmy the Cruel": _r(
            abilities="Ravenous Claw; enrages.",
            tank="Clear the courtyard; use cooldowns for the enrage.",
            melee="Save burst for the enrage.",
            ranged="Easy fight.",
            healer="Heal through the enrage."),
        "Postmaster Malown": _r(
            abilities="Shadow Shock, Curse of Weakness and a slam; three postmen.",
            tank="Gather the postmen.",
            melee="Adds first, then Malown.",
            ranged="Turn or Shackle Undead the postmen."),
        "Crimson Hammersmith": _r(
            abilities="A melee elite; may call for help.",
            tank="Be ready before someone clicks the pattern.",
            melee="Easy fight.",
            ranged="Easy fight.",
            healer="Steady damage on the tank."),
        "Cannon Master Willey": _r(
            abilities="Knock Away and Pummel; summons riflemen.",
            tank="Pick up the riflemen.",
            melee="Use cannonballs on the adds.",
            healer="Riflemen shoot at random players; heal them."),
        "Archivist Galford": _r(
            abilities="Burning Winds, Pyroblast and Fire Nova.",
            tank="Retake threat after Burning Winds.",
            melee="Step out of Fire Nova.",
            ranged="Spread out.",
            healer="Pyroblast hits hard; fire resistance helps."),
        "Balnazzar": _r(
            tank="Tank in the middle.",
            melee="Spread out; break Deep Sleep on others.",
            ranged="Spread out; dispel Psychic Scream if you can."),
        "Jarien and Sothos": _r(
            abilities="Two linked fighters; Mortal Strike and Shield Bash.",
            tank="Pick up both.",
            melee="Kill them close together.",
            ranged="Easy fight.",
            healer="Mortal Strike cuts healing on the tank."),
    },
    "Stratholme: Undead": {
        "Stonespine": _r(
            tank="Pull him away from other patrols.",
            melee="Easy fight.",
            ranged="Easy fight.",
            healer="Vicious Rend bleeds the tank; heal through it."),
        "Nerub'enkan": _r(
            tank="Tank him at the top of the ramp.",
            melee="Area damage on the scarabs.",
            ranged="Area damage on the scarabs.",
            healer="Encasing Webs slows the group; heal steadily."),
        "Baroness Anastari": _r(
            tank="Hold her still; she can possess you.",
            melee="Damage a possessed player to half to break it.",
            ranged="Decurse Banshee Curse."),
        "Black Guard Swordsmith": _r(
            abilities="A melee elite.",
            tank="Be ready before someone clicks the pattern.",
            melee="Easy fight.",
            ranged="Easy fight.",
            healer="Steady damage on the tank."),
        "Maleki the Pallid": _r(
            tank="When you're Ice Tombed, the second on threat takes him.",
            ranged="Interrupt Frostbolt and Drain Life.",
            healer="He hits hard; heal the stand-in tank."),
        "Magistrate Barthilas": _r(
            tank="Face him to a wall.",
            melee="Stand behind him.",
            ranged="Easy fight.",
            healer="Crowd Pummel hits nearby players."),
        "Ramstein the Gorger": _r(
            abilities="Trample and Knockout.",
            melee="A plate player stands second on threat.",
            ranged="Keep threat below the tank and the second.",
            healer="Knockout swaps him to the second; heal them."),
    },
    "Blackrock Depths": {
        "High Interrogator Gerstahn": _r(
            tank="Pull into a cleared hallway.",
            melee="Interrupt Mana Burn.",
            ranged="Dispel Shadow Word: Pain."),
        "Lord Roccor": _r(
            tank="Catch him on his patrol.",
            melee="A damage race; physical damage is weak on him.",
            ranged="Use spells.",
            healer="Ground Tremor silences briefly; heal ahead."),
        "Houndmaster Grebmar": _r(
            abilities="Demoralizing Shout and Bloodlust.",
            tank="Clear both dog packs first.",
            melee="Easy fight.",
            ranged="Dispel Bloodlust.",
            healer="Easy fight."),
        "Hedrum the Creeper": _r(
            **dict(_RING, ranged="Cure Baneful Poison.")),
        "Gorosh the Dervish": _r(
            **dict(_RING, melee="Step out during Whirlwind.")),
        "Grizzle": _r(
            **dict(_RING, melee="Ground Tremor stuns nearby.")),
        "Eviscerator": _r(
            **dict(_RING, melee="Physical damage gets through Anti-Magic Shield.")),
        "Ok'thor the Breaker": _r(
            **dict(_RING, ranged="Dispel Polymorph; step out of Arcane Explosion.")),
        "Anub'shiah": _r(
            **dict(_RING, ranged="Decurse Curse of Tongues.")),
        "Theldren": _r(
            abilities="Four gladiators fight with him.",
            tank="Gather the gladiators.",
            melee="Follow the marked kill order.",
            ranged="Follow the kill order; interrupt healers.",
            healer="Many enemies at once; save mana."),
        "Pyromancer Loregrain": _r(
            tank="Hold him still.",
            melee="Kill the Scorching Totem.",
            healer="Fire damage on the tank; easy fight."),
        "Fineous Darkvire": _r(
            abilities="Holy Light, Holy Strike and Cleave.",
            tank="Clear adds and pull him down the ramps.",
            melee="Interrupt Holy Light.",
            ranged="Interrupt Holy Light.",
            healer="Steady damage on the tank."),
        "Warder Stilgiss": _r(
            tank="Pick up Verek too.",
            melee="Kill Stilgiss first.",
            healer="Frost Nova roots; stand back."),
        "Lord Incendius": _r(
            tank="Tank him in the centre.",
            melee="Stay away from the edges.",
            ranged="Decurse Curse of the Elemental Lord."),
        "Bael'Gar": _r(
            tank="Face him to the wall.",
            ranged="Kill his adds first.",
            healer="Magma Splash stacks on the tank."),
        "General Angerforge": _r(
            tank="Pull from the top of the ramp.",
            melee="Area damage on his adds near the end.",
            ranged="Area damage on his adds near the end.",
            healer="Sunder Armor stacks; heal ahead."),
        "Golem Lord Argelmach": _r(
            tank="Gather his constructs.",
            melee="Stop melee while Lightning Shield is up.",
            ranged="Constructs first.",
            healer="Lightning Shield hurts melee; heal them."),
        "Hurley Blackbreath": _r(
            abilities="Drunken Rage and Flame Breath; four adds.",
            tank="Face him away.",
            melee="Control his adds.",
            ranged="Don't hit neutral patrons.",
            healer="Flame Breath hits the front; stand to the side."),
        "Ribbly Screwspigot": _r(
            abilities="Gouge and Hamstring; three cronies.",
            tank="Area threat on his cronies.",
            melee="Easy fight.",
            ranged="Easy fight.",
            healer="Easy fight."),
        "Plugger Spazzring": _r(
            tank="Attacking him turns the bar hostile.",
            melee="He can't be interrupted or stunned.",
            ranged="Decurse Curse of Tongues.",
            healer="Immolate burns; heal the tank."),
        "Phalanx": _r(
            tank="Use cooldowns for Mighty Blow.",
            melee="Step out of Thunderclap.",
            ranged="Fireball Volley hits everyone.",
            healer="Group damage from the volley."),
        "Ambassador Flamelash": _r(
            abilities="Fire blasts; Burning Spirits from the corners empower him.",
            tank="Hold him in the middle.",
            melee="Kill spirits before they reach him.",
            ranged="Kill spirits before they reach him.",
            healer="Fire damage on the tank."),
        "Panzor the Invincible": _r(
            abilities="Hits hard; reflects spells at times.",
            tank="Hold him still.",
            melee="Easy for melee.",
            ranged="Stop casting during Spell Reflection.",
            healer="Steady damage on the tank."),
        "The Seven": _r(
            abilities="Seven dwarf spirits, each with its own school; Doom'rel summons demons.",
            tank="Pick up each spirit as it comes.",
            melee="Interrupt and stun.",
            ranged="Interrupt casts.",
            healer="A long fight; save mana."),
        "Magmus": _r(
            tank="Tank in a corner.",
            melee="Stack behind him.",
            ranged="Stack behind him.",
            healer="Expect War Stomp."),
        "Princess Moira Bronzebeard": _r(
            abilities="Heal, Mind Blast and Shadow Word: Pain.",
            tank="Pick her up too.",
            ranged="Interrupt her heals on Thaurissan.",
            healer="Dispel Shadow Word: Pain."),
        "Emperor Dagran Thaurissan": _r(
            abilities="Hand of Thaurissan stuns; Avatar of Flame.",
            tank="Use cooldowns; he stuns.",
            melee="Burn him once Moira is dead.",
            ranged="Burn him.",
            healer="Avatar of Flame hits everyone close."),
    },
    "Lower Blackrock Spire": {
        "Spirestone Butcher": _r(
            abilities="A hard-hitting melee rare.",
            tank="Pull him with his pack.",
            melee="Control the rest; focus him.",
            ranged="Focus him.",
            healer="Steady damage on the tank."),
        "Spirestone Battle Lord": _r(
            abilities="A melee rare with caster adds.",
            tank="Hold him while casters are controlled.",
            melee="Control the casters, then focus him.",
            ranged="Control the casters.",
            healer="Steady damage on the tank."),
        "Spirestone Lord Magus": _r(
            abilities="Fireball, Polymorph and Frost Nova.",
            tank="Hold him still.",
            melee="Interrupt him.",
            ranged="Dispel Polymorph.",
            healer="Stay back from Frost Nova."),
        "Shadow Hunter Vosh'gajin": _r(
            tank="Hold her still.",
            melee="Control both priests; focus her.",
            ranged="Decurse Curse of Blood; dispel Hex."),
        "War Master Voone": _r(
            tank="Tank against a wall, away from the group.",
            ranged="Stay back.",
            healer="He hits very hard; use cooldowns early."),
        "Mor Grayhoof": _r(
            tank="Hold him in each form.",
            melee="Interrupt Healing Touch.",
            ranged="Stop casting in faerie dragon form.",
            healer="Stay out of Hurricane."),
        "Bannok Grimaxe": _r(
            abilities="A melee rare.",
            tank="Pull him in the orc tents.",
            melee="Easy fight.",
            ranged="Easy fight.",
            healer="Steady damage on the tank."),
        "Mother Smolderweb": _r(
            tank="Face her away.",
            melee="Stand behind her.",
            ranged="Stay out of her front."),
        "Crystal Fang": _r(
            abilities="Webs players; four small adds when it dies.",
            tank="Pick up the adds when it dies.",
            melee="Area damage on the adds.",
            ranged="Easy fight.",
            healer="Easy fight."),
        "Urok Doomhowl": _r(
            tank="Take Urok when he comes.",
            melee="Use the pike every 30 seconds.",
            ranged="Area damage on the waves.",
            healer="Intimidating Roar fears; save mana."),
        "Quartermaster Zigris": _r(
            abilities="Stun Bomb, Shoot and healing potions.",
            tank="Pull him to you.",
            melee="Spread out for Stun Bomb.",
            ranged="Spread out.",
            healer="Easy fight."),
        "Halycon": _r(
            abilities="Rend and Thrash; pups.",
            tank="Gather the pups.",
            melee="Kill the pups first.",
            ranged="Pups first.",
            healer="Gizrul comes next; drink if you can."),
        "Gizrul the Slavener": _r(
            melee="Burn him fast before the enrage.",
            ranged="Burn him fast.",
            healer="Infected Bite stacks; heal through the enrage."),
        "Ghok Bashguud": _r(
            abilities="A melee rare with two adds.",
            tank="Hold him while adds are controlled.",
            melee="Control his two adds; burn him.",
            ranged="Burn him.",
            healer="Steady damage on the tank."),
        "Burning Felguard": _r(
            abilities="Cleave and fire damage.",
            tank="Face it away.",
            melee="Stand behind it.",
            ranged="Easy fight.",
            healer="Steady damage on the tank."),
        "Overlord Wyrmthalak": _r(
            tank="Tank him against the wall behind his spot.",
            ranged="Control or taunt his adds at 50%.",
            healer="Cleave and Sweeping Slam hit near him."),
    },
    "Upper Blackrock Spire": {
        "Pyroguard Emberseer": _r(
            tank="Gather the Incarcerators, then him.",
            melee="Step out of Fire Nova.",
            healer="Fire Nova hits everyone close; stand back."),
        "Solakar Flamewreath": _r(
            melee="Kill the adds, then him; War Stomp stuns.",
            ranged="Area damage on the adds.",
            healer="Save mana for the waves."),
        "Jed Runewatcher": _r(
            abilities="A melee rare.",
            tank="Tank him against a wall.",
            melee="Easy fight.",
            ranged="Easy fight.",
            healer="Steady damage on the tank."),
        "Goraluk Anvilcrack": _r(
            abilities="Backhand stuns the tank.",
            tank="An off-tank taunts during Backhand.",
            melee="Easy fight.",
            ranged="Easy fight.",
            healer="Heal the off-tank when he swaps."),
        "Gyth": _r(
            tank="Main tank holds Gyth.",
            ranged="Kill Gyth first.",
            healer="Breaths hit the front; stand to the side."),
        "Warchief Rend Blackhand": _r(
            tank="Off-tank holds him until Gyth dies.",
            melee="Step out of Whirlwind.",
            ranged="Easy once Gyth is down.",
            healer="Thunderclap slows; heal the off-tank."),
        "The Beast": _r(
            tank="Back to a wall.",
            melee="Stay behind it.",
            healer="Heal whoever it charges; fear protection helps."),
        "Lord Valthalak": _r(
            melee="Kill the channeling adds at once.",
            ranged="Shadow Bolt Volley from 40%.",
            healer="Group damage from 40%; save mana."),
        "General Drakkisath": _r(
            tank="One tank per guard; taunt after Conflagration.",
            melee="Stand behind him.",
            healer="Fire resistance helps; save mana."),
    },
})


_GAPS = {
    ("Ragefire Chasm", "Taragaman the Hungerer"): _r(
        ranged="Easy for ranged; keep damage up.",
        healer="Stand away from him; heal melee after Fire Nova."),
    ("Hall of Thanes", "Magmatus"): _r(
        ranged="Kill the Summoner, then help on Magmatus at range.",
        healer="Combust hits random players; heal them first."),
    ("Hall of Thanes", "Durgen Dirgehammer"): _r(
        melee="Burn Durgen before his golems.",
        ranged="Burn Durgen; then the golems."),
    ("Ruins of Lordaeron", "The Baron"): _r(
        tank="Use cooldowns; Knockout takes about half your health.",
        ranged="Easy for ranged; keep damage up."),
    ("Gnomeregan", "Mekgineer Thermaplugg"): _r(
        melee="Kill walking bombs before they reach anyone.",
        healer="Bombs hit whoever they reach; heal through the explosions."),
    ("Razorfen Kraul", "Death Speaker Jargba"): _r(
        melee="Kill the Acolyte, then the Groundshaker, then Jargba.",
        ranged="Dispel Dominate Mind; interrupt Mana Burn."),
    ("Scarlet Monastery: Armory", "Herod"): _r(
        melee="Step back during Whirlwind.",
        ranged="Use area damage on the acolytes after he dies."),
    ("Scholomance", "Kirtonos the Herald"): _r(
        ranged="Decurse in human form; stay back in gargoyle form."),
    ("Scholomance", "Rattlegore"): _r(
        melee="Kill his add first; War Stomp stuns.",
        healer="Knock Away throws the tank; watch threat."),
    ("Scholomance", "Marduk Blackpool"): _r(
        tank="Face him away for Cleave.",
        healer="Shadow Bolt Volley hits everyone; save mana."),
    ("Scholomance", "Vectus"): _r(
        tank="Move him out of Flamestrike.",
        melee="Step out of Blast Wave and fire on the ground."),
    ("Scholomance", "Darkmaster Gandling"): _r(
        melee="If teleported, kill the small mobs and rejoin.",
        healer="Teleported players need heals in the side rooms."),
    ("Dire Maul: East", "Lethtendris"): _r(
        ranged="Kill Plimgib, then interrupt Void Bolt."),
    ("Dire Maul: East", "Zevrim Thornhoof"): _r(
        tank="Keep him facing away; expect a sacrificed player.",
        melee="Burn him quickly while a player is sacrificed."),
    ("Dire Maul: West", "Magister Kalendris"): _r(
        melee="Interrupt Mind Blast.",
        ranged="Interrupt his casts; dispel Shadow Word: Pain."),
    ("Dire Maul: North", "Guard Mol'dar"): _r(
        melee="Stand to the side for Shield Charge.",
        healer="Knock Away throws the tank; watch threat."),
    ("Stratholme: Undead", "Baron Rivendare"): _r(
        tank="Tank him in the back-right corner; pick up the skeletons."),
    ("Lower Blackrock Spire", "Highlord Omokk"): _r(
        ranged="Control one or both adds.",
        healer="Knock Away resets threat; save mana for the enrage."),
}
for (_i, _b), _t in _GAPS.items():
    ROLE_TIPS.setdefault(_i, {}).setdefault(_b, {}).update(_t)


_apply_role_tips()
