"""Who teaches each lesson of a profession plan, and the way to them."""
from functools import partial
from typing import NamedTuple

from forever_altstatus.professions import trainers, training
from forever_app.maps import outdoor, travel, zoneborders
from forever_app.professions import skillup


class Visit(NamedTuple):
    """A trainer that the plan has sent the character to."""
    npc: int
    lesson: str         # what the trip was for
    skill: int          # the character's skill by then
    level: int          # the level that this lesson asks for


def main_parts(journey, mid):
    """"Boat to Auberdine, fly to Rut'theran Village, portal to Darnassus": the trip without its short walks, or "" for a
    walk inside one zone. `mid` is the zone it ends in."""
    legs = (journey or {}).get("legs") or ()
    if all(leg["kind"] == "walk" for leg in legs) and (not legs or zoneborders.zone_of(legs[0]["start"]) == mid):
        return ""
    words, total = [], sum(leg["seconds"] for leg in legs)
    for leg in legs:
        kind = leg["kind"]
        if kind == "walk":
            if leg["seconds"] * 3 >= total and zoneborders.zone_of(leg["start"]) != zoneborders.zone_of(leg["end"]):
                words.append("walk " + travel.heading(leg, outdoor.ZONES[mid][0] if leg["dst"] == "G" else leg["to"]))
        elif kind == "teleport":
            words.append(leg["action"][0].lower() + leg["action"][1:])
        elif kind == "portal":
            words.append(leg["route"][0].lower() + leg["route"][1:])
        else:
            words.append(f"{kind} to {leg['to']}")
    text = ", ".join(words)
    return text[:1].upper() + text[1:]


class LessonWays:
    """The trainers of one plan, in the order of its steps. The trip to each is given once. Make a new one for each
    drawing: only which directions are open is kept, in `tab.open_ways`."""

    def __init__(self, tab, who, prof):
        self.tab, self.app, self.panel, self.who, self.prof = tab, tab.app, tab.app.panel, who, prof
        self.data = skillup.load(self.app.game_addons)
        self.level = (self.app.by_name.get(who) or {}).get("level") or 0
        self.visits = []
        self.told = {}              # npc -> the lesson that has the trip
        self.assumed = False        # whether it has said that flight points are taken as known

    # ---- the lines in a plan --------------------------------------------------------------
    def lessons(self, parts, sources, skill, optional=False):
        """The recipes to learn for a step that is made at this skill. Nobody counts on the trip for an `optional` one."""
        for craft, lesson in sources:
            if "fee" in lesson:
                self.learn(parts, craft, lesson, skill, optional)
            item = lesson.get("item")
            if item:
                label = self.panel.item_name(item)
                if label == f"item {item}":
                    label = f"Recipe for {craft} (#{item})"
                hint = self.tab.drop_hint(self.data, item)
                prompt = "Or use " if "fee" in lesson else "Learn from "
                parts.append((prompt + label, "link", ("call", partial(self.panel.open_recipe_source, self.who, craft, item))))
                parts.append(((" · " + hint if hint else "") + "\n", "dim"))

    def learn(self, parts, craft, lesson, skill, optional=False):
        teachers = skillup.teachers(self.data, lesson)
        skill = max(skill, lesson["skill"])         # a Master Tailor turns away a tailor on 190, but not at the step at 200
        places = self.panel.profession_trainers(self.who, self.prof, None, teachers, skill) if teachers else []
        visit = Visit(0, craft, -1 if optional else skill, lesson.get("level", 0))
        place, earlier = self.choose(places, lesson["skill"], visit.level)
        page = partial(self.panel.open_trainer, self.who, self.prof, craft, None, place and place["npc"], skill)
        parts += [(f"Learn {craft}", "link", ("call", page)), (f"  ·  {self.panel.fee_text(lesson['fee'])}\n", "dim")]
        later = not place and teachers and self.panel.profession_trainers(self.who, self.prof, None, teachers, 300)
        if later:
            parts.append(("%s in %s teaches it, but only from a skill of %d.\n" % (
                later[0]["name"], later[0]["zone"], trainers.trains_from(later[0]["title"])), "warn"))
        else:
            self.way(parts, place, earlier, visit, page, "Learn")

    def train(self, parts, rank, cap):
        """The rank that lets the skill go past `cap`."""
        _, need, level = training.rank_steps(self.prof)[cap]
        place, earlier = self.choose(self.panel.profession_trainers(self.who, self.prof, rank), need, level)
        page = partial(self.panel.open_trainer, self.who, self.prof, None, rank, place and place["npc"])
        self.way(parts, place, earlier, Visit(0, f"the {rank} rank", cap, level), page, "Train")

    def choose(self, places, skill, level):
        """(who to learn it from, the visit when that can be done or None). Somebody the plan visits anyway comes before
        somebody nearer, when the character has the skill and the level by then."""
        by_npc = {place["npc"]: place for place in places}
        for visit in self.visits:
            if visit.npc in by_npc and visit.skill >= skill and max(self.level, visit.level) >= level:
                return by_npc[visit.npc], visit
        return (places[0] if places else None), None

    def way(self, parts, place, earlier, visit, page, verb):
        if not place:
            parts.append((f"No trainer is known who teaches this to {self.who}.\n", "warn"))
            return
        if earlier:
            parts.append((f"{verb} it on the same visit as {earlier.lesson}, from {place['name']}.\n", "gain"))
            return
        self.visits.append(visit._replace(npc=place["npc"]))
        access = self.app.routes.access_for(self.who)
        place = access.visit(place)
        self.panel.service_line(parts, self.who, place, page)
        if place["npc"] in self.told:
            parts.append((f"The same way as for {self.told[place['npc']]}.\n", "dim"))
            return
        if words := main_parts(place["journey"], place["mid"]):
            self.told[place["npc"]] = visit.lesson
            self.trip(parts, access.om, place, visit.lesson, words)

    # ---- the trip --------------------------------------------------------------------------
    def trip(self, parts, om, place, lesson, words):
        key = self.who, self.prof, lesson
        shown = key in self.tab.open_ways
        parts += [(words + "  ·  ", "dim"), ("Hide directions" if shown else "Directions", "link", ("call", partial(self.turn, key))),
                  ("\n", "")]
        if shown:
            parts += [(line + "\n", "directions") for line in travel.describe(om, place["journey"], place["name"])]
        if not self.assumed and not self.app.taxi.get(self.who) and any(leg["kind"] == "fly" for leg in place["journey"]["legs"]):
            self.assumed = True
            parts.append(("The trips in this plan assume that all friendly flight points are known.\n", "dim"))

    def turn(self, key):
        """Open or close the directions. The plan is drawn again, and stays where it was being read."""
        self.tab.open_ways ^= {key}
        text, links = self.panel.drawer_text, self.panel.links
        top, at = text.index("@0,0"), links.at
        self.panel.nav["stack"].pop().reopen()
        text.yview(top)
        links.at = at
