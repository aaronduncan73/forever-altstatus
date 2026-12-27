<#
.SYNOPSIS
  Brings what is yours from a folder of loose Forever Alt Status scripts into your Git clone, and sets the folder aside.

.DESCRIPTION
  A copy of the scripts that was made by hand can't follow the project once its files move into folders. This script
  makes your clone the only copy you work in:

    1. It compares every file in the folder with the clone and with everything the project has ever held, and shows
       what it found.
    2. After your yes, it copies your own files (settings, notes, caches, scripts of your own) into the clone, where
       the clone has no file of that name. Roles picked for characters that the clone doesn't know are added.
    3. It tries the clone: the table must print and the window's code must load.
    4. Only then does the folder get another name, with everything still in it.

  Nothing in the clone is replaced. Where both have a file and they differ, the clone's stays and the other is listed.
  Nothing is deleted anywhere. Running it again after a problem is safe.

  It asks its one question as text and opens no window, so it works over SSH. A session over SSH often has no network
  drives: if the clone is on one, connect the drive first. Windows PowerShell 5.1 or PowerShell 7, Git and Python are
  needed.

.PARAMETER Folder
  The folder with the loose scripts, the one that altstatus.py is in.

.PARAMETER Into
  Your clone of the repository.

.PARAMETER PlanOnly
  Shows what would happen, and stops there.

.PARAMETER Yes
  Doesn't ask before going ahead.

.PARAMETER LeaveBehind
  Names of files and folders that aren't copied to the clone, such as backups. * and ? are wildcards.

.EXAMPLE
  .\Move-FlatCopy.ps1 -Folder 'D:\Tools\altstatus' -Into 'D:\Git\forever-altstatus' -PlanOnly
  .\Move-FlatCopy.ps1 -Folder 'D:\Tools\altstatus' -Into 'D:\Git\forever-altstatus'
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string] $Folder,

    [Parameter(Mandatory)]
    [string] $Into,

    [switch] $PlanOnly,

    [switch] $Yes,

    [string[]] $LeaveBehind = @('_backup*', '_updated*', '*-before-*', '*.bak-*')
)

$ErrorActionPreference = 'Stop'
# Made again by themselves, or only meaningful while the program is open.
$passing = '__pycache__', '*.pyc', 'altstatus.lock', 'altstatus.show'
$roles = 'gear-roles.json'
# Adds what only the first file has to the second, through the program's own careful writer.
$addRoles = @'
import sys, safefile
old, new = map(safefile.load, sys.argv[1:])
missing = {name: old[name] for name in old if name not in new}
if missing and not safefile.write_json(sys.argv[2], {**new, **missing}):
    sys.exit('Could not write ' + sys.argv[2])
print(len(missing))
'@

function Find-Program([string[]] $names, [string] $missing) {
    # Skip the Microsoft Store placeholders in WindowsApps: running one opens the Store.
    foreach ($name in $names) {
        $found = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue |
            Where-Object { $_.Source -notlike '*\WindowsApps\*' } | Select-Object -First 1
        if ($found) { return $found.Source }
    }
    throw $missing
}

function Test-Name([string] $relative, [string[]] $patterns) {
    foreach ($part in $relative.Split('/')) {
        foreach ($pattern in $patterns) { if ($part -like $pattern) { return $true } }
    }
    return $false
}

function Get-OwnFiles([string] $root) {
    # Every file below the folder, without following links out of it.
    $waiting = New-Object 'System.Collections.Generic.Stack[string]'
    $waiting.Push($root)
    while ($waiting.Count) {
        foreach ($item in Get-ChildItem -LiteralPath $waiting.Pop() -Force) {
            $relative = $item.FullName.Substring($root.Length).TrimStart('\', '/').Replace('\', '/')
            $link = [bool] ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)
            if ($item.PSIsContainer -and -not $link -and -not (Test-Name $item.Name ($passing + $LeaveBehind))) {
                $waiting.Push($item.FullName)
            } else {
                [pscustomobject]@{ Path = $item.FullName; Relative = $relative; Link = $link }
            }
        }
    }
}

function Get-BlobIds([string] $path) {
    # The names Git would give this content: as it is, and with the line endings Git stores.
    $latin = [Text.Encoding]::GetEncoding(28591)            # one character for each byte, both ways
    $bytes = [IO.File]::ReadAllBytes($path)
    $stored = $latin.GetBytes($latin.GetString($bytes).Replace("`r`n", "`n"))
    $sha = [Security.Cryptography.SHA1]::Create()
    try {
        foreach ($content in $bytes, $stored) {
            $head = $latin.GetBytes("blob $($content.Length)`0")
            $whole = New-Object byte[] ($head.Length + $content.Length)
            [Array]::Copy($head, $whole, $head.Length)
            [Array]::Copy($content, 0, $whole, $head.Length, $content.Length)
            [BitConverter]::ToString($sha.ComputeHash($whole)).Replace('-', '').ToLowerInvariant()
        }
    } finally {
        $sha.Dispose()
    }
}

function Invoke-Git {
    # Git's own messages go straight to the screen. Only its answer is returned.
    & $git @args
    if ($LASTEXITCODE -ne 0) { throw "git $($args -join ' ') failed (exit code $LASTEXITCODE)." }
}

function Test-Program([string] $where) {
    # Neither line opens a window, so this works in a session without a desktop.
    Push-Location -LiteralPath $where
    try {
        $table = & $python altstatus.py --table --no-color
        if ($LASTEXITCODE -ne 0) { throw "The program in $where could not print its table. Its message is above." }
        & $python -c 'import altgui, mainwindow'
        if ($LASTEXITCODE -ne 0) { throw "The window's code in $where does not load. The message is above." }
        Write-Host "The program works there: its table has $(@($table).Count) lines, and the window's code loads."
    } finally {
        Pop-Location
    }
}

function Show-Files([string] $heading, $files, [int] $most = 40) {
    $files = @($files)
    if (-not $files) { return }
    Write-Host "`n$heading ($($files.Count)):"
    # A cache of a thousand pictures is one line.
    $lines = @($files | Group-Object { if ($_.Relative.Contains('/')) { $_.Relative.Split('/')[0] + '/' } else { $_.Relative } } |
        Sort-Object Name | ForEach-Object {
            if ($_.Count -gt 5) { "  $($_.Name) ($($_.Count) files)" } else { $_.Group | ForEach-Object { "  $($_.Relative)" } }
        })
    $lines | Select-Object -First $most | Write-Host
    if ($lines.Count -gt $most) { Write-Host "  and $($lines.Count - $most) more" }
}

$git = Find-Program @('git') 'Git was not found. Install it from git-scm.com.'
$python = Find-Program @('py', 'python', 'python3') 'No Python was found. Install Python 3 from python.org.'
$Folder, $Into = foreach ($place in $Folder, $Into) {
    if (-not (Test-Path -LiteralPath $place -PathType Container)) {
        throw "There is no folder $place. If it is on a network drive, connect that drive in this session first."
    }
    $place = (Get-Item -LiteralPath $place -Force).FullName.TrimEnd('\', '/')
    foreach ($name in 'altstatus.py', 'altgui.py') {
        if (-not (Test-Path -LiteralPath (Join-Path $place $name))) { throw "$place has no $name, so it isn't a copy of the program." }
    }
    $place
}
if (-not (Test-Path -LiteralPath (Join-Path $Into '.git'))) { throw "$Into is not a Git clone." }
if (Test-Path -LiteralPath (Join-Path $Folder '.git')) { throw "$Folder is a Git clone itself, not a folder of loose scripts." }

# Windows doesn't rename a folder that a program is working in, this session included.
$parent = Split-Path -Parent $Folder
$start = (Get-Location -PSProvider FileSystem).ProviderPath
$inside = ($start + [IO.Path]::DirectorySeparatorChar).StartsWith($Folder + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)
$env:PYTHONIOENCODING = 'utf-8'

# Everything the project has ever held: the id of each version, and each name. They are asked for apart,
# because Git names a content once, also when it was in two places.
$ever = New-Object 'System.Collections.Generic.HashSet[string]'
$paths = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
foreach ($line in Invoke-Git -C $Into rev-list --objects --all) { [void] $ever.Add($line.Split(' ')[0]) }
foreach ($line in Invoke-Git -C $Into -c core.quotepath=off log --all --no-renames --name-only --pretty=format:) {
    [void] $paths.Add($line)
}

Write-Host "Comparing $Folder with $Into"
$sorted = @{ Mine = @(); Differs = @(); Changed = @(); Left = @(); Links = @() }
$project = 0
$same = 0
foreach ($file in Get-OwnFiles $Folder) {
    if (Test-Name $file.Relative $passing) { continue }
    if ($file.Link) { $sorted.Links += $file; continue }
    if (Test-Name $file.Relative $LeaveBehind) { $sorted.Left += $file; continue }
    if ($paths.Contains($file.Relative)) {
        if (Get-BlobIds $file.Path | Where-Object { $ever.Contains($_) }) { $project++ } else { $sorted.Changed += $file }
        continue
    }
    $there = Join-Path $Into $file.Relative
    if (-not (Test-Path -LiteralPath $there)) { $sorted.Mine += $file; continue }
    if ((Get-FileHash -LiteralPath $file.Path).Hash -eq (Get-FileHash -LiteralPath $there).Hash) { $same++ } else { $sorted.Differs += $file }
}

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$aside = "$Folder-set-aside-$stamp"
$both = @($sorted.Differs | Where-Object { $_.Relative -eq $roles })
Write-Host "`nThe project's own files, current or older: $project. The clone has them already."
Write-Host "Your files that are the same in both: $same."
Show-Files 'Yours, copied to the clone' $sorted.Mine
Show-Files 'In both, but different. The clone''s stays' $sorted.Differs
if ($both) { Write-Host "  Roles that only the old $roles has are added to the clone's." }
Show-Files 'Project files that you changed. The clone keeps the project''s version' $sorted.Changed
Show-Files 'Backups, not copied' $sorted.Left
Show-Files 'Links to other folders, not copied' $sorted.Links
Write-Host "`nYou work in  $Into`nThe old folder keeps everything and becomes  $aside`n"
if ($PlanOnly) { Write-Host 'Only the plan was asked for: nothing has changed.'; return }
if (-not $Yes -and (Read-Host 'Close Forever Alt Status first. Go ahead? (y/n)') -notmatch '^\s*y') {
    Write-Host 'Nothing has changed.'
    return
}

try {
    if ($inside) { Set-Location -LiteralPath $parent }
    [Environment]::CurrentDirectory = $parent

    foreach ($file in $sorted.Mine) {
        $target = Join-Path $Into $file.Relative
        [void] [IO.Directory]::CreateDirectory((Split-Path -Parent $target))
        Copy-Item -LiteralPath $file.Path -Destination $target
    }
    # Git needn't report the copied files as new. This list is only in this clone.
    $brought = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
    foreach ($file in $sorted.Mine) { [void] $brought.Add($file.Relative) }
    $untracked = @(Invoke-Git -C $Into -c core.quotepath=off ls-files --others --exclude-standard | Where-Object { $brought.Contains($_) })
    if ($untracked) {
        $exclude = (Invoke-Git -C $Into rev-parse --git-path info/exclude)
        if (-not [IO.Path]::IsPathRooted($exclude)) { $exclude = Join-Path $Into $exclude }
        [void] [IO.Directory]::CreateDirectory((Split-Path -Parent $exclude))
        $lines = $untracked | ForEach-Object { '/' + ($_ -replace '([\\*?\[\]])', '\$1') }
        [IO.File]::AppendAllText($exclude, "`n# Your own files, from $Folder`n" + ($lines -join "`n") + "`n")
    }
    if ($both) {
        Push-Location -LiteralPath $Into
        try {
            $added = & $python -c $addRoles $both[0].Path (Join-Path $Into $roles)
            if ($LASTEXITCODE -ne 0) { throw "The roles could not be added to $roles. The message is above." }
            Write-Host "Roles added: $added"
        } finally {
            Pop-Location
        }
    }
    Test-Program $Into

    try {
        [IO.Directory]::Move($Folder, $aside)
    } catch {
        throw "Your files are in the clone, but something is still using $Folder, so it has kept its name. Close what is in that folder and run this again. ($($_.Exception.Message))"
    }
    Write-Host "`nDone. Work in $Into from now on."
    Write-Host "The old folder is $aside; delete it when you no longer want it."
} finally {
    if ($inside) { Set-Location -LiteralPath $(if (Test-Path -LiteralPath $start) { $start } else { $parent }) }
}
