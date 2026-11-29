#!/usr/bin/env bash
set -euo pipefail

REPO_URL="https://github.com/randeepgupta/clarity.git"
DEFAULT_INSTALL_DIR="$HOME/Clarity"

# Determine whether we are running from an existing Clarity checkout or via curl | bash
SCRIPT_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

if [ -n "$SCRIPT_DIR" ] && [ -f "$SCRIPT_DIR/start.sh" ] && [ -d "$SCRIPT_DIR/backend" ] && [ -d "$SCRIPT_DIR/frontend" ]; then
  INSTALL_DIR="$SCRIPT_DIR"
else
  INSTALL_DIR="${CLARITY_INSTALL_DIR:-$DEFAULT_INSTALL_DIR}"
fi

echo "========================================="
echo "  Installing Clarity (Local-First macOS)"
echo "========================================="

# 1. Check prerequisites
for cmd in python3 node npm git; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Error: '$cmd' is required but not installed."
    case "$cmd" in
      python3) echo "  Install Python 3.10+ from https://www.python.org/downloads/macos/" ;;
      node|npm) echo "  Install Node.js 18+ from https://nodejs.org/" ;;
      git) echo "  Install Xcode Command Line Tools: xcode-select --install" ;;
    esac
    exit 1
  fi
done

# 2. Clone or update repository if running remotely
if [ ! -f "$INSTALL_DIR/start.sh" ]; then
  echo "Cloning Clarity into $INSTALL_DIR..."
  git clone "$REPO_URL" "$INSTALL_DIR"
fi

chmod +x "$INSTALL_DIR/start.sh" "$INSTALL_DIR/install.sh"

# 3. Create Obsidian-compatible vault
VAULT_DIR="${CLARITY_VAULT_PATH:-$HOME/ClarityVault}"
mkdir -p "$VAULT_DIR"
echo "Vault ready: $VAULT_DIR"

# 4. Set up Python backend virtual environment
BACKEND_DIR="$INSTALL_DIR/backend"
VENV_DIR="$BACKEND_DIR/.venv"
if [ ! -d "$VENV_DIR" ]; then
  echo "Creating Python virtual environment..."
  python3 -m venv "$VENV_DIR"
fi
echo "Installing backend dependencies..."
"$VENV_DIR/bin/pip" install --quiet --upgrade pip
"$VENV_DIR/bin/pip" install --quiet -r "$BACKEND_DIR/requirements.txt"

# 5. Install & build frontend
FRONTEND_DIR="$INSTALL_DIR/frontend"
echo "Installing frontend dependencies & building UI..."
(cd "$FRONTEND_DIR" && npm install --silent && npm run build)

# 6. Install 'clarity' CLI launcher in ~/.local/bin
mkdir -p "$HOME/.local/bin"
cat > "$HOME/.local/bin/clarity" <<EOF
#!/usr/bin/env bash
exec "$INSTALL_DIR/start.sh" "\$@"
EOF
chmod +x "$HOME/.local/bin/clarity"

if [ -f "$HOME/.zshrc" ] && ! grep -q '\.local/bin' "$HOME/.zshrc"; then
  echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.zshrc"
fi

# 7. Create lightweight macOS app bundle in ~/Applications/Clarity.app
APP_DIR="$HOME/Applications/Clarity.app"
mkdir -p "$APP_DIR/Contents/MacOS"
cat > "$APP_DIR/Contents/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key>
  <string>Clarity</string>
  <key>CFBundleDisplayName</key>
  <string>Clarity</string>
  <key>CFBundleIdentifier</key>
  <string>com.randeepgupta.clarity</string>
  <key>CFBundleVersion</key>
  <string>0.1.0</string>
  <key>CFBundleExecutable</key>
  <string>clarity-launcher</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
</dict>
</plist>
EOF

cat > "$APP_DIR/Contents/MacOS/clarity-launcher" <<EOF
#!/usr/bin/env bash
osascript -e 'tell application "Terminal" to do script "cd \"$INSTALL_DIR\" && ./start.sh --prod"'
osascript -e 'tell application "Terminal" to activate'
EOF
chmod +x "$APP_DIR/Contents/MacOS/clarity-launcher"

echo ""
echo "Clarity installed successfully!"
echo ""
echo "Run Clarity anytime with:"
echo "  clarity             # dev mode (Vite HMR + FastAPI)"
echo "  clarity --prod      # single-server lightweight mode"
echo "  or open ~/Applications/Clarity.app from Spotlight"
echo ""
echo "If 'clarity' isn't found in this terminal yet, run: source ~/.zshrc"
