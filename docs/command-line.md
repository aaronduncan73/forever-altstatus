# From a command prompt

[Back to the Read Me](../README.md)

The download also has **altstatus-cmdline.exe**, the same program for a command prompt (cmd or
PowerShell) or a script. With no options it opens the window too; any table option prints
the table instead:

```powershell
.\altstatus-cmdline.exe                          # the window
.\altstatus-cmdline.exe --table                  # every character, highest level first
.\altstatus-cmdline.exe --sort rest              # most rested first (also gold, xp, played, full, ...)
.\altstatus-cmdline.exe --sort full --min-level 10
.\altstatus-cmdline.exe --class mage --class rogue
.\altstatus-cmdline.exe --name "thor*"
.\altstatus-cmdline.exe --csv > alts.csv         # for a spreadsheet (--json too)
.\altstatus-cmdline.exe price linen              # Auctionator's prices for matching items
.\altstatus-cmdline.exe price --top 25           # the 25 dearest items scanned
.\altstatus-cmdline.exe price --holdings         # what everything you hold is worth
.\altstatus-cmdline.exe --help                   # every option (and: price --help)
```

Running from source, `.\Get-AltStatus.ps1` takes the same options in PowerShell style
(`-Table`, `-Sort rest`, `-MinLevel 10`, `-Class Mage, Rogue`, `-Csv`; `Get-Help
.\Get-AltStatus.ps1 -Full` lists them) and `.\Get-AHPrice.ps1 -Args '--top','25'` does the
prices.
