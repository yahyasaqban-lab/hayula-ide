#!/bin/bash
# 🚀 Hayula IDE — Post-Install Script
# Auto-installs Continue.dev + pre-configures Hayula models
set -e

HAYULA_DIR="$(cd "$(dirname "$0")/.." && pwd)"
EXTENSIONS_DIR="$HAYULA_DIR/resources/extensions"
CONFIG_SRC="$HAYULA_DIR/resources/continue-config"
CONTINUE_CONFIG_DIR="$HOME/.continue"

echo "🔧 Hayula IDE — Post-Install Setup"
echo "================================"

# Step 1: Install Continue.dev extension
echo ""
echo "1. Installing Continue.dev..."
VSIX="$EXTENSIONS_DIR/continue.vsix"

# Auto-download if missing
if [ ! -f "$VSIX" ]; then
    echo "   Downloading Continue.dev v2.1.0..."
    curl -sL -o "$VSIX" "https://open-vsx.org/api/Continue/continue/linux-x64/2.1.0/file/Continue.continue-2.1.0@linux-x64.vsix"
fi
if [ -f "$VSIX" ]; then
    # Check if hayula-ide binary exists
    if command -v hayula-ide &> /dev/null; then
        hayula-ide --install-extension "$VSIX" --force
        echo "   ✅ Continue.dev installed!"
    else
        echo "   ⚠️  hayula-ide not found. Install VSIX manually:"
        echo "      hayula-ide --install-extension $VSIX"
    fi
else
    echo "   ⚠️  Continue.vsix not found at $VSIX"
fi

# Step 2: Pre-configure Continue.dev with Hayula models
echo ""
echo "2. Configuring Hayula models..."
mkdir -p "$CONTINUE_CONFIG_DIR"
cp "$CONFIG_SRC/config.json" "$CONTINUE_CONFIG_DIR/config.json"
echo "   ✅ Hayula model config saved to $CONTINUE_CONFIG_DIR/config.json"

# Step 3: Apply Hayula default VS Code settings
echo ""
echo "3. Applying Hayula IDE defaults..."
HAYULA_SETTINGS="$HAYULA_DIR/branding/default-settings.json"
VSCODE_USER_DIR="$HOME/.config/Code - OSS/User"
mkdir -p "$VSCODE_USER_DIR"
if [ -f "$HAYULA_SETTINGS" ] && [ ! -f "$VSCODE_USER_DIR/settings.json" ]; then
    cp "$HAYULA_SETTINGS" "$VSCODE_USER_DIR/settings.json"
    echo "   ✅ Default settings applied!"
elif [ -f "$HAYULA_SETTINGS" ]; then
    echo "   ⚠️  settings.json exists — not overwriting"
fi

echo ""
echo "✅ Hayula IDE is ready!"
echo "Open Hayula IDE and press Ctrl+Shift+P → 'Continue: Open Chat'"
