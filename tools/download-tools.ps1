<#
.SYNOPSIS
    Downloads portable AI tools into E:\AI_SSD (or the drive this folder lives on).

.EXAMPLES
    powershell -ExecutionPolicy Bypass -File tools\download-tools.ps1 -What ollama
    powershell -ExecutionPolicy Bypass -File tools\download-tools.ps1 -What python,koboldcpp
    powershell -ExecutionPolicy Bypass -File tools\download-tools.ps1 -What comfyui -Force

.NOTES
    "all" means python + ollama + koboldcpp. ComfyUI is downloaded only on request
    because it is about 2 GB.
#>
[CmdletBinding()]
param(
    [ValidateSet('python', 'ollama', 'koboldcpp', 'koboldcpp-nocuda', 'comfyui', 'all')]
    [string[]]$What = @('all'),

    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Root = Split-Path -Parent $PSScriptRoot
$Headers = @{ 'User-Agent' = 'ai-ssd-setup' }

function Get-LatestAsset {
    param([string]$Repo, [string]$Pattern)

    $release = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/releases/latest" `
        -Headers $Headers -TimeoutSec 60
    $asset = $release.assets | Where-Object { $_.name -match $Pattern } | Select-Object -First 1
    if (-not $asset) {
        throw "В релизе $Repo $($release.tag_name) не найден файл по шаблону '$Pattern'"
    }
    [pscustomobject]@{
        Name    = $asset.name
        Url     = $asset.browser_download_url
        Size    = $asset.size
        Version = $release.tag_name
    }
}

function Save-Asset {
    param($Asset)

    $out = Join-Path $env:TEMP $Asset.Name
    if ((Test-Path $out) -and -not $Force) {
        Write-Host ("  уже скачано: {0}" -f $out)
        return $out
    }
    Write-Host ("  скачиваю {0} ({1:N1} МБ)..." -f $Asset.Name, ($Asset.Size / 1MB))
    Invoke-WebRequest -Uri $Asset.Url -OutFile $out -UseBasicParsing -TimeoutSec 3600
    return $out
}

function Expand-Zip {
    param([string]$Zip, [string]$Target)

    New-Item -ItemType Directory -Force -Path $Target | Out-Null
    Expand-Archive -Path $Zip -DestinationPath $Target -Force

    # Если архив распаковался в единственную подпапку — поднимаем содержимое наверх.
    $items = @(Get-ChildItem -Path $Target -Force)
    if ($items.Count -eq 1 -and $items[0].PSIsContainer) {
        $inner = $items[0].FullName
        $children = @(Get-ChildItem -Path $inner -Force)
        foreach ($child in $children) {
            Move-Item -Path $child.FullName -Destination $Target -Force
        }
        Remove-Item -Path $inner -Recurse -Force
    }
}

function Install-Python {
    $target = Join-Path $Root 'runtime\python'
    if ((Test-Path (Join-Path $target 'python.exe')) -and -not $Force) {
        Write-Host 'Python: уже установлен, пропускаю.'
        return
    }
    $asset = Get-LatestAsset 'astral-sh/python-build-standalone' `
        '^cpython-3\.12\..*x86_64-pc-windows-msvc-install_only_stripped\.tar\.gz$'
    $archive = Save-Asset $asset
    New-Item -ItemType Directory -Force -Path (Join-Path $Root 'runtime') | Out-Null
    if (Test-Path $target) { Remove-Item $target -Recurse -Force }
    Write-Host '  распаковываю...'
    & tar -xzf $archive -C (Join-Path $Root 'runtime')
    if ($LASTEXITCODE -ne 0) { throw 'tar завершился с ошибкой' }
    Write-Host ("Python: готово, {0}" -f $target)
}

function Install-Ollama {
    $target = Join-Path $Root 'apps\ollama'
    if ((Test-Path (Join-Path $target 'ollama.exe')) -and -not $Force) {
        Write-Host 'Ollama: уже установлена, пропускаю.'
        return
    }
    $asset = Get-LatestAsset 'ollama/ollama' '^ollama-windows-amd64\.zip$'
    $archive = Save-Asset $asset
    Write-Host '  распаковываю...'
    Expand-Zip -Zip $archive -Target $target
    if (-not (Test-Path (Join-Path $target 'ollama.exe'))) {
        throw 'После распаковки не найден apps\ollama\ollama.exe'
    }
    Write-Host ("Ollama: готово ({0})" -f $asset.Version)
}

function Install-KoboldCpp {
    param([string]$Variant = 'koboldcpp')

    $pattern = if ($Variant -eq 'koboldcpp-nocuda') { '^koboldcpp-nocuda\.exe$' } else { '^koboldcpp\.exe$' }
    $target = Join-Path $Root 'apps\koboldcpp'
    $exe = Join-Path $target "$Variant.exe"
    if ((Test-Path $exe) -and -not $Force) {
        Write-Host ("{0}: уже установлен, пропускаю." -f $Variant)
        return
    }
    $asset = Get-LatestAsset 'LostRuins/koboldcpp' $pattern
    $file = Save-Asset $asset
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    Copy-Item -Path $file -Destination $exe -Force
    Write-Host ("{0}: готово ({1})" -f $Variant, $asset.Version)
}

function Install-ComfyUI {
    $target = Join-Path $Root 'apps\comfyui'
    if ((Test-Path (Join-Path $target 'ComfyUI_windows_portable')) -and -not $Force) {
        Write-Host 'ComfyUI: уже установлен, пропускаю.'
        return
    }
    $asset = Get-LatestAsset 'comfyanonymous/ComfyUI' '^ComfyUI_windows_portable_nvidia\.7z$'
    $archive = Save-Asset $asset
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    Write-Host '  распаковываю (может занять несколько минут)...'
    & tar -xf $archive -C $target
    if ($LASTEXITCODE -ne 0) {
        $sevenZip = Get-Command 7z.exe -ErrorAction SilentlyContinue
        if ($sevenZip) {
            & $sevenZip.Source x $archive "-o$target" -y | Out-Null
        } else {
            throw "Не удалось распаковать 7z. Установите 7-Zip или распакуйте вручную в $target"
        }
    }
    Write-Host ("ComfyUI: готово ({0})" -f $asset.Version)
}

$targets = @()
foreach ($item in $What) {
    switch ($item) {
        'all' { $targets += 'python', 'ollama', 'koboldcpp' }
        default { $targets += $item }
    }
}
$targets = $targets | Select-Object -Unique

Write-Host ("Корень: {0}" -f $Root)
Write-Host ("Скачать: {0}" -f ($targets -join ', '))
Write-Host ''

$failed = @()
foreach ($target in $targets) {
    Write-Host ("=== {0} ===" -f $target)
    try {
        switch ($target) {
            'python' { Install-Python }
            'ollama' { Install-Ollama }
            'koboldcpp' { Install-KoboldCpp -Variant 'koboldcpp' }
            'koboldcpp-nocuda' { Install-KoboldCpp -Variant 'koboldcpp-nocuda' }
            'comfyui' { Install-ComfyUI }
        }
    }
    catch {
        Write-Host ("  ОШИБКА: {0}" -f $_.Exception.Message) -ForegroundColor Red
        $failed += $target
    }
    Write-Host ''
}

if ($failed.Count -gt 0) {
    Write-Host ("Не удалось: {0}" -f ($failed -join ', ')) -ForegroundColor Yellow
    exit 1
}

Write-Host 'Готово. Проверьте: launchers\doctor.cmd'
