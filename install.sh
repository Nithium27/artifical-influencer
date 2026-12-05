#!/bin/sh
# Social Autopilot installer for macOS and Linux.
# Run:  curl -fsSL https://raw.githubusercontent.com/Nithium27/artifical-influencer/main/install.sh | sh
set -e
SRC="social-autopilot-mcp @ git+https://github.com/Nithium27/artifical-influencer@main#subdirectory=social-autopilot/mcp-server"
HOME_DIR="${SOCIAL_AUTOPILOT_HOME:-$HOME/.social-autopilot}"
VENV="$HOME_DIR/venv"
VPY="$VENV/bin/python"

echo "Installing Social Autopilot..."
PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
    PY="$c"; break
  fi
done
[ -n "$PY" ] || { echo "Python 3.10+ not found. Install it (https://www.python.org/downloads/) and run this again."; exit 1; }
command -v git >/dev/null 2>&1 || { echo "Git not found. Install git and run this again."; exit 1; }

if [ ! -x "$VPY" ]; then
  mkdir -p "$HOME_DIR"
  "$PY" -m venv "$VENV" || { echo "Could not create a virtualenv. On Debian/Ubuntu: sudo apt install python3-venv"; exit 1; }
fi
"$VPY" -m pip install --quiet --upgrade pip
"$VPY" -m pip install --quiet "$SRC"
"$VPY" -m pip install --quiet --force-reinstall --no-deps "$SRC"   # always take the latest from GitHub

echo "Installed. Starting the setup wizard..."
if (exec </dev/tty) 2>/dev/null; then "$VPY" -m social_mcp.setup < /dev/tty; else "$VPY" -m social_mcp.setup; fi
echo
echo "Re-run the wizard any time:  $VPY -m social_mcp.setup"
