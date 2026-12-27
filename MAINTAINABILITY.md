# Limits on the code

[Back to working on the code](CONTRIBUTING.md)

These are the measurements that are checked, and what to do when one fails. Where code belongs is in
[How it fits together](docs/architecture.md).

Keep the steps of a feature visible together. Aim for 20–50 lines in a function, one screen at most when practical. Aim for 300–500 lines in a module with one area of responsibility. Start with five or fewer parameters, three levels of nesting, and complexity around ten or lower. These are design targets. The review thresholds below allow some room for readable layouts and data tables.

# Local checks

`python tools/check.py` runs everything GitHub does, and `--quick` leaves the tests out. [Working on Forever Alt
Status](CONTRIBUTING.md) has the set-up. The measurements alone are

```text
python tools/maintainability.py --base origin/main
```

The checker needs Git metadata. It reads tracked and non-ignored untracked Python files in the working tree. It does not import application modules. Once the tools are installed the checks work offline. For an offline machine, download the packages with `python -m pip download -r .github/requirements-quality.txt -d wheels` and install them with `python -m pip install --no-index --find-links wheels -r .github/requirements-quality.txt`.

# Types

basedpyright checks the types with the settings in `pyproject.toml`. What it already found when it was introduced is in `.basedpyright/baseline.json`: mostly Tk calls and values from saved files that it can't see through. Only something new fails. Mend it, rather than adding it to the list. When you have mended old ones, run `basedpyright` once: it takes them off the list by itself.

A class that is one part of a tab (`GearResults`, `ZoneMaps` and others) begins with a list of what it expects from the tab. `tests/test_app_services.py` checks that the tab really has it.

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

`tools/maintainability.json` records only enforced excesses by file, qualified name and metric. A method moving down a file retains its allowance, and so does a file that Git sees was moved. A different method cannot spend it. A new enforced violation, an increase in an enforced metric or a new E9/F lint error fails the check. An improved or deleted exception makes the baseline stale. Run `python tools/maintainability.py --tighten` after improvements and include the smaller baseline in the same change. The command refuses to record increases.

The default reference is HEAD. To preview a pull request use `python tools/maintainability.py --base origin/main`. CI uses the destination commit on pull requests and the previous tip on pushes to main. It compares both the measured code and the proposed baseline with the inherited limits. When the parent has no baseline, the initial measured file is the starting point. Review that file with the first adoption. Renaming a function that has an excess, or moving it to another file, requires either bringing the symbol within limits or a separately reviewed policy migration. Never approve an unexplained baseline increase.

The workflow publishes counts, the ten longest functions and the five highest over-limit Radon and cognitive scores. It is independent of the release job. Run functional tests separately. Code size cannot detect a missed signal, a callback retaining the wrong window, or a stale worker result.
