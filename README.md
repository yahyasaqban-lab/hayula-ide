# hayula-ide

Hayula AI IDE — Custom AI Coding IDE powered by local models.

## Structure

```
hayula-ide/
├── branding/           # VS Code fork branding (product.patch, theme, settings)
├── resources/
│   ├── extensions/     # Bundled VSIX extensions (Continue.dev v2.1.0)
│   └── continue-config/ # Pre-configured Continue.dev model config
├── scripts/
│   └── post-install.sh # Auto-installer for bundled extensions
├── gateway/            # Hayula AI Gateway (FastAPI router)
├── config.yaml         # Continue.dev config template (all Hayula models)
├── ARCHITECTURE.md     # Full architecture + implementation plan
└── README.md
```

## Quick Start

```bash
# 1. Clone VS Code + apply Hayula branding
./branding/setup.sh

# 2. Install bundled extension (Continue.dev)
./scripts/post-install.sh

# 3. Build
./branding/setup.sh --build
```

## Bundled Extensions

| Extension | Version | Role |
|-----------|---------|------|
| Continue.dev | 2.1.0 | AI Chat, Edit, Inline Code, Custom Models |
| Hayula Skills | 1.0.0 | Security Audit, Exploit PoC, Code Review, Arabic Assistant |
| Twinny | (planned) | FIM Code Completion |

## Hayula Skills Commands

| Command | Keybind | Description | Model |
|---------|---------|-------------|-------|
| 🔐 Security Audit | `Ctrl+Shift+A` | Find vulnerabilities | SAIF bugbounty |
| 💥 Exploit PoC | — | Generate exploit code | SAIF exploit |
| 👁️ Code Review | `Ctrl+Shift+R` | Review code quality + security | SAIF webapp |
| 🅰️ Arabic Assistant | — | Ask in Arabic | Averroes-Q-Instruct |

Right-click any selected code → **Hayula** menu for quick access.

## Models

All Hayula models pre-configured: SAIF (10 specialists), Averroes-Q, Ollama (Qwen3, DeepSeek, Llama).
See `resources/continue-config/config.json` or `config.yaml` for full list.
