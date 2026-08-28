#!/usr/bin/env bash
# verify-ollama-split.sh — Verify Ollama split configuration (bash version)
# Run as: sudo bash verify-ollama-split.sh

set -euo pipefail

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

GPU_PORT=11436  # moved off the 11434 default — reserved for a podman RAG container
CPU_PORT=11435

echo -e "${YELLOW}=== Ollama Split Verification ===${NC}"
echo ""

# ── Service status ────────────────────────────────────────────────────────────
echo "Service Status:"
if systemctl is-active --quiet ollama.service; then
    echo -e "  GPU (${GPU_PORT}): ${GREEN}ACTIVE${NC}"
else
    echo -e "  GPU (${GPU_PORT}): ${RED}INACTIVE${NC}"
fi

if systemctl is-active --quiet ollama-cpu.service; then
    echo -e "  CPU (${CPU_PORT}): ${GREEN}ACTIVE${NC}"
else
    echo -e "  CPU (${CPU_PORT}): ${RED}INACTIVE${NC}"
fi
echo ""

# ── Model counts ──────────────────────────────────────────────────────────────
echo "Model Counts:"
gpu_count=$(curl -s "http://127.0.0.1:${GPU_PORT}/api/tags" 2>/dev/null | grep -o '"name"' | wc -l || echo 0)
cpu_count=$(curl -s "http://127.0.0.1:${CPU_PORT}/api/tags" 2>/dev/null | grep -o '"name"' | wc -l || echo 0)
echo "  GPU instance: ${gpu_count} models"
echo "  CPU instance: ${cpu_count} models"
echo ""

# ── Disk usage ────────────────────────────────────────────────────────────────
echo "Disk Usage:"
gpu_dir_size=$(du -sh /var/lib/ollama/models-gpu 2>/dev/null | cut -f1 || echo "n/a")
cpu_dir_size=$(du -sh /var/lib/ollama/models-cpu 2>/dev/null | cut -f1 || echo "n/a")
blob_size=$(du -sh /var/lib/ollama/models-gpu/blobs 2>/dev/null | cut -f1 || echo "n/a")
echo "  GPU directory: ${gpu_dir_size}"
echo "  CPU directory: ${cpu_dir_size}"
echo "  Shared blobs:  ${blob_size}"
echo ""

# ── GPU model list ────────────────────────────────────────────────────────────
echo -e "${YELLOW}GPU Models (port ${GPU_PORT}):${NC}"
curl -s "http://127.0.0.1:${GPU_PORT}/api/tags" 2>/dev/null \
    | grep -o '"name":"[^"]*"' \
    | cut -d'"' -f4 \
    | sort \
    | while IFS= read -r model; do
        echo "  • ${model}"
    done
echo ""

# ── CPU model list ────────────────────────────────────────────────────────────
echo -e "${YELLOW}CPU Models (port ${CPU_PORT}):${NC}"
curl -s "http://127.0.0.1:${CPU_PORT}/api/tags" 2>/dev/null \
    | grep -o '"name":"[^"]*"' \
    | cut -d'"' -f4 \
    | sort \
    | while IFS= read -r model; do
        echo "  • ${model}"
    done
echo ""

echo -e "${GREEN}=== Verification Complete ===${NC}"
