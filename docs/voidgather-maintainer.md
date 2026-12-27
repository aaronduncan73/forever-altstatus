# Extending the VoidGather snapshot

The release uses `data/voidgather/nodes.json`. Ordinary builds never inspect the build machine's game files. The desktop reader still adds the local player's personal and shared spots at runtime.

# Collect and review

Use Python 3.12, Git, this repository and a local VoidGather checkout containing `aa9ef99c03576f1f2a147f7001ee63cee24a6798`. Run from the app repository. All steps work offline.

1. Ask contributors to use the [export instructions](voidgather-export.md). Keep incoming files and permission records outside the repository. The contributor format has a fixed set of fields. A valid file alone proves neither authorship nor permission.
2. Point `--personal` at your own **Forever** account's SavedVariables file after logout. Use `--community` for JSON exports only. Repeat either option for additional accounts or files, or omit the source you do not have.
3. Create a review and a CSV in a private working directory. Use fresh output paths for each review.

```powershell
$source = '..\voidgather'
$mine = 'C:\Program Files (x86)\World of Warcraft\_forever_\WTF\Account\ACCOUNT\SavedVariables\VoidGather.lua'
python tools/make_voidgather.py $source --personal $mine --community ..\spots.vg.json --review ..\review.vg.json --coverage ..\coverage.csv
```

The CSV gives counts before and after the proposed change per map, kind and resource. Personal and community columns are additions. The review contains only new spots, grouped by origin. It has no effect on the app. Check locations against game evidence and confirm permission under the project licence. Remove questionable rows from the review, keeping valid JSON, or rerun with fewer files. For separate permission decisions, process one contributor at a time.

# Approve and reproduce

```powershell
python tools/make_voidgather.py $source --approve ..\review.vg.json --confirm-redistribution --coverage ..\accepted.csv
python tools/make_voidgather.py $source --check
python -m unittest discover -s tests
git diff -- tools/voidgather_approved.json data/voidgather
```

Check each command succeeds before continuing. The confirmation records your decision at invocation time. Keep evidence of permissions separately. Commit only the reviewed ledger and generated changes. Repeating approval without the CSV option is idempotent. Each file is replaced atomically. If a write fails after updating the ledger, fix the cause and run `python tools/make_voidgather.py $source` followed by `--check`. To withdraw an addition, remove its ledger row and regenerate. A clean build requires only the pinned Git objects and committed ledger.

The generator preserves every upstream record, even existing overlaps and the two continent records. It uses the same resource, kind and map for matches. The radius is 12 world yards for mining and herbs and 45 for skinning, from [VoidGather Core.lua](https://github.com/bughatti/voidgather/blob/aa9ef99c03576f1f2a147f7001ee63cee24a6798/Core.lua). Existing approvals take precedence over new proposals. In a batch, personal spots win over community spots. Sorting makes input order irrelevant. Within a source, the first accepted coordinate is retained. It never averages or moves old spots.

Only known Forever map IDs and canonical names from the pinned seed or skill tables are accepted. A localisation or new resource needs a reviewed catalogue update. Input files are limited to 32 MiB each. The generator cannot detect the client flavour reliably from coordinates alone. Data from other versions can reuse map IDs.

When changing the upstream pin, review licence and attribution, update the coverage checks and seed digest, and reconcile ledger entries absorbed upstream. The test digest hashes the JSON encoding of sorted [map, kind, x, y, name] seed rows, before adding approved observations.

# Make a contributor kit

The current kit is `kits/Forever-Gather-Exporter.zip`; guildmates can download it from GitHub. Rebuild it whenever the exporter, its docs or `data/voidgather` change. After committing, create a source-only ZIP using the files from the same revision. The included project and upstream licences travel with it.

```powershell
git archive --format=zip --output=kits/Forever-Gather-Exporter.zip HEAD LICENSE docs/voidgather-export.md tools/export_voidgather.py forever_app/__init__.py forever_app/program/__init__.py forever_app/program/folders.py forever_app/saved/__init__.py forever_app/saved/addonsource.py forever_app/saved/luasv.py forever_app/maps/__init__.py forever_app/maps/outdoor.py data/voidgather
```
