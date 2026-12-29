# JOHN AI — Android Companion App

React Native + Expo (SDK 52) TypeScript client connected to the **unified `john-ai` backend (`:8000`)**.

## Features
- **Google Sign-In** via `expo-auth-session` → `POST /api/v1/auth/google` (tokens stored in `expo-secure-store` with rotating refresh tokens)
- **Chat** with all **10 AI Modes**, **Telugu / English / code-mixed / Roman Telugu** switching, explicit **Image Picker**, and **TTS speech playback** (`expo-speech`)
- **Synced Tasks & Notes**
- **User-Approved Memory** (list, create, delete)
- **12-Agent Coordinator** (browse & run all 12 agents)
- **Device Registration** (`POST /api/v1/devices/register`)

## Run

```powershell
cd apps/android
npm install
npm run typecheck
npx expo start
```

- **Android Emulator:** default URL `http://10.0.2.2:8000` reaches your Windows PC backend.
- **Physical Android Phone:** enter your Windows PC LAN IP in Settings (same trusted Wi-Fi) and configure an Android OAuth 2.0 Client ID in Google Cloud Console if required.
- Respects Android foreground/microphone restrictions — push-to-talk only, no hidden background listening.
