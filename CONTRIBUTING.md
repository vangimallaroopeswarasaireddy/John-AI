# Contributing to JOHN AI

Thank you for contributing to **JOHN AI**. All contributions must uphold the security, architecture, and evidence rules defined in [AI.md](AI.md).

## Workflow

1. Inspect relevant existing modules before editing — preserve working features and backward compatibility.
2. Follow clean modular boundaries (`backend/app/`, `apps/desktop/`, `apps/android/`, `windows-agent/`, `shared/`).
3. Use strict Python type annotations + Pydantic schemas on backend routes and strict TypeScript on clients.
4. Write unit/integration tests for every new route, tool, agent, or security boundary.
5. Update documentation (`README.md`, `CHANGELOG.md`, `docs/ROADMAP.md`, `AI.md`) whenever behavior or APIs change.

## Security Rules (Non-Negotiable)

- Never commit `.env`, API keys, tokens, credentials, or private user data.
- Never add unrestricted shell execution (`shell=True` with LLM-supplied commands) or `eval()`/`exec()`.
- Treat all web pages, uploaded images/documents, and dataset content as untrusted data.
- Keep all tool actions inside `backend/app/tools/registry.py` with explicit risk levels and Emergency Stop checks.

## Verification Commands

```powershell
# Main backend
python -m pytest c:\VRSR\john-ai\backend\tests -v

# Desktop HUD
Set-Location c:\VRSR\john-ai\apps\desktop
npm run build

# Android companion
Set-Location c:\VRSR\john-ai\apps\android
npm run typecheck

# Legacy / companion suites (if touched)
python -m pytest c:\VRSR\john-ai\john-desktop-ai\tests -q
python -m pytest c:\VRSR\john-ai\john-ai-brain\backend\tests -q
```

## License

Contributions are licensed under the **Apache License 2.0** (see [LICENSE](LICENSE)).
