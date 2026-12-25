# SPDX-License-Identifier: GPL-2.0-or-later
# The whole way on Windows, on card images attached as drives (VHD). Never
# names a drive it did not attach itself. Needs an administrator.
#   check-windows.ps1 PROGRAM FOLDER     FOLDER holds birdos.img.gz and *.card
param([string]$App, [string]$From)
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $false
$env:BIRD_TEST_IMAGES = "1"
$Work = Join-Path ([IO.Path]::GetTempPath()) ("bird-converter." + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory $Work | Out-Null
$Vhd = Join-Path $Work "card.vhd"
function Fail($why) { throw "FAIL: $why" }

# A fixed VHD is the plain image and one sector behind it.
function Add-Footer([string]$path) {
    $f = [IO.File]::Open($path, "Open", "ReadWrite")
    $size = $f.Length
    $b = New-Object byte[] 512
    function Put([int]$at, [byte[]]$v) { [Array]::Copy($v, 0, $b, $at, $v.Length) }
    function Big([uint64]$n, [int]$bytes) { $v = [BitConverter]::GetBytes($n); [Array]::Reverse($v); return [byte[]]$v[(8 - $bytes)..7] }
    Put 0 ([Text.Encoding]::ASCII.GetBytes("conectix"))
    Put 8 (Big 2 4); Put 12 (Big 0x10000 4); Put 16 (Big ([uint64]::MaxValue) 8)
    Put 28 ([Text.Encoding]::ASCII.GetBytes("bird")); Put 32 (Big 0x10000 4); Put 36 ([Text.Encoding]::ASCII.GetBytes("Wi2k"))
    Put 40 (Big $size 8); Put 48 (Big $size 8)
    $cylinders = [Math]::Min(65535, [Math]::Floor($size / 512 / 16 / 63))
    Put 56 (Big $cylinders 2); $b[58] = 16; $b[59] = 63
    Put 60 (Big 2 4); Put 68 ([Guid]::NewGuid().ToByteArray())
    $sum = [uint32]0; foreach ($x in $b) { $sum += $x }
    Put 64 (Big ([uint64]([uint32]::MaxValue - $sum)) 4)
    $f.Seek(0, "End") | Out-Null; $f.Write($b, 0, 512); $f.Close()
}
function Attach { $d = Mount-DiskImage -ImagePath $Vhd -PassThru | Get-Disk; Start-Sleep 3; return "disk$($d.Number)" }
function Detach { Dismount-DiskImage -ImagePath $Vhd -ErrorAction SilentlyContinue | Out-Null }
function Run([string[]]$a, [bool]$works = $true) {
    # Started this way the program has a place to print and we wait for it.
    $p = Start-Process -FilePath $App -ArgumentList ($a | ForEach-Object { "`"$_`"" }) -Wait -PassThru -NoNewWindow -RedirectStandardOutput "$Work\out" -RedirectStandardError "$Work\err"
    $text = (Get-Content "$Work\out" -Raw) + ""
    if (($p.ExitCode -eq 0) -ne $works) { Write-Host $text; Get-Content "$Work\err" | Write-Host; Fail "$a gave $($p.ExitCode)" }
    if (-not $works) { Write-Host ("  refused: " + (Get-Content "$Work\err" -Raw).Trim()) }
    return $text
}
function Code([string]$disk) {
    $script:look = Run @("look", $disk)
    if ($script:look -notmatch "call it (\S+)") { Fail "no name in $script:look" }
    return $Matches[1]
}

try {
    Write-Host (Run @("cards"))
    foreach ($card in Get-ChildItem "$From\*.card") {
        Write-Host "== $($card.BaseName)"
        Copy-Item $card.FullName $Vhd
        Add-Footer $Vhd
        $disk = Attach
        $env:BIRD_TEST_IMAGES = "0"; Run @("look", $disk) $false | Out-Null; $env:BIRD_TEST_IMAGES = "1"
        Run @("convert", $disk, "$From\birdos.img.gz", "$Work\b") $false | Out-Null
        foreach ($ask in "", "1") { # with the rights we have, then through the second copy
            $env:BIRD_TEST_ASK = $ask
            $code = Code $disk
            Run @("convert", $code, "$From\birdos.img.gz", "$Work\b") | Out-Null
            Run @("back", "-drop", $code, "$Work\b") $false | Out-Null
            $code = Code $disk
            if ($look -notmatch "^birdos") { Fail "this is no birdOS card: $look" }
            Run @("back", "-keep", "$Work\k", "-report", "$Work\report", $code, "$Work\b") | Out-Null
            Get-Content "$Work\report" -TotalCount 3 | Write-Host
            Run @("compare", $disk, "$Work\b") | Out-Null
            Remove-Item "$Work\b*", "$Work\k*", "$Work\report"
        }
        $env:BIRD_TEST_ASK = ""
        # Once Windows itself has seen both cards, the old one still opens.
        Detach
        Remove-Item $Vhd
        Write-Host "ok - $($card.BaseName)"
    }
    Write-Host "ok - all"
} finally {
    Detach
    Remove-Item -Recurse -Force $Work -ErrorAction SilentlyContinue
}
