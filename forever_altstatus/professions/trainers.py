"""Which rank a profession trainer teaches, from their title."""

TRAINER_WORDS = {
    "Alchemy": ("Alchemist", "Alchemy"), "Blacksmithing": ("Blacksmith",),
    "Enchanting": ("Enchanter", "Enchanting"), "Engineering": ("Engineer",),
    "Herbalism": ("Herbalis",), "Leatherworking": ("Leatherworker", "Leatherworking"),
    "Mining": ("Miner", "Mining"), "Skinning": ("Skinner", "Skinning"),
    "Tailoring": ("Tailor",), "Cooking": ("Cook",),
    "First Aid": ("First Aid", "Physician", "Trauma", "Medic"),
    "Fishing": ("Fisher", "Fishing"),
}
# A trainer's title is one rank above what they teach: a "Journeyman Tailor" teaches
# Apprentice, an "Expert" up to Journeyman, an "Artisan" up to Expert and a "Master" up to
# Artisan (wow-professions.com/forever/alchemy-trainers, and seen in game). Professions
# without such titles ("Mining Trainer", "Cook") have one trainer for every rank.
RANK_STEP = {"Apprentice": 0, "Journeyman": 1, "Expert": 2, "Artisan": 3}
TRAINER_CAP = {"Junior": 1, "Journeyman": 0, "Expert": 1, "Artisan": 2, "Master": 3}
TRAINS_FROM = {"Expert": 50, "Artisan": 125, "Master": 200}
TITLED = ("Alchemy", "Blacksmithing", "Enchanting", "Engineering", "Leatherworking", "Tailoring")
# They teach a speciality to those who have it, not the next rank.
SPECIALISTS = ("Dragonscale", "Elemental", "Tribal", "Shadoweave", "Gnome ", "Goblin ")
# Dalaran's trainers have plain titles and teach up to Expert. Other plain titles in the
# TITLED professions belong to starting areas.
DALARAN = ("Alard Schmied", "Linzy Blackbolt", "Patricia Egan", "Vanessa Sellers")


def plain_ranks(title):
    """Whether this is a profession whose trainers go by rank."""
    return any(word in title for skill in TITLED for word in TRAINER_WORDS[skill])


def trainer_cap(title, name=""):
    """The highest rank this trainer teaches, as in RANK_STEP."""
    if name in DALARAN:
        return 2
    if any(word in title for word in SPECIALISTS):
        return 0
    plain = 0 if plain_ranks(title) else 3
    return TRAINER_CAP.get(title.partition(" ")[0], plain)


def trains_from(title):
    """The skill below which this trainer has nothing to teach, even simple recipes. An Artisan Tailor turns away a
    tailor on 107. It is the skill that the rank they teach asks for (seen in game: Artisan and Master)."""
    if any(word in title for word in SPECIALISTS):
        return 0
    return TRAINS_FROM.get(title.partition(" ")[0], 0) if plain_ranks(title) else 0


def teaches_rank(title, name, rank):
    """Whether they teach this rank to someone who still needs it."""
    return RANK_STEP[rank] <= trainer_cap(title, name) and trains_from(title) <= RANK_STEP[rank] * 75


def teaches(profession, title):
    """Whether a trainer with this title teaches the profession."""
    return any(word in title for word in TRAINER_WORDS.get(profession, ()))
