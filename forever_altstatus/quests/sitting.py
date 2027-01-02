"""One evening with What next?: how long there is, the stops already done and those left for another day."""
import datetime as dt
from dataclasses import dataclass, replace

from forever_altstatus.journeys import casts

from . import handins
from .experience import after
from .routes import Time

CHOICES = (30, "30 min"), (60, "1 hour"), (120, "2 hours"), (240, "4 hours")
USUAL = 120
STOPS = 8                       # the most in one route
LAST = 10                       # minutes: with less than this left, the time is up
PAUSE = 6 * 3600                # seconds without a tick after which the time starts again
SKIP_DAYS = 7


def chosen(minutes):
    return next((m for m, _label in CHOICES if m == minutes), USUAL)


@dataclass(frozen=True)
class Sitting:
    """`seen` is when the game last saved this character. Once it saves again, its own record says what is done."""
    seen: int = 0
    when: float = 0             # of the last tick
    used: float = 0             # minutes
    done: tuple = ()            # quest IDs
    worked: tuple = ()          # those that are done but handed in at a later stop
    at: tuple | None = None     # (zone ID, x, y) of the last stop done
    stops: int = 0              # done
    skipped: tuple = ()         # (name, quest IDs, until)
    following: int = 0          # a quest of the chain they want to do first
    gained: int = 0             # XP, from the stops done
    rested: int = 0             # how much of what they were rested for is used up
    ahead: tuple = ()           # the quest IDs of each stop that was to follow
    taken: tuple = ()           # those that they picked up and haven't done yet
    cast: tuple = ()            # (spell, when it is ready again) of what the stops done have cast

    def ticked(self, hub, now):
        taken = tuple(q["id"] for q in hub["quests"] if handins.taken_along(q))
        later = tuple(q["id"] for q in hub["quests"] if q.get("later") and q["id"] not in taken)
        ids = tuple(q["id"] for q in hub["quests"] if not q.get("later"))
        return replace(self, when=now, used=self.used + hub["minutes"] + hub["travel"], done=self.done + ids, cast=self.casting(hub, now),
                       taken=tuple(q for q in self.taken if q not in ids + later) + taken,
                       worked=tuple(q for q in self.worked if q not in ids) + later,
                       at=(hub["zone_id"], hub["x"], hub["y"]), stops=self.stops + 1,
                       gained=self.gained + sum(hub.get(kind, 0) for kind in ("xp", "kills", "rested")), rested=self.rested + 2 * hub.get("rested", 0))

    def casting(self, hub, now):
        """`cast` with the hearthstone or teleport of the way to this stop. They took it when they set out: after the tick before
        this one, if that is more than the planned time ago and less than twice that. Nobody knows of a longer break."""
        planned, since = 60 * (hub["minutes"] + hub["travel"]), now - self.when
        began = now - (since if planned < since < 2 * planned else planned)
        legs = (hub.get("journey") or {}).get("legs", ())
        return tuple({**dict(self.cast), **{leg["spell"]: began + 60 * casts.READY.get(leg["spell"], casts.LONGEST)
                                            for leg in legs if leg.get("cooldown")}}.items())

    def waiting(self, now):
        """{spell: how many minutes until they can cast it again}"""
        return {spell: (ready - now) / 60 for spell, ready in self.cast if ready > now}

    def reached(self, row):
        """The character as the stops done leave them. The game says it itself once it saves them again."""
        level, into = after(row["level"], row.get("xp") or 0, self.gained)
        return dict(row, level=level, xp=into, rest_xp_est=max(0, (row.get("rest_xp_est") or 0) - self.rested))

    def skip(self, hub, name, today):
        until = (today + dt.timedelta(SKIP_DAYS)).isoformat()
        following = 0 if any(q.get("wanted") for q in hub["quests"]) else self.following
        return replace(self, following=following, skipped=(*self.skipped, (name, tuple(q["id"] for q in hub["quests"]), until)))

    def again(self):
        """The whole time again, from where they are."""
        return replace(self, used=0, stops=0, ahead=())

    def restart(self):
        return Sitting(seen=self.seen, skipped=self.skipped, following=self.following)

    def bring_back(self):
        return replace(self, skipped=(), ahead=())

    def over(self, minutes):
        return self.used > 0 and minutes - self.used < LAST

    def time(self, minutes):
        return Time(max(0, minutes - self.used), 0 if self.over(minutes) else STOPS, frozenset(q for _n, ids, _u in self.skipped for q in ids),
                    planned=self.ahead)

    def saved(self):
        return dict(seen=self.seen, when=self.when, used=self.used, done=list(self.done), worked=list(self.worked), taken=list(self.taken), stops=self.stops,
                    at=list(self.at) if self.at else None, following=self.following, gained=self.gained, rested=self.rested,
                    ahead=[list(ids) for ids in self.ahead], cast=[list(pair) for pair in self.cast],
                    skipped=[[name, list(ids), until] for name, ids, until in self.skipped])


def numbers(values: object, count: int | None = None) -> tuple[float, ...] | None:
    """These as a tuple when they are all numbers (and `count` of them), else None."""
    if not isinstance(values, (list, tuple)) or count not in (None, len(values)):
        return None
    return tuple(values) if all(isinstance(v, (int, float)) for v in values) else None


def read(saved, seen, now):
    """The sitting to go on with. What is damaged or out of date is left out."""
    saved = saved if isinstance(saved, dict) else {}
    today = dt.date.fromtimestamp(now).isoformat()
    skipped = tuple((str(s[0]), numbers(s[1]), str(s[2])) for s in saved.get("skipped") or ()
                    if isinstance(s, (list, tuple)) and len(s) == 3 and numbers(s[1]) and str(s[2]) > today)
    following, cast = saved.get("following"), saved.get("cast")
    waits = [pair for pair in (numbers(pair, 2) for pair in cast) if pair and 0 < pair[1] - now <= 60 * casts.LONGEST] if isinstance(cast, list) else ()
    fresh = Sitting(seen=seen, skipped=skipped, following=following if isinstance(following, int) else 0, cast=tuple(waits))
    times = numbers([saved.get("when"), saved.get("used"), saved.get("stops")])
    if times is None:
        return fresh
    if now - times[0] < PAUSE:
        when, used, stops = times
        ahead = saved.get("ahead")
        fresh = replace(fresh, when=when, used=used, stops=int(stops),
                        ahead=tuple(ids for ids in map(numbers, ahead) if ids) if isinstance(ahead, list) else ())
    if saved.get("seen") == seen:
        gained, rested = (saved.get(name) if isinstance(saved.get(name), int) else 0 for name in ("gained", "rested"))
        fresh = replace(fresh, when=times[0], done=numbers(saved.get("done")) or (), gained=gained, rested=rested,
                        worked=numbers(saved.get("worked")) or (), taken=numbers(saved.get("taken")) or (), at=numbers(saved.get("at"), 3))
    return fresh
