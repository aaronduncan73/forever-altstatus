"""Read only the travel tables we use. Never execute installed Lua."""
from functools import lru_cache
import json
import math
from pathlib import Path
import re

from forever_app.program import errlog, folders
from forever_app.saved import luasv

DATA = Path(folders.PROGRAM)
BUNDLE = DATA / "data/shortestpath/travel.json"
VERSION = (1, 59, 4)
FILES = ("Taxi", "Routes", "Transports", "Portals", "Teleports", "TravelSpeeds", "Services")


def tables(base, name):
    text = (base / (name + ".lua")).read_text(encoding="utf-8-sig")
    # The generated chunks begin with a namespace binding. Only parse literal
    # assignments after that. Indexed additions (e.g. Routes[176080]) get
    # unique keys so they cannot replace another route.
    body = text[text.index("\nns."):]
    body = re.sub(r"(?m)^ns\.(\w+)(?:\[(\d+)\])?\s*=", r"\1\2 =", body)
    return luasv.load(body)


def point(p):
    coords = [p["map"], p["x"], p["y"]]
    if not all(map(math.isfinite, coords)):
        raise ValueError("Invalid world position")
    return coords


def convert(base):
    taxi, ships, cars, portals, spells, speeds, services = (tables(base, f) for f in FILES)
    paths = [[p["from"], p["to"], p["seconds"], bool(p.get("estimated"))]
             for p in taxi["TaxiPaths"].values()]
    if not paths or any(not 0 < seconds < 86400 for _, _, seconds, _ in paths):
        raise ValueError("Invalid flight time")
    routes = []
    for number, r in list(ships["Routes"].items()) + [
            (int(k[6:]), v) for k, v in cars.items() if k.startswith("Routes") and v["kind"] == "tram"]:
        stops = []
        for s in r["stops"].values():
            dock = s["dock"]
            # Only world coordinates. Ignore all navigation-derived walk points.
            p = cars["Docks" + str(dock)]["pin"] if r["kind"] == "tram" else ships["Docks"][dock]
            stops.append([point(p), s["arrive"], s["depart"]])
        if (not 0 < r["period"] < 86400000 or len(stops) < 2
                or any(not (0 <= a <= r["period"] and 0 <= d <= r["period"]) for _, a, d in stops)):
            raise ValueError("Invalid timetable")
        side = {"Alliance": 1, "Horde": 2, None: 3}[r.get("faction")]
        if r["kind"] == "tram":
            side = 1
        routes.append([number, r["kind"], side, r["period"], stops])
    gates = [[p["name"], point(p["from"]), point(p["to"]), p["seconds"],
              {"Alliance": 1, "Horde": 2, None: 3}[p.get("faction")]]
             for p in portals["Portals"].values() if p["kind"] == "portal"]
    casts = [[p["spell"], p.get("item"), point(p["to"]) if "to" in p else None,
              p["cast"] / 1000, list(map(list, p.get("reagents", {}).items())),
              bool(p.get("requiresEquip"))] for p in spells["Teleports"].values()
             if p.get("bind") or "to" in p]
    return dict(taxi=paths, routes=routes, portals=gates, teleports=casts,
                speeds=[[k, v] for t in ("MountSkills", "TravelForms") for k, v in speeds[t].items()],
                trainers=[[i, cls, services["ClassTrainerCaps"].get(i, 0)]
                          for i, cls in services["ClassTrainers"].items() if i not in services["PortalTrainers"]],
                professions=list(map(list, services["ProfessionTrainers"].items())),
                food=list(services["Food"].values()), drink=list(services["Drink"].values()))


def stamp(path):
    try:
        st = path.stat()
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


def load(addons=None):
    addon = Path(addons) / "ShortestPathForever" if addons else None
    stamps = ()
    if addon:
        stamps = (stamp(addon / "ShortestPathForever.toc"),)
        if stamps[0]:
            stamps += tuple(stamp(addon / "Data" / (n + ".lua")) for n in FILES)
    return _load(BUNDLE, stamp(BUNDLE), addon, stamps)


@lru_cache(maxsize=4)
def _load(bundle, bundled_stamp, addon, stamps):
    data = {}
    if bundled_stamp:
        try:
            obj = json.loads(bundle.read_text(encoding="utf-8"))
            if obj.get("format") == 1:
                data = obj
        except (AttributeError, OSError, ValueError):
            pass
    if stamps and all(stamps):
        try:
            toc = (addon / "ShortestPathForever.toc").read_text(encoding="utf-8-sig")
            version = re.search(r"(?mi)^##\s*Version:\s*v?(\d+)\.(\d+)\.(\d+)\s*$", toc)
            if version and tuple(map(int, version.groups())) > VERSION:
                data.update(convert(addon / "Data"))
        except (OSError, KeyError, ValueError, TypeError, AttributeError, RecursionError, OverflowError):
            errlog.note("the installed ShortestPath Forever, the program's own copy is used")
    return data
