# Releases

[Back to working on the code](../CONTRIBUTING.md)

Changes gather on `main` under `## Unreleased` in `CHANGELOG.md`. A release is made when the owner wants one.

1. **Choose the number.** A fix raises the last part (1.83.1), something new the middle one (1.84.0).
2. **Name it.** In `CHANGELOG.md` turn `## Unreleased` into `## 1.84.0`. Set `VERSION` in `theme.py` to the same.
   Look at the pictures in `docs/` if a screen has changed.
3. **Check and push.** Run `python tools/check.py`, commit as "Version 1.84.0" and push `main`.
4. **Try the build.** On GitHub, Actions > Windows/Mac release > Run workflow. It runs every test on Windows and Mac,
   builds both programs and opens them on invented characters, but publishes nothing. The files are kept with the run.
5. **Publish.** On the Releases page, draft a release with a new tag `v1.84.0` on `main`, and publish it. The tag starts
   the same build, which adds the downloads and the notes from the changelog. It takes 5 to 15 minutes, depending on
   how soon GitHub has Mac machines free.
6. **Look at it.** The release should have `ForeverAltStatus-Setup.exe`, `ForeverAltStatus-portable.zip`,
   `ForeverAltStatus-Mac.dmg` and `SHA256SUMS`. Installed programs offer the update at their next start.

Don't push to `main` between steps 3 and 5, or the release isn't what you tried.

## When something goes wrong

- **A test or the Windows build fails.** Nothing is attached to the release. Fix it and release the next number. Its
  notes must include those of the version that failed, because nobody got them.
- **Only the Mac part fails.** The Windows downloads are released without the Mac one.
- **The Apple silicon run is red or cancelled.** It is a separate check in `mac-silicon.yml`. GitHub is often short of
  those machines. If it ran and failed, the app may not open on a newer Mac.
- **A bad version is out.** Release a fixed one. The updater only ever goes forward.

## What is in the build

`.github/ForeverAltStatus.spec` is the PyInstaller recipe, `installer.iss` the Windows installer. Packages have fixed
versions in `.github/requirements-*.txt` and actions are pinned to a commit, so a build changes only when we change it.
A new folder in `data/` must be added to the lists in `release.yml` that check the download is whole.

The program isn't signed with a paid certificate, so Windows SmartScreen and macOS may warn about it.
