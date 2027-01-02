"""SkillUp Forever plan data. Parse generated literals only, never run addon code."""
from collections import Counter
from functools import lru_cache
import json
import math
from pathlib import Path
import re
from typing import TypedDict

from forever_app.professions import profroutes
from forever_app.program import errlog, folders
from forever_app.saved import luasv


ROOT = Path(folders.PROGRAM)
BUNDLE = ROOT / "data" / "skillup" / "skillup.json"
FILES = ("Trainer", "Recipes", "Vendor", "Sources")
PIN = "ad2a9e40aded54cd4496d71566d4062d3f8b6dcf"
VERSION = (1, 23, 1)
BUILD = (1, 60, 1, 71346)


def literal(text, key):
    match = re.search(r"^ns\." + key + r" = (\{.*?^\})", text, re.M | re.S)
    if not match:
        raise ValueError("Missing " + key)
    return luasv.load("data = " + match[1])["data"]


def integer(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError("Invalid SkillUp value")
    return value


def convert(folder):
    files = {key: (folder / (key + ".lua")).read_text(encoding="utf-8-sig") for key in FILES}
    builds = {tuple(map(int, re.search(r"wow_classic_beta (\d+\.\d+\.\d+\.\d+)", text)[1].split(".")))
              for text in files.values()}
    if len(builds) != 1:
        raise ValueError("Mixed SkillUp builds")
    lines = literal(files["Recipes"], "ProfessionSkillLines")
    names = literal(files["Recipes"], "RecipeNames")
    scrolls = literal(files["Recipes"], "RecipeScrolls")
    training = literal(files["Trainer"], "TrainerRanks")
    fees = literal(files["Trainer"], "TrainerFees")
    sets = literal(files["Trainer"], "TrainerSets")
    taught = literal(files["Trainer"], "RecipeTrainerSets")
    levels = literal(files["Trainer"], "TrainerLevels")
    teachers = {str(group): sorted(integer(n, 1) for n in values.values())
                for group, values in sets.items()}
    # Deliberate allowlist. No gathering tables or node names.
    drops = literal(files["Sources"], "ScrollDrops")
    world = literal(files["Sources"], "WorldDrops")
    prices = literal(files["Vendor"], "VendorPrices")
    vendors = {}
    body = files["Vendor"].split("ns.VendorPrices = {", 1)[1].split("\n}", 1)[0]
    for key, label in re.findall(r"(?m)^\s*\[(\d+)\] = \d+, -- (.+)$", body):
        vendors[label.strip().lower()] = [int(key), integer(prices[int(key)])]
    if not vendors or len(vendors) < len(prices) * .9:
        raise ValueError("Missing vendor names")
    ranks, recipes, sources = {}, {}, {}
    for item, rows in drops.items():
        pairs = []
        for row in rows.values():
            chance = row[2]
            if type(chance) not in (int, float) or not 0 <= chance <= 100:
                raise ValueError("Invalid drop chance")
            pairs.append([integer(row[1], 1), chance])
        sources[str(integer(item, 1))] = {"drops": pairs}
    for item in world:
        sources.setdefault(str(integer(item, 1)), {"world": True})
    routes = {r["name"]: r for r in profroutes.ROUTES.values()}
    for prof, line in lines.items():
        if line not in training:
            continue
        route = routes.get(prof, {"steps": []})
        ranks[prof] = {str(integer(row[1], 1)): integer(row[2]) for row in training[line].values()}
        if prof in routes and not {"150", "225", "300"} <= ranks[prof].keys():
            raise ValueError("Incomplete trainer ranks")
        book = recipes[prof] = {}
        wanted = {e["craft"].lower() for e in route["steps"] + route.get("extras", [])}
        wanted.update(key.lower() for key in route.get("make", {}))
        for name, spell in names[line].items():
            # This name is ambiguous in Recipes.lua. Only one candidate is taught.
            if (not spell and prof == "Tailoring" and name == "Black Mageweave Leggings"
                    and 12049 in fees and 439088 not in fees):
                spell = 12049
            if not spell or (spell not in fees and name.lower() not in wanted):
                continue
            lesson = {}
            if spell in fees:
                lesson.update(fee=integer(fees[spell][1]), skill=integer(fees[spell][2]),
                              level=integer(levels.get(spell, 0)), name=name,
                              group=str(integer(taught[spell], 1)))
                if lesson["group"] not in teachers:
                    raise ValueError("Missing trainer list")
            if spell in scrolls:
                lesson["item"] = integer(scrolls[spell][1], 1)
            if lesson:
                book[name.lower()] = lesson
        if not book and prof in routes:
            raise ValueError("Missing recipe sources")
    return dict(format=1, build=list(builds.pop()), ranks=ranks, vendors=vendors,
                recipes=recipes, sources=sources, teachers=teachers)


def stamp(path):
    try:
        stat = path.stat()
        return stat.st_mtime_ns, stat.st_size
    except OSError:
        return None


def load(addons=None, bundle=BUNDLE):
    folder = Path(addons) / "SkillUpForever" if addons else None
    stamps = ()
    if folder:
        stamps = (stamp(folder / "SkillUpForever.toc"),) + tuple(
            stamp(folder / "Data" / (key + ".lua")) for key in FILES)
    return _load(bundle, stamp(bundle), folder, stamps)


@lru_cache(maxsize=4)
def _load(bundle, bundle_stamp, folder, stamps):
    data = {}
    try:
        obj = json.loads(bundle.read_text(encoding="utf-8"))
        if obj.get("format") == 1 and all(isinstance(obj.get(k), dict)
                                         for k in ("vendors", "ranks", "recipes")):
            data = obj
    except (OSError, ValueError, AttributeError):
        pass
    if folder and all(stamps):
        try:
            toc = (folder / "SkillUpForever.toc").read_text(encoding="utf-8-sig")
            version = re.search(r"(?mi)^##\s*Version:\s*v?(\d+)\.(\d+)\.(\d+)\s*$", toc)
            version = tuple(map(int, version.groups())) if version else ()
            header = (folder / "Data/Trainer.lua").read_text(encoding="utf-8-sig")[:1000]
            build = tuple(map(int, re.search(r"wow_classic_beta ([\d.]+)", header)[1].rstrip(".").split(".")))
            if not data or build > BUILD or (build == BUILD and version > VERSION):
                fresh = convert(folder / "Data")
                if tuple(fresh["build"]) == build:
                    return dict(fresh, installed=True)
        except (OSError, AttributeError, IndexError, KeyError, ValueError, TypeError,
                OverflowError, RecursionError):
            errlog.note("the installed SkillUp Forever, the program's own copy is used")
    return data


def teachers(data, lesson):
    return data.get("teachers", {}).get(lesson.get("group"), ())


def syllabus(data, profession, npc, known):
    """Only show lessons explicitly assigned to this trainer."""
    learned = {name.casefold() for name in known if name}
    rows = [(lesson["skill"], lesson["name"], lesson["fee"], lesson["level"],
             key.casefold() in learned)
            for key, lesson in data.get("recipes", {}).get(profession, {}).items()
            if npc in teachers(data, lesson)]
    return sorted(rows)


def rank_fee(data, profession, cap):
    """The planner passes the old cap. SkillUp indexes by the new one."""
    return data.get("ranks", {}).get(profession, {}).get(str(cap + 75))


def vendor(data, key, ids, observed):
    item, price = data.get("vendors", {}).get(key, (None, None))
    return observed.get(ids.get(key) or item, price)


def drop_source(lesson, npc_name):
    if lesson.get("drops"):
        return ", ".join(f"{npc_name(npc) or 'NPC ' + str(npc)} ({chance:g}%)"
                         for npc, chance in lesson["drops"])
    if lesson.get("world"):
        return "world drop · chance unknown"
    return ""




def price_batch(route, ledger, data, ids, observed, market):
    """Value each external input once. Internal intermediate output is already paid for."""
    from forever_altstatus.market.prices import price_basis
    totals = Counter()
    unknown = []
    for key, qty in (ledger.buy + ledger.short + ledger.drawn).items():
        unit = vendor(data, key, ids, observed)
        if unit is None:
            unit = profroutes.VENDOR_PRICES.get(route.show(key))
        kind = "vendor"
        if unit is None:
            record = market.get(ids.get(key)) or {}
            basis = price_basis(record)
            unit = basis["price"]
            kind = "stale" if basis["stale"] else "auction"
        if unit is None or not math.isfinite(unit) or unit < 0:
            unknown.append(route.show(key))
        else:
            totals[kind] += unit * qty
    return totals, unknown


class Estimate(TypedDict):
    """The total and the per-step breakdown shared by the plan and its alternatives."""
    rows: list[tuple[Counter, list[str], list[tuple[str, dict]]] | None]
    ranks: dict[int, int | None]
    training: int
    lessons: int
    total: float
    partial: bool
    points: int
    average: float | None


def estimate(result, gates, data, ids, observed, market, known) -> Estimate:
    """Remaining route at replacement value, including held stock and selected extras."""
    route = result["route"]
    rank_costs = {cap: rank_fee(data, route.name, cap) for _, cap, _, _ in gates}
    training = sum(cost or 0 for cost in rank_costs.values())
    partial = None in rank_costs.values()
    recipes = data.get("recipes", {}).get(route.name, {})
    lessons = materials = 0
    seen = {name.lower() for name in known if name}
    # A known recipe can have a different name from the item it produces.
    seen.update(row["entry"]["craft"].lower() for row in result["steps"] if row["entry"].get("held"))
    rows = []
    for row in result["steps"]:
        entry = row["entry"]
        if entry["kind"] == "manual":
            rows.append(None)
            partial = True
            continue
        costs, missing = price_batch(route, row["forecast"], data, ids, observed, market)
        materials += sum(costs.values())
        partial |= bool(missing)
        sources = []
        for craft in [*row["forecast"].made, entry["craft"].lower()]:
            if craft in seen or route.make.get(craft, {}).get("split"):
                continue
            seen.add(craft)
            lesson = recipes.get(craft)
            if lesson:
                sources.append((route.show(craft), lesson))
                lessons += lesson.get("fee", 0)
        rows.append((costs, missing, sources))
    points = max(0, route.target - result["start"])
    total = training + lessons + materials
    return Estimate(rows=rows, ranks=rank_costs, training=training, lessons=lessons,
                    total=total, partial=partial, points=points,
                    average=total / points if points and not partial else None)
