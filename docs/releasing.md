# Releases

[Back to working on the code](../CONTRIBUTING.md)

Changes gather on `main` under `## Unreleased` in `CHANGELOG.md`. A release is made when the owner wants one.

1. **Choose the number.** A fix raises the last part (1.83.1), something new the middle one (1.84.0).
2. **Name it.** In `CHANGELOG.md` turn `## Unreleased` into `## 1.84.0`. Set `VERSION` in `about.py` to the same.
   If a file in `addon/` has changed since the last release, its `.toc` needs a higher version too.
   Look at the pictures in `docs/` and their descriptions if a screen has changed, and at the Read Me if a tab or a menu has.
   If players have sent times since the last release, [collect them](bundled-data.md#times-that-players-send) first.
3. **Check and push.** Run `python tools/check.py`, commit as "Version 1.84.0" and push `main`.
4. **Try the build.** On GitHub, Actions > Windows/Mac release > Run workflow. It runs every test on Windows and Mac,
   builds both programs and opens them on invented characters, but publishes nothing. The files are kept with the run.
5. **Publish.** On the Releases page, draft a release with a new tag `v1.84.0` on `main`, and publish it. The tag starts
   the same build, which adds the downloads and the notes from the changelog. It takes 5 to 15 minutes, depending on
   how soon GitHub has Mac machines free.
6. **Look at it.** The release should have `ForeverAltStatus-Setup.exe`, `ForeverAltStatus-portable.zip`,
   `ForeverAltStatus-Mac.dmg`, `ForeverAltStatus-Addon.zip` and `SHA256SUMS`. Installed programs offer the update at their
   next start, or within a week for whoever chose that.
7. **If the companion addon has a new version,** and it has a page on an addon site, upload `ForeverAltStatus-Addon.zip`
   there. Its folder is at the top of the zip, as those sites want it.

Don't push to `main` between steps 3 and 5, or the release isn't what you tried.

The build compares the tag, `about.py`, the changelog and the addon before anything else, and stops when they don't agree
(`tools/release_notes.py`). `python tools/check.py` makes the same comparison without the tag.

## When something goes wrong

- **"The numbers agree" fails.** The run says which one is wrong. Nothing was built. Delete the release and its tag,
  correct the number, and publish it again.
- **A test or the Windows build fails.** Nothing is attached to the release. Fix it and release the next number. Its
  notes must include those of the version that failed, because nobody got them.
- **Only the Mac part fails.** The Windows downloads are released without the Mac one.
- **The Apple silicon run is red or cancelled.** It is a separate check in `mac-silicon.yml`. GitHub is often short of
  those machines. If it ran and failed, the app may not open on a newer Mac.
- **A bad version is out.** Release a fixed one. The updater only ever goes forward.

## What is in the build

`.github/ForeverAltStatus.spec` is the PyInstaller recipe, `installer.iss` the Windows installer. Packages have fixed
versions in `.github/requirements-*.txt` and actions are pinned to a commit, so a build changes only when we change it.
`tools/whole.py` compares the `data/` and `addon/` in a download with the project's, so a new folder needs nothing here.

The program isn't signed with a paid certificate, so Windows SmartScreen and macOS may warn about it.
