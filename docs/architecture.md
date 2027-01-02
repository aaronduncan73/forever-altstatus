# How it fits together

[Back to working on the code](../CONTRIBUTING.md)

The program reads files that game addons saved at the last logout, and shows them in one window. It has no server and
no database, and it never talks to the game.

```mermaid
flowchart LR
    game["The game's SavedVariables<br>(one Lua file for each addon)"] --> luasv["saved/luasv.py<br>text to tables"]
    luasv --> readers["saved/altdata.py and<br>forever_altstatus/saved<br>tables to plain facts"]
    readers --> accounts["saved/accounts.py<br>one list from every account"]
    data["data/<br>quests, maps, recipes"] --> rules
    accounts --> snapshot["saved/snapshot.py and App<br>what is loaded now"]
    snapshot --> rules["forever_altstatus<br>the rules"]
    rules --> tabs["tab_*.py<br>and the details panel"]
    snapshot --> tabs
    tabs --> own["Your own files<br>settings, notes, plans"]
```

## The layers

| Layer | Where | May import |
|---|---|---|
| The rules | `forever_altstatus/` | Only itself and Python. No window, no settings, nothing of `forever_app`. |
| Window pieces | `forever_ui/` | The rules and a few small helpers named in `tests/test_architecture.py`. |
| The program: readers, adapters and tabs | `forever_app/`, in a folder for each subject | Everything but the files that start it. |
| What you start | `Forever Alt Status.pyw`, `altgui.py`, `altstatus.py` and `ahprice.py`, at the top | Everything. |

`tests/test_architecture.py` enforces this and fails on any loop between files. New rules go in
`forever_altstatus/`, where they can be tested without a window. A new part of the
program goes into the folder of its subject in `forever_app/`: [Every file](files.md) says what each folder is for.

## From start to window

1. `Forever Alt Status.pyw`, `altstatus.py --gui` or the built program calls `altgui.run`. `onecopy.take` stops a
   second start on the same settings folder, after the open window has come forward.
2. `gamefolder` finds the SavedVariables folder. When it can't, `firstrun` helps to get there and `accountchoice` asks which.
3. `altgui.launch` opens the window in its place. `loadingview.LoadingView` fills it and says that the characters are being
   read, and closing the window ends the program.
4. `altgui.read` does all the reading, on a worker: the saved files with `accounts.load_settled`, which waits if the game is
   saving at that moment (`altdata.load_all` reads each account), and what other addons know with `referencedata.read`.
5. `App.read_data` checks what was loaded and publishes all of it together.
6. `MainWindow.build` puts the window together. Each tab builds its page and fills it from `App`.

**Refresh** repeats steps 4 and 5 on a worker, when the game has saved or at F5. If loading fails, the old data stays on
the screen. If it works, the snapshot's number goes up, caches that were registered with it are emptied, and every tab is
marked as out of date (`tabfills.py`). The tab in view is drawn at once. The others follow one at a time in spare
moments, so the window never stops for long. Opening a tab always draws it first if it is out of date. Dungeons, Raids
and Legacy are drawn only when they are opened.

What other addons know (quests, loot, the Dungeon Journal) belongs to `app.reference` (`referencedata.py`). It takes long
to read and rarely changes, so a refresh keeps it unless one of those addons was updated. F5 always reads all of it again.
A page never has to read or wait: `app.reference.plan`, `.zones` and `.loot` are there from the start. If Questie's quests
can't be read, the program's own ones take their place, `app.reference.failed` says why, the bar at the top of the window
says so (`refreshview.py`), and each refresh tries again. Without those too, `plan` and `zones` are None and only `loot`
is left.

## A damaged file

A game that crashes leaves half a file behind. `ForgivingReader` turns that into a warning in the message bar, and
the rest still loads. A part that can't be read is tried again
without the character whose record is wrong (`saved/apart.py`), so one record never empties a list for everyone. Only when no character can be read does the
program stop, with `Unusable` and a sentence for the player.

The program's own files go through `safefile`. One that can't be read gives way to its backup, or starts empty. `safefile.unreadable`
says which, the bar at the top tells the player, and the next save puts the damaged one aside instead of replacing it. Put a new file in
the place of an old one with `safefile.put`: Windows refuses that while another program reads the old one, so it tries again.

## Threads

Tk may be used from one thread only. Slow work follows one pattern:

```python
import background

def work():                         # on a worker: plain values in, plain values out
    return plan(facts)

def done(result):                   # back on the window's thread
    if slot.finish(request):        # is this still the answer that is wanted?
        self.show(result)

background.start(self.app.callbacks, work, done, failed)
```

- Hand the worker values or a `snapshot.worker_view`, never a widget or a Tk variable.
- `callbacks.post` is the only way back. It puts the answer in a mailbox that the window empties every 20 ms.
- An answer may come too late: the player has moved on. Use a `forever_ui.jobs.Slot` for work that can be replaced, a
  `forever_ui.visits.Visit` for a map or page, and `snapshot.guard` for data that may have been refreshed.
- Map pictures have one worker of their own, so Pillow work is never done twice at once.
- Python runs one thread at a time, so a worker slows the window down. `background.TURN` is how long the window waits at most
  before a busy worker has to let it go on: 0.1 ms. Windows counts whole milliseconds, which makes that none at all, and both
  lose most of the time by changing over. Planning a route therefore rests for a moment every 2 ms on Windows and every 5 ms elsewhere (`turns.WORK`, `turns.REST`): its loops
  call `turns.rest`, and the job is started with `rests=True`. While only such jobs run, Windows uses a turn of 4 ms.
- A job may say `rests=True` only if it calls `turns.rest` every few milliseconds all the way through. A long loop without it
  makes the window wait 4 ms for every call it makes on Windows. So a new loop over all quests, or along the roads, needs the call too.

## Where code belongs

- `altgui.launch` owns Tk startup and shutdown. It imports `mainwindow` lazily. Keep the command-line path independent of Tk. Window integrations use `altgui.create_window(root, sv_dir, session=None)` for a real MainWindow and its cleanup callback. The caller owns the root. Request an ordinary exit with `window.on_close()` and always run cleanup after leaving the loop.
- `MainWindow.build` assembles the shared controls, menus, tabs and callbacks in order. `App` in `appcore.py` holds the loaded data and the services the screens share, each declared with its type. Reach another screen through its service (`app.panel.open_item(...)`, `app.who.visible()`, `app.saving.persist_settings()`). Never put a loose function or value on `App`: `tests/test_app_services.py` checks every use against the declarations and keeps the list from growing. Keep tab-local controls on the controller.
- `MainWindow._build_tabs` constructs each controller and calls its `build()` method, then `bind_navigation(nav)` on the tabs. A tab registers its visit callback, row bindings and empty-state checks there. Its named actions operate on the current window. Domain calculations should stay independently testable outside Tk.
- `DungeonTab` puts six parts together: `index` (the roster and list), `book` (your notes and the Dungeon Journal), `loot`, `quests`, `strategy` and `routes` (the Map page). Each builds its own page and owns what it knows. They reach each other by name (`self.tab.loot.bosses_of(e)`), and `dungeon_state` holds only what is picked. `FloorRender` owns the state for a single repaint. Bindings belong to their canvas.
- Keep a request or visit separate when results may arrive after navigation. Examples include `UpgradeSearch`, `LootSearch`, `WorldView` and `OutdoorRequest`. Check the original visit or generation before applying delayed work. Keep widget writes on the Tk thread. A worker sends values through `callbacks.post`. Only the UI thread schedules timers or drains the mailbox. A replaceable operation gets its own `forever_ui.jobs.Slot`. Claim it before launching work, finish by identity, and check the generation and subject separately before showing data. Register non-blocking resource cleanup with `callbacks.on_close`.
- Use `app.commands.run("tab:Equipment", owner, item_id)` for a targeted upgrade, or pass the same values in an `("equip", owner, item_id)` alert link. A normal tab switch still takes no arguments. Only Equipment resolves the row.
- Keep the exit decision in `MainWindow.on_close`. Retry writes the latest pending values in the current window. Another switch or restart needs a fresh request. The explicit discard button closes without writing. A failed exit leaves polling and the editors alive.
- A page of the details panel says in its `detail_window` call whose it is, what happens after a refresh, and how it follows a character (`panelpages.py`).
- For shared details, start with `detailspanel`, `questdetails`, `trainerdetails` or `routepanel`. Public helpers that are usable without a window remain in `details` and `routeui`.

## Distances

Windows can show everything at 125% or 150%, and the program then draws that much larger itself, because Windows would only stretch
and blur it. Write a distance as you see it at 100%:

- Text has its size in points and grows by itself. Take the font from `theme.font()`.
- Gaps (`padx`, `pady`, `padding`) are plain numbers. `density.py` grows them for every widget at once. Only give a gap that you
  measured as a float, and it stays as it is.
- Everything else goes through `theme.dense(n)`, or through `layout.px(n)` where it goes with the text size too: canvas
  coordinates, line widths, column widths, `wraplength`, the size of a picture and the names drawn into it.
- What you save goes through `theme.ordinary(n)`, so that it is right on another screen as well.

`tests/test_density.py` opens the window at 100% and at 150% and names every control that stays small.

## Maps

- A map picture starts as a request (`forever_altstatus.maps.request`): plain values, no widgets and no file paths. Artwork is kept by its file revision and geometry. Layers, pins and routes are painted on a copy, so changing them never loads a picture.
- To add an outdoor style, add a provider to `zoneart.PROVIDERS` and its label in `outdoorview`. A provider says which yards it covers, what its file revision is and how to load it. Clean is the fallback.
- Every opening of a floor or drawer page is a new `forever_ui.visits.Visit`, also when Back or the floor picker returns to the same place. Pass the visit to `map_task` or `request_map`. Queued work is cancelled and late results are dropped when the visit ends. Release pictures and callbacks with `visit.on_end`.
- An edit belongs to the floor on screen, not to the picker. Use `shown_floor`, and check the visit again after a dialog.
- A shared route or strategy is checked and built on a copy before anything changes. A bad file raises `ValueError`. A failed write raises `journal.NotSaved`: the notes in memory, the file and its backup are as they were, and the import stays open for another try. `floor_signature` covers the original picture bytes and both crop bounds. Changing it invalidates every route already shared.

## Who owns a wrong result

| Symptom | Owner | Test |
| --- | --- | --- |
| A stale recipe | `snapshot` publishes the data, `forever_altstatus.professions` builds the rows | `test_economy`, `test_snapshot` |
| A quest wrongly offered or missing | `forever_altstatus.quests.eligibility` | `test_planning_catalogue`, `test_quest_destination` |
| A map result on the wrong floor or page | `forever_ui.visits` and the controller that began the visit | `test_map_visits` |
| An old picture or style | the provider's revision in `zoneart` | `test_map_visits` |
| A shared route refused or misplaced | `dungeonshare` | `test_map_exchange` |
| A shared quest or flight time refused, or counted twice | `forever_altstatus.messages` puts the text together, `swaps` checks what is in it | `test_messages`, `test_questshare`, `test_flightshare` |
| A name or too much in the file that **Share** saves | `playshare` lists what may leave, `bundle` puts the parts together | `test_share` |

## The packages and the older names

Keep the checkout runnable without a build or an editable install. The packages `forever_altstatus`, `forever_ui` and `forever_app` live beside the launchers. The domain imports nothing of `forever_app` and cannot depend on the UI. `forever_ui` may import only the leaf helpers named in `tests/test_architecture.py` (`theme`, `widgets`, `notemarkup`, `strategies`, `briefui`), never a tab, a launcher or `strategyui`. Installing from source requires the whole tree, including the nested Python files. The existing entry points, command arguments, settings locations and PyInstaller spec remain valid. PyInstaller can follow the explicit imports.

| Existing API | Where to change the logic |
| --- | --- |
| ZoneXP.plan_route | forever_altstatus.quests.routes owns one simulation. ranking selects pickups and computes scores. |
| Planner.upgrades | forever_altstatus.equipment.slots handles equipment positions and unknown items. upgrades ranks candidates and places. |
| travel.plan | forever_altstatus.journeys.network builds connections. search finds travel costs and combines the legs. |
| zoneart.draw | The window sends a `ZoneRequest` to `zoneart.draw`. forever_altstatus.maps.geometry sets extents, canvas projects and draws, landmarks controls label priority. |
| strategyui | The public entry for the Strategy page. `forever_ui.boss_card` owns the boss card editor. `forever_ui.notetext` renders and formats notes. |

The modules in `forever_app` adapt addon data, settings and optional dependencies. Keep Tk, launchers and `forever_app` out of the domain packages. Pass the relevant data, reader or callback to the operation. The architecture test checks ordinary static imports (including those inside functions) and cycles between any two of the program's files. Dynamic loading and runtime object references still need review.

Keep eligibility in the character-specific quest reader and express future ranking changes in the scoring rules. Recheck prerequisites, exclusions and travel at every turn. The routes that are compared share `QuestRoute.entries`, which holds each quest at a level and as it stands: to pick up, in the log, finished, or on the way to its hand-in. Whatever else an entry comes to depend on belongs in that key. Their `QuestJourneys` share the ways too, one set for each state of cooldowns and reagents. Only a selected stop can consume a journey option. Each has a clock (`now`), so that Astral Recall is ready again later on the route. While many routes are compared it has to save as much as a hearthstone (`careful`): from one minute on, the next stop by it looked best so often that whole evenings got worse. The best few are then planned once more without that (`again`). A finished route lets go of its roads (`let_go`), which take up to 40 MB, and keeps its directions.

A walk can carry a `toll` in yards: what the player's hazards and hostile creatures add to it. It is weighed against time when ways are compared, and never shown as time. The same goes for what a cast has to save, its `worth` in seconds. `maps/creatures.py` lays the pictures in `data/creatures` under the paths and gives every path its toll for one side and level. The search measures a walk only while it could still be part of the way, so what it is taken for until then has to be the least it can cost.

To add another package, extract one area behind an existing entry point. Keep the entry point working and test old and new callers together. Use the same procedure for a development tool only when it shares behaviour with the application.

## Decisions, and why

| Decision | Why |
|---|---|
| Tkinter | It comes with Python, so the source runs anywhere with nothing to install, and the download stays small. |
| No packages but Pillow | Fewer things to break or to trust. The Lua, CBOR and map table readers are small and tested here. |
| Reading saved files only | It works with the game closed and can't break the game's rules or anyone's saved data. |
| Never running addon code | Another person's Lua is not ours to run on the player's computer. A parser is also faster. |
| Data under other licences kept in `data/` as separate files | The program stays MIT. Each folder has its own licence and notice. |
| Every download passes one gate | One switch can truthfully promise that nothing goes out. |
| Settings are JSON beside the program, with a backup | A player can read, copy and mend them. `safefile` replaces a file in one step, so a crash can't leave half of one. It writes only what changed here into what is on the disk, so a second copy or an edit by hand isn't undone. |
| The measurements are a ratchet | Old, long functions may stay as they are. Nothing may get worse. See [the limits](../MAINTAINABILITY.md). |
| Help texts kept apart from the controls | Tests can prove that every control has them, and one person can read them all in one place. |
