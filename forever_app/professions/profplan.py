"""Account-wide profession planner.

Walks a profession's levelling route (profroutes.py) from a character's
current rank, crafting from what they hold until a step runs short, and
does the same again with everything the other characters could send them.
The difference is the transfer list: what to mail, from whom, and from where
(bags, bank or a mailbox not yet emptied).

What can be sent: soulbound copies never move, so they only count for the
character who holds them. Where the binding isn't recorded (Altoholic's
copy), items count as sendable and are flagged.

Reservations keep materials for one character: "keep 40 Copper Bar for
Dorn" takes those 40 out of everyone else's plans (from Dorn's own stock
first, then from whoever holds most) and counts them as Dorn's.

Plans: a character's intended profession is "proposed" or "confirmed", or
"superseded" when it was dropped. What the game shows (a learned rank) is
"observed" and always wins over a plan; a proposed plan that has been
learned is offered for confirming, and every change keeps its history.
"""
import datetime as dt
from forever_app.program import safefile
import math
import os
from collections import Counter, defaultdict

from forever_app.professions import profroutes as R
from forever_altstatus.professions import practice, preferred

PLACES = ("bags", "bank", "mail")
PLAN_FILE = "profession-plan.json"
STATUSES = ("proposed", "confirmed", "superseded")


def plan_sync(picked, current=""):
    """Show the grid pick even without a route. Only an empty grid may
    retain an explicit choice from the route selector."""
    prof = picked or (current if route_key(current) or current in practice.PROFESSIONS else "")
    if not prof:
        return "", "Choose a profession."
    if not route_key(prof) and prof not in practice.PROFESSIONS:
        return prof, "No levelling route for %s yet." % prof
    return prof, ""


def route_key(profession):
    """'Engineering' -> 'engineering' when there's a route for it, else None."""
    key = (profession or "").lower()
    return key if key in R.ROUTES else None


# --------------------------------------------------------------------------
# Route arithmetic
# --------------------------------------------------------------------------
class Ledger:
    """What a run through the route took, made, bought and couldn't find."""

    def __init__(self):
        self.needed = Counter()     # direct plus intermediate requirements
        self.used = Counter()       # taken from the inventory
        self.drawn = Counter()      # of used, units from pre-existing holdings
        self.made = Counter()       # intermediates crafted on demand
        self.buy = Counter()        # vendor items
        self.short = Counter()      # gathered items there weren't enough of

    def include(self, batch):
        for key in ("needed", "used", "drawn", "made", "buy", "short"):
            getattr(self, key).update(getattr(batch, key))


class Route:
    """One profession's route, cut at `to`, for a character of class `cls`
    (extras another class can't use are dropped)."""

    def __init__(self, key, to=None, extras=True, cls=None):
        data = R.ROUTES[key]
        self.key = key
        self.name = data["name"]
        self.source = data.get("source")
        self.notes = data.get("notes", [])
        self.tools = data.get("tools", [])
        self.display = {}
        self.bought = {self._k(i) for i in data.get("bought", [])}
        self.a_few = set()          # what vendors sell, but not enough of
        self.make = {self._k(item): {"reagents": self._lower(rec["reagents"]),
                                     "yields": rec["yields"], "split": rec.get("split", False)}
                     for item, rec in data.get("make", {}).items()}
        steps = [self._entry(s) for s in data["steps"]]
        self.end = steps[-1]["to"]
        self.target = max(1, min(to, self.end)) if to else self.end

        kept = []
        for s in steps:
            if s["from"] >= self.target:
                break
            if s["to"] > self.target:
                frac = (self.target - s["from"]) / float(s["to"] - s["from"])
                s["crafts"] = max(1, int(math.ceil(s["crafts"] * frac)))
                s["to"] = self.target
            kept.append(s)
        side = [self._entry(e) for e in data.get("extras", [])] if extras else []
        side = [e for e in side if e["skill"] <= self.target
                and (not cls or not e.get("classes") or cls in e["classes"])]
        self._lay_out(kept, side)

    def _lay_out(self, kept, side):
        self.plan = [e for e in side if kept and e["skill"] <= kept[0]["from"]]
        for s in kept:
            self.plan.append(s)
            self.plan += [e for e in side if s["from"] < e["skill"] <= s["to"]]

    def pick(self, craft, reagents, makes, yields, **facts):
        """A preferred craft in this route's own terms. Reagents are by name."""
        return preferred.Pick(self._entry({"craft": craft, "reagents": reagents, "makes": makes, "yields": yields,
                                           "source": "Your choice, %s. The number of crafts is an estimate."
                                                     % preferred.LABEL[facts["until"]]}), **facts)

    def prefer(self, picks, start):
        """Put the picks in place of the guide's steps from `start` on. Returns those that found a place."""
        steps = [e for e in self.plan if e["kind"] != "extra"]
        new = preferred.rework(steps, picks, start)
        used = [p for p in picks if any(e.get("pick") is p for e in new)]
        if used:
            # Later steps may still need what a replaced step would have left over.
            wanted = {key for e in new for key in e["reagents"]}
            for e in steps:
                if e["makes"] in wanted - self.make.keys() - self.bought:
                    self.make[e["makes"]] = {"reagents": e["reagents"], "yields": e["yields"], "split": False}
            self._lay_out(new, [e for e in self.plan if e["kind"] == "extra"])
        return used

    def _k(self, name):
        key = name.lower()
        self.display.setdefault(key, name)
        return key

    def _lower(self, reagents):
        return {self._k(r): n for r, n in reagents.items()}

    def _entry(self, raw):
        e = dict(raw)
        e["reagents"] = self._lower(raw["reagents"])
        e["makes"] = self._k(raw["makes"]) if raw.get("makes") else None
        return e

    def show(self, key):
        return self.display.get(key, key)

    def vendors(self, ids, vendor_ids, sellers, candidates=()):
        """Augment this route only. Keep explicit non-vendor exceptions, and what vendors have only a few of."""
        inputs = {k for e in [*self.plan, *self.make.values()] for k in e["reagents"]}
        inputs.update(k for pick in candidates for k in pick.entry["reagents"])
        for key in inputs:
            item = ids.get(key)
            if item and self.show(key) not in R.NOT_VENDOR and (item in vendor_ids or sellers(item)):
                (self.a_few if self.show(key) in R.A_FEW else self.bought).add(key)

    def materials(self, entry):
        """What a step is made from in the end, and what is made on the way, without what vendors sell."""
        found, look = set(), list(entry["reagents"])
        while look:
            key = look.pop()
            if key not in found and key not in self.bought:
                found.add(key)
                look += self.make[key]["reagents"] if key in self.make else ()
        return found

    def scarce(self, short):
        """A line on which of `short` a vendor may help with, or ""."""
        few = [self.show(k) for k in self.order(self.a_few & set(short))]
        return "Some vendors sell a few of these, too few to count on: %s.\n" % ", ".join(few) if few else ""

    def order(self, keys):
        """Item keys sorted by where they first appear in the route."""
        seen = {}
        for e in self.plan:
            for r in e["reagents"]:
                seen.setdefault(r, len(seen))
                for sub in (self.make.get(r) or {}).get("reagents", {}):
                    seen.setdefault(sub, len(seen))
        return sorted(keys, key=lambda k: (seen.get(k, 999), k))

    def take(self, inv, item, qty, led, depth=0, *, crafted=None):
        # The inventory still drives affordability. Only a committed run
        # carries output across batches. Trial crafts use a private copy.
        if qty:
            led.needed[item] += qty
        have = inv.get(item, 0)
        use = min(have, qty)
        if use:
            inv[item] = have - use
            led.used[item] += use
            local = min(use, crafted[item]) if crafted is not None else 0
            if local:
                crafted[item] -= local
            if use > local:
                led.drawn[item] += use - local
            qty -= use
        if qty <= 0:
            return
        if item in self.bought:
            led.buy[item] += qty
            return
        rec = self.make.get(item)
        if rec and depth < 8:
            n = -(-qty // rec["yields"])
            for reagent, k in rec["reagents"].items():
                self.take(inv, reagent, k * n, led, depth + 1, crafted=crafted)
            led.made[item] += n * rec["yields"]
            # Only the surplus can be taken later (e.g. a pair of bronze bars).
            surplus = n * rec["yields"] - qty
            inv[item] = inv.get(item, 0) + surplus
            if surplus and crafted is not None:
                crafted[item] += surplus
            return
        led.short[item] += qty

    def craft(self, inv, entry, n, led, *, crafted=None):
        for reagent, k in entry["reagents"].items():
            self.take(inv, reagent, k * n, led, crafted=crafted)
        if entry["makes"] and n:
            output = n * entry["yields"]
            inv[entry["makes"]] = inv.get(entry["makes"], 0) + output
            if crafted is not None:
                crafted[entry["makes"]] += output

    def shortfall(self, inv, entry, n):
        led = Ledger()
        self.craft(Counter(inv), entry, n, led)
        return led.short

    def affordable(self, inv, entry, most):
        """Largest n <= most that inv can make outright."""
        lo, hi = 0, most
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.shortfall(inv, entry, mid):
                hi = mid - 1
            else:
                lo = mid
        return lo


def remaining(entry, skill):
    """Crafts still to do in a step when already at `skill`."""
    if skill <= entry["from"]:
        return entry["crafts"]
    frac = (entry["to"] - skill) / float(entry["to"] - entry["from"])
    return max(1, int(math.ceil(entry["crafts"] * frac)))


def simulate(route, inv, skill, done=(), *, trace=None):
    """Climb until the first required shortfall. If requested, record the
    actual batches by plan index, including skipped optional crafts."""
    inv = Counter(inv)
    led = Ledger()
    crafted = Counter()
    assumed, stopped, short = [], None, Counter()
    for i, e in enumerate(route.plan):
        before = skill
        if e["kind"] == "extra":
            if e["makes"] in done:
                continue
            left = e["crafts"]
        elif skill >= e["to"]:
            continue
        elif e["kind"] == "manual":
            assumed.append("%d-%d by %s" % (e["from"], e["to"], e["craft"].lower()))
            skill = e["to"]
            left = 0
        else:
            left = remaining(e, skill)

        batch = Ledger() if trace is not None else led
        n = route.affordable(inv, e, left) if left else 0
        if left:
            route.craft(inv, e, n, batch, crafted=crafted)
        missing = route.shortfall(inv, e, left - n) if n < left else Counter()
        if e["kind"] == "step":
            if n < left:
                skill = int(skill + (e["to"] - skill) * n / float(left))
                stopped, short = e, missing
            else:
                skill = e["to"]
        if trace is not None:
            led.include(batch)
            trace[i] = dict(before=before, after=skill, crafts=n, batch=batch, short=missing)
        if stopped:
            break
    return {"skill": skill, "stopped": stopped, "short": short, "ledger": led,
            "assumed": assumed}


def demand(route, inv, skill, done=(), *, forecast=None):
    """Full-route demand assuming each shortfall is filled. Optional per-step
    ledgers describe future requirements, never extra transfers or purchases."""
    inv = Counter(inv)
    led = Ledger()
    crafted = Counter()
    for i, e in enumerate(route.plan):
        if e["kind"] == "manual":
            continue
        if e["kind"] == "extra":
            if e["makes"] in done:
                continue
            count = e["crafts"]
        elif skill < e["to"]:
            count = remaining(e, skill)
        else:
            continue
        batch = Ledger() if forecast is not None else led
        route.craft(inv, e, count, batch, crafted=crafted)
        if forecast is not None:
            led.include(batch)
            forecast[i] = batch
    return led


def _checklist(route, start, trace, forecast, own_places, transfers, who):
    """Use the existing account allocation, in order, exactly once. After a
    blocker only demand is known. Never imply those later crafts are ready."""
    stock = {p: Counter(own_places.get(p, {})) for p in PLACES}
    letters = defaultdict(list)
    for row in transfers:
        letters[row["key"]].append(dict(row))
    steps = []
    for i, e in enumerate(route.plan):
        actual = trace.get(i)
        if e["kind"] == "manual":
            if start >= e["to"]:
                continue
            count = 0
        elif i not in forecast:  # passed step or already owns this extra
            continue
        else:
            count = e["crafts"] if e["kind"] == "extra" else remaining(e, start)
        mail, allocations = [], {}
        if actual:
            batch = actual["batch"]
            for key, required in batch.needed.items():
                before = {p: stock[p][key] for p in PLACES}
                used = {}
                need = batch.drawn[key]
                for place in PLACES:
                    take = min(need, stock[place][key])
                    if take:
                        used[place] = take
                        stock[place][key] -= take
                        need -= take
                # Keep the account's existing transfer order, including mailbox collection.
                remaining_draw = need + used.get("mail", 0)
                sends = []
                for row in letters[key]:
                    take = min(remaining_draw, row["count"])
                    if take:
                        part = dict(row, count=take)
                        mail.append(part)
                        if row["from"] != who:
                            sends.append(part)
                        row["count"] -= take
                        remaining_draw -= take
                    if not remaining_draw:
                        break
                allocations[key] = dict(before=before, used=used, send=sends, buy=batch.buy[key],
                                        crafted=required - batch.drawn[key] - batch.buy[key])
        projected = forecast.get(i)
        short = actual["short"] if actual else (projected.short if projected else Counter())
        if e["kind"] == "manual":
            state = "manual"
        elif actual is None:
            state = "later"
        elif short:
            state = "short"
        elif mail:
            state = "mail"
        elif actual["batch"].buy:
            state = "buy"
        else:
            state = "ready"
        totals = {k: n * count for k, n in e["reagents"].items()}
        steps.append(dict(entry=e, count=count, totals=totals, actual=actual, short=short,
                          current=e["kind"] != "extra" and e["from"] <= start < e["to"],
                          state=state, mail=mail, forecast=projected, allocations=allocations))
    return steps


def training(start, reach, max_rank, level):
    """[(rank name, before skill, level needed, ready)] for each trainer visit
    between start and reach that the character hasn't made yet."""
    out = []
    for cap, need, rank in R.TRAINING:
        if start <= cap < reach and not (max_rank and max_rank > cap):
            out.append((rank, cap, need, level is None or level >= need))
    return out


# --------------------------------------------------------------------------
# Who holds what
# --------------------------------------------------------------------------
class Holdings:
    """Every character's stock by place, from altdata.collect_items rows
    ({item, id, character, where, count, bound}). Names are matched in lower
    case, as the routes name items."""

    def __init__(self, rows):
        self.at = defaultdict(lambda: {p: Counter() for p in PLACES})
        self.bound = defaultdict(lambda: {p: Counter() for p in PLACES})
        self.unknown = defaultdict(set)      # binding not recorded
        self.ids = {}
        for r in rows:
            if r.get("where") not in PLACES or not r.get("count"):
                continue
            key = r["item"].lower()
            who, place = r["character"], r["where"]
            self.at[who][place][key] += r["count"]
            if r.get("id"):
                self.ids.setdefault(key, r["id"])
            if r.get("bound") is None or r.get("unknown"):
                self.unknown[who].add(key)
            if r.get("bound"):
                self.bound[who][place][key] += min(r["bound"], r["count"])

    def people(self):
        return sorted(self.at)

    def owned(self, who):
        """Everything `who` holds, bound or not, in any place."""
        total = Counter()
        for counts in self.at.get(who, {}).values():
            total.update(counts)
        return total

    def sendable(self, who):
        """{place: Counter} of what `who` could mail: each place's own bound
        copies taken out (a bound ring in the bank doesn't block a tradeable
        one in the bags)."""
        out = {p: Counter(c) for p, c in self.at.get(who, {}).items()}
        for place, bound in self.bound.get(who, {}).items():
            if place in out:
                out[place].subtract(bound)     # each place's own bound copies
        return {p: +c for p, c in out.items()}

    def earmarks(self, reserves):
        """Where each reservation comes from: {for_whom: {holder: Counter}}.
        A reservation is met from that character's own stock first, then from
        whoever could send the most. Reservations are met in name order and
        never count one item twice."""
        # What's still unclaimed of each holder's stock (bound copies too, as
        # they count for their holder; _sendable_n keeps them from moving).
        free = {who: self.owned(who) for who in self.at}
        out = {}
        for target in sorted(reserves or {}):
            got = defaultdict(Counter)
            for item, n in sorted((reserves[target] or {}).items()):
                item = item.lower()
                n = int(n or 0)
                own = min(n, free.get(target, Counter()).get(item, 0))
                if own:
                    got[target][item] += own
                    free[target][item] -= own
                    n -= own
                others = sorted((w for w in free if w != target and free[w].get(item)),
                                key=lambda w: (-self._sendable_n(w, item, free), w))
                for holder in others:
                    if n <= 0:
                        break
                    take = min(n, self._sendable_n(holder, item, free))
                    if take > 0:
                        got[holder][item] += take
                        free[holder][item] -= take
                        n -= take
            out[target] = {h: +c for h, c in got.items() if +c}
        return out

    def _sendable_n(self, holder, item, free):
        """How many of `item` `holder` could still send, after earlier
        reservations (bound copies never)."""
        could = self._total(self.sendable(holder)).get(item, 0)
        used = self.owned(holder).get(item, 0) - free[holder].get(item, 0)
        return max(0, could - used)

    @staticmethod
    def _total(places):
        total = Counter()
        for c in places.values():
            total.update(c)
        return total


def _minus(places, counter):
    """Take `counter` out of {place: Counter}, bags first, mail last."""
    out = {p: Counter(c) for p, c in places.items()}
    for item, n in counter.items():
        for place in PLACES:
            if n <= 0:
                break
            take = min(n, out.get(place, Counter()).get(item, 0))
            if take:
                out[place][item] -= take
                n -= take
    return {p: +c for p, c in out.items()}


# --------------------------------------------------------------------------
# A plan for one character
# --------------------------------------------------------------------------
def done_extras(route, owned):
    return {e["makes"] for e in route.plan
            if e["kind"] == "extra" and e["makes"] and owned.get(e["makes"])}


def _held_back(route, others_marks):
    """Reservations for other characters that touch this guide or its alternatives."""
    held = {}
    for target, marks in others_marks.items():
        useful = Counter()
        for counts in marks.values():
            useful.update({k: v for k, v in counts.items() if k in route.display})
        if +useful:
            held[target] = +useful
    return held


def plan(route, who, holdings, start, reserves=None, *, adjust=None):
    """Everything the planner shows for `who` levelling `route` from `start`.

    -> dict:
      steps      remaining entries, actual account batches and later projections
      own        reach with what `who` holds (minus what's kept for others)
      reserved   reach with own stock plus what's kept for `who` (None if
                 nothing is)
      account    reach with what everyone could send
      free_reach reach if no reservations held anything back (None if none did)
      transfers  [{item, count, from, where, unknown}] to reach `account`;
                 from == who with where "mail" means collect your own mail
      held_back  {for_whom: Counter} kept for others that `who` could have used
      kept_for   {holder: Counter} kept for `who`
      rest       Ledger of the rest of the route (short = still missing)
      vendor     Counter of vendor items for the account run
    """
    reserves = reserves or {}
    marks = holdings.earmarks(reserves)
    others_marks = {t: m for t, m in marks.items() if t != who}
    kept_for = marks.get(who, {})

    def held_from(holder):
        total = Counter()
        for m in others_marks.values():
            total.update(m.get(holder, Counter()))
        return total

    own_places = _minus(dict(holdings.at.get(who, {})), held_from(who))
    own = Holdings._total(own_places)
    done = done_extras(route, holdings.owned(who))
    vendors = {k for k in route.bought if route.show(k) not in R.NOT_VENDOR}

    def transferable(counts):
        return Counter({k: v for k, v in counts.items() if k not in vendors})

    sources = {}
    for holder in holdings.people():
        if holder == who:
            continue
        places = _minus(holdings.sendable(holder), held_from(holder))
        sources[holder] = {place: transferable(counts) for place, counts in places.items()}

    pool = Counter(own)
    for places in sources.values():
        pool.update(Holdings._total(places))

    if adjust:
        route = adjust(own, pool, done)
    sim_own = simulate(route, own, start, done)
    trace, forecast = {}, {}
    sim_all = simulate(route, pool, start, done, trace=trace)
    sim_res = None
    if kept_for:
        mine = Counter(own)
        for holder, c in kept_for.items():
            if holder != who:
                mine.update(transferable(c))
        sim_res = simulate(route, mine, start, done)

    free_reach = None
    held_back = _held_back(route, others_marks)
    if held_back:
        free_pool = holdings.owned(who)
        for holder in holdings.people():
            if holder != who:
                free_pool.update(transferable(Holdings._total(holdings.sendable(holder))))
        free_route = adjust(holdings.owned(who), free_pool, done) if adjust else route
        free_reach = simulate(free_route, free_pool, start, done)["skill"]

    transfers = _transfers(route, who, own_places, sources, sim_all["ledger"].drawn,
                           kept_for, holdings)
    rest = demand(route, pool, start, done, forecast=forecast)
    steps = _checklist(route, start, trace, forecast, own_places, transfers, who)
    return {"route": route, "who": who, "start": start, "own": sim_own, "steps": steps,
            "account": sim_all, "reserved": sim_res, "free_reach": free_reach,
            "transfers": transfers, "held_back": held_back, "kept_for": kept_for,
            "rest": rest, "vendor": sim_all["ledger"].buy + Counter()}


def _transfers(route, who, own_places, sources, drawn, kept_for, holdings):
    rows = []
    for item in route.order(drawn):
        need = drawn[item]
        on_hand = sum(own_places.get(p, Counter()).get(item, 0) for p in ("bags", "bank"))
        need -= min(need, on_hand)
        in_mail = min(need, own_places.get("mail", Counter()).get(item, 0))
        if in_mail:
            rows.append({"item": route.show(item), "key": item, "count": in_mail,
                         "from": who, "where": "mail", "unknown": False})
            need -= in_mail
        if need <= 0:
            continue

        # Who sends: whoever holds what's kept for `who` first, then whoever
        # holds the most on hand (bags and bank, so fewer letters), then items
        # still waiting in someone's mailbox.
        def offer(holder, place):
            return sources[holder].get(place, Counter()).get(item, 0)
        holders = sorted((h for h in sources if offer(h, "bags") + offer(h, "bank")),
                         key=lambda h: (-(kept_for.get(h, Counter()).get(item, 0)),
                                        -(offer(h, "bags") + offer(h, "bank")), h))
        order = [(h, p) for h in holders for p in ("bags", "bank")]
        order += [(h, "mail") for h in sorted((h for h in sources if offer(h, "mail")),
                                              key=lambda h: (-offer(h, "mail"), h))]
        for holder, place in order:
            if need <= 0:
                break
            take = min(need, offer(holder, place))
            if take:
                rows.append({"item": route.show(item), "key": item, "count": take,
                             "from": holder, "where": place,
                             "unknown": item in holdings.unknown.get(holder, ())})
                need -= take
    return rows


def reserve_effect(route_for, holdings, reserves, ranks, *, work_out=plan):
    """How reservations change everyone's plans: [(who, profession, reach
    with reservations, reach without)] for each character whose reach moves.
    `route_for(who, profession)` -> Route or None; `ranks` is
    {who: {profession: (rank, max)}}."""
    out = []
    for who in sorted(ranks):
        for profession, (rank, _top) in sorted((ranks[who] or {}).items()):
            route = route_for(who, profession)
            if not route or rank >= route.target:
                continue
            start = max(rank, 1)
            with_r = work_out(route, who, holdings, start, reserves)["account"]["skill"]
            without = work_out(route, who, holdings, start, {})["account"]["skill"]
            if with_r != without:
                out.append((who, profession, with_r, without))
    return out


# --------------------------------------------------------------------------
# Plans and reservations, saved beside the program
# --------------------------------------------------------------------------
def load_plans(folder):
    """-> {"reserves": {who: {item: n}}, "plans": {who: {profession:
    {"status", "target", "history": [[date, status], ...]}}}, "preferred":
    {who: {profession: {"crafts": {spell: "orange", "yellow" or "grey"}, "usual": bool}}}}"""
    data = safefile.load(os.path.join(folder, PLAN_FILE))
    data.setdefault("reserves", {})
    data.setdefault("plans", {})
    data.setdefault("preferred", {})
    return data


def save_plans(folder, data):
    """Write atomically, leaving out empty entries."""
    clean = {
        "reserves": {w: {i: n for i, n in r.items() if n}
                     for w, r in data.get("reserves", {}).items() if any(r.values())},
        "plans": {w: p for w, p in data.get("plans", {}).items() if p},
    }
    chosen = {w: {prof: c for prof, c in p.items() if c.get("crafts")} for w, p in data.get("preferred", {}).items()}
    if any(chosen.values()):
        clean["preferred"] = {w: p for w, p in chosen.items() if p}
    path = os.path.join(folder, PLAN_FILE)
    return safefile.write_json(path, clean)


def set_target(data, who, profession, target):
    """How far the plan goes. That says nothing about learning the profession."""
    data.setdefault("plans", {}).setdefault(who, {}).setdefault(
        profession, {"status": None, "history": []})["target"] = int(target)


def set_status(data, who, profession, status, target=None, today=None):
    """Record a plan's new status, keeping the old one in its history."""
    if status not in STATUSES:
        raise ValueError(status)
    entry = data.setdefault("plans", {}).setdefault(who, {}).setdefault(
        profession, {"status": None, "history": []})
    when = (today or dt.date.today()).isoformat()
    if entry.get("status") != status:
        entry.setdefault("history", []).append([when, status])
        entry["status"] = status
    if target:
        entry["target"] = int(target)
    return entry


