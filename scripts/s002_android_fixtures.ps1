<#
.SYNOPSIS
  Copies the SPEC-002 synthetic video fixtures into the private files directory of the DEBUG app
  on an Android emulator or device (adb push to a staging folder, then `run-as` copy).

.DESCRIPTION
  Generate the files first (tests/fixtures/video/generate_fixtures.py, see its header). Nothing
  outside /data/local/tmp/arty_fixtures and the app's own data is touched. `run-as` only works
  for debuggable builds, so this cannot read or write a release app.
  `flutter test integration_test` installs the app, runs, then uninstalls it (which deletes its
  data): start this script with -WaitForApp in a second terminal BEFORE the test. It waits for the
  installation, copies the files, then writes a READY marker the tests wait for.
  -Clean removes the staging folder and the app's copy.

.EXAMPLE
  scripts\s002_android_fixtures.ps1 -Device emulator-5554 -WaitForApp 600
#>
param(
  [string]$Device = 'emulator-5554',
  [int]$WaitForApp = 0,
  [switch]$Clean
)
$ErrorActionPreference = 'Stop'
$adb = Join-Path $env:LOCALAPPDATA 'Android\Sdk\platform-tools\adb.exe'
if (-not (Test-Path $adb)) { $adb = 'adb' }
$package = 'app.arty.arty'
$staging = '/data/local/tmp/arty_fixtures'
$source = Join-Path $PSScriptRoot '..\tests\fixtures\video\generated'

if ($Clean) {
  & $adb -s $Device shell rm -rf $staging
  & $adb -s $Device shell run-as $package rm -rf files/fixtures
  Write-Host "Removed fixtures on $Device"
  return
}
if (-not (Test-Path $source)) { throw "No fixtures at $source. Run tests/fixtures/video/generate_fixtures.py first." }

& $adb -s $Device shell rm -rf $staging
& $adb -s $Device shell mkdir -p $staging
$files = Get-ChildItem $source -File | Where-Object { $_.Extension -in '.mp4', '.mov', '.3gp' }
foreach ($f in $files) {
  & $adb -s $Device push $f.FullName "$staging/$($f.Name)" | Out-Null
  Write-Host ('{0,-36} {1,14:N0} bytes' -f $f.Name, $f.Length)
}

if ($WaitForApp -gt 0) {
  $deadline = (Get-Date).AddSeconds($WaitForApp)
  $installed = $false
  while ((Get-Date) -lt $deadline) {
    if ((& $adb -s $Device shell pm path $package) -join '') { $installed = $true; break }
    Start-Sleep -Seconds 2
  }
  if (-not $installed) { throw "$package was not installed within $WaitForApp s" }
}

& $adb -s $Device shell run-as $package mkdir -p files/fixtures
& $adb -s $Device shell run-as $package rm -f files/fixtures/READY
foreach ($f in $files) {
  & $adb -s $Device shell run-as $package cp "$staging/$($f.Name)" "files/fixtures/$($f.Name)"
}
& $adb -s $Device shell run-as $package touch files/fixtures/READY
& $adb -s $Device shell rm -rf $staging
Write-Host 'READY'
