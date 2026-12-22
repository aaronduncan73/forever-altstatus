"""Only permanent exclusions constitute positive evidence for disposal."""


def _reason(qid, rule, done, race, cls):
    if qid in done:
        return "completed"
    if rule.get("r") and race and not rule["r"] & race:
        return "other faction or race"
    if rule.get("c") and cls and not rule["c"] & cls:
        return "other class"
    for other in rule.get("ex", ()):
        if other in done:
            return f"exclusive quest #{other} completed"


def reasons(item, index, active, done, race, cls):
    if item in (9240, 9241) or active is None:
        return ()
    uses, titles, repeatable, rules = index
    result = []
    for qid in uses.get(item, ()):
        if qid in active or qid in repeatable:
            return ()
        reason = _reason(qid, rules.get(qid, {}), done, race, cls)
        if not reason:
            return ()
        result.append(f"{titles.get(qid) or f'Quest #{qid}'} — {reason}")
    return tuple(result)
