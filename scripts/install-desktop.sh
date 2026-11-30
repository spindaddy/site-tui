#!/usr/bin/env bash
# Install site-tui on a Linux desktop (e.g. spindaddy-desktop) and optionally
# enable a user systemd service for Chrome + telnet.
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/spindaddy/site-tui.git}"
BRANCH="${BRANCH:-cursor/site-tui-cli-8678}"
INSTALL_DIR="${INSTALL_DIR:-$HOME/src/site-tui}"
TELNET_PORT="${TELNET_PORT:-2323}"
START_URL="${START_URL:-https://example.com}"
PYTHON="${PYTHON:-python3}"

echo "==> Install dir: $INSTALL_DIR"
mkdir -p "$(dirname "$INSTALL_DIR")"

if [[ -d "$INSTALL_DIR/.git" ]]; then
  echo "==> Updating existing checkout"
  git -C "$INSTALL_DIR" fetch origin
  git -C "$INSTALL_DIR" checkout "$BRANCH"
  git -C "$INSTALL_DIR" pull --ff-only origin "$BRANCH" || true
else
  echo "==> Cloning $REPO_URL ($BRANCH)"
  git clone --branch "$BRANCH" "$REPO_URL" "$INSTALL_DIR"
fi

cd "$INSTALL_DIR"

echo "==> Python deps (+ chrome + serial extras)"
"$PYTHON" -m pip install --user -U pip
"$PYTHON" -m pip install --user -e '.[all]'

echo "==> Playwright Chrome channel"
"$PYTHON" -m playwright install chrome || {
  echo "NOTE: playwright install chrome reported an issue; system Chrome may still work."
}

BIN_DIR="$HOME/.local/bin"
mkdir -p "$BIN_DIR"
# Ensure site-tui is on PATH for the user
if [[ ! -x "$BIN_DIR/site-tui" ]]; then
  "$PYTHON" -m pip install --user -e .
fi

UNIT_DIR="$HOME/.config/systemd/user"
mkdir -p "$UNIT_DIR"
UNIT_FILE="$UNIT_DIR/site-tui.service"

cat > "$UNIT_FILE" <<EOF
[Unit]
Description=site-tui (Chrome + telnet for retro terminals)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=$INSTALL_DIR
ExecStart=$BIN_DIR/site-tui --chrome --telnet 0.0.0.0:${TELNET_PORT} --cols 80 --rows 24 ${START_URL}
Restart=on-failure
RestartSec=3
Environment=PATH=$BIN_DIR:/usr/local/bin:/usr/bin:/bin
Environment=DISPLAY=\${DISPLAY:-:0}
# Uncomment for headless Chrome instead of a visible window:
# Environment=SITE_TUI_EXTRA=--headless

[Install]
WantedBy=default.target
EOF

echo "==> Wrote $UNIT_FILE"
echo
echo "Next steps on this machine:"
echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
echo "  # smoke test (headed Chrome + classic UI):"
echo "  site-tui --chrome --classic https://example.com"
echo
echo "  # enable always-on telnet service (port $TELNET_PORT):"
echo "  systemctl --user daemon-reload"
echo "  systemctl --user enable --now site-tui.service"
echo "  # allow lingering so it survives logout (once):"
echo "  sudo loginctl enable-linger \"\$USER\""
echo
echo "  # from the retro box:"
echo "  telnet <spindaddy-desktop-ip> $TELNET_PORT"
echo
echo "Done."
