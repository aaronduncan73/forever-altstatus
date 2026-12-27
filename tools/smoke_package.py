"""Try the finished download on its own, with invented characters: the zip on Windows, the app on a Mac.

Run from the repository root, with the zip or the app. Never copy the user's settings or caches.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TABS = {"Characters", "Equipment", "Zones", "Dungeons", "Raids", "Professions",
        "Reputation & skills", "Bags & Mail", "Items", "Market", "Legacy"}


def sample(root):
    sv = root / "WTF" / "Account" / "MAIN" / "SavedVariables"
    shutil.copytree(Path(__file__).resolve().parents[1] / "tests/sample-sv", sv)
    (sv / "DataStore_Characters.lua").write_text(
        'DataStore_Characters_Info = {{name="Ada",BaseInfo=3117,zone="Elwynn Forest"},'
        '{name="Bram",BaseInfo=2236,zone="Westfall"}}', encoding="utf-8")
    return sv


def sample_market(sv):
    """Two synthetic Auctionator CBOR blocks. Ada has cloth at 12, a zero and a vest.
    The smaller realm has cloth at 7. Keep the fixture independent of our decoder.
    """
    blocks = {"Ada": "a36432353839a3616d0c6168a2186412186511616ca218640a18650b"
                     "6436393438a1616d006432353638a1616d18c8",
              "Bram": "a16432353839a1616d07"}
    lines = ["AUCTIONATOR_PRICE_DATABASE = {"]
    for realm, block in blocks.items():
        encoded = "".join(f"\\{byte:03d}" for byte in bytes.fromhex(block))
        lines.extend([f'  ["{realm}"] = {{', f'    "{encoded}",', "  },"])
    (sv / "Auctionator.lua").write_text("\n".join(lines + ["}"]), encoding="ascii")


def check_prices(cli, sv, env):
    """Exercise the frozen price dispatcher, including zero and explicit realm selection."""
    def invoke(*args):
        result = subprocess.run([cli, "price", "--sv", sv, "--json", *args],
                                cwd=Path(cli).parent, env=env, check=True, timeout=60,
                                capture_output=True, text=True, encoding="utf-8")
        return json.loads(result.stdout), result.stderr

    quote, error = invoke("2589")
    if error or quote["realm"] != "Ada" or quote["items"][0]["last_min"] != 12:
        raise RuntimeError((quote, error))
    held, error = invoke("--holdings", "--coverage")
    if held["total_copper"] != 294 or error != "3 of 3 stacks priced · 0 unpriced\n":
        raise RuntimeError((held, error))
    other, error = invoke("--holdings", "--realm", "Bram")
    if error or other["realm"] != "Bram" or other["total_copper"] != 196:
        raise RuntimeError((other, error))
    print("Frozen prices passed: ask 12, holdings 294, second realm 196")


def install(root, download):
    """Put the program where a player would. -> its settings folder, both programs, and what to add to the environment."""
    if sys.platform == "darwin":
        bundle = shutil.copytree(download, root / "Forever Alt Status.app", symlinks=True)
        app = root / "Library/Application Support/Forever Alt Status"
        app.mkdir(parents=True)
        programs = bundle / "Contents/MacOS"
        if not (bundle / "Contents/Resources/CHANGELOG.md").is_file():
            raise RuntimeError("Help > What's new has no change notes")
        return app, programs / "altstatus-cmdline", programs / "Forever Alt Status", {"HOME": str(root)}
    app = root / "app"
    shutil.unpack_archive(download, app)
    return app, app / "altstatus-cmdline.exe", app / "Forever Alt Status.exe", {}


def open_window(gui, app, env, marker, *options):
    """Open the window, which closes itself once it is drawn. -> the characters in it"""
    marker.unlink(missing_ok=True)
    window = subprocess.run([gui, *options], cwd=app, env=env, timeout=60)
    log = app / "altstatus-error.log"
    if log.exists() and log.stat().st_size:
        raise RuntimeError(log.read_text(encoding="utf-8"))
    window.check_returncode()
    report = json.loads(marker.read_text(encoding="utf-8"))
    print("Window startup:", *options, report)
    if report["log"] or not TABS.issubset(report["tabs"]):
        raise RuntimeError("Incomplete window startup. " + report["log"])
    return report["characters"]


def check(root, download):
    sv = sample(root)
    app, cli, gui, home = install(root, download)
    opts = dict(auto_download=False, portraits=False, setup_shown=True,
                check_updates_on_start=False, auto_refresh=False)
    (app / "altstatus-settings.json").write_text(json.dumps(opts), encoding="utf-8")
    env = dict(os.environ, ALTSTATUS_SV=str(sv), ALTSTATUS_SMOKE="", **home)
    result = subprocess.run([cli, "--sv", sv, "--json"], cwd=app, env=env,
                            timeout=60, capture_output=True)
    names = ["Ada", "Bram"]
    if result.returncode or b"Traceback" in result.stderr:
        raise RuntimeError(f"CLI failed ({result.returncode}): {result.stderr!r}")
    if sorted(row["name"] for row in json.loads(result.stdout)) != names:
        raise RuntimeError("Unexpected CLI roster")
    sample_market(sv)
    check_prices(cli, sv, env)
    marker = root / "started.json"
    env["ALTSTATUS_SMOKE"] = str(marker)
    if open_window(gui, app, env, marker) != names:
        raise RuntimeError("Unexpected characters in the window")
    if len(open_window(gui, app, env, marker, "--example")) != 5:
        raise RuntimeError("Look around first doesn't show its made-up characters")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp), Path(sys.argv[1]).resolve())
