#Requires -Version 5.1
<#
.SYNOPSIS
  Skillshuttle one-line installer for Windows (no pip needed).

.DESCRIPTION
  Downloads the single-file zipapp from the GitHub Release (by default
  through a community mirror so the download works from mainland China),
  installs it as skillshuttle.pyz plus skillshuttle.cmd / askill.cmd shims
  into a directory of your choice, adds that directory to your user PATH,
  and smoke-runs `skillshuttle version`.

  The script is intentionally short and readable: read it before running it.
  It only writes to -InstallDir and the user PATH environment variable.

.EXAMPLE
  irm https://cdn.jsdelivr.net/gh/yxdwind/skillshuttle@master/install.ps1 | iex
  ./install.ps1 -Version 1.2.0
  ./install.ps1 -Version 1.2.0 -Source github -InstallDir D:\tools\skillshuttle
#>
param(
  [string]$Version = "",
  [ValidateSet("mirror", "github")]
  [string]$Source = "mirror",
  [string]$InstallDir = "$env:USERPROFILE\.local\bin"
)
$ErrorActionPreference = "Stop"

# --- resolve the version -------------------------------------------------
if (-not $Version) {
  try {
    $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/yxdwind/skillshuttle/releases/latest" `
      -TimeoutSec 10 -Headers @{ "User-Agent" = "skillshuttle-installer" }
    $Version = $rel.tag_name.TrimStart("v")
  } catch {
    Write-Error "Could not resolve the latest release (network?). Pass -Version explicitly, e.g. -Version 1.2.0"
    exit 1
  }
}

# --- build the download URL ----------------------------------------------
# mirror = community gh-proxy prefixes (measured working from mainland China);
# github = direct, for machines that can reach github.com release assets.
$asset = "releases/download/v$Version/skillshuttle-$Version.pyz"
$url = if ($Source -eq "mirror") {
  "https://ghproxy.net/https://github.com/yxdwind/skillshuttle/$asset"
} else {
  "https://github.com/yxdwind/skillshuttle/$asset"
}

# --- download -------------------------------------------------------------
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
$pyz = Join-Path $InstallDir "skillshuttle.pyz"
Write-Host "Downloading $url"
Invoke-WebRequest -Uri $url -OutFile $pyz -TimeoutSec 120 -UseBasicParsing
if (-not (Test-Path $pyz) -or (Get-Item $pyz).Length -lt 100KB) {
  Write-Error "Download looks wrong ($pyz too small). Try -Source github, or another mirror."
  exit 1
}

# --- shims (python with a py-launcher fallback) ----------------------------
$shimBody = @"
@echo off
where python >nul 2>nul && (python "%~dp0skillshuttle.pyz" %*) || (py "%~dp0skillshuttle.pyz" %*)
exit /b %ERRORLEVEL%
"@
$shimBody | Out-File -FilePath (Join-Path $InstallDir "skillshuttle.cmd") -Encoding ascii
Copy-Item (Join-Path $InstallDir "skillshuttle.cmd") (Join-Path $InstallDir "askill.cmd") -Force

# --- user PATH (idempotent) ------------------------------------------------
$userPath = [Environment]::GetEnvironmentVariable("PATH", "User")
if (($userPath -split ";") -notcontains $InstallDir) {
  [Environment]::SetEnvironmentVariable("PATH", "$userPath;$InstallDir", "User")
  Write-Host "Added $InstallDir to your user PATH (reopen the terminal to pick it up)."
}

# --- smoke -----------------------------------------------------------------
& (Join-Path $InstallDir "skillshuttle.cmd") version
Write-Host "`nDone. Usage: skillshuttle status / sync / audit ...  (alias: askill)"
Write-Host "Upgrade later: re-run this script with a newer -Version, or pip install --upgrade skillshuttle."
