#!/usr/bin/env bash
# Hayula IDE One-Command Installer (macOS / Linux)
# Installs VSCodium (if missing), installs hayula-skills.vsix, and configures Continue.dev
# to use Uta (:8765/v1), Local AI Studio (:8080/v1), and Ollama (:11434).
#
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/yahyasaqban-lab/hayula-ide/main/install.sh | bash

set -euo pipefail

REPO_URL="${HAYULA_IDE_REPO:-https://github.com/yahyasaqban-lab/hayula-ide.git}"
IDE_HOME="${HAYULA_IDE_HOME:-$HOME/.hayula-ide}"
CONTINUE_DIR="$HOME/.continue"

echo "🐉 Installing Hayula IDE..."

# 1. Ensure VSCodium or VS Code CLI is available
CODE_BIN=""
if command -v codium >/dev/null 2>&1; then
  CODE_BIN="codium"
elif command -v code >/dev/null 2>&1; then
  CODE_BIN="code"
elif [[ "$(uname -s)" == "Darwin" ]] && command -v brew >/dev/null 2>&1; then
  echo "📦 Installing VSCodium via Homebrew..."
  brew install --cask vscodium
  CODE_BIN="codium"
else
  echo "⚠️  Neither 'codium' nor 'code' found on PATH."
  echo "   Install VSCodium from https://vscodium.com and re-run this script."
fi

# 2. Fetch or update hayula-ide config & extensions
SCRIPT_DIR=""
if [[ -n "${BASH_SOURCE[0]:-}" && -f "${BASH_SOURCE[0]}" ]]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

if [[ -n "$SCRIPT_DIR" && -f "$SCRIPT_DIR/config.yaml" ]]; then
  SRC="$SCRIPT_DIR"
else
  if [[ -d "$IDE_HOME/.git" ]]; then
    git -C "$IDE_HOME" pull --ff-only
  else
    git clone --depth 1 "$REPO_URL" "$IDE_HOME"
  fi
  SRC="$IDE_HOME"
fi

# 3. Install Hayula Skills VSIX extension
if [[ -n "$CODE_BIN" && -f "$SRC/resources/extensions/hayula-skills.vsix" ]]; then
  echo "🧩 Installing hayula-skills.vsix into $CODE_BIN..."
  "$CODE_BIN" --install-extension "$SRC/resources/extensions/hayula-skills.vsix" --force || true
fi

# 4. Drop pre-wired config.yaml for Continue.dev
mkdir -p "$CONTINUE_DIR"
cp "$SRC/config.yaml" "$CONTINUE_DIR/config.yaml"
echo "⚙️  Installed Continue config → $CONTINUE_DIR/config.yaml"

echo ""
echo "✅ Hayula IDE setup complete!"
echo "   Open VSCodium/VS Code and pick 'Uta Agent (:8765)', 'Local AI Studio (:8080)', or Ollama."
