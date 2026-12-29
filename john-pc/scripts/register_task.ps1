# Registers the weekly silent JohnAutoUpdater task in Windows Task Scheduler.
# Runs Sunday at 3:00 AM via pythonw.exe (no console window popup).

$ErrorActionPreference = "Stop"

$TaskName = "JohnAutoUpdater"
$ProjectDir = Split-Path -Parent $PSScriptRoot
$PythonW = Join-Path $ProjectDir ".venv\Scripts\pythonw.exe"
$ScriptPath = Join-Path $ProjectDir "auto_updater.py"

if (-not (Test-Path $PythonW)) {
    throw "pythonw.exe not found at $PythonW. Create .venv and install requirements.txt first."
}
if (-not (Test-Path $ScriptPath)) {
    throw "auto_updater.py not found at $ScriptPath."
}

$Action = New-ScheduledTaskAction `
    -Execute $PythonW `
    -Argument "`"$ScriptPath`"" `
    -WorkingDirectory $ProjectDir

$Trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At 3:00AM

$Settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "JOHN Hybrid PC Assistant weekly Ollama model update & web_learner RAG sync." `
    -Force

Write-Host "Registered scheduled task '$TaskName' for $ProjectDir"
Write-Host ""
Write-Host "Useful commands:"
Write-Host "  Get-ScheduledTask -TaskName $TaskName | Format-List TaskName,State,Actions,Triggers"
Write-Host "  Start-ScheduledTask -TaskName $TaskName"
Write-Host "  Unregister-ScheduledTask -TaskName $TaskName -Confirm:`$false"
