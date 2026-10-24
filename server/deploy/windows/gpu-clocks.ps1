# Holds the GPU's graphics clock at or above $MinMHz so that routine
# localization queries, which arrive about 1.5 s apart, do not wait for an
# idle GPU to clock up (E-10-05: about 35 to 40 ms per query). Registers the
# "BeliefNav GPU clocks" task, which applies the lock at every start of
# Windows (a lock does not survive a reboot or a driver reload), and applies
# it now. Run it in a PowerShell opened as administrator:
#
#   powershell -ExecutionPolicy Bypass -File gpu-clocks.ps1
#
# Undo: nvidia-smi -rgc, then Unregister-ScheduledTask -TaskName 'BeliefNav GPU clocks'

$ErrorActionPreference = 'Stop'
$name = 'BeliefNav GPU clocks'
$MinMHz = 1800   # well above the idle clock (217 MHz); raises idle power a little
$MaxMHz = 3090   # the card's maximum graphics clock (nvidia-smi -q -d CLOCK)
$smi = Join-Path $env:SystemRoot 'System32\nvidia-smi.exe'
if (-not (Test-Path $smi)) { $smi = 'nvidia-smi.exe' }

& $smi -lgc "$MinMHz,$MaxMHz"
if ($LASTEXITCODE -ne 0) { throw "nvidia-smi -lgc failed ($LASTEXITCODE): run as administrator" }

$action = New-ScheduledTaskAction -Execute $smi -Argument "-lgc $MinMHz,$MaxMHz"
$boot = New-ScheduledTaskTrigger -AtStartup
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
Register-ScheduledTask -TaskName $name -Action $action -Trigger $boot -Settings $settings `
    -Principal $principal -Force `
    -Description "Locks the GPU graphics clock to $MinMHz to $MaxMHz MHz for BeliefNav localization (E-10-05)" | Out-Null

"Task:   $((Get-ScheduledTask -TaskName $name).State)"
& $smi --query-gpu=clocks.gr,clocks.max.gr,power.draw --format=csv
