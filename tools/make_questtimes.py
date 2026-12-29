"""Collect the quest times that players sent, and build the ones that come with the program.

    make_questtimes.py FOLDER               what the messages and files in it hold. Changes nothing
    make_questtimes.py FOLDER --accept      keep it, and build
    make_questtimes.py --list               who sent what
    make_questtimes.py --forget NUMBER      drop everything from a player, and build
    make_questtimes.py --check              the built files match what was accepted

Save what players sent in one folder, under any names: the text of their messages, and the files they attached. Other
messages in between do no harm, and the parts of a long text may be in several files.

Only times that the sender ticked as free to share on are taken. What a player sends again replaces what they sent
before. A quest's time comes with the program once three players roughly agree on it, and then the middle one counts.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from forever_app.equipment import gearplan  # noqa: E402
from forever_app.quests import bundledtimes, questdata, questshare  # noqa: E402
from forever_app.saved import swaps  # noqa: E402
from forever_altstatus import messages  # noqa: E402
from forever_altstatus.journeys import exchange  # noqa: E402
from forever_altstatus.wording import part, plural  # noqa: E402

LEDGER = Path(__file__).with_name("questtimes_accepted.json")
OUTPUT = bundledtimes.PATH.parent
PRIVATE = "Not free to share on"
SAID = {swaps.NEW: "new", swaps.NEWER: "newer than before", swaps.SAME: "here already", swaps.OLDER: "older than what is here",
        questshare.ODD: "left out for an unusual time", questshare.TOO_LOW: "left out for too low a level",
        questshare.UNKNOWN: "left out for a quest nobody knows", PRIVATE: "left out as not free to share on"}
LICENCE = """Forever Alt Status quest times
(times.json in this folder)

Copyright (c) 2026 aaronduncan73 and the players who sent their times. Those who wanted credit are named in the file.

Licensed under the Creative Commons Attribution 4.0 International licence (CC BY 4.0).
SPDX-License-Identifier: CC-BY-4.0

You may copy, share, change and reuse the times, also commercially, as long as you:
  - give credit: "Quest times from Forever Alt Status by aaronduncan73 and contributors", with the names in the file,
    and a link to https://github.com/aaronduncan73/forever-altstatus
  - link to the licence
  - say if you changed anything.

The full licence, which applies over this summary, is at
https://creativecommons.org/licenses/by/4.0/legalcode

The program itself is separate and stays under the MIT licence.
"""


def player(by, sender):
    return "%s (%s)" % (by or "A player", sender[:8])


def load(ledger):
    """Every record that was accepted. The list has one line for each player."""
    if not ledger.exists():
        return []
    records = [record for doc in json.loads(ledger.read_text(encoding="utf-8")) for record in questshare.SWAP.unpack(doc)]
    if not all(record.reuse for record in records) or len({record.key for record in records}) != len(records):
        raise ValueError("Unexpected content in " + ledger.name)
    return records


def store(ledger, records):
    players = {}
    for record in sorted(records, key=lambda r: (r.sender, r.by, r.quest)):
        players.setdefault((record.sender, record.by), []).append(record)
    if not players:
        ledger.unlink(missing_ok=True)
        return
    lines = (json.dumps(questshare.SWAP.pack(found, *who, True), ensure_ascii=False, separators=(",", ":"))
             for who, found in players.items())
    ledger.write_text("[\n" + ",\n".join(lines) + "\n]\n", encoding="utf-8", newline="\n")


def read(folder):
    """-> (the records in all the files of the folder, [what is wrong with others])"""
    inbox, records, wrong = messages.Inbox("a text of " + questshare.SWAP.what), [], []
    for path in sorted(path for path in Path(folder).rglob("*") if path.is_file() and not path.name.startswith(".")):
        try:
            found, bad = questshare.SWAP.bring(path.read_bytes(), inbox)
        except ValueError as err:
            found, bad = [], [str(err)]
        records += found
        wrong += ["%s: %s" % (path.relative_to(folder), words) for words in bad]
    return records, wrong + inbox.missing


def sort_out(accepted, records, zones):
    """-> (what is accepted with these, [what became of each player's])"""
    kept, players = {record.key: record for record in accepted}, {}
    for record in sorted(records, key=lambda r: (r.month, r.count)):        # of two texts from one player the newer one counts
        state = questshare.SWAP.beside(record, kept.get(record.key), questshare.against(zones, record)) if record.reuse else PRIVATE
        if state in swaps.TAKEN:
            kept[record.key] = record
        players.setdefault((record.by, record.sender), Counter())[state] += 1
    said = [(player(*who), ", ".join("%d %s" % (states[state], words) for state, words in SAID.items() if states[state]))
            for who, states in sorted(players.items())]
    return list(kept.values()), ["%s: %s" % line for line in said]


def built(records):
    """{name: its bytes} of the files that ship. There are none until three players agree on a quest."""
    times = questshare.agreed(records)
    if not times:
        return {}
    names = sorted({record.by for record in records if record.by and record.quest in times})
    head = json.dumps(dict(format=bundledtimes.FORMAT, licence=exchange.LICENCE, by=names), ensure_ascii=False, indent=1)
    rows = ",\n".join('  "%d": [%d, %d]' % (quest, round(time.seconds), time.players) for quest, time in sorted(times.items()))
    text = '%s,\n "quests": {\n%s\n }\n}\n' % (head.removesuffix("\n}"), rows)
    bundledtimes.check(json.loads(text))
    return {bundledtimes.PATH.name: text.encode("utf-8"), "LICENSE": LICENCE.encode("utf-8")}


def build(records, output):
    files = built(records)
    if files:
        output.mkdir(parents=True, exist_ok=True)
    for name in bundledtimes.PATH.name, "LICENSE":
        if name in files:
            (output / name).write_bytes(files[name])
        else:
            (output / name).unlink(missing_ok=True)
    if not files and output.is_dir() and not any(output.iterdir()):
        output.rmdir()


def check(records, output):
    here = {path.name: path.read_bytes().replace(b"\r\n", b"\n") for path in output.iterdir()} if output.is_dir() else {}
    if here != built(records):
        raise ValueError("The built quest times differ from the accepted ones. Run the tool again with --accept or --forget")


def agreement(records):
    """Two lines: how many quests come with the program, and how many need only one more player."""
    quests = questshare.by_quest(records)
    near = sum(len(questshare.players(found)) == questshare.ENOUGH - 1 for found in quests.values())
    return "Three players agree, so these come with the program: %s\nTimed by two players so far: %s" % (
        part(len(questshare.agreed(records)), len(quests), "quest"), plural(near, "quest"))


def collect(folder, ledger, output, accept):
    records, wrong = read(folder)
    accepted, said = sort_out(load(ledger), records, gearplan.ZoneXP("no game", questdata.BundledDB()))
    print("\n".join([*said, *wrong, agreement(accepted)]))
    if accept:
        store(ledger, accepted)
        build(accepted, output)
        print("Kept, and built.")
    else:
        print("Nothing was changed. Add --accept to keep this.")


def forget(numbers, ledger, output):
    records = load(ledger)
    for number in numbers:
        found = {record.sender for record in records if record.sender.startswith(number)}
        if len(found) != 1:
            raise ValueError("%s players have a number that starts with %s" % (len(found) or "No", number))
        records = [record for record in records if record.sender not in found]
    store(ledger, records)
    build(records, output)
    print("Forgotten.\n" + agreement(records))


def main(argv=None, ledger=LEDGER, output=OUTPUT):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", nargs="?", type=Path)
    parser.add_argument("--accept", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--forget", nargs="+", metavar="NUMBER")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.check:
            records = load(ledger)
            check(records, output)
            print(len(questshare.agreed(records)), "bundled quest times checked")
        elif args.list:
            players = Counter((record.by, record.sender) for record in load(ledger))
            print("\n".join(["%s: %s" % (player(*who), plural(count, "quest")) for who, count in sorted(players.items())] or ["Nobody yet."]))
        elif args.forget:
            forget(args.forget, ledger, output)
        elif args.folder and args.folder.is_dir():
            collect(args.folder, ledger, output, args.accept)
        else:
            parser.error("Give the folder with what players sent.")
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
