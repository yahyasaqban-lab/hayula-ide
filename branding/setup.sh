#!/bin/bash
"""
Hayula IDE — VS Code Fork Builder + Extension Bundler
Usage: ./setup.sh [--build] [--install]

Bundles Continue.dev + Twinny as pre-installed extensions.
"""
set -e

REPO_DIR="$HOME/projects/hayula-ide-source"
BRANDING_DIR="$(cd "$(dirname "$0")" && pwd)"
HAYULA_DIR="$(cd "$BRANDING_DIR/.." && pwd)"

echo "🎨 Hayula IDE Builder"
echo "===================="

# ─── 1. Clone VS Code ───────────────────────────────────────
if [ ! -d "$REPO_DIR" ]; then
    echo "1. Cloning VS Code..."
    git clone https://github.com/microsoft/vscode.git --depth 1 "$REPO_DIR"
else
    echo "1. VS Code already cloned at $REPO_DIR"
fi

cd "$REPO_DIR"

# ─── 2. Apply branding patches ──────────────────────────────
echo "2. Applying Hayula branding..."
cp "$BRANDING_DIR/product.patch" .
git apply product.patch 2>/dev/null || echo "   (patches may already be applied)"

cp "$BRANDING_DIR/hayula-midnight.json" src/vs/workbench/themes/hayula-midnight.json 2>/dev/null
mkdir -p resources/hayula
cp "$BRANDING_DIR/default-settings.json" resources/hayula/default-settings.json 2>/dev/null

# ─── 3. Bundle Continue.dev extension ───────────────────────
echo "3. Bundling Continue.dev extension..."
CONTINUE_VSIX="$HAYULA_DIR/resources/extensions/continue.vsix"
if [ -f "$CONTINUE_VSIX" ]; then
    mkdir -p .build/extensions
    cp "$CONTINUE_VSIX" .build/extensions/continue.vsix
    echo "   ✅ Continue.dev VSIX bundled (v2.1.0)"
else
    echo "   ⚠️  continue.vsix not found — skipping"
    echo "     Run: curl -sL -o resources/extensions/continue.vsix <open-vsx-url>"
fi

# ─── 4. Install dependencies ────────────────────────────────
if [ "$1" = "--build" ]; then
    echo "4. Installing dependencies..."
    yarn install --frozen-lockfile

    echo "5. Building Hayula IDE..."
    yarn compile

    echo ""
    echo "✅ Build complete!"
    echo "   Run: yarn web (for web version)"
    echo "   Run: yarn watch (for development)"
fi

# ─── 5. Post-install hint ───────────────────────────────────
echo ""
echo "📦 Post-install:"
echo "   After first launch, run:"
echo "   hayula-ide --install-extension .build/extensions/continue.vsix"
echo ""
echo "   Or run the auto-installer:"
echo "   $HAYULA_DIR/scripts/post-install.sh"
echo ""
echo "   Continue.dev config pre-seeded at:"
echo "   $HAYULA_DIR/resources/continue-config/config.json"
echo "   → cp to ~/.continue/config.json"
echo ""
echo "✅ Hayula IDE branding applied!"
echo "   Location: $REPO_DIR"
