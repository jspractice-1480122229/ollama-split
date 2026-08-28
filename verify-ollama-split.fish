#!/usr/bin/env fish
# Verify Ollama Split Configuration

set -l GREEN '\033[0;32m'
set -l YELLOW '\033[1;33m'
set -l RED '\033[0;31m'
set -l NC '\033[0m'

echo -e "$YELLOW""=== Ollama Split Verification ===""$NC"
echo ""

# Check services
echo "Service Status:"
systemctl is-active ollama.service; and echo -e "  GPU (11436): $GREEN""ACTIVE""$NC" or echo -e "  GPU (11436): $RED""INACTIVE""$NC"
systemctl is-active ollama-cpu.service; and echo -e "  CPU (11435): $GREEN""ACTIVE""$NC" or echo -e "  CPU (11435): $RED""INACTIVE""$NC"
echo ""

# Check model counts
echo "Model Counts:"
set -l gpu_count (curl -s http://127.0.0.1:11436/api/tags | grep -o '"name"' | wc -l)
set -l cpu_count (curl -s http://127.0.0.1:11435/api/tags | grep -o '"name"' | wc -l)
echo "  GPU instance: $gpu_count models"
echo "  CPU instance: $cpu_count models"
echo ""

# Check disk usage
echo "Disk Usage:"
set -l gpu_dir_size (du -sh /var/lib/ollama/models-gpu 2>/dev/null | cut -f1)
set -l cpu_dir_size (du -sh /var/lib/ollama/models-cpu 2>/dev/null | cut -f1)
set -l blob_size (du -sh /var/lib/ollama/models-gpu/blobs 2>/dev/null | cut -f1)
echo "  GPU directory: $gpu_dir_size"
echo "  CPU directory: $cpu_dir_size"
echo "  Shared blobs: $blob_size"
echo ""

# Check GPU models
echo -e "$YELLOW""GPU Models (port 11436):""$NC"
curl -s http://127.0.0.1:11436/api/tags | grep -o '"name":"[^"]*"' | cut -d'"' -f4 | while read model
    echo "  • $model"
end
echo ""

# Check CPU models
echo -e "$YELLOW""CPU Models (port 11435):""$NC"
curl -s http://127.0.0.1:11435/api/tags | grep -o '"name":"[^"]*"' | cut -d'"' -f4 | while read model
    echo "  • $model"
end
echo ""

echo -e "$GREEN""=== Verification Complete ===""$NC"
