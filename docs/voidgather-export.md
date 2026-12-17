# Contribute gathering locations

Download `kits/Forever-Gather-Exporter.zip` from the forever-altstatus repository and extract it.

Use Python 3.12 and the files in this kit or the Forever Alt Status source tree. After logging out of WoW Forever, open PowerShell in the extracted folder and replace the sample path with your own. The input is the account **SavedVariables** file from the Forever client.

```powershell
$sv = 'C:\Program Files (x86)\World of Warcraft\_forever_\WTF\Account\ACCOUNT\SavedVariables\VoidGather.lua'
python tools/export_voidgather.py $sv .\spots.vg.json
```

The exporter works offline and creates a new file. It reads Lua as data. It keeps only personal gathers with a positive count and a recognised resource. It excludes minimap-only sightings and the network share table. Unknown names, unsupported maps and invalid coordinates are skipped.

Inspect `spots.vg.json` before sharing. Each row contains a map ID, resource type (h herb, m mining, s skinning), x, y and resource name. Divide each coordinate by 100 for the percentage shown in game. The file has no character names, account IDs, times or reporter fields. Locations can still reveal where you play.

Send **only the JSON** to the maintainer if you want to contribute. Use a neutral filename. Confirm separately that you gathered the spots yourself in Forever and agree to their inclusion and redistribution under the project's MIT licence. Keep your Lua file private. Nothing is sent automatically. Choose another output name to repeat the export.
