# Recorded city streets

Only use your own walks. Keep raw SavedVariables outside the repository.
The generator reads the [schema 2 format](https://github.com/Polestar-Guides/polestar/blob/next/docs/RECORDING.md)
with the existing literal Lua reader. It exports zone coordinates, links in
yards, map ID, format version and source date. It never needs a Polestar
navigation database. The app reads only validated JSON.

Two kinds of positions are used. A **trail** (`/psrec trail on`) has one every yard or two and always
wins. **Background** positions, noted whenever `/psrec on` is active, are 10 to 30 yards apart and only fill
in what the trails leave out. See "Background positions" below.

Walks from the **companion addon** work too, on their own or together with Polestar recordings. See "Walks from
the companion addon" below.

1. Use `/psrec on` and `/psrec trail on` and walk the streets in both
   directions. Mark the end with `/psrec trail off`. Cover junctions,
   the flight master, destination doorways and the city gates. Avoid
   stacked floors, roofs and elevated crossings.
2. After logout, preserve a private copy of the recorder file. Supply all
   relevant files together on every rebuild. Overlapping copies are fine: each chunk counts once. A run replaces the graphs of
   cities represented in that run. It leaves other city files alone.
3. Run from the repository root, using the actual source date (without
   `--date` the newest input modification date in UTC is used).

```
python tools/make_citystreets.py --out staging --date 2026-12-21 walk1.lua walk2.lua
python tools/make_citystreets.py --out staging --check
```

4. Review the staged JSON. Put approved files only in `data/citystreets`,
   restart the app and run `python tools/make_citystreets.py --check`.
   With no files the optional check reports zero. The synthetic crossing
   and building tests still run. Never publish test geometry as real streets.
5. In Stormwind (1453), check the flight master to Grimand Elmore via the
   Trade District and Old Town. Check entry and exit through a gate, plus
   an unrelated trip outside the capital. Remove a bad graph and restart
   to restore Journal-only routing.

Samples must be on foot. Indoors is allowed.
Mounted, swimming, flying and ghost samples break a trail. A jump of up to
1.2 seconds is bridged from take-off to landing. A longer fall breaks the
trail, because nobody can walk back up a ledge. The importer also splits on map
changes, pauses and implausible jumps. A walk carries on through consecutive
chunks of one session. It discards fragments under eight yards. It joins crossings in 2D
and snaps within two yards. Check bridges manually because there is no
height in the position record. If a stop lies over or under another floor's
streets, list it with the street that leads to it under `DOORS` in the generator. If a straight,
open way between two walks wasn't recorded and you know it can be walked, add it under `LINKS`. A street needs to pass within 12 yards of
an endpoint, or within 40 if no Journal path is nearer. Eligible Journal nodes
at the city perimeter connect within 24 yards, and nodes further in connect
within 5. If only one end is near a street, the route uses the streets and the
Journal's paths together. Disconnected or uncovered routes use the original
walking network.

## Walks from the companion addon

Give each walk a name when you start it, such as `/fas walk start Ironforge streets`, and keep it with `/fas walk stop`
and `/reload`. Then name the walks to use, so that one recorded for something else isn't added to the streets:

```
python tools/make_citystreets.py --out staging --walk "Ironforge streets" --walk "Military Ward" ForeverAltStatus.lua
```

Without `--walk` the tool lists the names in the file. Supply every file and name again on each rebuild, as with
Polestar recordings.

The addon keeps a point only at a bend of over 1.5 yards or after 100 yards, so the tool fills in the straight lines
between them. It doesn't join a walk across a pause, a flight, a boat, a teleport, a loading screen or a place without
a map. Things to know:

- A walk that was mounted or swam at any time is refused, because the addon marks only the whole walk.
- The addon doesn't mark falls. Leave out a walk in which you dropped from a ledge, or pause it (`/fas walk pause`) before
  the drop. The same goes for Blink, Charge and other jumps of under 45 yards.
- A walk holds 3,000 points and the addon keeps the newest 30 walks, so copy the file before the oldest are replaced.

## Background positions

`tools/streetfill.py` adds them after the trails. Two that follow each other make a step. The speed and time
in the recording say how far the way between them can have strayed from a straight line, and the surest steps
are used first. A step is left out when the streets so far already join its ends by a way at most 1.4 times
as long (plus 4 yards). So every further walk can replace a cut corner with a better one, and a trail
replaces both on the next rebuild. Trail streets themselves never change.

A step of over 32 yards or a minute ends the walk, and so does a position in mid-air, a mount, or an area
without a map (the tram). A drop from a ledge between two positions can't be seen. Look at new streets on the
map before you publish them, and record a trail where one cuts a corner or goes through a wall. A run also
writes a city that you only passed through, so check which files changed.
