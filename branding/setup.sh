#!/bin/bash
"""
Hayula IDE — VS Code Fork Builder
Usage: ./setup.sh [--build] [--install]
"""
set -e

REPO_DIR="$HOME/projects/hayula-ide-source"
BRANDING_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "🎨 Hayula IDE Builder"
echo "===================="

# 1. Clone VS Code if not exists
if [ ! -d "$REPO_DIR" ]; then
    echo "1. Cloning VS Code..."
    git clone https://github.com/microsoft/vscode.git --depth 1 "$REPO_DIR"
else
    echo "1. VS Code already cloned at $REPO_DIR"
fi

cd "$REPO_DIR"

# 2. Apply branding patches
echo "2. Applying Hayula branding..."
cp "$BRANDING_DIR/product.patch" .
git apply product.patch 2>/dev/null || echo "   (patches may already be applied)"

cp "$BRANDING_DIR/hayula-midnight.json" src/vs/workbench/themes/hayula-midnight.json 2>/dev/null
mkdir -p resources/hayula
cp "$BRANDING_DIR/default-settings.json" resources/hayula/ 2>/dev/null

# 3. Install dependencies if needed
if [ "$1" = "--build" ]; then
    echo "3. Installing dependencies..."
    yarn install --frozen-lockfile
    
    echo "4. Building Hayula IDE..."
    yarn compile
    
    echo "✅ Build complete!"
    echo "Run: yarn web (for web version)"
    echo "Run: yarn watch (for development)"
fi

echo ""
echo "✅ Hayula IDE branding applied!"
echo "Location: $REPO_DIR"
