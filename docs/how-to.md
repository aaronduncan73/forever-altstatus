# How to add things

[Back to working on the code](../CONTRIBUTING.md)

Each part ends with the test that tells you when you have forgotten something.

## A button

1. Make it with `ttk.Button`. Use `style="Accent.TButton"` only for the page's one main action. A button that opens a
   map is made with `widgets.map_button` and sits first on the left.
2. Give its label an entry in `buttontips.TIPS`. A label with a different meaning elsewhere goes in `PLACES`.
3. Open a menu with `widgets.show_menu`, never `tk_popup`: on a Mac that one waits until the menu closes.

Tests: `test_button_tips.py`, `test_buttons.py`.

## A column, list or other control

Make tables with `widgets.Table`. Give each row a sort value apart from its text, so "1g 75s" sorts as money. Then
describe the column or control in `whatsthis.py`. Tests: `test_whats_this.py`, `test_column_sizes.py`.

A list has to work without a mouse. `nav.on_enter(table, show)` gives it Enter and `table.context_menu(...)` its menu,
both for a click and for the keyboard. Links in a text come from `textlinks.of(text)`, which gives them the arrow keys
and Enter. Don't bind these keys to a list or a text yourself. Tests: `test_keyboard.py`, `test_text_links.py`.

## A command with a shortcut

Register it with `app.commands.add(id, label, handler, ...)` and put it in a menu with `app.commands.menu`. It is then
also in Search (Ctrl+K). Add it to `helptopics.py` where it helps with a page. Tests: `test_commands.py`, `test_help.py`.

## A page in the details panel

Call `app.panel.detail_window` and say in the call whose page it is (`who`), what happens after a refresh (`after`)
and how to show it for another character (`follow`). `panelpages.py` explains the choices.
Tests: `test_panel_refresh.py`, `test_follow_character.py`.

## A tab

`tab_legacy.py` is a small one to copy.

1. Write a controller that takes `app` and `notebook`, with `build()` and `bind_navigation(nav)`.
2. In `build()`, add the page to the notebook and register how to fill it again:
   `app.tab(self.notebook, page, self.fill)`. Add `ahead=False` if filling it takes long or starts a search, and it is
   filled only when somebody opens it.
3. Construct it in `MainWindow._build_tabs`, and add it to the list there that gets `bind_navigation`.
4. If other tabs need to reach it, declare it on `App` in `appcore.py`.
5. Give it a topic in `helptopics.py`. `tabnotes.py` shows its first sentence once at the top of the tab.
6. Keep decisions out of it. What is worth showing belongs in `forever_altstatus/`.

Tests: `test_app_services.py`, `test_help.py`, `test_screens.py`.

## Something new from a saved file

1. Look at a real file, then add the same shape with invented values to `tests/realistic.py`.
2. Read the table through the reader you are given (`load` in `addontables.py`), which parses each file once and
   reports a damaged one. Never open the file yourself.
3. Check every value before you use it. The file may be old, half written or from another version of the addon.
4. Return plain dictionaries keyed by the character's label. Add the part to `_load_all`, and to `accounts.merge` if two
   accounts need joining. Declare it on `App`.
5. Add a damaged example to `test_damaged_files.py`.

[Saved files](saved-files.md) lists what is read now.

## A setting

Read it with `app.settings.get("name", default)` and treat a missing or odd value as the default. Change it and call
`app.saving.persist_settings()`, which also offers another try when the disk refuses. The control goes in `settingsui.py`.

## A download

Add its purpose to `network.PURPOSES`, call `network.check(purpose)` right before each connection, and do the work with
`background.start`. List the site in [Internet, saved data and files](internet-and-files.md).
Test: `test_network.py`.

## A file of the player's own

Its folder is `ownfiles.HERE`, not the program's folder, because on a Mac they differ. Read and write it with
`safefile`. Add its name to `.gitignore`, to `carryover.py` if it should move to another copy of the program, and to
[Internet, saved data and files](internet-and-files.md). Tests: `test_safe_saving.py`, `test_carryover.py`.

## A module

A rule goes into `forever_altstatus/`, a piece of window that any tab could use into `forever_ui/`, and the rest into the folder
of its subject in `forever_app/`. Nothing new goes at the top. Start it with one sentence that says what it owns. Add it to [Every file](files.md). Tests: `test_docs.py`, `test_architecture.py`.
