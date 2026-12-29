# Installation Guide — john Desktop AI

## 1. Prerequisites
- Windows 10 22H2+ or Windows 11
- Python 3.12+
- Node.js 20 LTS + npm
- Ollama for Windows (for live local `gemma3:4b` and `qwen3:4b` inference)

## 2. Backend Setup
```powershell
cd john-desktop-ai
Copy-Item .env.example .env
python -m pip install -r requirements.txt
```

Optional packages for live screen capture, OCR, automation, and local voice:
```powershell
python -m pip install mss pillow pytesseract pyautogui faster-whisper
```

## 3. Local Models (Ollama)
```powershell
.\scripts\install_models.ps1
```

## 4. Start Services
```powershell
# Backend
.\scripts\start.ps1

# Frontend (new terminal)
cd frontend
npm install
npm run dev
```

## 5. Run Tests
```powershell
.\scripts\test.ps1
```
