"""Character gates and quest progress. No reward, route or display preferences."""
from forever_altstatus.turns import rest


def matches(q, class_bit, race_bit):
    return not ((q.get("races") and race_bit and not q["races"] & race_bit)
                or (q.get("classes") and class_bit and not q["classes"] & class_bit))


def excluded(q, done, active=()):
    return any(i in done or i in active for i in q.get("exclusive") or ())


def unavailable(q, level):
    return q.get("gate") is False or bool(level and q.get("max_level") and level > q["max_level"])


def requirements(q):
    required = [*(q.get("pre_all") or ()), q.get("parent"), q.get("start_with")]
    return list(dict.fromkeys(i for i in required if i)), list(q.get("pre_any") or ())


def steps_before(records, qid, done, fits, seen=()):
    """How many quests come first. Of several that each open it, the shortest way counts, and one's own faction's."""
    first, stack = set(), [qid]
    while stack:
        q = records.get(stack.pop())
        if not q:
            continue
        needed, either = requirements(q)
        if either and not any(i in done for i in either):
            ways = [i for i in either if fits(i)] or either
            needed.append(ways[0] if len(ways) == 1 or len(seen) > 3 else min(
                ways, key=lambda i: steps_before(records, i, done, fits, (*seen, qid))))
        for i in needed:
            if i not in done and i not in first and i != qid:
                first.add(i)
                stack.append(i)
    return len(first)


def prerequisites_met(q, done):
    # Called for every candidate on every pass through the reachable set.
    if q.get("gate") or q.get("gate") is False:
        return False
    if q.get("pre_all") and not all(x in done for x in q["pre_all"]):
        return False
    if q.get("pre_any") and not any(x in done for x in q["pre_any"]):
        return False
    return all(not q.get(key) or q[key] in done for key in ("parent", "start_with"))


def ready(q, done):
    """Prerequisites after a real or simulated hand-in, independent of level."""
    return (q.get("until") not in done and q.get("breadcrumb_for") not in done
            and not excluded(q, done) and prerequisites_met(q, done))


def status(qid, q, level, done, active=(), *, fits=True):
    """Facts take precedence over current restrictions on a new pick-up."""
    if qid in done:
        return "done"
    if qid in active:
        return "log"
    if not fits:
        return "character"
    if unavailable(q, level):
        return "unavailable"
    if excluded(q, done, active) or q.get("breadcrumb_for") in active:
        return "conflict"
    if level and (q.get("req") or 0) > level:
        return "level"
    if not ready(q, done):
        return "locked"
    return "open"


def whatever_is_done(q, level):
    """Is a quest open at this level (True) or not (False), whichever others are done or in the log? None: it depends on them."""
    if unavailable(q, level) or q.get("gate") or (level and (q.get("req") or 0) > level):
        return False
    return None if depends_on(q) else True


def depends_on(q):
    """The other quests that can open or close this one, by being done or in the log."""
    others = {*(q.get("pre_all") or ()), *(q.get("pre_any") or ()), *(q.get("exclusive") or ()),
              *(q.get(key) for key in ("parent", "start_with", "until", "breadcrumb_for"))}
    return {i for i in others if i}


def chain_state(state, kind, target, choices, done, active):
    """Decorate an eligibility answer for optional and alternative branches."""
    if state in ("done", "log"):
        return state
    if kind in ("lead", "any") and any(x in done for x in choices):
        return "skipped"
    if kind == "lead" and (target in done or target in active):
        return "skipped"
    if state == "conflict":
        return "skipped"
    return "locked" if state in ("unavailable", "character") else state


def conflict(records, a, b):
    def excludes(i, j):
        q = records[i]
        return j in (q.get("exclusive") or ()) or j == q.get("breadcrumb_for")
    return excludes(a, b) or excludes(b, a)


def potential(qid, q, level, done, active, fits):
    """Can this appear in a future chain? Gates with a reason remain explainable."""
    rest()
    if qid in done or q["repeatable"] or not q["starter"]:
        return False
    if unavailable(q, level) or not fits(qid):
        return False
    return not excluded(q, done, active) and q.get("breadcrumb_for") not in active


def reachable(records, fits, level, done, active, above):
    """Zone XP includes future steps. Potential completions are not actual
    hand-ins, so mutually exclusive alternatives can both be reachable."""
    cap = level + above
    todo = {i: q for i, q in records.items()
            if not q["special"] and q["level"] <= cap and q["req"] <= cap
            and potential(i, q, level, done, active, fits)
            and not any(q[k] and q[k] in done for k in ("next", "until", "breadcrumb_for"))}
    counted = set()
    reach = set(done)
    while True:
        before = len(counted)
        rest()
        for qid, q in todo.items():
            if qid not in counted and prerequisites_met(q, reach):
                counted.add(qid)
                reach.add(qid)
        if len(counted) == before:
            return todo, counted


def reasons(q, level, done, active, records, fits):
    out = []
    if q["req"] > level:
        out.append((f"level {q['req']}", None))
    if q.get("gate"):
        out.append((q["gate"], None))
    required, alternatives = requirements(q)
    if alternatives and not any(i in done for i in alternatives):
        choices = [i for i in alternatives if i in active or fits(i) or i not in records]
        if not choices:
            return []
        required.append(min(choices, key=lambda i: i not in active))
    for pre in dict.fromkeys(required):
        if pre not in done:
            out.append((records.get(pre, {}).get("name") or f"quest {pre}", pre))
    return out
