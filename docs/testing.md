# Tests

[Back to working on the code](../CONTRIBUTING.md)

They use Python's `unittest` and nothing else.

```text
python tools/check.py                                   everything GitHub runs
python tools/check.py --only "Bundled data"             the checks whose name starts with that
python -m unittest discover -s tests -p test_prices.py  one file
python tools/run_tests.py --part 1/3                    a third of them, as GitHub does on several machines
lua5.1 tests/check_vendor.lua                           one check of the companion addon
```

Run them from the repository's own folder. On Linux, put `xvfb-run -a -s "-screen 0 1920x1080x24"` in front of a command that opens windows. `check.py` does that
by itself. On Windows and a Mac, windows flash by for a few minutes: leave the mouse and keyboard alone. Window tests
can't share one screen, so never run two parts at once there.

## Which kind to write

| You changed | Write | Example |
|---|---|---|
| A rule in `forever_altstatus/` | A plain test with values. No files, no window. | `test_quest_danger.py` |
| A reader | A test with a small saved file in a temporary folder, and a damaged one. | `test_datastore.py`, `test_damaged_files.py` |
| Something in the window | A test that opens the real window on the invented characters. | `test_tab_links.py` |
| The companion addon | A Lua check. | `check_quests.lua` |
| A bundled file | A test of a few known facts in it. | `test_trainers.py` |

`tests/realistic.py` makes the invented characters:

```python
with realistic.window(self) as ui:          # the whole window
    ui.app.gear_tab.open_equipment(...)

with realistic.sample() as folder:          # only the files
    ...
```

Everybody in it logged out an hour ago, whatever day it is, because `time.time()` and `date.today()` go by the sample's own clock
there. With today's date the characters were fully rested after a week, and a release failed at tests that nobody had touched.

`tests/realistic.py` writes invented characters, items and a dungeon in the layouts the addons and Wowhead really use. Add to it when a real file has a shape the sample lacks: a thin sample hid a fault that stopped every item with a sell price from opening. `tests/test_screens.py` opens the main screens over it. `tests/test_click_through.py` presses things at random, differently on every run, and fails on any fault, also one the window would only log. A failure names its number: set `CLICK_SEED` to take the same walk again and `CLICK_STEPS` for a longer one.

A window test also fails on a fault that the window only wrote in its error log, because the page it was for stayed empty or old.
A missing file, network or optional addon doesn't count. A test that breaks something on purpose patches `errlog.note`, or clears `window_fixture.FAULTS`.

CI fails when the tests reach less than the share of the code named in the workflow. Raise that number when coverage grows. Never lower it.

## Tests that guard the project itself

| Test | Fails when |
|---|---|
| `test_architecture.py` | A layer imports what it may not, files import each other in a loop, or a name that moved is still used. |
| `test_app_services.py` | A screen puts something on `App` that isn't declared, or uses something that isn't there. |
| `test_button_tips.py`, `test_whats_this.py`, `test_help.py` | A control or page has no help, or help points at something gone. |
| `test_density.py` | A control stays small on a screen that shows everything larger, or a gap grows twice. |
| `test_docs.py` | A link in a page is broken, a page can't be reached, or a module is missing from [Every file](files.md). |
| `test_maintainability.py` | The checker itself is wrong. |

## When a window test fails only sometimes

Machines are slow and busy. Wait until a page is mapped before you measure or click it (`root.update()` in a loop with
a limit), don't rely on which window has the keyboard, and don't compare times. A test that builds a window by hand must
patch `theme._ROOT` and `theme._FONTS`, because fonts belong to one root. `window_fixture.opened` does it for you.
