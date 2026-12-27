"""Offline raid gates from VoidQuest. Never execute installed Lua."""
import re
import time
from pathlib import Path

from forever_app.quests import voidquest


def parse(text):
    table = re.search(r"(?m)^\s*VoidQuest\.ForeverRaidQuests\s*=\s*\{([^{}]*)\}", text)
    if not table:
        raise ValueError("Missing ForeverRaidQuests table")
    rows = {}
    for line in table[1].splitlines():
        code, _, comment = line.partition("--")
        if not code.strip():
            continue
        m = re.fullmatch(r'\s*\[(\d+)\]\s*=\s*"([^"]+)"\s*,?\s*', code)
        if not m or not all(part.strip() for part in re.split(r"[+/]", m[2])):
            raise ValueError("Invalid raid rule")
        parent = re.search(r"after quest (\d+)", comment)
        row = {"needs": m[2]}
        if parent:
            row["after"] = int(parent[1])
        rows[int(m[1])] = row
    if not rows:
        raise ValueError("Empty raid rules")
    return rows


def load(path):
    rows = {int(i): row for i, row in voidquest.load("raidquests").items()}
    try:
        local = parse(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, TypeError):
        return rows
    for i, row in local.items():
        if rows.get(i, {}).get("needs") == row["needs"]:
            row = {**rows[i], **row}
        rows[i] = row
    return rows


def normalise(name):
    name = name.replace("’", "'").strip().casefold()
    return {"temple of ahn'qiraj": "ahn'qiraj", "ahn'qiraj temple": "ahn'qiraj"}.get(name, name)


def missing(rows, qid, done, lockouts=None, rules=None):
    """Plus joins required groups. Slash joins alternatives within a group.
    A completed ancestor proves only its own requirements, never every raid
    on the character. A disjunction proves that group, not a specific raid."""
    if qid not in rows or qid in done:
        return ""
    now = time.time()
    unlocked = {normalise(n) for n, expires in (lockouts or {}).items() if expires > now}

    def groups(i):
        for group in rows[i]["needs"].split("+"):
            names = [s.strip() for s in group.split("/")]
            yield names, {normalise(n) for n in names}

    seen, pending, proven = set(), [qid], []
    while pending:
        i = pending.pop()
        if i in seen:
            continue
        seen.add(i)
        if i in done and i in rows:
            proven.extend(ids for _, ids in groups(i))
        parent = rows.get(i, {}).get("after")
        if parent:
            pending.append(parent)
        rule = (rules or {}).get(i, {})
        pending.extend(rule.get("pa") or ())
        pending.extend(rule.get("py") or ())
    needs = []
    for names, ids in groups(qid):
        if not ids.intersection(unlocked) and not any(group <= ids for group in proven):
            needs.append(" or ".join(names))
    return " and ".join(f"({n})" if " or " in n and len(needs) > 1 else n for n in needs)
