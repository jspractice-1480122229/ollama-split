#!/usr/bin/env bash
# install.sh — ollama-split installer
# Installs wrapper scripts, systemd service, and validates environment.
# Run as: sudo bash install.sh

set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_BIN="/usr/local/bin"
SERVICE_DST="/etc/systemd/system/ollama-cpu.service"
GPU_OVERRIDE_DIR="/etc/systemd/system/ollama.service.d"
GPU_OVERRIDE="${GPU_OVERRIDE_DIR}/override.conf"

ok()   { echo -e "  ${GREEN}✓${NC} $*"; }
warn() { echo -e "  ${YELLOW}⚠${NC}  $*"; }
fail() { echo -e "  ${RED}✗${NC} $*"; exit 1; }
section() { echo -e "\n${CYAN}── $*${NC}"; }

# ── Root check ────────────────────────────────────────────────────────────────
if [[ $EUID -ne 0 ]]; then
    fail "Must run as root: sudo bash install.sh"
fi

echo -e "${CYAN}=== ollama-split installer ===${NC}"

# ── Preflight: Ollama installed? ──────────────────────────────────────────────
section "Checking prerequisites"

if ! command -v ollama &>/dev/null; then
    fail "Ollama not found. Install from https://ollama.com before running this script."
fi
ok "Ollama found: $(command -v ollama)"

if ! id ollama &>/dev/null; then
    fail "'ollama' system user not found. Was Ollama installed via the official installer?"
fi
ok "ollama system user exists"

if [[ ! -f "${SCRIPT_DIR}/ollama-cpu.service" ]]; then
    fail "ollama-cpu.service not found in ${SCRIPT_DIR}. Clone the full repo."
fi

# ── Install wrapper scripts ───────────────────────────────────────────────────
section "Installing wrapper scripts"

for script in ollama-gpu ollama-cpu; do
    src="${SCRIPT_DIR}/${script}"
    dst="${INSTALL_BIN}/${script}"
    if [[ ! -f "$src" ]]; then
        warn "${script} not found in ${SCRIPT_DIR} — skipping"
        continue
    fi
    cp "$src" "$dst"
    chmod +x "$dst"
    ok "Installed ${dst}"
done

# ── Install CPU systemd service ───────────────────────────────────────────────
section "Installing ollama-cpu.service"

if [[ -f "$SERVICE_DST" ]]; then
    warn "ollama-cpu.service already exists — backing up to ${SERVICE_DST}.bak"
    cp "$SERVICE_DST" "${SERVICE_DST}.bak"
fi

cp "${SCRIPT_DIR}/ollama-cpu.service" "$SERVICE_DST"
chmod 644 "$SERVICE_DST"
ok "Installed ${SERVICE_DST}"

# ── GPU service override ──────────────────────────────────────────────────────
section "Configuring GPU service override"

mkdir -p "$GPU_OVERRIDE_DIR"

if [[ -f "$GPU_OVERRIDE" ]]; then
    warn "GPU override already exists — backing up to ${GPU_OVERRIDE}.bak"
    cp "$GPU_OVERRIDE" "${GPU_OVERRIDE}.bak"
fi

cat > "$GPU_OVERRIDE" <<'SERVICE'
[Service]
Environment=OLLAMA_KEEP_ALIVE=5m
Environment=OLLAMA_HOME=/var/lib/ollama
Environment=OLLAMA_MODELS=/var/lib/ollama/models-gpu
# Default Ollama port (11434) is reserved on this host for a podman RAG
# container that hardcodes it — the GPU instance runs on 11436 instead.
Environment=OLLAMA_HOST=0.0.0.0:11436
# Flash attention + quantized KV cache: GPU models here run tight against
# VRAM (5-6GB models on a 5.6GiB card) — this buys headroom before falling
# back to CPU silently.
Environment=OLLAMA_FLASH_ATTENTION=true
Environment=OLLAMA_KV_CACHE_TYPE=q8_0
Environment=OLLAMA_GPU_OVERHEAD=268435456
SERVICE

chmod 644 "$GPU_OVERRIDE"
ok "GPU service override written to ${GPU_OVERRIDE}"

# ── Reload systemd ────────────────────────────────────────────────────────────
section "Reloading systemd"

systemctl daemon-reload
ok "systemd daemon reloaded"

systemctl enable ollama-cpu.service
ok "ollama-cpu.service enabled"

# ── Summary ───────────────────────────────────────────────────────────────────
echo -e "\n${CYAN}────────────────────────────────────────${NC}"
echo -e "${GREEN}✓ Installation complete${NC}"
echo ""
echo "Next steps:"
echo "  1. Run the pre-flight check:"
echo "       sudo python3 ${SCRIPT_DIR}/ollama-split-preflight.py"
echo ""
echo "  2. If pre-flight passes, run the migration:"
echo "       sudo python3 ${SCRIPT_DIR}/ollama-split-v2.py"
echo ""
echo "  3. Verify the split:"
echo "       sudo fish ${SCRIPT_DIR}/verify-ollama-split.fish"
echo ""
echo "  4. After verifying, clean up the old model directory:"
echo "       sudo rm -rf /var/lib/ollama/.ollama/models"
echo -e "${CYAN}────────────────────────────────────────${NC}\n"
