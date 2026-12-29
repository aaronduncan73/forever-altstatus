"""What everybody has in their bags, bank and mailbox, from whichever addon saw it last.

Baganator (Syndicator) says the most about a stack, so its copy comes first as long as it is as new as the others. Then
Altoholic's, unless the companion addon or Alts Forever saw the character later.
"""
from collections import Counter, defaultdict
from operator import itemgetter
import os
import time

from forever_app.saved.addontables import datastore_names, datastore_records, load, load_companion, short
from forever_app.saved import charread
from forever_altstatus.saved import datastore, endings, mail as mail_rules, people as saved_people
from forever_altstatus.saved.people import NOBODY
from forever_altstatus.saved.reader import FolderReader, Unusable, array_values, values
from forever_app.online import wowhead
from forever_app.saved import inventory, luasv

BAGS_WARN_FREE = 3


# DataStore's bag numbers: 0 the backpack, 1-4 the bags, 6-11 Forever's bank
# tabs (6 being the bank itself).
DS_BAGS, DS_BANK = (0, 1, 2, 3, 4), (6, 7, 8, 9, 10, 11)


def wowhead_names():
    """{itemID: name} from the Wowhead cache."""
    return {int(key): entry["name"] for key, entry in wowhead.load_cache().items() if key.isdigit() and entry.get("name")}


def syndicator_names(sv_dir):
    """{itemID: name} from every item link Syndicator has saved."""
    path = os.path.join(sv_dir, "Syndicator.lua")
    names = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as fh:
            for match in datastore.ITEM_LINK.finditer(fh.read()):
                names.setdefault(*_named(match))
    return names


def saved_names(sv_dir, people=NOBODY):
    """{itemID: name} from whatever the addons saved of everybody's items."""
    names = syndicator_names(sv_dir)
    for item, (_quality, name) in saved_people.item_names(load_companion(sv_dir)).items():
        names.setdefault(item, name)
    for person in people.values():
        for link in person.links():
            found = datastore.ITEM_LINK.search(link)
            if found:
                names.setdefault(*_named(found))
    return names


def _named(link):
    """(itemID, name) from a link. The ending isn't part of it: other pieces with that number have another."""
    return int(link[1]), endings.plain(link[2]) if endings.bonuses(link[0]) else link[2]


def _later(people, label):
    """{character: Person} for those Altoholic has nothing as new of."""
    return {label(name): person for name, person in people.items() if person.newest}


def datastore_containers(sv_dir, label=short):
    """{character: {bagID: bag record}} from Altoholic's DataStore_Containers."""
    return {who: record.get("Containers") or {} for who, record in datastore_records(
        sv_dir, "DataStore_Containers.lua", "DataStore_Containers_Characters", label)}


def _datastore_bags(sv_dir, label=short):
    """collect_bags' shape from DataStore_Containers."""
    out: dict[str, dict] = {}
    for who, containers in datastore_containers(sv_dir, label).items():
        bags, bag_slots = [], []
        for n in DS_BAGS:
            summary, slots = datastore.bag_contents(containers.get(n) or {}, "backpack" if n == 0 else "bag")
            if n == 0:
                summary["name"] = "Backpack"
            bags.append(summary)
            bag_slots.append(slots)
        bank, bank_slots = [], []
        for tab_id, n in enumerate(DS_BANK, 1):
            summary, slots = datastore.bag_contents(containers.get(n) or {}, "bank" if tab_id == 1 else "bag")
            if not slots:
                continue
            summary.update(tab_id=tab_id, source="Altoholic",
                           kind="bank" if tab_id == 1 else "bag")
            summary["name"] = summary["name"] or ("Bank" if tab_id == 1 else "Tab %d" % tab_id)
            bank.append(summary)
            bank_slots.append(slots)
        out[who] = {"bags": bags, "bank": bank or None, "bag_slots": bag_slots,
                    "bank_slots": bank_slots or None}
    return out


def stock(sv_dir, *, label=short, people=NOBODY):
    """{character: {itemID: count in bags and bank}}, without Baganator's."""
    out = {}
    for who, containers in datastore_containers(sv_dir, label=label).items():
        counts = defaultdict(int)
        for n in DS_BAGS + DS_BANK:
            for packed in ((containers.get(n) or {}).get("items") or {}).values():
                if packed:
                    counts[int(packed) >> 16] += int(packed) & 0xFFFF or 1
        out[who] = dict(counts)
    for name, person in people.items():
        if person.bags and (person.newest or label(name) not in out):
            counts = Counter()
            for (kind, _bound), count in saved_people.held(person).items():
                counts[endings.number(kind)] += count
            out[label(name)] = dict(counts)
    return out


def _written(sv_dir, filename, otherwise):
    try:
        return os.path.getmtime(os.path.join(sv_dir, filename))
    except OSError:
        return otherwise


def syndicator_containers(sv_dir, *, label=short, people=NOBODY):
    """{Syndicator's key: (its record, its bags, bank and mail)}, without whom another addon saw after Baganator was switched off:
    the game writes the file of every addon that is on, at each logout."""
    data = load(sv_dir, "Syndicator.lua").get("SYNDICATOR_DATA") or {}
    found = {key: (c, inventory.containers(c)) for key, c in (data.get("Characters") or {}).items() if isinstance(c, dict)}
    written, later = _written(sv_dir, "Syndicator.lua", time.time()), _later(people, label)
    return {key: held for key, held in found.items() if label(key) not in later or later[label(key)].at <= written + saved_people.SAME}


def collect_bags(sv_dir, label=short, *, observed=None, people=NOBODY):
    """{short name: {bags: [bag], bank: [bag] or None, bag_slots: [[slot]],
    bank_slots: [[slot]] or None, keyring_slots and mail_slots: [slot]
    (optional)}}.
    bag: {name, slots, free, bound, quality, item_id, kind} where kind is
    "backpack", "bag", "empty" (no bag in that slot) or "bank" (the bank's
    own tab). slot: None (empty) or {id, count, quality, name, bound}.
    Syndicator keeps every bag slot by slot, empty ones included, so a bag's
    size is its slot count. Forever's bank is tabbed: tab 1 is the bank
    itself and each further tab is a bag placed in the bank."""
    out, names = _datastore_bags(sv_dir, label), {}
    if observed is None:
        observed = syndicator_containers(sv_dir, label=label, people=people)
    if people:
        names = {item: name for item, (_quality, name) in saved_people.item_names(load_companion(sv_dir)).items()}
    for name, person in people.items():
        if person.bags and (person.newest or label(name) not in out):
            out[label(name)] = saved_people.bags(person, names)
    now = time.time()

    def slot_of(st):
        if st is None:
            return None
        return {"id": st.item_id, "count": st.count, "quality": st.quality,
                "name": st.name, "bound": st.bound, "link": st.link}

    def bag_of(entry, slots, kind):
        item = slot_of(inventory.stack(entry))
        return {"name": item["name"] if item else None, "slots": len(slots),
                "free": sum(1 for s in slots if s is None),
                "bound": item["bound"] if item else None,
                "quality": item["quality"] if item else None,
                "item_id": item["id"] if item else None,
                "kind": kind if item or kind in ("backpack", "bank") else "empty"}

    for key, (c, found) in observed.items():
        info = c.get("containerInfo") or {}
        contents = [[slot_of(x) for x in bag] for bag in found["bags"]]
        while len(contents) < 5:
            contents.append([])
        bag_slots = contents[:5]
        bags = [bag_of(None, bag_slots[0], "backpack")]
        bags[0]["name"] = "Backpack"
        holders = values(info.get("bags"))
        for i in range(4):
            bags.append(bag_of(holders[i] if i < len(holders) else None,
                               bag_slots[i + 1], "bag"))
        who = label(key)
        fallback = out.get(who, {})
        tabs = {holder["tab_id"]: (holder, slots)
                for holder, slots in zip(fallback.get("bank") or [], fallback.get("bank_slots") or [])}
        if found["bank_layout"] == "legacy":
            tabs.clear()  # Older bank containers have no reliable cross-addon tab mapping.
        holders = dict(inventory.indexed(info.get("characterBank") or info.get("bank")))
        metadata = dict(inventory.indexed(c.get("bankTabs")))
        for tab_id, raw in zip(found["bank_ids"], found["bank"] or []):
            slots = [slot_of(x) for x in raw]
            kind = "bank" if tab_id == 1 else "bag"
            b = bag_of(holders.get(tab_id), slots, kind)
            tab = metadata.get(tab_id)
            name = tab.get("name") if isinstance(tab, dict) else None
            b.update(tab_id=tab_id, source="Baganator", kind=kind)
            b["name"] = "Bank" if tab_id == 1 else b["name"] or name or "Tab %d" % tab_id
            tabs[tab_id] = b, slots
        ordered = [tabs[i] for i in sorted(tabs)]
        out[who] = {"bags": bags, "bank": [b for b, _ in ordered] or None,
                    "bag_slots": bag_slots, "bank_slots": [s for _, s in ordered] or None}
        if found["keyring"] is not None:
            out[who]["keyring_slots"] = [slot_of(s) for s in found["keyring"]]
        if found["mail"] is not None:
            out[who]["mail_slots"] = [{**(slot_of(s) or {}), "left": None if s.expires is None else (s.expires - now) / 86400}
                                      for s in found["mail"] if s]
    return out


def collect_mail(sv_dir, label=short, *, opened=None, people=NOBODY):
    """-> {character: [letter]} from whichever addon read that mailbox last:
    what each letter holds and how many days it has left, counted on from
    when the mailbox was opened. A letter with "returned" set is deleted when
    it runs out, not sent back. "read" is unset for one that another of your
    characters sent since. opened: filled with when each mailbox was last opened."""
    now = time.time()
    out, opened = {}, {} if opened is None else opened
    for who, record in datastore_records(sv_dir, "DataStore_Mails.lua", "DataStore_Mails_Characters", label):
        letters, updated = [], record.get("lastUpdate") or 0
        opened[who] = updated
        for m in array_values(record.get("Mails")):
            if not isinstance(m, dict) or m.get("daysLeft") is None:
                continue
            checked = m.get("lastCheck") or record.get("lastUpdate") or now
            left = float(m["daysLeft"]) - max(0, now - checked) / 86400.0
            link, sender = m.get("link") or "", m.get("sender") or ""
            match = datastore.ITEM_LINK.search(link)
            letters.append({
                "quality": mail_rules.link_quality(link),
                "left": left,
                "returned": bool(m.get("returned")),
                "item_id": m.get("itemID"),
                "link": link or None,
                "name": match.group(2) if match else (m.get("subject") or "a letter"),
                "count": m.get("count") or 1,
                "money": m.get("money") or 0,
                "sender": sender if "Auction House" in sender else label(sender),
                "read": checked <= updated + 60,
            })
        # DataStore lists a letter and each thing attached to it separately;
        # keep the bare letter only when nothing is attached to it.
        attached = {round(letter["left"], 3) for letter in letters if letter["item_id"]}
        letters = [letter for letter in letters if letter["item_id"] or letter["money"]
                   or round(letter["left"], 3) not in attached]
        out[who] = sorted(letters, key=itemgetter("left"))
    for name, person in people.items():
        who = label(name)
        if who in opened and person.mail_at <= opened[who] + saved_people.SAME:
            continue
        if person.mail is not None:
            out[who] = sorted((dict(letter, sender=letter["sender"] if "Auction House" in letter["sender"] else label(letter["sender"]))
                               for letter in person.mail), key=itemgetter("left"))
            opened[who] = person.mail_at
        elif person.stacks is not None:         # what is in it is with their bags, and no letter is
            out.pop(who, None)
            opened[who] = person.mail_at
    return out


def collect_mailboxes(sv_dir, *, label=short, bags, people=NOBODY):
    """-> ({character: [cell]}, {character: [cell]}): what is in each mailbox
    now, by whichever addon saw it last, and what ran out in it, with where
    each letter "went". See forever_altstatus/saved/mail.py."""
    opened, now = {}, time.time()
    letters = collect_mail(sv_dir, label, opened=opened, people=people)
    saved = _written(sv_dir, "Syndicator.lua", now)
    stale = {who for who, at in opened.items() if saved + 3600 < at <= now}
    return mail_rules.settled(mail_rules.mailboxes(letters, bags, stale), opened, now)


def collect_items(sv_dir, *, bags=None, label=short, observed=None, links=None, mail=None, people=NOBODY):
    """-> list of {item, id, kind, character, where, count, bound, unknown,
    source}, one per kind of item, holder and place. prices.valued adds the worth.
    bound: how many of the count are confirmed soulbound; unknown: how many
    have no binding recorded (all of them in Altoholic's copy, where bound is
    None). Bank quantities come from the same selected tabs as Bags. A
    mixed-source row retains the binding counts from each contributing tab.
    mail: what is in each mailbox, as `collect_mailboxes` has it."""
    names = wowhead_names()
    names.update(saved_names(sv_dir, people) if links is None else links)
    if observed is None:
        observed = syndicator_containers(sv_dir, label=label, people=people)
    if bags is None:
        bags = collect_bags(sv_dir, label, observed=observed, people=people)
    if mail is None:
        mail, _gone = collect_mailboxes(sv_dir, label=label, bags=bags, people=people)
    rows, covered = [], set()
    for who, (_, slots) in sorted(observed.items()):
        inventory.slot_names(slots, names)
        covered.add(label(who))
        rows.extend(inventory.stock_rows(label(who), "bags", inventory.totals(slots["bags"]), "Baganator", names))
    for who, entry in bags.items():
        counts, sources = inventory.bank_counts(entry, names)
        rows.extend(inventory.stock_rows(who, "bank", counts, sources, names))
    later = _later(people, label)
    for who, containers in sorted(datastore_containers(sv_dir, label).items()):
        # Only where Syndicator didn't see the bags, and nobody else did later.
        if who not in covered and containers and not (who in later and later[who].bags):
            covered.add(who)
            rows.extend(inventory.stock_rows(who, "bags", _bag_counts(containers, names), "Altoholic", names))
    for name, person in sorted(people.items()):
        if label(name) not in covered:
            rows.extend(inventory.stock_rows(label(name), "bags", saved_people.held(person, bank=False), person.source, names))
    for who, cells in sorted(mail.items()):
        rows.extend(_mail_rows(who, cells, names))
    for row in rows:
        if row["item"].startswith("item ") and names.get(row["id"]):
            row["item"] = names[row["id"]]
    return rows


def _bag_counts(containers, names):
    counts = Counter()
    for n in DS_BAGS:
        bag = containers.get(n) or {}
        for index in (bag.get("items") or {}):
            slot = datastore.slot(bag, index)
            if slot:
                counts[endings.of(slot), None] += slot["count"]
                inventory.note_name(names, endings.of(slot), slot["name"])
    return counts


def _mail_rows(who, cells, names):
    """What is in one mailbox, by item. Altoholic doesn't say what is bound."""
    counts, sources = Counter(), defaultdict(set)
    for cell in cells:
        if cell["id"]:
            kind = endings.kind(int(cell["id"]), cell.get("link"))
            counts[kind, cell["bound"]] += int(cell["count"] or 1)
            sources[kind].add(cell.get("source") or ("Altoholic" if cell["bound"] is None else "Baganator"))
            inventory.note_name(names, kind, cell["name"])
    return inventory.stock_rows(who, "mail", counts, {kind: " + ".join(sorted(s)) for kind, s in sources.items()}, names)


def holdings_stock(folder):
    """Use the same item rows as the window. The caller adds the prices."""
    sv_dir = FolderReader(folder, luasv.load)
    sv_dir.observe("Syndicator.lua")
    try:
        _rows, _label, people = charread.read_folder(sv_dir)
    except Unusable:
        people = NOBODY
    data = load(sv_dir, "Syndicator.lua").get("SYNDICATOR_DATA") or {}
    names = [*(data.get("Characters") or {}), *datastore_names(sv_dir, label=str).values(), *people]
    # DataStore can contain a bare first name for a character whose
    # Syndicator entry gives the surname. Only distinct full names prove a collision.
    shared = charread.shared_first_names(n for n in names if " " in n.split("-")[0])
    rows = collect_items(sv_dir, label=lambda n: charread.label(n, shared), people=people)
    sv_dir.manifest.verify()
    return rows
