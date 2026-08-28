#!/usr/bin/env fish
# install.fish — ollama-split installer (Fish shell version)
# Installs wrapper scripts, systemd service, and validates environment.
# Run as: sudo fish install.fish

set RED '\033[0;31m'
set GREEN '\033[0;32m'
set YELLOW '\033[1;33m'
set CYAN '\033[0;36m'
set NC '\033[0m'

set SCRIPT_DIR (cd (dirname (status filename)); and pwd)
set INSTALL_BIN /usr/local/bin
set SERVICE_DST /etc/systemd/system/ollama-cpu.service
set GPU_OVERRIDE_DIR /etc/systemd/system/ollama.service.d
set GPU_OVERRIDE $GPU_OVERRIDE_DIR/override.conf

function ok
    echo -e "  $GREEN✓$NC $argv"
end

function warn
    echo -e "  $YELLOW⚠$NC  $argv"
end

function fail
    echo -e "  $RED✗$NC $argv"
    exit 1
end

function section
    echo -e "\n$CYAN── $argv$NC"
end

# ── Root check ────────────────────────────────────────────────────────────────
if test (id -u) -ne 0
    fail "Must run as root: sudo fish install.fish"
end

echo -e "$CYAN=== ollama-split installer ===$NC"

# ── Prerequisites ─────────────────────────────────────────────────────────────
section "Checking prerequisites"

if not command -v ollama &>/dev/null
    fail "Ollama not found. Install from https://ollama.com before running this script."
end
ok "Ollama found: "(command -v ollama)

if not id ollama &>/dev/null
    fail "'ollama' system user not found. Was Ollama installed via the official installer?"
end
ok "ollama system user exists"

if not test -f $SCRIPT_DIR/ollama-cpu.service
    fail "ollama-cpu.service not found in $SCRIPT_DIR. Clone the full repo."
end

# ── Install wrapper scripts ───────────────────────────────────────────────────
section "Installing wrapper scripts"

for script in ollama-gpu ollama-cpu
    set src $SCRIPT_DIR/$script
    set dst $INSTALL_BIN/$script
    if not test -f $src
        warn "$script not found in $SCRIPT_DIR — skipping"
        continue
    end
    cp $src $dst
    chmod 755 $dst
    ok "Installed $dst"
end

# ── Install CPU systemd service ───────────────────────────────────────────────
section "Installing ollama-cpu.service"

if test -f $SERVICE_DST
    warn "ollama-cpu.service already exists — backing up to $SERVICE_DST.bak"
    cp $SERVICE_DST $SERVICE_DST.bak
end

cp $SCRIPT_DIR/ollama-cpu.service $SERVICE_DST
chmod 644 $SERVICE_DST
ok "Installed $SERVICE_DST"

# ── GPU service override ──────────────────────────────────────────────────────
section "Configuring GPU service override"

mkdir -p $GPU_OVERRIDE_DIR

if test -f $GPU_OVERRIDE
    warn "GPU override already exists — backing up to $GPU_OVERRIDE.bak"
    cp $GPU_OVERRIDE $GPU_OVERRIDE.bak
end

echo "[Service]" > $GPU_OVERRIDE
echo "Environment=OLLAMA_KEEP_ALIVE=5m" >> $GPU_OVERRIDE
echo "Environment=OLLAMA_HOME=/var/lib/ollama" >> $GPU_OVERRIDE
echo "Environment=OLLAMA_MODELS=/var/lib/ollama/models-gpu" >> $GPU_OVERRIDE
# Default Ollama port (11434) is reserved on this host for a podman RAG
# container that hardcodes it — the GPU instance runs on 11436 instead.
echo "Environment=OLLAMA_HOST=0.0.0.0:11436" >> $GPU_OVERRIDE
# Flash attention + quantized KV cache: GPU models here run tight against
# VRAM (5-6GB models on a 5.6GiB card) — this buys headroom before falling
# back to CPU silently.
echo "Environment=OLLAMA_FLASH_ATTENTION=true" >> $GPU_OVERRIDE
echo "Environment=OLLAMA_KV_CACHE_TYPE=q8_0" >> $GPU_OVERRIDE
echo "Environment=OLLAMA_GPU_OVERHEAD=268435456" >> $GPU_OVERRIDE

chmod 644 $GPU_OVERRIDE
ok "GPU service override written to $GPU_OVERRIDE"

# ── Reload systemd ────────────────────────────────────────────────────────────
section "Reloading systemd"

systemctl daemon-reload
ok "systemd daemon reloaded"

systemctl enable ollama-cpu.service
ok "ollama-cpu.service enabled"

# ── Summary ───────────────────────────────────────────────────────────────────
echo -e "\n$CYAN────────────────────────────────────────$NC"
echo -e "$GREEN✓ Installation complete$NC"
echo ""
echo "Next steps:"
echo "  1. Run the pre-flight check:"
echo "       sudo python3 $SCRIPT_DIR/ollama-split-preflight.py"
echo ""
echo "  2. If pre-flight passes, run the migration:"
echo "       sudo python3 $SCRIPT_DIR/ollama-split-v2.py"
echo ""
echo "  3. Verify the split:"
echo "       sudo fish $SCRIPT_DIR/verify-ollama-split.fish"
echo "       # or: sudo bash $SCRIPT_DIR/verify-ollama-split.sh"
echo ""
echo "  4. After verifying, clean up the old model directory:"
echo "       sudo rm -rf /var/lib/ollama/.ollama/models"
echo -e "$CYAN────────────────────────────────────────$NC"
