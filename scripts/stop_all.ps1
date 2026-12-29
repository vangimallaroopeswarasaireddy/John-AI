# Stops local JOHN AI services listening on their standard localhost ports.
# Does not delete databases, logs, or user files.
param(
    [switch]$IncludeOllama,
    [switch]$IncludeLegacyBrain
)

$Ports = @(5173, 8000, 8787, 8765)
if ($IncludeLegacyBrain) { $Ports += @(5175, 8200) }
if ($IncludeOllama) { $Ports += @(11434) }

Write-Host "=== JOHN AI Service Stopper ===" -ForegroundColor Cyan

foreach ($port in $Ports) {
    $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if (-not $conns) {
        Write-Host "  [IDLE] Port $port not listening." -ForegroundColor DarkGray
        continue
    }
    $pids = $conns | Select-Object -ExpandProperty OwningProcess -Unique
    foreach ($procId in $pids) {
        try {
            $proc = Get-Process -Id $procId -ErrorAction Stop
            Stop-Process -Id $procId -Force -ErrorAction Stop
            Write-Host "  [STOP] Port $port (PID $procId, $($proc.ProcessName))" -ForegroundColor Green
        } catch {
            Write-Host "  [WARN] Could not stop PID $procId on port ${port}: $_" -ForegroundColor Yellow
        }
    }
}
