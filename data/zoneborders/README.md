# Zone ownership (built)

`0.png` (Eastern Kingdoms) and `1.png` (Kalimdor) say which zone each spot of a continent
belongs to. A pixel holds the zone's map ID minus 1400, or 0 for none. They are built from
the subzone outlines in `data/openmap` (OpenMap contributors, MIT, see
`data/openmap/LICENSE.txt`) by `tools/make_zoneborders.py`. Run it with `--check` to compare.
