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
OPENVSX_URL="https://open-vsx.org/api/Continue/continue/linux-x64/2.1.0/file/Continue.continue-2.1.0@linux-x64.vsix"
CONTINUE_VSIX="$HAYULA_DIR/resources/extensions/continue.vsix"

if [ ! -f "$CONTINUE_VSIX" ]; then
    echo "   Downloading Continue.dev v2.1.0 VSIX..."
    mkdir -p "$(dirname "$CONTINUE_VSIX")"
    curl -sL -o "$CONTINUE_VSIX" "$OPENVSX_URL"
    echo "   ✅ Downloaded Continue.dev VSIX"
elif [ -f "$CONTINUE_VSIX" ]; then
    echo "   ✅ Continue.dev VSIX already present"
fi

mkdir -p .build/extensions
cp "$CONTINUE_VSIX" .build/extensions/continue.vsix
echo "   ✅ Continue.dev VSIX bundled (v2.1.0)"

# ─── 3b. Bundle Hayula Skills extension ─────────────────────
SKILLS_VSIX="$HAYULA_DIR/resources/extensions/hayula-skills.vsix"
if [ -f "$SKILLS_VSIX" ]; then
    cp "$SKILLS_VSIX" .build/extensions/hayula-skills.vsix
    echo "   ✅ Hayula Skills VSIX bundled (v1.0.0)"
else
    echo "   ⚠️  hayula-skills.vsix not found — run 'cd extensions/hayula-skills && npx @vscode/vsce package'"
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
echo "📦 Bundled Extensions:"
echo "   - Continue.dev v2.1.0 (.build/extensions/continue.vsix)"
echo "   - Hayula Skills v1.0.0 (.build/extensions/hayula-skills.vsix)"
echo ""
echo "   Install with:"
echo "   hayula-ide --install-extension .build/extensions/continue.vsix"
echo "   hayula-ide --install-extension .build/extensions/hayula-skills.vsix"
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
