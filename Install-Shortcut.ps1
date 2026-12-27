<#
.SYNOPSIS
  Adds a "Forever Alt Status (Source)" shortcut to the Start menu and the desktop.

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
$links = $places | ForEach-Object { Join-Path $_ "$name (Source).lnk" }
$launcher = Join-Path $PSScriptRoot "$name.pyw"
$shell = New-Object -ComObject WScript.Shell

if ($Remove) {
    foreach ($folder in $places) {
        # Older source shortcuts shared a name with the installer's desktop link.
        foreach ($leaf in "$name (Source).lnk", "$name.lnk") {
            $link = Join-Path $folder $leaf
            if (Test-Path -LiteralPath $link) {
                $old = $shell.CreateShortcut($link)
                if ((Split-Path -Leaf $old.TargetPath) -in 'pyw.exe', 'pythonw.exe' -and
                        $old.Arguments.Trim('"') -eq $launcher) {
                    Remove-Item -LiteralPath $link
                    Write-Host "Removed $link"
                }
            }
        }
    }
    return
}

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

# WScript.Shell does not expose System.AppUserModel.ID. Set that property on
# the saved link via the Windows Shell, using only the built-in COM interfaces.
if (-not ('ForeverShortcut' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

public static class ForeverShortcut {
    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    struct Key { public Guid fmtid; public uint pid; }

    [StructLayout(LayoutKind.Sequential)]
    struct Value { public long vt; public IntPtr text, padding; }

    [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"),
     InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface PropertyStore {
        void GetCount(out uint count);
        void GetAt(uint index, out Key key);
        void GetValue(ref Key key, out Value value);
        void SetValue(ref Key key, ref Value value);
        void Commit();
    }

    public static void SetAppId(string path, string id) {
        var clsid = new Guid("00021401-0000-0000-C000-000000000046");
        var link = Activator.CreateInstance(Type.GetTypeFromCLSID(clsid));
        var key = new Key { fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), pid = 5 };
        var value = new Value { vt = 31, text = Marshal.StringToCoTaskMemUni(id) };
        try {
            var file = (IPersistFile)link;
            file.Load(path, 2);
            ((PropertyStore)link).SetValue(ref key, ref value);
            file.Save(path, true);
        } finally {
            Marshal.FreeCoTaskMem(value.text);
            Marshal.ReleaseComObject(link);
        }
    }
}
'@
}

# Keep the crest available to Explorer even if the checkout drive is offline.
$icons = Join-Path $env:LOCALAPPDATA 'Forever Alt Status\Shortcuts'
[IO.Directory]::CreateDirectory($icons) | Out-Null
$icon = Join-Path $icons 'ForeverAltStatus.ico'
$python = $pythonw -replace 'pythonw\.exe$', 'python.exe' -replace 'pyw\.exe$', 'py.exe'
$draw = 'import sys; sys.path.insert(0, sys.argv[1]); from forever_app.window import theme; theme.write_ico(sys.argv[2]); print(theme.SOURCE_APP_USER_MODEL_ID)'
$appId = & $python -c $draw $PSScriptRoot $icon
if ($LASTEXITCODE -ne 0 -or -not $appId -or -not (Test-Path -LiteralPath $icon)) {
    throw 'Could not draw the source icon or read the taskbar ID. Shortcuts were not changed.'
}

foreach ($link in $links) {
    $shortcut = $shell.CreateShortcut($link)
    $shortcut.TargetPath = $pythonw
    $shortcut.Arguments = '"' + $launcher + '"'
    $shortcut.WorkingDirectory = $PSScriptRoot
    $shortcut.Description = 'Every WoW Forever character at a glance, without logging in'
    $shortcut.IconLocation = "$icon,0"
    $shortcut.Save()
    [ForeverShortcut]::SetAppId($link, $appId.Trim())
    Write-Host "Made $link"
}
