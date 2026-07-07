#!/bin/bash
"""
Hayula IDE — VS Code Fork Builder + Extension Bundler
Usage: ./setup.sh [--build] [--install]

Bundles Continue.dev + Hayula Skills as pre-installed extensions.
"""
set -e

REPO_DIR="${REPO_DIR:-$HOME/projects/hayula-ide-source}"
# To use external drive:
#   REPO_DIR="/run/media/y7/SSD/hayula-ide-build" ./setup.sh [--build]
# Or on macOS:
#   REPO_DIR="/Volumes/KINGSTON/projects/hayula-ide-source" ./setup.sh [--build]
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
python3 "$BRANDING_DIR/apply-branding.py" "$REPO_DIR"

# Copy theme
mkdir -p src/vs/workbench/themes
cp "$BRANDING_DIR/hayula-midnight.json" src/vs/workbench/themes/hayula-midnight.json 2>/dev/null
echo "   ✅ Hayula Midnight theme copied"

# Copy default settings
mkdir -p resources/hayula
cp "$BRANDING_DIR/default-settings.json" resources/hayula/default-settings.json 2>/dev/null
echo "   ✅ Default settings copied"

# ─── 3. Bundle extensions ───────────────────────────────────
echo "3. Bundling extensions..."
mkdir -p .build/extensions

# Continue.dev — download if needed
CONTINUE_VSIX="$HAYULA_DIR/resources/extensions/continue.vsix"
if [ ! -f "$CONTINUE_VSIX" ]; then
    echo "   Downloading Continue.dev v2.1.0 VSIX..."
    mkdir -p "$(dirname "$CONTINUE_VSIX")"
    # Detect platform
    case "$(uname -s)" in
        Darwin) PLATFORM="darwin-arm64" ;;
        Linux)  PLATFORM="linux-x64" ;;
        *)      PLATFORM="linux-x64" ;;
    esac
    curl -sL -o "$CONTINUE_VSIX" \
        "https://open-vsx.org/api/Continue/continue/${PLATFORM}/2.1.0/file/Continue.continue-2.1.0@${PLATFORM}.vsix"
fi
cp "$CONTINUE_VSIX" .build/extensions/continue.vsix
echo "   ✅ Continue.dev VSIX bundled (v2.1.0)"

# Hayula Skills
SKILLS_VSIX="$HAYULA_DIR/resources/extensions/hayula-skills.vsix"
if [ -f "$SKILLS_VSIX" ]; then
    cp "$SKILLS_VSIX" .build/extensions/hayula-skills.vsix
    echo "   ✅ Hayula Skills VSIX bundled (v1.0.0)"
else
    echo "   ⚠️  hayula-skills.vsix not found — run: cd extensions/hayula-skills && npx @vscode/vsce package"
fi

# Skip if already bundled (Twinny)
TWINNY_VSIX="$HAYULA_DIR/resources/extensions/twinny.vsix"
if [ -f "$TWINNY_VSIX" ]; then
    mkdir -p .build/extensions
    cp "$TWINNY_VSIX" .build/extensions/twinny.vsix
    echo "   ✅ Twinny VSIX bundled (v3.23.31)"
fi

# ─── 4. Install & Build ─────────────────────────────────────
if [ "$1" = "--build" ]; then
    echo "4. Installing dependencies (npm install)..."
    npm install 2>&1 | tail -5

    echo "5. Building Hayula IDE (npm run compile)..."
    npm run compile 2>&1 | tail -10

    echo ""
    echo "✅ Build complete!"
    echo "   Run: npm run watch (for development)"
    echo "   Run: npm run package (for production)"
fi

# ─── 5. Post-install info ───────────────────────────────────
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
echo "✅ Hayula IDE setup complete!"
echo "   Location: $REPO_DIR"
