# Registers a scheduled task that starts the calling supervisor (kavach-calling.ps1) at logon, hidden,
# and restarts it if it ever exits. Run once:  pwsh -File calling\install-autostart.ps1
# Remove:  Unregister-ScheduledTask -TaskName "Dukaan Kavach calling" -Confirm:$false

$script = Join-Path $PSScriptRoot "kavach-calling.ps1"
$pwsh = (Get-Command pwsh).Source

$action = New-ScheduledTaskAction -Execute $pwsh `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`""
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName "Dukaan Kavach calling" -Action $action -Trigger $trigger `
    -Settings $settings -Principal $principal -Force | Out-Null
Write-Host "Registered 'Dukaan Kavach calling' (runs at logon)."
