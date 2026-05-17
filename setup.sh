#!/usr/bin/env bash
# MMJ Dashboard — dependency installer

set -e

GREEN='\033[0;32m'
BOLD='\033[1m'
RESET='\033[0m'
VENV="$HOME/mmj_dashboard/venv"

echo -e "\n${BOLD}${GREEN}================================${RESET}"
echo -e "${BOLD}${GREEN}   MMJ Dashboard Setup${RESET}"
echo -e "${BOLD}${GREEN}================================${RESET}\n"

# ── Python check ───────────────────────────────────────────────────────────────
if ! command -v python3 &>/dev/null; then
  echo "ERROR: Python 3 is required."
  echo "Install with: sudo apt install python3 python3-venv"
  exit 1
fi

PYTHON_VER=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
echo -e "→ Python ${PYTHON_VER} found"

# ── Virtual environment ────────────────────────────────────────────────────────
echo -e "→ Creating virtual environment at ~/mmj_dashboard/venv …"
python3 -m venv "$VENV"
PIP="$VENV/bin/pip"
PYTHON="$VENV/bin/python"

# ── Install Python packages ────────────────────────────────────────────────────
echo -e "→ Installing Python packages…"
"$PIP" install --upgrade pip --quiet
"$PIP" install \
  flask \
  cryptography \
  requests \
  beautifulsoup4 \
  playwright

echo -e "→ Installing Playwright Chromium browser…"
"$PYTHON" -m playwright install chromium

# Install system dependencies for Playwright (Debian/Ubuntu)
if command -v apt-get &>/dev/null; then
  echo -e "→ Installing Playwright system dependencies…"
  "$PYTHON" -m playwright install-deps chromium 2>/dev/null || \
    echo "   (skipped — if Chromium fails, run: sudo $PYTHON -m playwright install-deps chromium)"
fi

# ── Create data directory with restricted perms ────────────────────────────────
echo -e "→ Setting up data directory…"
mkdir -p ~/mmj_dashboard/data
chmod 700 ~/mmj_dashboard/data

# ── Write a convenience run script ────────────────────────────────────────────
cat > ~/mmj_dashboard/run.sh <<'RUNEOF'
#!/usr/bin/env bash
cd "$(dirname "$0")"
exec ./venv/bin/python mmj_dashboard.py "$@"
RUNEOF
chmod +x ~/mmj_dashboard/run.sh

# ── Desktop launcher ───────────────────────────────────────────────────────────
echo -e "→ Installing desktop launcher…"
mkdir -p ~/Desktop 2>/dev/null || true
cp ~/mmj_dashboard/MMJ_Dashboard.desktop ~/Desktop/ 2>/dev/null || true
chmod +x ~/Desktop/MMJ_Dashboard.desktop 2>/dev/null || true
if command -v gio &>/dev/null; then
  gio set ~/Desktop/MMJ_Dashboard.desktop metadata::trusted true 2>/dev/null || true
fi

echo -e "\n${BOLD}${GREEN}✓ Setup complete!${RESET}\n"
echo -e "To start the dashboard, run:"
echo -e "  ${BOLD}bash ~/mmj_dashboard/run.sh${RESET}"
echo -e "\nThen open:  ${BOLD}http://localhost:5050${RESET}\n"
echo -e "Or double-click ${BOLD}MMJ_Dashboard${RESET} on your Desktop.\n"
