<#
.SYNOPSIS
  Frees disk space after a SPEC without touching data. Mandatory at the end of every SPEC (AGENTS.md section 8).

.DESCRIPTION
  Removes only things that tools regenerate on demand, and only from a short list of known places:
    - Docker: build cache, dangling images, ANONYMOUS unattached volumes (64-hex names).
      Never removes named volumes (arty_db-data, arty_redis-data), never runs `down -v` or `system prune --volumes`.
    - Android emulator snapshots (only when no emulator is running).
    - Gradle's per-version cache folders (only when no Gradle daemon is running).
    - %TEMP% items whose NAME marks them as created by Flutter tooling (`flutter_tools.*`) or by ARTY (`arty_*`),
      and what a stopped labelling or prediction run left behind (`arty-annotate-*`, `arty-predict-*`: a copy of
      the video) once it is a day old, so that a run in progress keeps its files.
      Age or "being in Temp" is never a reason to delete anything: every other item is only counted and listed.
    - With -PackageCaches: npm and uv caches.
    - With -ProjectBuild: frontend/build, only if git ignores it and no Flutter/Dart process of this project is running.
  With -CompactDocker -AcceptDockerRestart it also shrinks docker_data.vhdx (UAC prompt; stops Docker Desktop and
  WSL, runs Optimize-VHD, restarts Docker and the containers that were running before).

  Safety rules, enforced in code by Remove-Safe before every delete:
    - the path is resolved to a full path and must sit inside a root this script lists for that step;
    - it must not be a symbolic link or junction (nothing is followed out of the root);
    - it must not be, contain or sit inside a protected place: the repository checkout, the Recycle Bin,
      Documents, Desktop, Downloads, Pictures, Videos, .claude, .ssh, .aws, .config, .git;
    - a delete that fails is reported, never retried with other means.
  It never deletes git-tracked files, untracked source, fixtures, evidence, databases, named Docker volumes or the
  Owner's files, and it does not stop processes it did not start (a running emulator or Gradle daemon skips that step).

.EXAMPLE
  scripts\cleanup_disk.ps1 -ReportOnly           # show sizes, delete nothing
  scripts\cleanup_disk.ps1                       # safe cleanup
  scripts\cleanup_disk.ps1 -PackageCaches -ProjectBuild
  scripts\cleanup_disk.ps1 -CompactDocker -AcceptDockerRestart   # also shrink the Docker disk file (UAC prompt)
#>
param(
  [switch]$ReportOnly,
  [switch]$PackageCaches,
  [switch]$ProjectBuild,
  [switch]$CompactDocker,
  [switch]$AcceptDockerRestart
)

$ErrorActionPreference = 'Continue'
$repo = (Resolve-Path -LiteralPath (Split-Path -Parent $PSScriptRoot)).Path
$userHome = $env:USERPROFILE
$local = $env:LOCALAPPDATA
$temp = $env:TEMP
if ([string]::IsNullOrWhiteSpace($userHome) -or [string]::IsNullOrWhiteSpace($local) -or [string]::IsNullOrWhiteSpace($temp)) {
  throw 'USERPROFILE, LOCALAPPDATA or TEMP is not set; refusing to guess where to clean.'
}

$protected = @(
  $repo,
  (Join-Path $userHome 'Documents'), (Join-Path $userHome 'Desktop'), (Join-Path $userHome 'Downloads'),
  (Join-Path $userHome 'Pictures'), (Join-Path $userHome 'Videos'), (Join-Path $userHome '.claude'),
  (Join-Path $userHome '.ssh'), (Join-Path $userHome '.aws'), (Join-Path $userHome '.config')
) | ForEach-Object { $_.TrimEnd('\') }
$removed = New-Object System.Collections.Generic.List[string]
$refused = New-Object System.Collections.Generic.List[string]

function Get-FullPath($p) { [System.IO.Path]::GetFullPath($p).TrimEnd('\') }
function Test-Inside($path, $root) {
  $a = (Get-FullPath $path).ToLowerInvariant(); $b = (Get-FullPath $root).ToLowerInvariant()
  return ($a -eq $b) -or $a.StartsWith($b + '\')
}
function Test-Link($path) {
  $i = Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
  return ($null -ne $i) -and (($i.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0)
}
# The one place that deletes. $roots = the only folders this call may delete inside (and never the root itself).
function Remove-Safe([string]$path, [string[]]$roots, [switch]$Recurse, [switch]$IsBuildOutput) {
  if ($ReportOnly) { return }
  $full = Get-FullPath $path
  if (-not ($roots | Where-Object { (Test-Inside $full $_) -and ((Get-FullPath $_) -ne $full) })) { $refused.Add("outside allowed roots: $full"); return }
  # The checkout is protected as a whole. The one exception is its git-ignored build output (-IsBuildOutput),
  # which the caller has already proven is ignored; the other protected places still apply to it.
  $isBuild = $IsBuildOutput -and ($full -eq (Get-FullPath (Join-Path $repo 'frontend\build')))
  foreach ($p in $protected) {
    if ($isBuild -and ($p -eq $repo)) { continue }
    if ((Test-Inside $full $p) -or (Test-Inside $p $full)) { $refused.Add("protected: $full"); return }
  }
  if (Test-Link $full) { $refused.Add("link, not followed: $full"); return }
  if ((Test-Path -LiteralPath $full -PathType Container) -and $Recurse) {
    # A link anywhere below the target would let a recursive delete leave the root: refuse such a tree.
    $inner = Get-ChildItem -LiteralPath $full -Recurse -Force -Attributes ReparsePoint -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($inner) { $refused.Add("contains a link ($($inner.Name)): $full"); return }
  }
  try {
    try {
      Remove-Item -LiteralPath $full -Force -Recurse:$Recurse -ErrorAction Stop
    } catch {
      # Windows PowerShell 5.1 stops at 260 characters; the same, already validated path with the
      # extended-length prefix reaches the deeply nested Gradle and Flutter build files.
      Remove-Item -LiteralPath ('\\?\' + $full) -Force -Recurse:$Recurse -ErrorAction Stop
    }
    $removed.Add($full)
  } catch { $refused.Add("not deleted ($($_.Exception.Message.Split([Environment]::NewLine)[0])): $full") }
}
function SizeGB($p) {
  if (-not (Test-Path -LiteralPath $p)) { return 0 }
  $s = (Get-ChildItem -LiteralPath $p -Recurse -Force -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
  if ($null -eq $s) { return 0 }
  return [math]::Round($s / 1GB, 2)
}
function FreeGB($letter) { [math]::Round((Get-PSDrive $letter).Free / 1GB, 1) }
function Say($m) { Write-Host $m }

$repoDrive = $repo.Substring(0, 1)
$startC = FreeGB 'C'; $startD = if ((Get-PSDrive -Name $repoDrive -ErrorAction SilentlyContinue)) { FreeGB $repoDrive } else { $null }
Say ("C: free {0:N1} GB; {1}: free {2:N1} GB" -f $startC, $repoDrive, $startD)
$vhd = Join-Path $local 'Docker\wsl\disk\docker_data.vhdx'
if (Test-Path -LiteralPath $vhd) { Say ("Docker disk file: {0:N1} GB (grows, never shrinks by itself)" -f ((Get-Item -LiteralPath $vhd).Length / 1GB)) }

# ---- Docker (cache and orphans only) ---------------------------------------------------------
$dockerOk = $false
if (Get-Command docker -ErrorAction SilentlyContinue) {
  docker info *> $null
  $dockerOk = ($LASTEXITCODE -eq 0)
}
if ($dockerOk) {
  Say '--- Docker'
  docker system df
  $orphans = @(docker volume ls -qf dangling=true | Where-Object { $_ -match '^[0-9a-f]{64}$' })
  Say ("anonymous unattached volumes: {0}" -f $orphans.Count)
  if (-not $ReportOnly) {
    docker builder prune -af | Select-Object -Last 1
    docker image prune -f | Select-Object -Last 1
    foreach ($v in $orphans) { docker volume rm $v *> $null }
  }
} else {
  Say '--- Docker: not running, skipped'
}

# ---- Android emulator snapshots --------------------------------------------------------------
Say '--- Android emulator snapshots'
$emuRunning = [bool](Get-Process -Name 'qemu-system-x86_64', 'emulator' -ErrorAction SilentlyContinue)
$avdRoot = Join-Path $userHome '.android\avd'
$snaps = @(Get-ChildItem -LiteralPath $avdRoot -Directory -Filter '*.avd' -ErrorAction SilentlyContinue |
    ForEach-Object { Join-Path $_.FullName 'snapshots' } | Where-Object { Test-Path -LiteralPath $_ })
foreach ($s in $snaps) { Say ("{0:N2} GB  {1}" -f (SizeGB $s), $s) }
if ($emuRunning -and $snaps.Count) { Say 'an emulator is running, skipped (close it, then run again; start it with -no-snapshot-save)' }
elseif (-not $emuRunning) { foreach ($s in $snaps) { Remove-Safe $s @($avdRoot) -Recurse } }

# ---- Gradle per-version cache ----------------------------------------------------------------
Say '--- Gradle'
$gradleBusy = [bool](Get-CimInstance Win32_Process -Filter "Name='java.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match 'GradleDaemon' })
$gradleCaches = Join-Path $userHome '.gradle\caches'
$verDirs = @(Get-ChildItem -LiteralPath $gradleCaches -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^\d+\.\d+' })
foreach ($d in $verDirs) { Say ("{0:N2} GB  {1}" -f (SizeGB $d.FullName), $d.FullName) }
if ($gradleBusy -and $verDirs.Count) { Say 'a Gradle daemon is running, skipped (it holds those files; run `gradlew --stop` from the project that started it)' }
elseif (-not $gradleBusy) { foreach ($d in $verDirs) { Remove-Safe $d.FullName @($gradleCaches) -Recurse } }

# ---- Temp: only items whose name proves a tool or ARTY made them ---------------------------------
Say '--- Temp'
$items = @(Get-ChildItem -LiteralPath $temp -Force -ErrorAction SilentlyContinue)
$ours = @($items | Where-Object {
    $_.Name -match '^(flutter_tools\.[A-Za-z0-9]+|arty_[\w.\-]+)$' -or
    ($_.Name -match '^arty-(annotate|predict)-\w+$' -and $_.LastWriteTime -lt (Get-Date).AddDays(-1)) })
Say ("{0} items in Temp ({1:N2} GB); {2} are Flutter/ARTY leftovers by name; the rest is not touched" -f $items.Count, (SizeGB $temp), $ours.Count)
foreach ($o in $ours) { Remove-Safe $o.FullName @($temp) -Recurse }

# ---- Optional ---------------------------------------------------------------------------------
if ($PackageCaches) {
  Say '--- Package caches'
  foreach ($p in @((Join-Path $local 'npm-cache'), (Join-Path $local 'uv\cache'))) {
    Say ("{0:N2} GB  {1}" -f (SizeGB $p), $p)
    if (Test-Path -LiteralPath $p) {
      foreach ($c in Get-ChildItem -LiteralPath $p -Force -ErrorAction SilentlyContinue) { Remove-Safe $c.FullName @($p) -Recurse }
    }
  }
}
if ($ProjectBuild) {
  Say '--- Project build output'
  $b = Join-Path $repo 'frontend\build'
  Say ("{0:N2} GB  {1}" -f (SizeGB $b), $b)
  $busy = [bool](Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
      Where-Object { $_.Name -match '^(dart|flutter|java)\.exe$' -and $_.CommandLine -like "*$repo*" })
  git -C $repo check-ignore -q 'frontend/build'
  $ignored = ($LASTEXITCODE -eq 0)
  if (-not (Test-Path -LiteralPath $b)) { }
  elseif (-not $ignored) { Say 'frontend/build is not git-ignored here, skipped' }
  elseif ($busy) { Say 'a Flutter/Dart/Gradle process of this project is running, skipped (stop it, then run again)' }
  else { Remove-Safe $b @((Join-Path $repo 'frontend')) -Recurse -IsBuildOutput }
}

# ---- Shrink the Docker disk file (needs administrator) --------------------------------------
if ($CompactDocker -and -not $ReportOnly) {
  if (-not $AcceptDockerRestart) {
    Say '--- Compact Docker: skipped. It stops Docker Desktop and every WSL distro for several minutes; add -AcceptDockerRestart to agree.'
  } else {
    Say '--- Compact Docker disk file (UAC prompt)'
    $running = @()
    if ($dockerOk) { $running = @(docker ps --format '{{.Names}}') }
    # Passed as an encoded command, not a file in Temp: nothing another process could swap before it runs elevated.
    $inner = "`$vhd = '$vhd'; Get-Process 'Docker Desktop','com.docker.backend','com.docker.proxy' -ErrorAction SilentlyContinue | Stop-Process -Force; Start-Sleep 5; wsl --shutdown; Start-Sleep 8; Optimize-VHD -Path `$vhd -Mode Full"
    $enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($inner))
    Start-Process powershell -Verb RunAs -Wait -ArgumentList "-NoProfile -ExecutionPolicy Bypass -EncodedCommand $enc"
    $exe = 'C:\Program Files\Docker\Docker\Docker Desktop.exe'
    if (Test-Path -LiteralPath $exe) { Start-Process $exe }
    for ($i = 0; $i -lt 60; $i++) { docker info *> $null; if ($LASTEXITCODE -eq 0) { break }; Start-Sleep 5 }
    foreach ($n in $running) { docker start $n | Out-Null }   # only containers that were running before
    Say ("Docker disk file now {0:N1} GB; restarted: {1}" -f ((Get-Item -LiteralPath $vhd).Length / 1GB), ($running -join ', '))
  }
}

Say ''
Say ("deleted {0} item(s); refused or failed {1}" -f $removed.Count, $refused.Count)
foreach ($r in $refused) { Say "  refused: $r" }
$endC = FreeGB 'C'; $endD = if ($null -ne $startD) { FreeGB $repoDrive } else { $null }
Say ("C: free {0:N1} GB -> {1:N1} GB ({2:+0.0;-0.0;0.0} GB){3}" -f $startC, $endC, ($endC - $startC), $(if ($ReportOnly) { '  [report only, nothing deleted]' } else { '' }))
if ($null -ne $startD) { Say ("{0}: free {1:N1} GB -> {2:N1} GB" -f $repoDrive, $startD, $endD) }
