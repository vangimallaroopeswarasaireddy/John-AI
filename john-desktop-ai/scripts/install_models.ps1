# Install recommended local Ollama models for 16 GB RAM / 6 GB VRAM
Write-Host "Checking Ollama installation..."
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Error "Ollama is not installed. Download it from https://ollama.com/download/windows"
    exit 1
}

Write-Host "Pulling Vision Model (gemma3:4b)..."
ollama pull gemma3:4b

Write-Host "Pulling Reasoning Model (qwen3:4b)..."
ollama pull qwen3:4b

Write-Host "Installed models:"
ollama list
