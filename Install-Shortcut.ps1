<#
.SYNOPSIS
  Adds a "Forever Alt Status" shortcut to the Start menu and the desktop.

.DESCRIPTION
  The shortcut opens the window directly, with the app's own icon and no
  console window behind it (it runs "Forever Alt Status.pyw" with pythonw).
  Run it again after moving this folder or reinstalling Python.

.PARAMETER NoDesktop
  Only the Start menu shortcut.

.PARAMETER Remove
  Takes the shortcuts away again.

.EXAMPLE
  .\Install-Shortcut.ps1
  .\Install-Shortcut.ps1 -NoDesktop
  .\Install-Shortcut.ps1 -Remove
#>
[CmdletBinding()]
param(
    [switch] $NoDesktop,
    [switch] $Remove
)

$ErrorActionPreference = 'Stop'
$name = 'Forever Alt Status'
$places = @([Environment]::GetFolderPath('Programs'))
if (-not $NoDesktop) { $places += [Environment]::GetFolderPath('Desktop') }
$links = $places | ForEach-Object { Join-Path $_ "$name.lnk" }

if ($Remove) {
    foreach ($link in $links) {
        if (Test-Path -LiteralPath $link) {
            Remove-Item -LiteralPath $link
            Write-Host "Removed $link"
        }
    }
    return
}

$launcher = Join-Path $PSScriptRoot "$name.pyw"
if (-not (Test-Path -LiteralPath $launcher)) {
    throw "$name.pyw not found next to this script ($PSScriptRoot)."
}

# The windowless Python: pyw.exe (the py launcher's), else pythonw.exe beside
# python.exe. Skip the Microsoft Store placeholders in WindowsApps.
$pythonw = $null
foreach ($candidate in 'pyw', 'pythonw') {
    $cmd = Get-Command $candidate -CommandType Application -ErrorAction SilentlyContinue |
        Where-Object { $_.Source -notlike '*\WindowsApps\*' } |
        Select-Object -First 1
    if ($cmd) { $pythonw = $cmd.Source; break }
}
if (-not $pythonw) {
    $python = Get-Command python -CommandType Application -ErrorAction SilentlyContinue |
        Where-Object { $_.Source -notlike '*\WindowsApps\*' } |
        Select-Object -First 1
    if ($python) {
        $beside = Join-Path (Split-Path $python.Source) 'pythonw.exe'
        if (Test-Path -LiteralPath $beside) { $pythonw = $beside }
    }
}
if (-not $pythonw) {
    throw 'No pythonw.exe or pyw.exe found (the Microsoft Store placeholder does not count). Install Python 3 from python.org.'
}

# The icon is drawn by theme.py, the same crest as the window's.
$icon = Join-Path $PSScriptRoot 'ForeverAltStatus.ico'
$python = $pythonw -replace 'pythonw\.exe$', 'python.exe' -replace 'pyw\.exe$', 'py.exe'
& $python -c "import sys; sys.path.insert(0, sys.argv[1]); import theme; theme.write_ico(sys.argv[2])" $PSScriptRoot $icon
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $icon)) {
    Write-Warning 'Could not draw the icon; the shortcut will use the Python one.'
    $icon = $null
}

$shell = New-Object -ComObject WScript.Shell
foreach ($link in $links) {
    $shortcut = $shell.CreateShortcut($link)
    $shortcut.TargetPath = $pythonw
    $shortcut.Arguments = '"' + $launcher + '"'
    $shortcut.WorkingDirectory = $PSScriptRoot
    $shortcut.Description = 'Every WoW Forever character at a glance, without logging in'
    if ($icon) { $shortcut.IconLocation = "$icon,0" }
    $shortcut.Save()
    Write-Host "Made $link"
}
