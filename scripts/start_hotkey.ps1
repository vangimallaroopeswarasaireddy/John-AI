param(
    [int]$Device = 1,
    [string]$Language = "auto",
    [switch]$VerifySpeaker,
    [switch]$SpeakReplies
)

$Root = Split-Path -Parent $PSScriptRoot
$JohnPc = Join-Path $Root "john-pc"
$Python = Join-Path $JohnPc ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    Write-Error "john-pc virtual environment not found at $Python"
    exit 1
}

$ArgsList = @("voice_io.py", "--hotkey", "--device", "$Device", "--language", $Language)
if ($VerifySpeaker) {
    $ArgsList += "--verify-speaker"
}
if ($SpeakReplies) {
    $ArgsList += "--tts"
}

Write-Host "Starting JOHN AI Global Hotkey Daemon (Ctrl + Shift + Space | Silent Fast Mode | Telugu+English)..." -ForegroundColor Cyan
Set-Location $JohnPc
& $Python @ArgsList
