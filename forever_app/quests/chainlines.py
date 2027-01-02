"""What next?'s answer for a quest chain in words: carry on, do it later, or leave it for now."""
from functools import partial

from forever_altstatus.quests import chains
from forever_altstatus.wording import plural


def answer(chain):
    if chain.answer == chains.NOW:
        return "Carry on: stop %d" % chain.stop
    if chain.answer == chains.LATER:
        return "Pick it up, do it later"
    if chain.answer == chains.NO_ROOM:
        return "No room for it"
    return "Leave it for now"


def to_pick_up(hub):
    """'Pick up Magical Analysis for later', for the lists that have no room for the reasons. '' when there is nothing."""
    names = [chain.name for chain in hub.get("chains", ()) if chain.answer == chains.LATER]
    return "Pick up %s for later" % " and ".join(names) if names else ""


def way(chain):
    if not chain.zone:
        return ""
    if chain.minutes is None:
        return "It leads to %s%s. How long that takes isn't known." % (chain.zone, " and back" if chain.back else "")
    return "It leads to %s%s, about %d min%s." % (
        chain.zone, " and back" if chain.back else "", max(1, round(chain.minutes)), " each way" if chain.back else " away")


def gives(chain):
    pay = ["%s XP" % format(chain.xp, ",")] if chain.xp else []
    pay += ["a +%.1f upgrade" % chain.upgrade] if chain.upgrade else []
    return "The %s left give %s." % (plural(chain.left, "step"), " and ".join(pay)) if pay else ""


def hurdle(chain):
    if not chain.hurdle:
        return ""
    step = "It" if chain.hurdle.quest == chain.quest else chain.hurdle.name
    return step + (" needs a group." if chain.hurdle.group else " can join the route from level %d." % chain.hurdle.level)


def reason(chain):
    said = ["Your quest log has no room left for it on this route." if chain.answer == chains.NO_ROOM else "",
            "%s starts it." % chain.giver if chain.giver else "", way(chain), gives(chain), hurdle(chain),
            "Goes well with %s." % chain.near if chain.near else ""]
    return " ".join(filter(None, said))


def lines(parts, hub, following, follow):
    """The chains of one stop. `follow(quest ID)` puts one first. `following` is the one that is first already."""
    for chain in hub.get("chains", ()):
        parts += [("\tNext in the chain: ", "dim"), (chain.name, "", ("quest", chain.quest)),
                  ("  (step %d of %d)  " % (chain.step, chain.steps), "dim"),
                  (answer(chain) + "\n", "gain" if chain.answer == chains.NOW else "sub")]
        if chain.answer == chains.NOW:
            continue
        parts.append(("\t" + reason(chain), "dim"))
        blocked = chain.hurdle and chain.hurdle.quest == chain.quest
        if follow and not blocked and chain.quest not in following:
            parts.append(("  Follow this chain", "link", ("call", partial(follow, chain.quest))))
        parts.append(("\n", ""))


def leads_on(parts, hub):
    """The other quests that a stop opens up, as links."""
    told = {chain.quest for chain in hub.get("chains", ())}
    others = [(quest, name) for quest, name in hub["unlocks"] if quest not in told]
    if not others:
        return
    parts.append(("\t%s: " % ("Also leads on to" if told else "Leads on to"), "dim"))
    for i, (quest, name) in enumerate(others[:6]):
        parts += [(", " if i else "", "dim"), (name, "", ("quest", quest))]
    parts.append(("\n", ""))
