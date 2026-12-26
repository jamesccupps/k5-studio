# Test the portable zip and the installer as people will get them: check what they contain, run each
# copy's self-test, uninstall, and check nothing is left behind. No keyboard needed: the self-test
# never opens one. CI runs this; on your own PC it REPLACES an installed copy of K5 Studio.
# With -Publisher (a release), every exe must also be signed by that publisher.
#
#   pwsh packaging/test_downloads.ps1 -Version 1.0.0 [-Publisher 'CN=..., O=...']
param([Parameter(Mandatory)][string]$Version, [string]$Publisher = '')
$ErrorActionPreference = 'Stop'
$dist = Join-Path (Split-Path $PSScriptRoot) 'dist'
$scratch = Join-Path ([IO.Path]::GetTempPath()) "k5studio-test-$PID"
New-Item -ItemType Directory $scratch | Out-Null

function Assert-Signed([string[]]$Path) {
    if ($Publisher) { & (Join-Path $PSScriptRoot 'check_signatures.ps1') -Publisher $Publisher -Path $Path }
}
function Test-Copy([string]$Dir, [string]$ExpectData) {
    # A windowed exe: Start-Process -Wait -PassThru, never $LASTEXITCODE, which isn't set for one.
    $report = Join-Path $scratch 'report.txt'
    Remove-Item $report -ErrorAction SilentlyContinue
    $p = Start-Process (Join-Path $Dir 'K5Studio.exe') -ArgumentList '--self-test', "`"$report`"" -PassThru
    if (-not $p.WaitForExit(90000)) { $p.Kill(); throw "the self-test in $Dir didn't finish" }
    if (Test-Path $report) { Get-Content $report }
    if ($p.ExitCode -ne 0) { throw "the self-test in $Dir failed (exit $($p.ExitCode))" }
    $text = Get-Content $report -Raw
    if ($text -notmatch [regex]::Escape("K5 Studio $Version")) { throw "not version $Version" }
    if ($text -notmatch [regex]::Escape("data: $ExpectData")) { throw "expected its data in $ExpectData" }
}

# Portable
Expand-Archive (Join-Path $dist 'K5Studio-win64.zip') -DestinationPath $scratch
$dir = Join-Path $scratch 'K5Studio'
foreach ($f in 'K5Studio.exe', 'portable.txt', 'LICENSE', 'THIRD-PARTY-NOTICES.md') {
    if (-not (Test-Path (Join-Path $dir $f))) { throw "the zip has no K5Studio\$f" }
}
Assert-Signed (Join-Path $dir 'K5Studio.exe')
Test-Copy $dir $dir
"portable ok"

# Installer
$setup = Join-Path $dist 'K5Studio-Setup.exe'
Assert-Signed $setup
$log = Join-Path $scratch 'setup.log'
$p = Start-Process $setup -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/LOG=`"$log`"" -Wait -PassThru
if ($p.ExitCode -ne 0) { Get-Content $log -ErrorAction SilentlyContinue; throw "Setup exited with $($p.ExitCode)" }
$dir = Join-Path $env:LOCALAPPDATA 'Programs\K5 Studio'
foreach ($f in 'K5Studio.exe', 'unins000.exe', 'LICENSE') {
    if (-not (Test-Path (Join-Path $dir $f))) { throw "nothing installed at $dir\$f" }
}
if (Test-Path (Join-Path $dir 'portable.txt')) { throw 'the installed copy has portable.txt' }
Assert-Signed @(Get-ChildItem $dir -Filter *.exe | ForEach-Object FullName)
$entry = Get-ChildItem 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall' |
    ForEach-Object { Get-ItemProperty $_.PSPath } | Where-Object { $_.DisplayName -eq 'K5 Studio' }
if (-not $entry) { throw 'no entry in Settings > Apps' }
if ($entry.DisplayVersion -ne $Version) { throw "Settings > Apps says $($entry.DisplayVersion), not $Version" }
$lnk = Join-Path ([Environment]::GetFolderPath('Programs')) 'K5 Studio.lnk'
if (-not (Test-Path $lnk)) { throw "no Start menu shortcut at $lnk" }
Test-Copy $dir (Join-Path $env:APPDATA 'K5 Studio')
$u = Start-Process (Join-Path $dir 'unins000.exe') -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait -PassThru
if ($u.ExitCode -ne 0) { throw "the uninstaller exited with $($u.ExitCode)" }
# The uninstaller hands off to a copy of itself in %TEMP% to delete its own exe.
for ($i = 0; $i -lt 60 -and (Test-Path (Join-Path $dir 'K5Studio.exe')); $i++) { Start-Sleep -Milliseconds 500 }
if (Test-Path (Join-Path $dir 'K5Studio.exe')) { throw 'uninstalling left the program behind' }
if (Test-Path $lnk) { throw 'uninstalling left the Start menu shortcut' }
"installer ok"
Remove-Item -Recurse -Force $scratch
