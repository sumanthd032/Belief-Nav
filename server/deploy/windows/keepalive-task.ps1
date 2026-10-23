# Registers the "BeliefNav WSL keep-alive" task so that exactly one hidden
# loop holds Ubuntu-24.04 running at all times (docs/11 section 2.4, setup
# skill F4). Run it in a PowerShell opened as administrator; it replaces the
# task if it exists, stops every running copy and starts one.
#
#   powershell -ExecutionPolicy Bypass -File keepalive-task.ps1

$ErrorActionPreference = 'Stop'
$name = 'BeliefNav WSL keep-alive'
$distro = 'Ubuntu-24.04'

$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument (
    "-NoProfile -WindowStyle Hidden -Command while (`$true) " +
    "{ wsl.exe -d $distro --exec sleep infinity; Start-Sleep 10 }")

# At sign-in, and a check every 5 minutes for ever: with IgnoreNew a running
# loop is left alone and a killed one comes back within 5 minutes.
$logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$every = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes 5)
$every.Repetition.Duration = ''  # empty means indefinitely

$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -MultipleInstances IgnoreNew -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -DontStopOnIdleEnd -StartWhenAvailable

$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive -RunLevel Limited

if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $name
}
# Copies started by hand outside the task.
Get-CimInstance Win32_Process |
    Where-Object { $_.Name -eq 'powershell.exe' -and $_.CommandLine -like '*--exec sleep infinity; Start-Sleep*' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

Register-ScheduledTask -TaskName $name -Action $action -Trigger @($logon, $every) `
    -Settings $settings -Principal $principal -Force `
    -Description "Keeps $distro running for the BeliefNav services (docs/11 section 2.4)" | Out-Null
Start-ScheduledTask -TaskName $name
Start-Sleep 5

$t = Get-ScheduledTask -TaskName $name
$loops = @(Get-CimInstance Win32_Process |
    Where-Object { $_.Name -eq 'powershell.exe' -and $_.CommandLine -like '*--exec sleep infinity; Start-Sleep*' }).Count
"State:     $($t.State)"
"Triggers:  " + (($t.Triggers | ForEach-Object {
    $_.CimClass.CimClassName.Replace('MSFT_Task', '') + ' every ' + $_.Repetition.Interval + ' for ' + $_.Repetition.Duration }) -join '; ')
"Instances: $($t.Settings.MultipleInstances), time limit $($t.Settings.ExecutionTimeLimit), restarts $($t.Settings.RestartCount)"
"Loops:     $loops (must be 1)"
