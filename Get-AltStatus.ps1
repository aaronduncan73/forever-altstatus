<#
.SYNOPSIS
  Opens the Forever Alt Status window, or prints every WoW Forever character's
  level, XP, rested XP and gold as a table, without logging in.

.DESCRIPTION
  A thin wrapper around altstatus.py in this folder, which reads DataStore's
  SavedVariables (written by Altoholic at each logout). It works the same way
  as altstatus-cmdline.exe in the Windows download: with no options it opens the
  window; -Table, or any of the table options (-Sort, -MinLevel, -Class,
  -Name, -NoColor, -Csv, -Json), prints the table instead. The table is sorted
  by level, highest first, and totals the gold column underneath. Rested is shown
  as a percentage of the current level, so the cap is 150%. Anything passed in
  -ExtraArgs goes straight through to the script.

.PARAMETER Table
  Prints the table instead of opening the window (the other table options
  imply it).

.PARAMETER Gui
  Opens the window (what happens anyway without table options), with tabs for
  Characters, Equipment, Professions, Reputation & skills, Bags and Items.
  Every column sorts by clicking its heading, the Items tab searches every
  bag, bank and mailbox at once, and clicking a character on the Bags tab
  opens a Baganator-style bags and bank window. Needs
  tkinter, which the python.org installer includes by default. The console
  stays open while the window is up, so any error is still visible.
  Recipe reagents that no saved file names (vendor reagents nobody has carried,
  such as Mild Spices) are looked up on Wowhead in the background the first
  time and cached in wowhead-cache.json, so they never show as "item 1234".
  The Equipment tab's Find upgrades button lists quest rewards and dungeon
  drops near the character's level that beat their gear (gearplan.py; loot
  from AtlasLoot, quests from Questie, item stats from foreverbuilds.io,
  downloaded once into foreverbuilds-db.json.gz, stat weights are vanilla
  rules of thumb). Pick the character's role in the box beside it.

.PARAMETER Sort
  Column to sort by. Tab-completes. Defaults to level (highest first).
    level    highest first (default)      gold     richest first
    name     A-Z                          rest     most rested first
    class    A-Z, then level              xp       furthest through the level
    played   most time played first       offline  longest parked first
    logout   oldest logout first, so the character you just played is last
    full     FULL first, then soonest to cap (who to play next)

.PARAMETER MinLevel
  Only characters at this level or above.

.PARAMETER Class
  Only these classes. Tab-completes; give several with commas.

.PARAMETER Name
  Only names matching this pattern. * and ? wildcards, any case.

.PARAMETER NoColor
  Plain text even in a console. Colour is already off when piped or for -Csv/-Json.

.PARAMETER Csv
  Prints CSV (UTF-8) instead of the table, for a spreadsheet.

.PARAMETER Json
  Prints JSON (UTF-8) instead of the table.

.PARAMETER Sv
  SavedVariables folder to read: <WoW>\_forever_\WTF\Account\<ACCOUNT>\SavedVariables.
  Without it the scripts look in sv-path.txt, then for a World of Warcraft
  folder this one sits inside, the folder Battle.net recorded, and the usual
  install places on every drive. See the README.

.PARAMETER Remember
  With -Sv, saves the folder to sv-path.txt beside the scripts so it never
  has to be given again.

.PARAMETER ExtraArgs
  Extra arguments passed straight to altstatus.py. -Args still works as an alias.

.EXAMPLE
  .\Get-AltStatus.ps1                 # the window
  .\Get-AltStatus.ps1 -Table
  .\Get-AltStatus.ps1 -Sort gold
  .\Get-AltStatus.ps1 -Sort rest
  .\Get-AltStatus.ps1 -Sort full -MinLevel 10
  .\Get-AltStatus.ps1 -Class Mage, Rogue
  .\Get-AltStatus.ps1 -Name 'snow*'
  .\Get-AltStatus.ps1 -Csv | Set-Content alts.csv -Encoding UTF8
  .\Get-AltStatus.ps1 -Sv 'D:\Games\World of Warcraft\_forever_\WTF\Account\MYACCOUNT\SavedVariables' -Remember
#>
[CmdletBinding(DefaultParameterSetName = 'Table')]
param(
    [Parameter(ParameterSetName = 'Gui')]
    [switch] $Gui,

    [Parameter(ParameterSetName = 'Table')]
    [switch] $Table,

    [ValidateSet('level', 'name', 'class', 'gold', 'rest', 'xp', 'played', 'offline', 'logout', 'full')]
    [string] $Sort,

    [ValidateRange(1, 255)]
    [int] $MinLevel,

    [ValidateSet('Warrior', 'Paladin', 'Hunter', 'Rogue', 'Priest', 'Death Knight', 'Shaman',
                 'Mage', 'Warlock', 'Monk', 'Druid', 'Demon Hunter', 'Evoker')]
    [string[]] $Class,

    [string] $Name,

    [switch] $NoColor,

    [Parameter(ParameterSetName = 'Csv')]
    [switch] $Csv,

    [Parameter(ParameterSetName = 'Json')]
    [switch] $Json,

    [string] $Sv,

    [switch] $Remember,

    [Alias('Args')]
    [string[]] $ExtraArgs = @()
)

$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot 'altstatus.py'
if (-not (Test-Path $script)) {
    throw "altstatus.py not found next to this script ($PSScriptRoot)."
}

if ($Remember) {
    if (-not $Sv) { throw '-Remember needs -Sv <SavedVariables folder>.' }
    $full = (Resolve-Path -LiteralPath $Sv).Path
    Set-Content -LiteralPath (Join-Path $PSScriptRoot 'sv-path.txt') -Value $full -Encoding UTF8
    Write-Host "Saved $full to sv-path.txt; -Sv is no longer needed."
}

# Skip the Microsoft Store placeholders in WindowsApps: Get-Command finds them,
# but running one just opens the Store instead of Python.
$python = $null
foreach ($candidate in 'py', 'python', 'python3') {
    $cmd = Get-Command $candidate -CommandType Application -ErrorAction SilentlyContinue |
        Where-Object { $_.Source -notlike '*\WindowsApps\*' } |
        Select-Object -First 1
    if ($cmd) { $python = $cmd.Source; break }
}
if (-not $python) {
    throw 'No Python found on PATH (the Microsoft Store placeholder does not count). Install Python 3 from python.org.'
}

# Named switches first, then anything passed through in -ExtraArgs, so an
# explicit --sort there still wins (argparse keeps the last one it sees).
$passed = @()
if ($Gui)  { $passed += '--gui' }
if ($Table) { $passed += '--table' }
if ($Sort) { $passed += @('--sort', $Sort) }
if ($Sv)   { $passed += @('--sv', $Sv) }
if ($MinLevel) { $passed += @('--min-level', $MinLevel) }
foreach ($c in $Class) { $passed += @('--class', $c) }
if ($Name)    { $passed += @('--name', $Name) }
if ($NoColor) { $passed += '--no-color' }
if ($Csv)  { $passed += '--csv' }
if ($Json) { $passed += '--json' }
$passed += $ExtraArgs

# altstatus.py writes UTF-8; make PowerShell read it as UTF-8 too, so accented
# names survive a pipe. Put the console back afterwards.
$env:PYTHONIOENCODING = 'utf-8'
$oldEncoding = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    & $python $script @passed
    $code = $LASTEXITCODE
}
finally {
    [Console]::OutputEncoding = $oldEncoding
}
exit $code
