<#
.SYNOPSIS
  Reports auction prices from Auctionator's last scans, without logging in.

.DESCRIPTION
  A thin wrapper around ahprice.py in this folder, which decodes Auctionator's
  CBOR-packed price database in SavedVariables. Arguments pass straight through.

.EXAMPLE
  .\Get-AHPrice.ps1
  .\Get-AHPrice.ps1 -Args '6359','6358'
  .\Get-AHPrice.ps1 -Args 'snapper'
  .\Get-AHPrice.ps1 -Args '--top','25'
  .\Get-AHPrice.ps1 -Args '--csv' | Set-Content prices.csv
#>
param(
    [string[]] $Args = @()
)

$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot 'ahprice.py'
if (-not (Test-Path $script)) {
    throw "ahprice.py not found next to this script ($PSScriptRoot)."
}

$python = $null
foreach ($candidate in 'py', 'python', 'python3') {
    $cmd = Get-Command $candidate -CommandType Application -ErrorAction SilentlyContinue |
        Where-Object { $_.Source -notlike '*\WindowsApps\*' } |
        Select-Object -First 1
    if ($cmd) { $python = $cmd.Source; break }
}
if (-not $python) {
    throw 'No Python found on PATH. Install Python 3, or run: python ahprice.py'
}

& $python $script @Args
