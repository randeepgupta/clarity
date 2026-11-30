#!/usr/bin/env bash
set -euo pipefail

REPO_URL="https://github.com/randeepgupta/clarity.git"
DEFAULT_INSTALL_DIR="$HOME/Clarity"
SERVICE_LABEL="com.randeepgupta.clarity"
PLIST_PATH="$HOME/Library/LaunchAgents/$SERVICE_LABEL.plist"
LOG_DIR="$HOME/Library/Logs/Clarity"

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
echo "  Installing Clarity (Native macOS App)"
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

# 3. Create Obsidian-compatible vault & log directories
VAULT_DIR="${CLARITY_VAULT_PATH:-$HOME/ClarityVault}"
mkdir -p "$VAULT_DIR" "$LOG_DIR"
echo "Vault ready: $VAULT_DIR"

# 4. Set up Python backend virtual environment (includes pywebview on macOS)
BACKEND_DIR="$INSTALL_DIR/backend"
VENV_DIR="$BACKEND_DIR/.venv"
if [ ! -d "$VENV_DIR" ]; then
  echo "Creating Python virtual environment..."
  python3 -m venv "$VENV_DIR"
fi
echo "Installing backend & native desktop dependencies..."
"$VENV_DIR/bin/pip" install --quiet --upgrade pip
"$VENV_DIR/bin/pip" install --quiet -r "$BACKEND_DIR/requirements.txt"

# 5. Install & build frontend bundle
FRONTEND_DIR="$INSTALL_DIR/frontend"
echo "Installing frontend dependencies & building UI..."
(cd "$FRONTEND_DIR" && npm install --silent && npm run build)

# 6. Register & start macOS launchd background daemon (auto-starts silently on login, zero Terminal!)
echo "Configuring macOS login background daemon ($SERVICE_LABEL)..."
mkdir -p "$HOME/Library/LaunchAgents"
cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>$SERVICE_LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$VENV_DIR/bin/uvicorn</string>
    <string>app.main:app</string>
    <string>--host</string>
    <string>127.0.0.1</string>
    <string>--port</string>
    <string>8765</string>
  </array>
  <key>WorkingDirectory</key>
  <string>$BACKEND_DIR</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>CLARITY_VAULT_PATH</key>
    <string>$VAULT_DIR</string>
    <key>PATH</key>
    <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
  </dict>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>$LOG_DIR/server.log</string>
  <key>StandardErrorPath</key>
  <string>$LOG_DIR/server.log</string>
</dict>
</plist>
EOF

UID_NUM="$(id -u)"
launchctl bootout "gui/$UID_NUM" "$PLIST_PATH" >/dev/null 2>&1 || launchctl unload "$PLIST_PATH" >/dev/null 2>&1 || true
launchctl bootstrap "gui/$UID_NUM" "$PLIST_PATH" >/dev/null 2>&1 || launchctl load -w "$PLIST_PATH" >/dev/null 2>&1 || true

# 7. Create native macOS app bundle in ~/Applications/Clarity.app (WKWebView, zero Terminal!)
APP_DIR="$HOME/Applications/Clarity.app"
mkdir -p "$APP_DIR/Contents/MacOS" "$APP_DIR/Contents/Resources"

# Build Clarity.icns from assets/clarity-icon.png if sips & iconutil are available
ICON_SRC="$INSTALL_DIR/assets/clarity-icon.png"
if [ -f "$ICON_SRC" ] && command -v sips >/dev/null 2>&1 && command -v iconutil >/dev/null 2>&1; then
  ICONSET_TMP="$(mktemp -d)/Clarity.iconset"
  mkdir -p "$ICONSET_TMP"
  for sz in 16 32 128 256 512; do
    sips -z "$sz" "$sz" "$ICON_SRC" --out "$ICONSET_TMP/icon_${sz}x${sz}.png" >/dev/null 2>&1 || true
    sz2=$((sz * 2))
    sips -z "$sz2" "$sz2" "$ICON_SRC" --out "$ICONSET_TMP/icon_${sz}x${sz}@2x.png" >/dev/null 2>&1 || true
  done
  iconutil -c icns "$ICONSET_TMP" -o "$APP_DIR/Contents/Resources/Clarity.icns" >/dev/null 2>&1 || true
  rm -rf "$(dirname "$ICONSET_TMP")"
fi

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
  <string>0.2.0</string>
  <key>CFBundleShortVersionString</key>
  <string>0.2.0</string>
  <key>CFBundleExecutable</key>
  <string>Clarity</string>
  <key>CFBundleIconFile</key>
  <string>Clarity</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>NSHighResolutionCapable</key>
  <true/>
</dict>
</plist>
EOF

cat > "$APP_DIR/Contents/MacOS/Clarity" <<EOF
#!/usr/bin/env bash
export CLARITY_VAULT_PATH="${VAULT_DIR}"
export PYTHONPATH="${BACKEND_DIR}"
cd "${BACKEND_DIR}"
exec "${VENV_DIR}/bin/python" -m app.desktop
EOF
chmod +x "$APP_DIR/Contents/MacOS/Clarity"
# Remove legacy launcher if upgrading from 0.1.0
rm -f "$APP_DIR/Contents/MacOS/clarity-launcher"

# 8. Install 'clarity' CLI controller in ~/.local/bin/clarity
mkdir -p "$HOME/.local/bin"
cat > "$HOME/.local/bin/clarity" <<EOF
#!/usr/bin/env bash
set -euo pipefail

CMD="\${1:-open}"
UID_NUM="\$(id -u)"
PLIST="$PLIST_PATH"

case "\$CMD" in
  open|app)
    open -a "$APP_DIR"
    ;;
  web|browser)
    open "http://127.0.0.1:8765"
    ;;
  status)
    if curl -fsS "http://127.0.0.1:8765/api/health" >/dev/null 2>&1; then
      echo "Clarity daemon: RUNNING (http://127.0.0.1:8765)"
      curl -fsS "http://127.0.0.1:8765/api/health" && echo ""
    else
      echo "Clarity daemon: STOPPED"
    fi
    echo "Logs: $LOG_DIR/server.log"
    ;;
  start)
    launchctl bootstrap "gui/\$UID_NUM" "\$PLIST" 2>/dev/null || launchctl load -w "\$PLIST"
    echo "Clarity background daemon started."
    ;;
  stop)
    launchctl bootout "gui/\$UID_NUM" "\$PLIST" 2>/dev/null || launchctl unload "\$PLIST" || true
    echo "Clarity background daemon stopped."
    ;;
  restart)
    launchctl bootout "gui/\$UID_NUM" "\$PLIST" 2>/dev/null || launchctl unload "\$PLIST" || true
    launchctl bootstrap "gui/\$UID_NUM" "\$PLIST" 2>/dev/null || launchctl load -w "\$PLIST"
    echo "Clarity background daemon restarted."
    ;;
  logs)
    tail -n 60 -f "$LOG_DIR/server.log"
    ;;
  dev|--prod|--desktop)
    if [ "\$CMD" = "dev" ]; then
      exec "$INSTALL_DIR/start.sh"
    else
      exec "$INSTALL_DIR/start.sh" "\$CMD"
    fi
    ;;
  uninstall-service)
    launchctl bootout "gui/\$UID_NUM" "\$PLIST" 2>/dev/null || launchctl unload "\$PLIST" || true
    rm -f "\$PLIST"
    echo "Removed Clarity login daemon (\$PLIST)."
    ;;
  *)
    echo "Usage: clarity [open|web|status|start|stop|restart|logs|dev|uninstall-service]"
    exit 1
    ;;
esac
EOF
chmod +x "$HOME/.local/bin/clarity"

if [ -f "$HOME/.zshrc" ] && ! grep -q '\.local/bin' "$HOME/.zshrc"; then
  echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.zshrc"
fi

echo ""
echo "Clarity installed & background daemon started!"
echo ""
echo "  • Open native macOS app:  ⌘Space → 'Clarity'  (or run: clarity)"
echo "  • Open in browser:        clarity web         (http://127.0.0.1:8765)"
echo "  • Service controls:       clarity status | restart | stop | logs"
echo "  • Dev mode (Vite HMR):    clarity dev"
echo ""
echo "If 'clarity' isn't in your current shell PATH yet, run: source ~/.zshrc"
