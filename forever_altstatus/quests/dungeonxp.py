"""XP for quests of Forever's new dungeons, which the quest data lists without any."""
from statistics import median

ADDED = 78000           # quests from this number on came with Forever. An older one without XP really gives none.
AROUND = 2              # levels: quests this close give about the same

# What the quest pages of warcraft.wiki.gg say, read in December 2026.
KNOWN = {96393: 3200, 96394: 2300, 96395: 2300, 96403: 2950, 98423: 2550,       # The Hall of Thanes
         95189: 6200, 95204: 5450}                                              # Ruins of Lordaeron


def _wanted(qid, record):
    return qid >= ADDED and not record["repeatable"] and not record["special"]


def fill(records, base_xp, inside):
    """Add what is known to `base_xp`, {quest: (level, XP)}. -> the same for the others, guessed from what dungeon quests
    of about their level give. `inside(zone)` says whether a zone is an instance."""
    for qid, xp in KNOWN.items():
        if qid in records and not base_xp.get(qid, (0, 0))[1]:
            base_xp[qid] = records[qid]["level"], xp
    theirs = {qid: record for qid, record in records.items() if record["zone"] > 0 and inside(record["zone"])}
    paid = [base_xp[qid] for qid in theirs if base_xp.get(qid, (0, 0))[1]]
    guesses = {}
    for qid, record in theirs.items():
        near = [xp for level, xp in paid if abs(level - record["level"]) <= AROUND]
        if near and _wanted(qid, record) and not base_xp.get(qid, (0, 0))[1]:
            guesses[qid] = record["level"], round(median(near))
    return guesses
