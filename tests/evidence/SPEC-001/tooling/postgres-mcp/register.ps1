<#
.SYNOPSIS
  Registers a per-project PostgreSQL MCP (Crystal DBA Postgres MCP Pro) in Claude Code LOCAL scope,
  after proving that the endpoint is this project's own development database.

.DESCRIPTION
  Thin wrapper around register.mjs. The connection URI is read from the environment variable named by
  -UriEnv (or, with -FromLegacy, from the old flat DPAPI file of the same server name). It is never
  printed and never placed on a command line. Identity, credential storage and container lifecycle are
  all per project (see launch.mjs). Re-running is safe: an identical registration is left unchanged.

  Refused unless: the name is postgres-<project>-(dev|test); the host is local; exactly one running
  Docker Compose container of -ComposeProject/-Service exists, started from -ProjectRoot, publishes
  the URI's port, and answers with the URI's database and user.

.EXAMPLE
  $env:P2_DB_URI = '...'
  .\register.ps1 -Name postgres-myproj-dev -ComposeProject myproj -Service db
  Remove-Item Env:P2_DB_URI

.EXAMPLE
  .\register.ps1 -Name postgres-arty-dev -ComposeProject arty -Service db -FromLegacy -Check
#>
param(
  [Parameter(Mandatory)][ValidatePattern('^postgres-[a-z0-9]+(-[a-z0-9]+)*-(dev|test)$')][string]$Name,
  [Parameter(Mandatory)][string]$ComposeProject,
  [Parameter(Mandatory)][string]$Service,
  [string]$ProjectRoot,
  [string]$UriEnv = 'P2_DB_URI',
  [switch]$FromLegacy,
  [switch]$Check
)
$ErrorActionPreference = 'Stop'
if (-not $ProjectRoot) {
  $top = git rev-parse --show-toplevel 2>$null
  $ProjectRoot = if ($LASTEXITCODE -eq 0 -and $top) { $top } else { (Get-Location).Path }
}
$argv = @((Join-Path $PSScriptRoot 'register.mjs'), '--name', $Name, '--project-root', $ProjectRoot,
          '--uri-env', $UriEnv, '--compose-project', $ComposeProject, '--service', $Service)
if ($FromLegacy) { $argv += '--from-legacy' }
if ($Check) { $argv += '--check' }
node @argv
exit $LASTEXITCODE
