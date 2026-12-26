<#
.SYNOPSIS
  Turns a folder of loose Forever Alt Status scripts into a proper Git clone, and keeps what is yours.

.DESCRIPTION
  A copy of the scripts that was made by hand can't follow the project once its files move into folders.
  This script puts a clone from GitHub in its place, under the same name, so shortcuts keep working:

    1. It downloads a fresh clone beside the folder.
    2. It compares every file with everything the project has ever held, and shows what it found.
    3. After your yes, it copies your own files (settings, notes, caches, scripts of your own) into the clone.
    4. It tries the clone: the table must print and the window's code must load.
    5. Only then do the two folders change places. The old folder stays beside the new one, complete.

  Nothing is ever changed or deleted in the old folder, and if a step fails it is still where it was. A project file
  that you had changed yourself is not carried over: it is listed, and your version is in the old folder.

  On a folder that is a clone already it fetches the latest version instead, so the same command serves both.
  It asks its one question as text and opens no window, so it works over SSH. Windows PowerShell 5.1 or
  PowerShell 7, Git and Python are needed.

.PARAMETER Folder
  The folder with the loose scripts, the one that altstatus.py is in.

.PARAMETER PlanOnly
  Shows what would happen, and stops there.

.PARAMETER Yes
  Doesn't ask before going ahead.

.PARAMETER LeaveBehind
  Names of files and folders that aren't copied to the clone, such as backups. * and ? are wildcards.

.PARAMETER From
  Where to clone from.

.EXAMPLE
  .\Convert-FlatCopy.ps1 -Folder 'D:\Tools\altstatus' -PlanOnly
  .\Convert-FlatCopy.ps1 -Folder 'D:\Tools\altstatus'
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string] $Folder,

    [switch] $PlanOnly,

    [switch] $Yes,

    [string[]] $LeaveBehind = @('_backup*', '*-before-*', '*.bak-*'),

    [string] $From = 'https://github.com/aaronduncan73/forever-altstatus.git'
)

$ErrorActionPreference = 'Stop'
# Made again by themselves, or only meaningful while the program is open.
$passing = '__pycache__', '*.pyc', 'altstatus.lock', 'altstatus.show'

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
if (-not (Test-Path -LiteralPath $Folder -PathType Container)) { throw "There is no folder $Folder." }
$Folder = (Get-Item -LiteralPath $Folder -Force).FullName.TrimEnd('\', '/')
foreach ($name in 'altstatus.py', 'altgui.py') {
    if (-not (Test-Path -LiteralPath (Join-Path $Folder $name))) { throw "$Folder has no $name, so it isn't a copy of the program." }
}

# Windows doesn't rename a folder that a program is working in, this session included.
$parent = Split-Path -Parent $Folder
$start = (Get-Location -PSProvider FileSystem).ProviderPath
$inside = ($start + [IO.Path]::DirectorySeparatorChar).StartsWith($Folder + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)
$env:PYTHONIOENCODING = 'utf-8'

if (Test-Path -LiteralPath (Join-Path $Folder '.git')) {
    Write-Host "$Folder is a clone already."
    if ($PlanOnly) { return }
    Invoke-Git -C $Folder pull --ff-only
    Test-Program $Folder
    return
}

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$fresh = "$Folder-clone-$stamp"
$kept = "$Folder-before-clone-$stamp"
$swapped = $false
try {
    if ($inside) { Set-Location -LiteralPath $parent }
    [Environment]::CurrentDirectory = $parent

    Write-Host "Downloading a clone to $fresh"
    Invoke-Git clone --quiet $From $fresh

    # Everything the project has ever held: the id of each version, and each name. They are asked for apart,
    # because Git names a content once, also when it was in two places.
    $ever = New-Object 'System.Collections.Generic.HashSet[string]'
    $paths = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
    foreach ($line in Invoke-Git -C $fresh rev-list --objects --all) { [void] $ever.Add($line.Split(' ')[0]) }
    foreach ($line in Invoke-Git -C $fresh -c core.quotepath=off log --all --no-renames --name-only --pretty=format:) {
        [void] $paths.Add($line)
    }

    Write-Host 'Comparing your folder with every version of the project'
    $sorted = @{ Mine = @(); Changed = @(); Left = @(); Links = @() }
    $project = 0
    foreach ($file in Get-OwnFiles $Folder) {
        if (Test-Name $file.Relative $passing) { continue }
        if ($file.Link) { $sorted.Links += $file; continue }
        if (Test-Name $file.Relative $LeaveBehind) { $sorted.Left += $file; continue }
        if (-not $paths.Contains($file.Relative)) { $sorted.Mine += $file; continue }
        if (Get-BlobIds $file.Path | Where-Object { $ever.Contains($_) }) { $project++ } else { $sorted.Changed += $file }
    }

    Write-Host "`nThe project's own files, current or older: $project. The clone has the latest of each."
    Show-Files 'Yours, copied to the clone' $sorted.Mine
    Show-Files 'Project files that you changed. The clone gets the project''s version, and yours stays in the old folder' $sorted.Changed
    Show-Files 'Backups, left in the old folder' $sorted.Left
    Show-Files 'Links to other folders, left in the old folder' $sorted.Links
    Write-Host "`nThe clone becomes  $Folder`nThe old folder becomes  $kept`n"
    if ($PlanOnly) { Write-Host 'Only the plan was asked for: nothing has changed.'; return }
    if (-not $Yes -and (Read-Host 'Close Forever Alt Status first. Go ahead? (y/n)') -notmatch '^\s*y') {
        Write-Host 'Nothing has changed.'
        return
    }

    foreach ($file in $sorted.Mine) {
        $target = Join-Path $fresh $file.Relative
        [void] [IO.Directory]::CreateDirectory((Split-Path -Parent $target))
        Copy-Item -LiteralPath $file.Path -Destination $target -Force
    }
    # Git needn't report your own files as new. This list is only in this clone.
    $exclude = Join-Path $fresh '.git/info/exclude'
    [void] [IO.Directory]::CreateDirectory((Split-Path -Parent $exclude))
    $untracked = @(Invoke-Git -C $fresh -c core.quotepath=off ls-files --others --exclude-standard)
    if ($untracked) {
        $lines = $untracked | ForEach-Object { '/' + ($_ -replace '([\\*?\[\]])', '\$1') }
        [IO.File]::AppendAllText($exclude, "`n# Your own files, from the folder this clone replaced`n" + ($lines -join "`n") + "`n")
    }
    Test-Program $fresh

    try {
        [IO.Directory]::Move($Folder, $kept)
    } catch {
        throw "Something is still using $Folder, so nothing has changed. Close Forever Alt Status and any window that is in that folder, and run this again. ($($_.Exception.Message))"
    }
    try {
        [IO.Directory]::Move($fresh, $Folder)
    } catch {
        [IO.Directory]::Move($kept, $Folder)
        throw "The clone could not take its place, so the old folder is back. ($($_.Exception.Message))"
    }
    $swapped = $true
    Write-Host "`nDone. $Folder is a clone now. The old folder is $kept; delete it when you no longer want it."
    Write-Host 'To update from now on, run this script again on the same folder.'
} finally {
    # Until the swap the clone holds nothing but copies.
    if (-not $swapped -and (Test-Path -LiteralPath $fresh)) { Remove-Item -LiteralPath $fresh -Recurse -Force }
    if ($inside) { Set-Location -LiteralPath $(if (Test-Path -LiteralPath $start) { $start } else { $Folder }) }
}
