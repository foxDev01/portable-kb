<#
.SYNOPSIS
    Updates portable Ollama in E:\AI_SSD (or the drive this folder lives on).
.DESCRIPTION
    Stops running services, backs up apps\ollama, downloads the latest Ollama
    release into apps\ollama, and prints the installed version.
    Models in models\llm are not touched.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File tools\update-ollama.ps1
.EXAMPLE
    tools\update-ollama.cmd
#>
[CmdletBinding()]
param(
    [switch]$NoStop,
    [switch]$KeepBackup
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$OllamaDir = Join-Path $Root 'apps\ollama'
$OllamaExe = Join-Path $OllamaDir 'ollama.exe'
$Downloader = Join-Path $Root 'tools\download-tools.ps1'

if (-not (Test-Path $Downloader)) {
    throw "Downloader not found: $Downloader"
}

Write-Host "=== Ollama update (portable) ==="
Write-Host ("Root: {0}" -f $Root)

if (-not $NoStop) {
    $stop = Join-Path $Root 'launchers\stop-all.cmd'
    if (Test-Path $stop) {
        Write-Host "Stopping services..."
        try { cmd /c "`"$stop`"" | Out-Host } catch { Write-Host ("Warning: stop-all failed: {0}" -f $_.Exception.Message) }
    }
} else {
    Write-Host "[NoStop] services left running (update may fail if files are locked)."
}

$backup = $null
if (Test-Path $OllamaExe) {
    try {
        $oldVer = & $OllamaExe --version 2>&1 | Select-Object -First 1
        Write-Host ("Current: {0}" -f $oldVer)
    } catch { Write-Host "Current: (version unknown)" }
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $backup = Join-Path $Root ("apps\ollama_backup_{0}" -f $stamp)
    Write-Host ("Backing up: {0} -> {1}" -f $OllamaDir, $backup)
    Move-Item -Path $OllamaDir -Destination $backup -Force
} elseif (Test-Path $OllamaDir) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $backup = Join-Path $Root ("apps\ollama_backup_{0}" -f $stamp)
    Write-Host ("Moving existing folder: {0} -> {1}" -f $OllamaDir, $backup)
    Move-Item -Path $OllamaDir -Destination $backup -Force
} else {
    Write-Host "No existing apps\ollama installation found; performing fresh install."
}

try {
    Write-Host "Downloading latest Ollama..."
    & powershell -ExecutionPolicy Bypass -File $Downloader -What ollama
    if ($LASTEXITCODE -ne 0) { throw "download-tools.ps1 exited with code $LASTEXITCODE" }
} catch {
    Write-Host ("ERROR: update failed: {0}" -f $_.Exception.Message)
    if ($backup -and (Test-Path $backup) -and -not (Test-Path $OllamaDir)) {
        Write-Host ("Restoring backup from {0}" -f $backup)
        Move-Item -Path $backup -Destination $OllamaDir -Force
        $backup = $null
    }
    throw
}

if (-not (Test-Path $OllamaExe)) {
    throw "Update finished but ollama.exe not found at $OllamaExe"
}

$newVer = & $OllamaExe --version 2>&1 | Select-Object -First 1
Write-Host ("Installed: {0}" -f $newVer)
Write-Host "Models in models\llm were not modified."

if ($backup -and (Test-Path $backup) -and -not $KeepBackup) {
    Write-Host ("Removing backup: {0}" -f $backup)
    Remove-Item -Path $backup -Recurse -Force -ErrorAction SilentlyContinue
} elseif ($backup -and (Test-Path $backup)) {
    Write-Host ("Backup kept: {0}" -f $backup)
}

Write-Host ""
Write-Host "Done. Start with: launchers\start.cmd (or launchers\ollama.cmd)"