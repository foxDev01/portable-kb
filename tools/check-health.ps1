#requires -Version 5.1
<#
.SYNOPSIS
    check-health.ps1 - быстрая проверка "здоровья" ноутбука с портативным AI-стеком.

.DESCRIPTION
    Показывает:
      * модель, BIOS, версию и дату драйвера NVIDIA;
      * живые данные GPU (температура, загрузка, частота, память);
      * аварийные выключения (Kernel-Power 41 / EventLog 6008) с расшифровкой bugcheck;
      * аппаратные ошибки PCIe (WHEA-Logger 17) - по дням и по устройствам;
      * питание и износ батареи;
      * свободное место на дисках;
      * запущены ли Ollama / Open WebUI / KoboldCpp / ComfyUI.

    Краткая строка дописывается в index\health.log, полный отчет - в index\health-last.txt.

.PARAMETER Days
    За сколько дней строить таблицу WHEA и искать падения. По умолчанию 7.

.PARAMETER NoLog
    Не дописывать строку в index\health.log (отчет health-last.txt пишется всегда).

.PARAMETER Deep
    Дополнительно проверить целостность SQLite-баз (kb, webui, chroma) через портативный Python.

.EXAMPLE
    .\check-health.ps1

.EXAMPLE
    .\check-health.ps1 -Days 30 -Deep

.NOTES
    Код возврата: 0 - проблем не найдено, 1 - есть предупреждения (см. блок "ИТОГ").
#>
[CmdletBinding()]
param(
    [int]$Days = 7,
    [switch]$NoLog,
    [switch]$Deep
)

$ErrorActionPreference = 'SilentlyContinue'
$ProgressPreference = 'SilentlyContinue'

if ($Days -lt 1) { $Days = 1 }

$ScriptDir = $PSScriptRoot
$Root = Split-Path -Parent $ScriptDir
$IndexDir = Join-Path $Root 'index'
$LogFile = Join-Path $IndexDir 'health.log'
$LastFile = Join-Path $IndexDir 'health-last.txt'

$script:Lines = New-Object 'System.Collections.Generic.List[string]'

# ---------- вывод ----------

function Add-Line {
    param([string]$Text = '', [string]$Color = 'Gray')
    Write-Host $Text -ForegroundColor $Color
    [void]$script:Lines.Add($Text)
}

function Add-Head {
    param([string]$Text)
    $tail = [Math]::Max(3, 74 - $Text.Length)
    Add-Line ''
    Add-Line ('--- ' + $Text + ' ' + ('-' * $tail)) 'Cyan'
}

function Add-Item {
    param([string]$Name, [string]$Value, [string]$Color = 'White')
    Add-Line (('{0,-24}: {1}' -f $Name, $Value)) $Color
}

function Get-LevelColor {
    param([double]$Value, [double]$Warn, [double]$Bad)
    if ($Value -ge $Bad) { return 'Red' }
    if ($Value -ge $Warn) { return 'Yellow' }
    return 'Green'
}

function Format-Gb {
    param([double]$Bytes)
    return ('{0:N1} GB' -f ($Bytes / 1GB))
}

function New-Bar {
    param([int]$Count, [int]$Max = 40)
    $n = [Math]::Min($Max, [Math]::Max(0, $Count))
    return (('#' * $n) -join '')
}

# ---------- шапка ----------

$now = Get-Date
$os = Get-CimInstance Win32_OperatingSystem
$cs = Get-CimInstance Win32_ComputerSystem
$bios = Get-CimInstance Win32_BIOS

Add-Line ''
Write-Host ''
Write-Host ('  ' + ('=' * 60)) -ForegroundColor DarkCyan
Write-Host ('   ПРОВЕРКА ЗДОРОВЬЯ   ' + $now.ToString('dd.MM.yyyy HH:mm')) -ForegroundColor White
Write-Host ('  ' + ('=' * 60)) -ForegroundColor DarkCyan
[void]$script:Lines.Add('')
[void]$script:Lines.Add('=== ПРОВЕРКА ЗДОРОВЬЯ ' + $now.ToString('yyyy-MM-dd HH:mm:ss') + ' ===')
[void]$script:Lines.Add('')

Add-Head 'Система'
Add-Item 'Модель' (($cs.Manufacturer + ' ' + $cs.Model).Trim())
Add-Item 'BIOS' ($bios.SMBIOSBIOSVersion + ' от ' + ([datetime]$bios.ReleaseDate).ToString('dd.MM.yyyy'))
Add-Item 'Windows' ($os.Caption + ' ' + $os.Version + ' (build ' + $os.BuildNumber + ')')
Add-Item 'ОЗУ' ('{0:N1} GB' -f ($cs.TotalPhysicalMemory / 1GB))
Add-Item 'Загружен' ($os.LastBootUpTime.ToString('dd.MM HH:mm'))
$uptimeMin = [int]((New-TimeSpan -Start $os.LastBootUpTime -End $now).TotalMinutes)
if ($uptimeMin -ge 1440) {
    Add-Item 'Время работы' ('{0} д {1} ч {2} мин' -f [int]($uptimeMin / 1440), [int](($uptimeMin % 1440) / 60), ($uptimeMin % 60))
} elseif ($uptimeMin -ge 60) {
    Add-Item 'Время работы' ('{0} ч {1} мин' -f [int]($uptimeMin / 60), ($uptimeMin % 60))
} else {
    Add-Item 'Время работы' ('{0} мин' -f $uptimeMin)
}

# ---------- GPU ----------

Add-Head 'Видеокарта'

$drv = Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.DeviceName -match 'NVIDIA GeForce' } | Select-Object -First 1
$drvVersion = 'нет данных'
$drvDate = 'нет данных'
$drvAgeDays = 9999
if ($drv) {
    $drvVersion = [string]$drv.DriverVersion
    if ($drv.DriverDate) {
        $drvDate = ([datetime]$drv.DriverDate).ToString('dd.MM.yyyy')
        $drvAgeDays = [int]($now - [datetime]$drv.DriverDate).TotalDays
    }
}

Add-Item 'Драйвер NVIDIA' ($drvVersion + ' от ' + $drvDate)
$drvColor = Get-LevelColor -Value $drvAgeDays -Warn 365 -Bad 730
Add-Item 'Возраст драйвера' ($drvAgeDays.ToString() + ' дн.' + $(if ($drvAgeDays -ge 730) { '  (очень старый - обновите)' } elseif ($drvAgeDays -ge 365) { '  (стоит обновить)' } else { '' })) $drvColor

$smi = (Get-Command nvidia-smi -ErrorAction SilentlyContinue).Source
if (-not $smi -and $env:SystemRoot) {
    $cand = Join-Path $env:SystemRoot 'System32\nvidia-smi.exe'
    if (Test-Path $cand) { $smi = $cand }
}

$gpuTemp = -1.0
$gpuUtil = 'n/a'
if ($smi) {
    $raw = & $smi '--query-gpu=name,temperature.gpu,utilization.gpu,power.draw,pstate,memory.used,memory.total,clocks.sm' '--format=csv,noheader,nounits' 2>$null
    if ($raw) {
        $parts = ([string]$raw) -split ','
        if ($parts.Count -ge 8) {
            $gpuName = $parts[0].Trim()
            $parsedTemp = 0.0
            $tempText = $parts[1].Trim()
            $inv = [System.Globalization.CultureInfo]::InvariantCulture
            if ([double]::TryParse($tempText, [System.Globalization.NumberStyles]::Float, $inv, [ref]$parsedTemp)) { $gpuTemp = $parsedTemp }
            $gpuUtil = $parts[2].Trim()
            $gpuPower = $parts[3].Trim()
            $gpuPstate = $parts[4].Trim()
            $gpuMemUsed = $parts[5].Trim()
            $gpuMemTotal = $parts[6].Trim()
            $gpuClock = $parts[7].Trim()

            Add-Item 'Модель' $gpuName
            $tempColor = Get-LevelColor -Value $gpuTemp -Warn 80 -Bad 87
            Add-Item 'Температура' ($gpuTemp.ToString('0') + ' C') $tempColor
            Add-Item 'Загрузка GPU' ($gpuUtil + ' %')
            Add-Item 'Частота / питание' ($gpuClock + ' MHz / ' + $gpuPower + ' W')
            Add-Item 'Состояние (P-state)' $gpuPstate
            Add-Item 'Видеопамять' ($gpuMemUsed + ' / ' + $gpuMemTotal + ' MiB')
        }
    }
}
if ($gpuTemp -lt 0) {
    Add-Item 'Живые данные GPU' 'nvidia-smi недоступен' 'Yellow'
}

$drvInfo = & $smi '--query-gpu=driver_version' '--format=csv,noheader' 2>$null
if ($drvInfo) {
    Add-Item 'Версия по nvidia-smi' ([string]$drvInfo).Trim()
}

# ---------- падения ----------

Add-Head ('Аварийные выключения (за ' + $Days + ' дн.)')

$bugcheckNames = @{
    0   = 'не записан (жёсткое зависание или пропадание питания)'
    10  = 'IRQL_NOT_LESS_OR_EQUAL'
    26  = 'MEMORY_MANAGEMENT'
    59  = 'SYSTEM_SERVICE_EXCEPTION'
    80  = 'PAGE_FAULT_IN_NONPAGED_AREA'
    124 = 'CRITICAL_PROCESS_DIED'
    159 = 'DRIVER_POWER_STATE_FAILURE (сбой питания/драйвера при сне)'
    209 = 'DRIVER_IRQL_NOT_LESS_OR_EQUAL'
    257 = 'CLOCK_WATCHDOG_TIMEOUT'
    275 = 'VIDEO_DXGKRNL_FATAL_ERROR (сбой графической подсистемы)'
    292 = 'WHEA_UNCORRECTABLE_ERROR (аппаратная ошибка)'
}

$crashes = @(Get-WinEvent -FilterHashtable @{ LogName = 'System'; Id = 41; ProviderName = 'Microsoft-Windows-Kernel-Power'; StartTime = $now.AddDays(-$Days) })
$notClean = @(Get-WinEvent -FilterHashtable @{ LogName = 'System'; Id = 6008; StartTime = $now.AddDays(-$Days) })

if ($crashes.Count -eq 0) {
    Add-Item 'Kernel-Power 41' ('0 за ' + $Days + ' дн.') 'Green'
} else {
    $crashColor = Get-LevelColor -Value $crashes.Count -Warn 1 -Bad 3
    Add-Item 'Kernel-Power 41' ($crashes.Count.ToString() + ' за ' + $Days + ' дн.') $crashColor
    foreach ($e in ($crashes | Sort-Object TimeCreated -Descending | Select-Object -First 6)) {
        $code = 0
        [void][int]::TryParse([string]$e.Properties[0].Value, [ref]$code)
        $arg1 = [string]$e.Properties[1].Value
        $fromEfi = [string]$e.Properties[12].Value
        $name = $bugcheckNames[[int]$code]
        if (-not $name) { $name = 'код 0x' + $code.ToString('X') }
        $line = '    ' + $e.TimeCreated.ToString('dd.MM HH:mm') + '  bugcheck=' + $code + ' (0x' + $code.ToString('X') + ')'
        if ($arg1 -and $arg1 -ne '0') { $line += ' arg1=' + $arg1 }
        if ($fromEfi -eq 'True') { $line += ' [EFI]' }
        Add-Line ($line + '  ' + $name) 'Yellow'
    }
}

Add-Item 'Неожиданных завершений (6008)' ($notClean.Count.ToString()) $(if ($notClean.Count -eq 0) { 'Green' } else { 'Yellow' })

$minidumps = @(Get-ChildItem (Join-Path $env:SystemRoot 'Minidump') -Filter '*.dmp' -ErrorAction SilentlyContinue)
if ($minidumps.Count -gt 0) {
    Add-Item 'Дампы (Minidump)' ($minidumps.Count.ToString() + ' шт., последний ' + ($minidumps | Sort-Object LastWriteTime -Descending | Select-Object -First 1).LastWriteTime.ToString('dd.MM HH:mm'))
} else {
    Add-Item 'Дампы (Minidump)' 'нет (при сбое GPU Windows не успевает их писать)' 'DarkGray'
}

# ---------- WHEA / PCIe ----------

Add-Head 'Аппаратные ошибки PCIe (WHEA-Logger 17)'

$whea = @(Get-WinEvent -FilterHashtable @{ LogName = 'System'; Id = 17; ProviderName = 'Microsoft-Windows-WHEA-Logger'; StartTime = $now.AddDays(-$Days) })
$whea24 = @($whea | Where-Object { $_.TimeCreated -ge $now.AddHours(-24) })
$wheaBoot = @($whea | Where-Object { $_.TimeCreated -ge $os.LastBootUpTime })

$whea24Color = Get-LevelColor -Value $whea24.Count -Warn 6 -Bad 51
Add-Item 'За последние 24 часа' ($whea24.Count.ToString()) $whea24Color
Add-Item 'С момента загрузки' ($wheaBoot.Count.ToString()) $(if ($wheaBoot.Count -eq 0) { 'Green' } else { 'Yellow' })
Add-Item ('Всего за ' + $Days + ' дн.') ($whea.Count.ToString()) 'White'

if ($whea.Count -gt 0) {
    Add-Line ''
    Add-Line '  по дням:' 'DarkGray'
    $byDay = $whea | Group-Object { $_.TimeCreated.ToString('dd.MM') } | Sort-Object Name
    foreach ($g in $byDay) {
        $c = Get-LevelColor -Value $g.Count -Warn 6 -Bad 51
        Add-Line ('    ' + $g.Name + '  ' + $g.Count.ToString().PadLeft(5) + '  ' + (New-Bar -Count $g.Count)) $c
    }

    Add-Line ''
    Add-Line '  по устройствам:' 'DarkGray'
    $devs = @{}
    foreach ($e in $whea) {
        $pnp = ''
        if ($e.Properties.Count -gt 24) { $pnp = [string]$e.Properties[24].Value }
        if (-not $pnp) {
            $m = [regex]::Match([string]$e.Message, 'PCI\\VEN_[0-9A-Fa-f]{4}&DEV_[0-9A-Fa-f]{4}')
            if ($m.Success) { $pnp = $m.Value }
        }
        if (-not $pnp) { $pnp = 'неизвестно' }
        if (-not $devs.ContainsKey($pnp)) { $devs[$pnp] = 0 }
        $devs[$pnp] = $devs[$pnp] + 1
    }
    foreach ($k in ($devs.Keys | Sort-Object { -$devs[$_] })) {
        $hint = ''
        if ($k -match 'VEN_1022&DEV_14B8') { $hint = '  <- PCIe-мост видеокарты (RTX 4060)' }
        Add-Line ('    ' + $k + '  x' + $devs[$k] + $hint) 'Yellow'
    }

    $last = ($whea | Sort-Object TimeCreated -Descending | Select-Object -First 1)
    Add-Item 'Последняя ошибка' ($last.TimeCreated.ToString('dd.MM HH:mm:ss')) 'Yellow'
}

# ---------- питание ----------

Add-Head 'Питание и батарея'

$bat = Get-CimInstance Win32_Battery | Select-Object -First 1
$batWmi = Get-CimInstance -Namespace 'root\wmi' -ClassName BatteryStatus | Select-Object -First 1
if ($bat) {
    $acOnline = ($bat.BatteryStatus -eq 2)
    if ($batWmi) { $acOnline = [bool]$batWmi.PowerOnline }
    $acText = 'от батареи'
    if ($acOnline) { $acText = 'от сети' }
    Add-Item 'Сеть / батарея' ($acText + ', заряд ' + $bat.EstimatedChargeRemaining + ' %') $(if ($acOnline) { 'Green' } else { 'Yellow' })
}
$full = (Get-CimInstance -Namespace 'root\wmi' -ClassName BatteryFullChargedCapacity | Select-Object -First 1).FullChargedCapacity
$static = Get-CimInstance -Namespace 'root\wmi' -ClassName BatteryStaticData | Select-Object -First 1
if ($full -and $static -and $static.DesignedCapacity -gt 0) {
    $health = [math]::Round(100.0 * $full / $static.DesignedCapacity, 1)
    Add-Item 'Износ батареи' ([string]$health + ' % от заводской') (Get-LevelColor -Value (100 - $health) -Warn 25 -Bad 40)
}

# ---------- диски ----------

Add-Head 'Диски'

foreach ($v in (Get-Volume | Where-Object { $_.DriveLetter } | Sort-Object DriveLetter)) {
    $freePct = 0
    if ($v.Size -gt 0) { $freePct = [math]::Round(100.0 * $v.SizeRemaining / $v.Size, 1) }
    $col = Get-LevelColor -Value (100 - $freePct) -Warn 85 -Bad 92
    Add-Item ($v.DriveLetter + ':') ((Format-Gb $v.SizeRemaining) + ' свободно из ' + (Format-Gb $v.Size) + ' (' + $freePct + ' %)') $col
}

# ---------- сервисы ----------

Add-Head 'Сервисы стека'

$services = @(
    @{ Port = 11434; Name = 'Ollama';     Url = 'http://127.0.0.1:11434/api/version' },
    @{ Port = 8081;  Name = 'Open WebUI'; Url = 'http://127.0.0.1:8081/api/config' },
    @{ Port = 5001;  Name = 'KoboldCpp';  Url = 'http://127.0.0.1:5001/api/v1/model' },
    @{ Port = 8188;  Name = 'ComfyUI';    Url = 'http://127.0.0.1:8188/system_stats' }
)

foreach ($s in $services) {
    $conn = @(Get-NetTCPConnection -LocalPort $s.Port -State Listen -ErrorAction SilentlyContinue)
    if ($conn.Count -eq 0) {
        Add-Item $s.Name ('порт ' + $s.Port + ': не запущен') 'DarkGray'
        continue
    }
    $proc = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $conn[0].OwningProcess)
    $exe = [string]$proc.ExecutablePath
    $ours = $false
    if ($exe -and $Root -and ($exe.ToLower().StartsWith($Root.ToLower()))) { $ours = $true }
    $state = 'порт ' + $s.Port + ': слушает'
    if ($ours) { $state += ' (наш, из ' + $Root + ')' }
    Add-Line (('{0,-24}: {1}' -f $s.Name, $state)) 'Green'
}

# ---------- целостность баз ----------

$issues = New-Object 'System.Collections.Generic.List[string]'

if ($Deep) {
    Add-Head 'Целостность баз (SQLite)'
    $py = Join-Path $Root 'runtime\python\python.exe'
    if (-not (Test-Path $py)) {
        Add-Item 'Python' ('не найден: ' + $py) 'Yellow'
    } else {
        $dbFiles = @(
            @{ Name = 'kb.sqlite';      Path = (Join-Path $Root 'index\kb.sqlite') },
            @{ Name = 'webui.db';       Path = (Join-Path $Root 'index\webui\webui.db') },
            @{ Name = 'chroma.sqlite3'; Path = (Join-Path $Root 'index\webui\vector_db\chroma.sqlite3') }
        )
        foreach ($db in $dbFiles) {
            if (-not (Test-Path $db.Path)) {
                Add-Item $db.Name 'нет файла' 'DarkGray'
                continue
            }
            $code = 'import sqlite3,sys;con=sqlite3.connect(sys.argv[1],timeout=10);print(con.execute("PRAGMA quick_check").fetchone()[0]);con.close()'
            $res = (& $py -c $code $db.Path 2>&1 | Select-Object -Last 1)
            if ([string]$res -eq 'ok') {
                Add-Item $db.Name 'ok' 'Green'
            } else {
                Add-Item $db.Name ('ПРОБЛЕМА: ' + [string]$res) 'Red'
                [void]$issues.Add(('база ' + $db.Name + ' повреждена'))
            }
        }
    }
}

# ---------- итог ----------

if ($wheaBoot.Count -ge 51) {
    [void]$issues.Add('шторм ошибок PCIe продолжается: ' + $wheaBoot.Count + ' с момента загрузки (видеокарта / линия PCIe)')
} elseif ($whea24.Count -ge 51) {
    [void]$issues.Add('шторм ошибок PCIe был до последней загрузки: ' + $whea24.Count + ' за 24 ч, после загрузки ' + $wheaBoot.Count + ' - наблюдайте')
} elseif ($whea24.Count -ge 6) {
    [void]$issues.Add('повышенное число ошибок PCIe: ' + $whea24.Count + ' за сутки - наблюдайте')
}

if ($crashes.Count -ge 1) {
    [void]$issues.Add('аварийных выключений за ' + $Days + ' дн.: ' + $crashes.Count)
}

if ($gpuTemp -ge 87) {
    [void]$issues.Add('высокая температура GPU: ' + $gpuTemp.ToString('0') + ' C')
}

if ($drvAgeDays -ge 730) {
    [void]$issues.Add('драйвер NVIDIA старше 2 лет - обновите')
}

Add-Head 'ИТОГ'

if ($issues.Count -eq 0) {
    Add-Line '  [!] OK - проблем не найдено.' 'Green'
} else {
    foreach ($i in $issues) {
        Add-Line ('  [!] ' + $i) 'Yellow'
    }
    Add-Line ''
    Add-Line '  Если ошибки PCIe повторяются в простое - это железо (GPU/питание), нужен сервис.' 'DarkGray'
}

Add-Line ''
Add-Line ('  Отчет сохранен: ' + $LastFile) 'DarkGray'

# ---------- запись ----------

if (-not (Test-Path $IndexDir)) {
    New-Item -ItemType Directory -Path $IndexDir -Force | Out-Null
}

$report = ($script:Lines -join "`r`n")
[IO.File]::WriteAllText($LastFile, $report + "`r`n", (New-Object System.Text.UTF8Encoding($true)))

if (-not $NoLog) {
    $gpuTempText = 'n/a'
    if ($gpuTemp -ge 0) { $gpuTempText = $gpuTemp.ToString('0') }
    $summary = '{0} | uptime={1}min | drv={2} | whea24={3} | wheaBoot={4} | crashes{5}={6} | gpu={7}C {8}% | issues={9}' -f `
        $now.ToString('yyyy-MM-dd HH:mm:ss'), $uptimeMin, $drvVersion, $whea24.Count, $wheaBoot.Count, $Days, $crashes.Count, `
        $gpuTempText, $gpuUtil, $issues.Count
    Add-Content -Path $LogFile -Value $summary -Encoding UTF8
}

if ($issues.Count -gt 0) { exit 1 }
exit 0
