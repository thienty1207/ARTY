<#
.SYNOPSIS
  Runs the ARTY Flutter Web UI Preview (SPEC-001) for Brave on this PC and, optionally, for a phone on the same Wi-Fi.

.DESCRIPTION
  Default (local): http://localhost:8080 only. Nothing is reachable from other devices.
  -Lan: binds 0.0.0.0, prints the LAN URL and a QR code, and passes the URL to the app so the gallery can show it.
        Reachable only from the local network if your router does not forward the port. It never opens a router port,
        never changes the Windows firewall and never publishes anything. When Windows asks whether Flutter/Dart may
        accept private-network connections, answering is your decision; allow Private networks only.
  Debug build only. Hot Reload: press r in this window. Hot Restart: press R. Quit: press q.

.EXAMPLE
  scripts\preview.ps1            # Brave on this PC
  scripts\preview.ps1 -Lan       # also an iPhone/Android phone on the same Wi-Fi
  scripts\preview.ps1 -Port 9000 -NoBrowser
#>
param(
  [int]$Port = 8080,
  [switch]$Lan,
  [switch]$NoBrowser,
  [switch]$DryRun   # print the URL, QR code and command only; start nothing and bind no port
)

$ErrorActionPreference = 'Stop'
$frontend = Join-Path (Split-Path -Parent $PSScriptRoot) 'frontend'

$flutter = (Get-Command flutter -ErrorAction SilentlyContinue).Source
if (-not $flutter) {
  throw 'flutter was not found on PATH. Install Flutter stable and add its bin folder to PATH.'
}

$hostname = 'localhost'
$defines = @()
if ($Lan) {
  # Private (RFC 1918) IPv4 address of a connected adapter that has a default gateway.
  $cfg = Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } | Select-Object -First 1
  $ip = $cfg.IPv4Address.IPAddress
  if (-not $ip -or $ip -notmatch '^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)') {
    throw 'No private LAN IPv4 address found. Connect to Wi-Fi/Ethernet, or run without -Lan.'
  }
  $hostname = '0.0.0.0'
  $lanUrl = "http://${ip}:$Port"
  $defines += "--dart-define=ARTY_PREVIEW_LAN_URL=$lanUrl"
  Write-Host ''
  Write-Host "Open on the phone (same Wi-Fi): $lanUrl" -ForegroundColor Green
  Write-Host 'Do not forward this port on the router. This address is private; do not commit or share screenshots of it.'
  Push-Location $frontend
  try { & dart run tool/lan_qr.dart $lanUrl } finally { Pop-Location }
}

if ($DryRun) {
  Write-Host ''
  Write-Host "[dry run] would run in frontend\: flutter run -d web-server --web-hostname $hostname --web-port $Port $($defines -join ' ')"
  Write-Host '[dry run] nothing was started and no port was opened.'
  return
}

if (-not $NoBrowser) {
  $brave = 'C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe'
  if (Test-Path $brave) {
    # Start after the compiler has had time to start the server; Flutter prints the URL when ready.
    Start-Job -ScriptBlock { param($b, $u) Start-Sleep -Seconds 25; & $b $u } -ArgumentList $brave, "http://localhost:$Port" | Out-Null
  } else {
    Write-Host "Brave not found. Open http://localhost:$Port in a browser."
  }
}

Push-Location $frontend
try {
  & flutter run -d web-server --web-hostname $hostname --web-port $Port @defines
} finally {
  Pop-Location
}
