"""Read-only visiting orders for estimates. Never apply to a player's route."""
import re


SITE = "Excavation Site: Wetlands"
LOOP = ["Saltspine", "Shadetooth", "Highland Horror", "Relic Guardian"]

# Integer keys use Journal floor numbers (also for matched Game floors).
# Atlas sheets have independent numbering and may combine several floors.
# Specify only the prefix needed to realise each order. Keep stable suffixes
# and unrecognised pins. See SOURCES for the reference walk per instance.
ORDER = {
    "Alcaz Prison": {
        1: ["Tidemistress Ca'zass"],
        "atlas:1": ["Tidemistress Ca'zass", "Overseer Wrex", "Katerina the Cleaner", "Blazeroar"],
    },
    "Barrow Deeps": {
        1: ["Chillhowl", "Elder Tangleclaw", "Amethrax", "Well of Sorrow"],
    },
    "Blackmaw Hold": {
        # Optional pins. Keep Mopes beside Impaan and Gortek before the Behemoth.
        1: ["Impaan the Imprisoner", "Mopes"],
        6: ["Gortek the Apprentice"],
    },
    "Blackrock Depths": {
        1: ["Lord Roccor", "High Interrogator Gerstahn", "Houndmaster Grebmar",
            "Gorosh the Dervish", "Grizzle", "Eviscerator", "Ok'thor the Breaker", "Anub'shiah",
            "Hedrum the Creeper", "Fineous Darkvire", "Lord Incendius"],
        2: ["Pyromancer Loregrain", "Warder Stilgiss", "Fineous Darkvire", "Lord Incendius",
            "General Angerforge", "Golem Lord Argelmach", "Hurley Blackbreath", "Phalanx"],
        "atlas:1": ["Overmaster Pyron", "Lord Roccor", "Kharan Mighthammer", "Commander Gor'shak", "Marshal Windsor",
                    "High Interrogator Gerstahn", "Ring of Law", "Pyromancer Loregrain",
                    "Warder Stilgiss", "Fineous Darkvire", "Lord Incendius", "Bael'Gar",
                    "The Shadowforge Lock", "General Angerforge", "Golem Lord Argelmach",
                    "Blacksmithing Plans", "Hurley Blackbreath", "Ambassador Flamelash",
                    "Panzor the Invincible"],
    },
    "City of Dalaran": {
        2: ["Arcane Anomaly", "Arcanic Enigma", "Unstable Sentinel"],
    },
    "Dire Maul: East": {
        2: ["Hydrospawn"],
    },
    "Dire Maul: North": {
        1: ["Guard Mol'dar", "Stomper Kreeg", "Guard Fengus", "Guard Slip'kik",
            "Captain Kromcrush", "King Gordok"],
    },
    "Hall of Thanes": {
        "atlas:1": ["Faldrim Anvilmar", "Magmatus"],
    },
    "Hyjal Summit": {
        1: ["Bandalar", "Ancient of Decay", "Time-Lost Battalion", "Sylvestris Dusksong",
            "Anara Chillwind", "Elder Minderel", "Tracker Stillwind"],
    },
    "Lower Blackrock Spire": {
        1: ["Burning Felguard"],
        2: ["Highlord Omokk"],
        3: ["Shadow Hunter Vosh'gajin", "Crystal Fang", "Bannok Grimaxe"],
    },
    "Maraudon": {
        1: ["Noxxion", "Razorlash", "Meshlok the Harvester"],
        "atlas:1": ["Veng", "Noxxion", "Razorlash", "Meshlok the Harvester"],
    },
    "Razorfen Kraul": {
        1: ["Roogug", "Aggem Thorncurse", "Death Speaker Jargba", "Overlord Ramtusk",
            "Earthcaller Halmgar", "Agathelos the Raging"],
        "atlas:1": ["Roogug", "Aggem Thorncurse", "Death Speaker Jargba", "Overlord Ramtusk",
                    "Earthcaller Halmgar"],
    },
    "Ruins of Lordaeron": {
        "atlas:1": ["Witherfang", "The Baron", "Viktor the Vile"],
    },
    "Scarlet Monastery: Cathedral": {
        1: ["Scarlet Commander Mograine", "High Inquisitor Whitemane"],
    },
    "Shadowfang Keep": {
        1: ["Rethilgore", "Razorclaw the Butcher", "Baron Silverlaine", "Commander Springvale"],
        2: ["Odo the Blindwatcher"],
    },
    "Shaper's Terrace": {
        1: ["Cinder", "Titanosaur", "Snowtalon", "Izha'Rel and Tor'Rel", "Vitrix", "Venomridge",
            "Bolt", "Thunderhoof"],
    },
    "Stratholme: Living": {
        1: ["Ezra Grimm"],
    },
    "Stratholme: Undead": {
        1: ["Nerub'enkan", "Stonespine", "Baroness Anastari", "Maleki the Pallid"],
    },
    "Sunken Temple": {
        1: ["Atal'alarion", "Jammal'an the Prophet", "Ogom the Wretched"],
    },
    "The Stockade": {
        1: ["Targorr the Dread", "Kam Deepfury", "Hamhock", "Bazil Thredd", "Bruegal Ironknuckle"],
    },
    "Upper Blackrock Spire": {
        1: ["Pyroguard Emberseer", "Solakar Flamewreath", "Goraluk Anvilcrack", "Jed Runewatcher",
            "Gyth", "Warchief Rend Blackhand", "The Beast", "General Drakkisath"],
    },
    "Wailing Caverns": {
        1: ["Lord Cobrahn", "Lady Anacondra", "Kresh", "Lord Serpentis", "Deviate Faerie Dragon"],
        "atlas:1": ["Lord Cobrahn", "Lady Anacondra", "Kresh", "Lord Serpentis",
                    "Deviate Faerie Dragon", "Lord Pythas", "Skum", "Verdan the Everliving"],
    },
    "Zul'Farrak": {
        1: ["Antu'sul", "Theka the Martyr", "Witch Doctor Zum'rah", "Shadowpriest Sezz'ziz",
            "Sergeant Bly", "Hydromancer Velratha", "Gahz'rilla", "Chief Ukorz Sandscalp",
            "Ruuzlu", "Sandarr Dunereaver"],
        "atlas:1": ["Antu'sul", "Theka the Martyr", "Witch Doctor Zum'rah", "Nekrum Gutchewer",
                    "Sergeant Bly", "Hydromancer Velratha", "Chief Ukorz Sandscalp",
                    "Sandarr Dunereaver"],
    },
    SITE: {1: LOOP, "atlas:1": LOOP},
}
SOURCES = {
    "Alcaz Prison": "https://forg.gg/en/forever/dungeons/alcaz-prison",
    "Barrow Deeps": "https://forg.gg/en/forever/raids/barrow-deeps",
    "Blackmaw Hold": "https://www.warcrafttavern.com/forever/guides/blackmaw-hold/",
    "Blackrock Depths": "https://forg.gg/en/forever/dungeons/blackrock-depths",
    "City of Dalaran": "https://forg.gg/en/forever/dungeons/city-of-dalaran",
    "Dire Maul: East": "https://www.warcrafttavern.com/forever/guides/dire-maul-east/",
    "Dire Maul: North": "https://forg.gg/en/forever/dungeons/dire-maul-north",
    "Hall of Thanes": "https://forg.gg/en/forever/dungeons/hall-of-thanes",
    "Hyjal Summit": "https://wow4evernews.com/en/articles/wow-forever-hyjal-summit-raid-guide",
    "Lower Blackrock Spire": "https://forg.gg/en/forever/dungeons/lower-blackrock-spire",
    "Maraudon": "https://forg.gg/en/forever/dungeons/maraudon",
    "Razorfen Kraul": "https://www.warcrafttavern.com/forever/guides/razorfen-kraul/",
    "Ruins of Lordaeron": "https://forg.gg/en/forever/dungeons/ruins-of-lordaeron",
    "Scarlet Monastery: Cathedral": "https://forg.gg/en/forever/dungeons/sm-cathedral",
    "Shadowfang Keep": "https://forg.gg/en/forever/dungeons/shadowfang-keep",
    "Shaper's Terrace": "https://forg.gg/en/forever/dungeons/shapers-terrace",
    "Stratholme: Living": "https://forg.gg/en/forever/dungeons/stratholme-live",
    "Stratholme: Undead": "https://forg.gg/en/forever/dungeons/stratholme-dead",
    "Sunken Temple": "https://forg.gg/en/forever/dungeons/temple-of-atal-hakkar",
    "The Stockade": "https://forg.gg/en/forever/dungeons/stockade",
    "Upper Blackrock Spire": "https://forg.gg/en/forever/dungeons/upper-blackrock-spire",
    "Wailing Caverns": "https://forg.gg/en/forever/dungeons/wailing-caverns",
    "Zul'Farrak": "https://forg.gg/en/forever/dungeons/zul-farrak",
    SITE: "https://forg.gg/en/forever/dungeons/whelgar-excavation",
}
RETURN = {(SITE, 1), (SITE, "atlas:1")}

# Places worth a pin that a run doesn't walk to: the suggested path leaves them out.
ASIDE = {("Blackrock Depths", "atlas:1"): {"The Black Forge", "The Molten Core"}}


def label(authored, force_estimate=False):
    if authored and not force_estimate:
        return "Default (authored by the Journal)"
    return "Default (estimated)"


def floor_key(source, floor, info):
    if source == "game":
        return info.get("journal_floor")
    if source == "atlas":
        return f"atlas:{floor}"
    return floor if source == "journal" else None


def boss_name(key, title):
    """The name alone: an Atlas pin also has a number and perhaps a hint."""
    if isinstance(key, str):
        return re.sub(r"^\d+\s+", "", title).partition(" (")[0]
    return title


def arrange(name, key, items, title):
    """Stable sort, including ties for different spawns of the same boss."""
    names = ORDER.get(name, {}).get(key)
    if not names:
        return list(items)
    rank = {boss: i for i, boss in enumerate(names)}

    def priority(item):
        return rank.get(boss_name(key, title(item)), len(rank))

    return sorted(items, key=priority)


def visits(name, key, start, bosses, onward=()):
    aside = ASIDE.get((name, key), ())
    bosses = [b for b in bosses if boss_name(key, b[2]) not in aside]
    out = start + arrange(name, key, bosses, lambda b: b[2])
    if start and bosses and not onward and (name, key) in RETURN:
        out.append(start[0])
    return out + list(onward)


# Outdoor ground shading misleads the corridor tracer. These are rounded
# bends from the anonymous group walk, in Journal space only. Always take
# actual endpoints from live markers. Never project these turns onto Atlas.
_BENDS = (
    ((.842, .231), (.812, .233), (.772, .202), (.743, .229), (.675, .263),
     (.657, .289), (.611, .308), (.571, .357)),
    ((.426, .486), (.358, .477), (.339, .489), (.327, .509), (.315, .508)),
    ((.283, .436), (.263, .436), (.246, .492), (.232, .508), (.198, .479), (.121, .477)),
    ((.090, .513), (.081, .580), (.090, .624), (.157, .703), (.186, .706),
     (.205, .725), (.241, .704), (.300, .727)),
    ((.523, .523), (.588, .373), (.690, .272), (.763, .234), (.786, .233), (.834, .255)),
)


def recorded(name, source, floor, stops):
    """Fall back to normal tracing if a later map moves or adds a pin."""
    if (name, source, floor) != (SITE, "journal", 1):
        return None
    if [s[2] for s in stops] != ["Entrance", *LOOP, "Entrance"]:
        return None
    anchors = ((.886, .258), (.555, .361), (.301, .494), (.087, .415), (.326, .686))
    points = [(x, y) for x, y, _ in stops]
    for (x, y), (a, b), label in zip(points, (*anchors, anchors[0]), ["Entrance", *LOOP, "Entrance"]):
        # Journal 3.0.14 moved only Relic Guardian. Keep every other guard tight.
        tolerance = .04 if label == "Relic Guardian" else .02
        if abs(x-a) > tolerance or abs(y-b) > tolerance:
            return None
    return [([a, *turns, b], True) for a, turns, b in zip(points, _BENDS, points[1:])]


# Turns read off the map where the shading leads the corridor tracer over rock
# or lava: from, its spot, to, its spot, and the turns between them.
_ATLAS_HALL = ((.436, .670), (.436, .465), (.640, .457))
_HIGHWAY = ((.440, .525), (.386, .593), (.314, .664), (.214, .686), (.143, .657))
TURNS = {
    ("Alcaz Prison", 1): (
        ("Entrance", (.353, .160), "Tidemistress Ca'zass", (.356, .715), ()),
        ("Tidemistress Ca'zass", (.356, .715), "Overseer Wrex", (.643, .339), ((.355, .340),)),
        ("Overseer Wrex", (.643, .339), "The Questioner", (.247, .173), ((.248, .340),)),
        ("The Questioner", (.247, .173), "To floor 2", (.331, .553), ((.248, .553),)),
    ),
    ("Alcaz Prison", 2): (
        ("Katerina the Cleaner", (.390, .715), "Blazeroar", (.662, .714), ()),
    ),
    ("Alcaz Prison", "atlas:1"): (
        ("Tidemistress Ca'zass", (.402, .721), "Overseer Wrex", (.711, .449), _ATLAS_HALL),
        ("Overseer Wrex", (.711, .449), "Katerina the Cleaner", (.443, .719), _ATLAS_HALL[::-1]),
    ),
    ("Blackrock Depths", 1): (
        ("Hedrum the Creeper", (.501, .636), "Fineous Darkvire", (.635, .211),
         ((.457, .665), (.415, .690), (.375, .655), (.362, .620), (.485, .425), (.565, .312))),
        ("Fineous Darkvire", (.635, .211), "Lord Incendius", (.565, .312), ()),
    ),
    ("Blackrock Depths", "atlas:1"): (
        ("Pyromancer Loregrain", (.467, .752), "Warder Stilgiss", (.543, .535),
         ((.470, .690), (.483, .665), (.482, .600), (.505, .560))),
        ("Fineous Darkvire", (.553, .424), "Lord Incendius", (.467, .477), ()),
        ("Lord Incendius", (.467, .477), "Bael'Gar", (.090, .613), _HIGHWAY),
        ("Bael'Gar", (.090, .613), "The Shadowforge Lock", (.311, .709), _HIGHWAY[:2:-1]),
        ("Panzor the Invincible", (.383, .283), "Summoner's Tomb", (.436, .182), ((.410, .235),)),
        ("Summoner's Tomb", (.436, .182), "The Lyceum", (.582, .096), ((.530, .160),)),
        ("The Lyceum", (.582, .096), "Magmus", (.744, .096), ()),
        ("Magmus", (.744, .096), "Emperor Dagran Thaurissan", (.871, .098), ()),
    ),
}


def with_turns(name, key, stops, legs):
    """The traced legs, with known turns wherever both pins still stand where they were read."""
    known = {(a, b): (p, q, turns) for a, p, b, q, turns in TURNS.get((name, key), ())}
    out = []
    for (x, y, start), (u, v, end), leg in zip(stops, stops[1:], legs):
        p, q, turns = known.get((boss_name(key, start), boss_name(key, end)), (None, None, ()))
        near = p and max(abs(x-p[0]), abs(y-p[1]), abs(u-q[0]), abs(v-q[1])) <= .02
        out.append(([(x, y), *turns, (u, v)], True) if near else leg)
    return out
