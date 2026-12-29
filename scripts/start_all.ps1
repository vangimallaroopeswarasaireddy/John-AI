# Unified Launcher for JOHN AI (Windows PowerShell 5.1)
# Starts the unified two-in-one stack:
#   - Ollama local LLM server (127.0.0.1:11434) with RTX 3050 6GB tuning
#   - JOHN PC Agent Bridge (127.0.0.1:8787)
#   - JOHN AI Unified Backend (127.0.0.1:8000)
#   - JOHN AI Desktop HUD (http://localhost:5173)
#
# Optional switches:
#   -IncludeWindowsAgent   Also start windows-agent/agent.py on 127.0.0.1:8765
#   -IncludeLegacyBrain    Also start legacy john-ai-brain (:8200 + :5175)
#   -SkipOllama            Do not auto-start Ollama
#   -OpenBrowser           Open http://localhost:5173/ once ready

param(
    [switch]$IncludeWindowsAgent,
    [switch]$IncludeLegacyBrain,
    [switch]$SkipOllama,
    [switch]$OpenBrowser
)

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot

function Test-PortOpen {
    param([int]$Port)
    $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if ($conn) { return $true }
    foreach ($hostAddr in @("127.0.0.1", "::1")) {
        $client = $null
        try {
            $family = if ($hostAddr -eq "::1") { [System.Net.Sockets.AddressFamily]::InterNetworkV6 } else { [System.Net.Sockets.AddressFamily]::InterNetwork }
            $client = New-Object System.Net.Sockets.TcpClient($family)
            $iar = $client.BeginConnect($hostAddr, $Port, $null, $null)
            $connected = $iar.AsyncWaitHandle.WaitOne(350, $false)
            if ($connected -and $client.Connected) {
                $client.EndConnect($iar)
                return $true
            }
        } catch {
        } finally {
            if ($null -ne $client) { $client.Close() }
        }
    }
    return $false
}

function Wait-HttpOk {
    param(
        [string]$Name,
        [string]$Url,
        [int]$TimeoutSeconds = 20
    )
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
            if ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 400) {
                Write-Host "  [READY] $Name ($Url)" -ForegroundColor Green
                return $true
            }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    Write-Host "  [WAIT]  $Name did not respond within ${TimeoutSeconds}s ($Url)" -ForegroundColor Yellow
    return $false
}

Write-Host "=== JOHN AI Unified Launcher ===" -ForegroundColor Cyan

# 1. Ollama local runtime (11434)
if (-not $SkipOllama) {
    if (Test-PortOpen -Port 11434) {
        Write-Host "[SKIP] Ollama already listening on 127.0.0.1:11434" -ForegroundColor DarkGray
    } else {
        $OllamaExe = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
        if (Test-Path $OllamaExe) {
            Write-Host "[START] Ollama (127.0.0.1:11434, 16K ctx, q8_0 KV)..." -ForegroundColor Cyan
            $ollamaCmd = '$env:OLLAMA_FLASH_ATTENTION=''1''; $env:OLLAMA_KV_CACHE_TYPE=''q8_0''; $env:OLLAMA_CONTEXT_LENGTH=''16384''; $env:OLLAMA_NUM_PARALLEL=''1''; $env:OLLAMA_MAX_LOADED_MODELS=''1''; & ''' + $OllamaExe + ''' serve'
            Start-Process powershell -ArgumentList "-NoExit", "-Command", $ollamaCmd
        } else {
            Write-Host "[WARN] Ollama not found at $OllamaExe (skipping)." -ForegroundColor Yellow
        }
    }
}

# 2. Local JOHN PC Agent Bridge (8787)
if (Test-PortOpen -Port 8787) {
    Write-Host "[SKIP] JOHN PC Bridge already listening on 127.0.0.1:8787" -ForegroundColor DarkGray
} else {
    $PcPython = Join-Path $Root "john-pc\.venv\Scripts\python.exe"
    if (Test-Path $PcPython) {
        Write-Host "[START] JOHN PC Agent Bridge (127.0.0.1:8787)..." -ForegroundColor Cyan
        $pcCmd = "Set-Location '$Root\john-pc'; & '$PcPython' -m uvicorn api_server:app --host 127.0.0.1 --port 8787"
        Start-Process powershell -ArgumentList "-NoExit", "-Command", $pcCmd
    } else {
        Write-Host "[WARN] john-pc .venv not found at $PcPython (skipping)." -ForegroundColor Yellow
    }
}

# 3. Main Unified FastAPI Backend (8000)
if (Test-PortOpen -Port 8000) {
    Write-Host "[SKIP] JOHN AI Backend already listening on 127.0.0.1:8000" -ForegroundColor DarkGray
} else {
    Write-Host "[START] JOHN AI Unified Backend (127.0.0.1:8000)..." -ForegroundColor Cyan
    $backendCmd = "Set-Location '$Root\backend'; python -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
    Start-Process powershell -ArgumentList "-NoExit", "-Command", $backendCmd
}

# 4. Unified Desktop HUD (5173)
if (Test-PortOpen -Port 5173) {
    Write-Host "[SKIP] Desktop HUD already listening on http://localhost:5173" -ForegroundColor DarkGray
} else {
    Write-Host "[START] JOHN AI Desktop HUD (http://localhost:5173)..." -ForegroundColor Cyan
    $hudCmd = "Set-Location '$Root\apps\desktop'; npm run dev"
    Start-Process powershell -ArgumentList "-NoExit", "-Command", $hudCmd
}

# Optional: Windows Automation Agent (8765)
if ($IncludeWindowsAgent) {
    if (Test-PortOpen -Port 8765) {
        Write-Host "[SKIP] Windows Agent already listening on 127.0.0.1:8765" -ForegroundColor DarkGray
    } else {
        Write-Host "[START] Windows Automation Agent (127.0.0.1:8765)..." -ForegroundColor Yellow
        $winCmd = "Set-Location '$Root\windows-agent'; python agent.py"
        Start-Process powershell -ArgumentList "-NoExit", "-Command", $winCmd
    }
}

# Optional: Legacy Brain 2.0 (8200 + 5175)
if ($IncludeLegacyBrain) {
    if (-not (Test-PortOpen -Port 8200)) {
        Write-Host "[START] Legacy Brain 2.0 Backend (127.0.0.1:8200)..." -ForegroundColor Yellow
        Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root\john-ai-brain\backend'; python -m uvicorn app.main:app --host 127.0.0.1 --port 8200"
    }
    if (-not (Test-PortOpen -Port 5175)) {
        Write-Host "[START] Legacy Brain 2.0 UI (http://localhost:5175)..." -ForegroundColor Yellow
        Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root\john-ai-brain\frontend'; npm run dev"
    }
}

Write-Host "`nWaiting for core services..." -ForegroundColor Cyan
if (-not $SkipOllama) { Wait-HttpOk -Name "Ollama" -Url "http://127.0.0.1:11434/api/tags" -TimeoutSeconds 15 | Out-Null }
Wait-HttpOk -Name "JOHN PC Bridge" -Url "http://127.0.0.1:8787/api/update-status" -TimeoutSeconds 20 | Out-Null
Wait-HttpOk -Name "JOHN AI Backend" -Url "http://127.0.0.1:8000/api/v1/health" -TimeoutSeconds 20 | Out-Null
Wait-HttpOk -Name "Desktop HUD" -Url "http://localhost:5173/" -TimeoutSeconds 20 | Out-Null

Write-Host "`nOpen JOHN AI at: http://localhost:5173/" -ForegroundColor Green
if ($OpenBrowser) {
    Start-Process "http://localhost:5173/"
}
