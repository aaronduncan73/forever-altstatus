"""Run from the repository root. Never copy the user's settings or caches."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def sample(root):
    sv = root / "WTF" / "Account" / "MAIN" / "SavedVariables"
    shutil.copytree(Path(__file__).resolve().parents[1] / "tests/sample-sv", sv)
    (sv / "DataStore_Characters.lua").write_text(
        'DataStore_Characters_Info = {{name="Ada",BaseInfo=3117,zone="Elwynn Forest"},'
        '{name="Bram",BaseInfo=2236,zone="Westfall"}}', encoding="utf-8")
    return sv


def check(root, build):
    sv = sample(root)
    app = root / "app"
    shutil.copytree(build / "_internal", app / "_internal")
    cli = shutil.copy2(build / "altstatus-cmdline.exe", app)
    gui = shutil.copy2(build / "Forever Alt Status.exe", app)
    opts = dict(auto_download=False, portraits=False, setup_shown=True,
                check_updates_on_start=False, auto_refresh=False)
    (app / "altstatus-settings.json").write_text(json.dumps(opts), encoding="utf-8")
    env = dict(os.environ, ALTSTATUS_SV=str(sv), ALTSTATUS_SMOKE="")
    result = subprocess.run([cli, "--sv", sv, "--json"], cwd=app, env=env,
                            timeout=60, capture_output=True)
    names = ["Ada", "Bram"]
    if result.returncode or b"Traceback" in result.stderr:
        raise RuntimeError(f"CLI failed ({result.returncode}): {result.stderr!r}")
    if sorted(row["name"] for row in json.loads(result.stdout)) != names:
        raise RuntimeError("Unexpected CLI roster")
    marker = root / "started.json"
    env["ALTSTATUS_SMOKE"] = str(marker)
    window = subprocess.run([gui], cwd=app, env=env, timeout=60)
    log = app / "altstatus-error.log"
    if log.exists() and log.stat().st_size:
        raise RuntimeError(log.read_text(encoding="utf-8"))
    window.check_returncode()
    report = json.loads(marker.read_text(encoding="utf-8"))
    print("CLI and window startup:", report)
    tabs = {"Characters", "Equipment", "Zones", "Dungeons", "Raids", "Professions",
            "Reputation & skills", "Bags & Mail", "Items", "Market", "Legacy"}
    if report["characters"] != names or not tabs.issubset(report["tabs"]):
        raise RuntimeError("Incomplete window startup")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp), Path("dist/Forever Alt Status").resolve())
