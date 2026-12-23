# Keeping the window maintainable

Keep the steps of a feature visible together. Aim for 20–50 lines in a function, one screen at most when practical. Aim for 300–500 lines in a module with one area of responsibility. Start with five or fewer parameters, three levels of nesting, and complexity around ten or lower. These are design targets. The review thresholds below allow some room for readable layouts and data tables.

# Where code belongs

- `altgui.launch` owns Tk startup and shutdown. It imports `mainwindow` lazily. Keep the command-line path independent of Tk. Window integrations use `altgui.create_window(root, sv_dir, session=None)` for a real MainWindow and its cleanup callback. The caller owns the root. Request an ordinary exit with `window.on_close()` and always run cleanup after leaving the loop.
- `MainWindow.build` assembles the shared controls, menus, tabs and callbacks in order. `App` in `appcore.py` holds the loaded data and the services the screens share, each declared with its type. Reach another screen through its service (`app.panel.open_item(...)`, `app.who.visible()`, `app.saving.persist_settings()`). Never put a loose function or value on `App`: `tests/test_app_services.py` checks every use against the declarations and keeps the list from growing. Keep tab-local controls on the controller.
- `MainWindow._build_tabs` constructs each controller and calls its `build()` method, then `bind_navigation(nav)` on the tabs. A tab registers its visit callback, row bindings and empty-state checks there. Its named actions operate on the current window. Domain calculations should stay independently testable outside Tk.
- `DungeonTab` puts six parts together: `index` (the roster and list), `book` (your notes and the Dungeon Journal), `loot`, `quests`, `strategy` and `routes` (the Map page). Each builds its own page and owns what it knows. They reach each other by name (`self.tab.loot.bosses_of(e)`), and `dungeon_state` holds only what is picked. `FloorRender` owns the state for a single repaint. Bindings belong to their canvas.
- Keep a request or visit separate when results may arrive after navigation. Examples include `UpgradeSearch`, `LootSearch`, `WorldView` and `OutdoorRequest`. Check the original visit or generation before applying delayed work. Keep widget writes on the Tk thread. A worker sends values through `callbacks.post`. Only the UI thread schedules timers or drains the mailbox. A replaceable operation gets its own `forever_ui.jobs.Slot`. Claim it before launching work, finish by identity, and check the generation and subject separately before showing data. Register non-blocking resource cleanup with `callbacks.on_close`.
- Use `app.commands.run("tab:Equipment", owner, item_id)` for a targeted upgrade, or pass the same values in an `("equip", owner, item_id)` alert link. A normal tab switch still takes no arguments. Only Equipment resolves the row.
- Keep the exit decision in `MainWindow.on_close`. Retry writes the latest pending values in the current window. Another switch or restart needs a fresh request. The explicit discard button closes without writing. A failed exit leaves polling and the editors alive.
- A page of the details panel says in its `detail_window` call whose it is, what happens after a refresh, and how it follows a character (`panelpages.py`).
- For shared details, start with `detailspanel`, `questdetails`, `trainerdetails` or `routepanel`. Public helpers that are usable without a window remain in `details` and `routeui`.

# Maps

- A map picture starts as a request (`forever_altstatus.maps.request`): plain values, no widgets and no file paths. Artwork is kept by its file revision and geometry. Layers, pins and routes are painted on a copy, so changing them never loads a picture.
- To add an outdoor style, add a provider to `zoneart.PROVIDERS` and its label in `outdoorview`. A provider says which yards it covers, what its file revision is and how to load it. Clean is the fallback.
- Every opening of a floor or drawer page is a new `forever_ui.visits.Visit`, also when Back or the floor picker returns to the same place. Pass the visit to `map_task` or `request_map`. Queued work is cancelled and late results are dropped when the visit ends. Release pictures and callbacks with `visit.on_end`.
- An edit belongs to the floor on screen, not to the picker. Use `shown_floor`, and check the visit again after a dialog.
- A shared route or strategy is checked and built on a copy before anything changes. A bad file raises `ValueError`. A failed write raises `journal.NotSaved`: the notes in memory, the file and its backup are as they were, and the import stays open for another try. `floor_signature` covers the original picture bytes and both crop bounds. Changing it invalidates every route already shared.

# Who owns a wrong result

| Symptom | Owner | Test |
| --- | --- | --- |
| A stale recipe | `snapshot` publishes the data, `forever_altstatus.professions` builds the rows | `test_economy`, `test_snapshot` |
| A quest wrongly offered or missing | `forever_altstatus.quests.eligibility` | `test_planning_catalogue`, `test_quest_destination` |
| A map result on the wrong floor or page | `forever_ui.visits` and the controller that began the visit | `test_map_visits` |
| An old picture or style | the provider's revision in `zoneart` | `test_map_visits` |
| A shared route refused or misplaced | `dungeonshare` | `test_map_exchange` |

# Domain packages and source compatibility

Keep the checkout runnable without a build or an editable install. The domain package and the sibling `forever_ui` package live beside the launchers. The domain imports no root modules and cannot depend on the UI. `forever_ui` may import only the leaf helpers named in `tests/test_architecture.py` (`theme`, `widgets`, `notemarkup`, `strategies`, `briefui`), never a tab, a launcher or `strategyui`. Installing from source requires the whole tree, including the nested Python files. The existing entry points, command arguments, settings locations and PyInstaller spec remain valid. PyInstaller can follow the explicit imports.

| Existing API | Where to change the logic |
| --- | --- |
| ZoneXP.plan_route | forever_altstatus.quests.routes owns one simulation. ranking selects pickups and computes scores. |
| Planner.upgrades | forever_altstatus.equipment.slots handles equipment positions and unknown items. upgrades ranks candidates and places. |
| travel.plan | forever_altstatus.journeys.network builds connections. search finds travel costs and combines the legs. |
| zoneart.draw | The window sends a `ZoneRequest` to `zoneart.draw`. forever_altstatus.maps.geometry sets extents, canvas projects and draws, landmarks controls label priority. |
| strategyui | The public entry for the Strategy page. `forever_ui.boss_card` owns the boss card editor. `forever_ui.notetext` renders and formats notes. |

The root modules adapt addon data, settings and optional dependencies. Keep Tk, launchers and root imports out of the domain packages. Pass the relevant data, reader or callback to the operation. The architecture test checks ordinary static imports (including those inside functions) and cycles between any two of the program's files. Dynamic loading and runtime object references still need review.

For #19 keep eligibility in the character-specific quest reader and express future ranking changes in the scoring rules. Recheck prerequisites, exclusions and travel at every turn. The current entry cache assumes the same level, pace and reward information for a single run. If a route starts simulating level changes, invalidate the affected entries or include level in the cache key. Only a selected stop can consume a journey option.

To add another package, extract one area behind an existing entry point. Keep the entry point working and test old and new callers together. Use the same procedure for a development tool only when it shares behaviour with the application.

# Local checks

Use Python 3.12 from the repository root. Install the development tools in a separate environment outside the checkout. The app, installer and addon do not need these packages.

```text
python -m pip install -r .github/requirements-quality.txt
python -m unittest discover -s tests -p test_maintainability.py
python -m unittest discover -s tests -p test_architecture.py
python tools/maintainability.py
```

The checker needs Git metadata. It reads tracked and non-ignored untracked Python files in the working tree. It does not import application modules. Once the tools are installed the checks work offline. For an offline machine, download the packages and dependencies on a matching Python installation with `python -m pip download -r .github/requirements-quality.txt -d wheels` and install with `python -m pip install --no-index --find-links wheels -r .github/requirements-quality.txt`.

# Tests over realistic files

`tests/realistic.py` writes invented characters, items and a dungeon in the layouts the addons and Wowhead really use. Add to it when a real file has a shape the sample lacks: a thin sample hid a fault that stopped every item with a sell price from opening. `tests/test_screens.py` opens the main screens over it. `tests/test_click_through.py` presses things at random, differently on every run, and fails on any fault, also one the window would only log. A failure names its number: set `CLICK_SEED` to take the same walk again and `CLICK_STEPS` for a longer one.

CI fails when the tests reach less than the share of the code named in the workflow. Raise that number when coverage grows. Never lower it.

# What triggers review

The local cognitive estimate, Radon cyclomatic complexity, Ruff C901, Radon maintainability index and Xenon average are advisory. Review the scores alongside changed code. All other limits are enforced. Analysis failures and missing coverage still fail the check. The one-time policy migration drops advisory entries from the saved baseline. This is a classification change, independent of any code improvement.

| Check | Ceiling or minimum |
| --- | --- |
| Function or method, including nested definitions | 100 physical lines from def through the final statement |
| Module | 1,000 physical lines |
| Parameters | 7, excluding a leading method receiver named self or cls, counting positional, keyword-only and variadic arguments |
| Control flow nesting | 4, counting conditional expressions, blocks, try and handlers, with elif at the same depth |
| Local cognitive estimate | 15 per function |
| Radon cyclomatic complexity and Ruff C901 | 15 each |
| Ruff PLR0912, PLR0913 and PLR0915 | 12 branches, 7 arguments and 50 statements |
| Radon maintainability index | Minimum 20, rounded down, recording the shortfall as mi_deficit |
| Xenon | Repository average rank B or better across .py files |
| Ruff BLE001, S110, S112 | No new blanket `except Exception`, and none that hides what went wrong. Name the errors you expect, and call `errlog.note()` for the rest |
| Ruff B | No new common mistakes (flake8-bugbear, without B905) |
| Ruff E9 and F | No findings, including suppressed ones |

The local cognitive estimate adds one plus enclosing depth for each decision, conditional expression, loop, match or exception handler. Boolean operations, break and continue add one each. It skips nested definitions and lambdas. Each named nested function gets a separate measurement. This estimate helps spot expensive control flow and is not a Sonar score. The independent Ruff and Radon metrics can disagree about nested functions. The .pyw launcher receives every check except Xenon.

# How the baseline gets smaller

`tools/maintainability.json` records only enforced excesses by file, qualified name and metric. A method moving down a file retains its allowance. A different method cannot spend it. A new enforced violation, an increase in an enforced metric or a new E9/F lint error fails the check. An improved or deleted exception makes the baseline stale. Run `python tools/maintainability.py --tighten` after improvements and include the smaller baseline in the same change. The command refuses to record increases.

The default reference is HEAD. To preview a pull request use `python tools/maintainability.py --base origin/main`. CI uses the destination commit on pull requests and the previous tip on pushes to main. It compares both the measured code and the proposed baseline with the inherited limits. When the parent has no baseline, the initial measured file is the starting point. Review that file with the first adoption. A rename or move that retains an excess requires either bringing the symbol within limits or a separately reviewed policy migration. Never approve an unexplained baseline increase.

The workflow publishes counts, the ten longest functions and the five highest over-limit Radon and cognitive scores. It is independent of the release job. Run functional tests separately. Code size cannot detect a missed signal, a callback retaining the wrong window, or a stale worker result.
