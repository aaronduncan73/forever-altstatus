"""Quests of one name in a chain, told apart: "Look to the Stars (part 2 of 4)"."""


def part_name(name, quest, chain, records):
    """`chain`: [(quest ID, step)] in order. Quests that share a step are a choice, so they are the same part."""
    steps = dict(chain)
    same = sorted({step for qid, step in chain if (records.get(qid) or {}).get("name") == name})
    if len(same) < 2 or steps.get(quest) not in same:
        return name
    return "%s (part %d of %d)" % (name, same.index(steps[quest]) + 1, len(same))
