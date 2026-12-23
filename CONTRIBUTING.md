# Working on Forever Alt Status

[Back to the Read Me](README.md)

This page is for anyone who changes the code. It takes you from an empty folder to a tested change.

## The first hour

You need **Python 3.12** with tkinter, and Git. You don't need the game, its addons or an internet connection
once the packages are installed.

| System | Python with tkinter |
|---|---|
| Windows | [python.org](https://www.python.org/downloads/windows/), with **tcl/tk and IDLE** ticked. |
| Mac | [python.org](https://www.python.org/downloads/macos/). Homebrew's Python needs `python-tk@3.12` as well. |
| Linux | `python3.12`, `python3-tk` and, for the tests, `xvfb` and `xauth`. |

```text
git clone https://github.com/aaronduncan73/forever-altstatus.git
cd forever-altstatus
python -m venv ../altstatus-env
../altstatus-env/bin/activate            (Windows: ..\altstatus-env\Scripts\activate)
python -m pip install -r .github/requirements-tests.txt -r .github/requirements-quality.txt
```

On a Mac or Linux put `source ` in front of the activate line. Then:

```text
python tools/demo.py            the window, on invented characters. Click on anything.
python tools/check.py           every check that GitHub runs
python tools/check.py --quick   the same without the tests, in seconds
```

With the game on the same computer, `python altstatus.py --gui` opens the window on your own characters. It only
ever reads the game's files.

## What to read next

| Page | What it answers |
|---|---|
| [How it fits together](docs/architecture.md) | How a saved file becomes a row on the screen, what runs on which thread, and why it is built this way. |
| [Words used here](docs/glossary.md) | The game's words and the project's own. |
| [Every file](docs/files.md) | What each module is for, by area. |
| [How to add things](docs/how-to.md) | A button, a tab, a page in the details panel, a new saved file, a setting, a download. |
| [Saved files and the companion addon](docs/saved-files.md) | What is read from which addon, and how to change the companion. |
| [Bundled data](docs/bundled-data.md) | Where each folder in `data/` comes from and how to rebuild it. |
| [Tests](docs/testing.md) | Where a test belongs and how to run a few of them. |
| [Releases](docs/releasing.md) | From a change to a download. |
| [Limits on the code](MAINTAINABILITY.md) | The measurements that are enforced, and what to do when one fails. |

## Making a change

1. Find the owner of what you want to change in [Every file](docs/files.md). "Who owns a wrong result" in
   [How it fits together](docs/architecture.md#who-owns-a-wrong-result) helps with faults.
2. Write a test that fails, then change the code. Run the test files that cover it while you work.
3. Add a line under `## Unreleased` in `CHANGELOG.md` if a player would notice. Say what changed for them, not
   which function did it.
4. Run `python tools/check.py`. If it says the baseline is stale because the code got better, run
   `python tools/maintainability.py --tighten` and commit the smaller baseline too.
5. Commit with a message that says what is different now.

## Rules that are easy to break

- **The game's files are read only.** Never write under `WTF`. The one thing written to the game folder is the
  companion addon, when the player asks for it.
- **Never run addon code.** Lua files are parsed as text by `luasv.py`.
- **The repository is public.** No real character, account or realm names, no recordings, and no game art beyond what
  [Licences and credits](docs/credits.md) lists. Samples use invented names.
- **Bundled data needs a licence that allows it**, and a `NOTICE` beside it with the source and its revision.
- **The app itself needs only Python and Pillow**, and it works without Pillow. Development tools don't count.
- **Every download goes through `network.check(purpose)`**, so Work offline really is offline.
- **Only the window's thread touches widgets.** See [Threads](docs/architecture.md#threads).
- **Don't swallow errors.** Name the ones you expect. For the rest call `errlog.note()`, so Help > Open the error log
  has them.
- **Words are part of a control.** A button, column or page without its help text fails a test. See
  [How to add things](docs/how-to.md).
