"""Shared rich text for What next, ranked starts and dungeon preparation."""
from functools import partial

import errlog


def title(h):
    return "%s %.0f,%.0f" % (h["zone"], h["x"], h["y"])


def travel(h):
    kinds = [leg["kind"] for leg in (h.get("journey") or {}).get("legs", [])]
    modes = list(dict.fromkeys("flight" if k == "fly" else k for k in kinds if k != "walk"))
    how = " by " + " and ".join(modes) if modes else " on foot" if kinds else " estimated"
    return ("%d min" % round(h["travel"]) if h["travel"] >= 1 else "<1 min") + how


def quests(parts, h, uncertain):
    for e in h["quests"]:
        parts.append(("\t", ""))
        parts.append((e["name"], "", ("quest", e["id"])))
        bits = ["%d" % e["level"]]
        if e.get("action") and not e.get("ready"):
            bits.append(e["action"].lower())
        if e.get("ready"):
            ready = "probably done, hand in" if uncertain else "done, hand in"
            bits.append(ready + (" to %s" % e["to"] if e["to"] else ""))
        elif e["status"] == "log":
            bits.append("in the log" + (", hand in to %s" % e["to"] if e["to"] else ""))
        elif e["from"]:
            bits.append("from %s" % e["from"])
        parts.append(("  (%s)" % ", ".join(bits), "dim"))
        parts.append(("  %s XP" % format(e["xp"], ","), ""))
        if e["upgrade"]:
            parts.append(("  +%.1f upgrade" % e["upgrade"], "gain"))
        if e["hard"]:
            parts.append(("  harder", "bad"))
        parts.append(("\n", ""))
    if h["unlocks"]:
        parts.append(("\tLeads on to: ", "dim"))
        for i, (qid, name) in enumerate(h["unlocks"][:6]):
            parts.append((", " if i else "", "dim"))
            parts.append((name, "", ("quest", qid)))
        parts.append(("\n", ""))


def stops(parts, route, journey, uncertain, show_map):
    hubs = route["stops"]
    parts.append(("\nYour route: %d stop%s in order\n" % (len(hubs), "" if len(hubs) == 1 else "s"), "head"))
    for n, h in enumerate(hubs, 1):
        parts.append(("\n%s · %s to %s\n" % ("Then" if n > 1 else "Start", travel(h), h["zone"]), "dim"))
        parts.append((f"{n}. {title(h)}", "sub"))
        directions = []
        if h.get("journey") and journey:
            try:
                directions = journey.directions(h)
            except Exception:
                errlog.note()
        if directions:
            stop = (h["x"], h["y"], h["journey"])
            parts.append(("  Map", "link", ("call", partial(show_map, h["zone"], stop=stop))))
        elif any(e.get("action") for e in h["quests"]):
            stop = (h["x"], h["y"], None, "Preparation", "Quest stop")
            parts.append(("  Map", "link", ("call", partial(show_map, h["zone"], stop=stop))))
        parts.append(("\n%d quest%s · %s XP · about %d min incl. travel\n" %
                      (len(h["quests"]), "" if len(h["quests"]) == 1 else "s",
                       format(h["xp"], ","), round(h["minutes"] + h["travel"])), "dim"))
        if directions:
            parts.append((" ".join(directions) + "\n", "directions"))
        quests(parts, h, uncertain)


def alternatives(parts, text, others, expanded, choose, uncertain):
    """Only the quest bodies are elided. Reuse ten tags across all characters."""
    if not others:
        return
    parts.append(("\nOther places to start (ranked)\n", "head"))
    parts.append(("Select a place to show or hide its quests.\n", "dim"))

    def toggle(tag, key):
        expanded.symmetric_difference_update({key})
        text.tag_configure(tag, elide=key not in expanded)

    for n, h in enumerate(others, 1):
        tag, key = "alt_body_%d" % n, h["key"]
        text.tag_configure(tag, elide=key not in expanded)
        parts.append((f"\n{n}. {title(h)}", "link", ("call", partial(toggle, tag, key))))
        total = round(h["minutes"] + h["travel"])
        parts.append((f"\n{h['xp']:,} XP · {total} min incl. {travel(h)} travel\n", "dim"))
        body = []
        quests(body, h, uncertain)
        for part in body:
            parts.append((*part[:2], part[2] if len(part) > 2 else None, tag))
        parts.append(("Start the route here\n", "link", ("call", partial(choose, key))))

def build(app, notebook):
    from routepanel import RoutePanel
    return RoutePanel(app, notebook).build()
