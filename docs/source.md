# Running from source

[Back to the Read Me](../README.md)

For anyone who wants to change the code, or would rather run the Python scripts than the
.exe. The [.exe download](../README.md#download-for-windows) is the same program, so you don't need any of this to use
it.

## 1. Python and PowerShell

| Need | Why | Notes |
|---|---|---|
| **Windows PowerShell 5.1** or PowerShell 7 | runs `Get-AltStatus.ps1` | Built into Windows 10 and 11. |
| **Python 3.12** | the scripts themselves | Install from [python.org](https://www.python.org/downloads/windows/). Leave **tcl/tk and IDLE** ticked (it's on by default), because the window needs `tkinter`. The Microsoft Store "python" shortcut doesn't count; the script skips it. |
| **Pillow** (optional) | item icons on the Equipment and Bags & Mail tabs | `py -m pip install pillow`. Without it you get lettered boxes instead of icons; everything else works. |

Nothing else needs installing: the scripts use only Python's standard library, apart from
Pillow.

## 2. Setting up

1. Install Python and the [addons](addons.md), and log each character in and out once.
2. Download this repository (**Code > Download ZIP** on GitHub, or `git clone`) and unzip
   it anywhere.
3. Open PowerShell in that folder and run `.\Get-AltStatus.ps1`.
4. Optional: run `.\Install-Shortcut.ps1` once for a **Forever Alt Status (Source)** shortcut in
   the Start menu and on the desktop. It opens the window straight away, with its own
   icon and no PowerShell window behind it. (`-NoDesktop` for the Start menu only,
   `-Remove` to take them away. Run it again if you move the folder.)
   If you used the older source helper, run it with `-Remove` from that checkout,
   then run it again without switches. Re-pin **Forever Alt Status (Source)** if
   needed. The source shortcut has its own taskbar group and a local copy of the
   crest. Its source folder must still be available to launch the program.

If PowerShell says running scripts is disabled, run this once (it only affects your own
account):

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

If the files came from a downloaded ZIP, Windows may also block them. Unblock them with:

```powershell
Get-ChildItem -Recurse | Unblock-File
```

From PowerShell in the repository folder, `Get-AltStatus.ps1` does what `altstatus-cmdline.exe`
does in the download (see [From a command prompt](command-line.md)):

```powershell
.\Get-AltStatus.ps1               # the window
.\Get-AltStatus.ps1 -Table        # the table in the console (or -Sort, -Csv, ...)
.\Get-AHPrice.ps1 -Args 'linen'   # auction prices
```

The repository doesn't include the .exe files: like most projects, it keeps only the
source, and each [release](https://github.com/aaronduncan73/forever-altstatus/releases)
builds them.

## A folder of loose scripts

A copy of the scripts that was put together by hand can't follow the program once its files move into folders. Clone
the repository, and bring over what is yours. This works over SSH too:

```powershell
.\tools\Move-FlatCopy.ps1 -Folder 'D:\Tools\altstatus' -Into 'D:\Git\forever-altstatus' -PlanOnly   # only shows the plan
.\tools\Move-FlatCopy.ps1 -Folder 'D:\Tools\altstatus' -Into 'D:\Git\forever-altstatus'
```

Your settings, notes, caches and scripts of your own are copied into the clone, and nothing there is replaced. The old
folder gets another name and keeps everything.

## Changing the code

[Working on Forever Alt Status](../CONTRIBUTING.md) starts from an empty folder, on Windows, a Mac or Linux. It leads
to the pages about how the program is built, [every file](files.md), the tests and the releases.
