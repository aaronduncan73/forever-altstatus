"""What a character's own runs of a dungeon gave: the time they took and their XP an hour.

Reads the runs that the companion addon records (docs/saved-files.md, "Dungeon runs"). A run that ended early tells about
the part that was played, but never what a whole run is like.
"""
from dataclasses import dataclass
from statistics import median

ENOUGH = 2                  # whole runs at a similar level before they may change any advice
SIMILAR = 2                 # levels up or down that still are similar
CARRIED = 5                 # somebody this far above the character probably did most of the work
HOUR = 3600


@dataclass(frozen=True)
class Run:
    map: int
    difficulty: int
    start: float
    levels: tuple           # the character's own, lowest and highest
    active: float           # seconds in there without breaks. Deaths, walking and resting count
    outside: float
    kill: int               # XP, with the rested and the group bonus in it
    quest: int
    other: int
    rest: int
    deaths: int
    kills: int
    bosses: frozenset       # creature IDs, and the names of the fights that were won
    party: tuple            # the others' known levels, the highest of any part first
    known: bool             # whether everybody's level was known all the time
    partial: bool

    @property
    def xp(self):
        return self.kill + self.quest + self.other

    @property
    def carried(self):
        return any(level >= self.levels[0] + CARRIED for level in self.party)

    def whole(self, last):
        """Whether it got to the end. `last` are the creature IDs and names of its last boss. Without them nobody can say."""
        return not self.partial and bool(self.bosses & set(last))


def run(row):
    """One recorded run, as companion.recordings has checked it."""
    parts = row["parts"]

    def total(group, *keys):
        return sum(part[group].get(key, 0) for part in parts for key in keys)
    levels = [part["level"] for part in parts]
    party = [level for part in parts for level in part["party"]]
    return Run(row["map"], row.get("difficulty", 0), row["start"], (min(levels), max(levels)),
               sum(sum(part["s"].values()) - part["s"].get("away", 0) for part in parts), row.get("outside", 0),
               total("xp", "kill"), total("xp", "quest"), total("xp", "other"), total("xp", "rest"),
               sum(part.get("deaths", 0) for part in parts), sum(part.get("kills", 0) for part in parts),
               frozenset(row["bosses"]) | set(row.get("won", ())), tuple(sorted((level for level in party if level), reverse=True)),
               all(party), row["partial"])


@dataclass(frozen=True)
class Pace:
    """Several runs together."""
    runs: int
    levels: tuple           # the character's own, over all of them
    minutes: float          # the one in the middle
    kills_hour: float       # XP an hour from kills alone, which the next run gives again
    all_hour: float         # with quests and everything else that these visits gave
    rested: float           # how much of the kill XP was the rested bonus, 0 to 1
    deaths: int
    carried: int            # runs with somebody far above the character

    @property
    def enough(self):
        return self.runs >= ENOUGH


def pace(runs):
    """-> Pace, or None when there is no time to divide by. All the XP by all the time, so a long run weighs more."""
    runs = [r for r in runs if r.active > 0]
    if not runs:
        return None
    seconds, kill = sum(r.active for r in runs), sum(r.kill for r in runs)
    return Pace(len(runs), (min(r.levels[0] for r in runs), max(r.levels[1] for r in runs)),
                median(r.active for r in runs) / 60, HOUR * kill / seconds, HOUR * sum(r.xp for r in runs) / seconds,
                sum(r.rest for r in runs) / kill if kill else 0, sum(r.deaths for r in runs), sum(r.carried for r in runs))


def comparable(runs, map_id, level, last, difficulty=None):
    """The whole runs of one dungeon that say something about the next one at this level."""
    return [r for r in runs if r.map == map_id and r.whole(last) and (difficulty is None or r.difficulty == difficulty) and
            r.levels[0] - SIMILAR <= level <= r.levels[1] + SIMILAR]
