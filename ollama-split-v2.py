#!/usr/bin/env python3
"""
Ollama Model Split Script - GPU vs CPU segregation via hardlinks
Properly handles manifest parsing and selective hardlinking
"""

import os
import sys
import json
import shutil
import subprocess
from pathlib import Path
from typing import List, Set

# ANSI colors
RED = '\033[0;31m'
GREEN = '\033[0;32m'
YELLOW = '\033[1;33m'
NC = '\033[0m'  # No Color

# Paths
OLLAMA_BASE = Path("/var/lib/ollama")
OLD_MODELS = OLLAMA_BASE / ".ollama" / "models"
GPU_MODELS = OLLAMA_BASE / "models-gpu"
CPU_MODELS = OLLAMA_BASE / "models-cpu"

# Model classifications
GPU_MODEL_NAMES = {
    "qwen2.5-coder-builder:latest",
    "qwen2.5-coder:7b",
    "qwen2.5:7b-instruct-q4_K_M",
    "gerry-creative-llama:latest",
    "llama3.1:8b",
    "llama3.1:8b-instruct-q4_K_M",
    "deepseek-r1:8b",
    "llava-llama3:8b",
    "deepseek-autocomplete:latest",
    "deepseek-coder:1.3b",
    "nomic-embed-text:latest",
}

CPU_MODEL_NAMES = {
    "mixtral-checker:latest",
    "mixtral:8x7b-instruct-v0.1-q4_K_M",
    "gerry-creative-mixtral:latest",
}


def run_command(cmd: List[str], check=True) -> subprocess.CompletedProcess:
    """Run shell command and return result."""
    return subprocess.run(cmd, check=check, capture_output=True, text=True)


def print_color(color: str, message: str):
    """Print colored message."""
    print(f"{color}{message}{NC}")


def stop_services():
    """Stop both Ollama services."""
    print_color(YELLOW, "Step 1: Stopping Ollama services...")
    run_command(["systemctl", "stop", "ollama.service", "ollama-cpu.service"])

    # Verify stopped
    gpu_status = run_command(["systemctl", "is-active", "ollama.service"], check=False)
    cpu_status = run_command(["systemctl", "is-active", "ollama-cpu.service"], check=False)

    if gpu_status.stdout.strip() == "active" or cpu_status.stdout.strip() == "active":
        print_color(RED, "Failed to stop services!")
        sys.exit(1)

    print_color(GREEN, "✓ Services stopped")


def create_directories():
    """Create split model directories."""
    print_color(YELLOW, "Step 2: Creating split directories...")

    # Clean slate - remove any previous failed attempts
    if GPU_MODELS.exists():
        shutil.rmtree(GPU_MODELS)
    if CPU_MODELS.exists():
        shutil.rmtree(CPU_MODELS)

    GPU_MODELS.mkdir(parents=True, exist_ok=True)
    CPU_MODELS.mkdir(parents=True, exist_ok=True)

    # Set ownership
    run_command(["chown", "-R", "ollama:ollama", str(GPU_MODELS), str(CPU_MODELS)])
    print_color(GREEN, "✓ Directories created")


def get_blob_references(manifest_file: Path) -> Set[str]:
    """Extract blob SHA256 references from a manifest file."""
    try:
        with open(manifest_file, 'r') as f:
            manifest = json.load(f)

        blobs = set()

        # Get config blob
        if 'config' in manifest and 'digest' in manifest['config']:
            blobs.add(manifest['config']['digest'])

        # Get layer blobs
        if 'layers' in manifest:
            for layer in manifest['layers']:
                if 'digest' in layer:
                    blobs.add(layer['digest'])

        return blobs
    except Exception as e:
        print(f"Warning: Failed to parse {manifest_file}: {e}")
        return set()


def hardlink_model(model_name: str, target_dir: Path, all_blobs: Set[str]) -> bool:
    """Hardlink a specific model's manifest and collect its blob references."""
    manifest_path = model_name.replace(':', '/')
    source_manifest = OLD_MODELS / "manifests" / "registry.ollama.ai" / "library" / manifest_path

    if not source_manifest.exists():
        print_color(RED, f"  ✗ {model_name} (manifest not found at {source_manifest})")
        return False

    # Create target manifest directory structure
    target_manifest = target_dir / "manifests" / "registry.ollama.ai" / "library" / manifest_path
    target_manifest.parent.mkdir(parents=True, exist_ok=True)

    # Hardlink manifest
    try:
        os.link(source_manifest, target_manifest)
    except FileExistsError:
        pass  # Already exists, that's fine

    # Collect blob references from this manifest
    blobs = get_blob_references(source_manifest)
    all_blobs.update(blobs)

    print(f"  ✓ {model_name} ({len(blobs)} blobs)")
    return True


def hardlink_blobs(blobs: Set[str], target_dir: Path):
    """Hardlink specific blobs to target directory."""
    source_blobs_dir = OLD_MODELS / "blobs"
    target_blobs_dir = target_dir / "blobs"
    target_blobs_dir.mkdir(parents=True, exist_ok=True)

    linked_count = 0
    for blob_digest in blobs:
        # Blob digest format is usually "sha256:xxxxx"
        if ':' in blob_digest:
            algo, hash_val = blob_digest.split(':', 1)
            source_blob = source_blobs_dir / f"sha256-{hash_val}"
            target_blob = target_blobs_dir / f"sha256-{hash_val}"

            if source_blob.exists():
                try:
                    if not target_blob.exists():
                        os.link(source_blob, target_blob)
                        linked_count += 1
                except Exception as e:
                    print(f"Warning: Failed to link blob {hash_val[:12]}: {e}")

    return linked_count


def process_gpu_models():
    """Process and hardlink GPU models."""
    print_color(YELLOW, "Step 3: Hardlinking GPU models...")

    all_blobs = set()
    success_count = 0

    for model in sorted(GPU_MODEL_NAMES):
        if hardlink_model(model, GPU_MODELS, all_blobs):
            success_count += 1

    print_color(YELLOW, f"Step 4: Hardlinking {len(all_blobs)} GPU model blobs...")
    blob_count = hardlink_blobs(all_blobs, GPU_MODELS)
    print_color(GREEN, f"✓ {success_count} models, {blob_count} blobs hardlinked")


def process_cpu_models():
    """Process and hardlink CPU models."""
    print_color(YELLOW, "Step 5: Hardlinking CPU models...")

    all_blobs = set()
    success_count = 0

    for model in sorted(CPU_MODEL_NAMES):
        if hardlink_model(model, CPU_MODELS, all_blobs):
            success_count += 1

    print_color(YELLOW, f"Step 6: Hardlinking {len(all_blobs)} CPU model blobs...")
    blob_count = hardlink_blobs(all_blobs, CPU_MODELS)
    print_color(GREEN, f"✓ {success_count} models, {blob_count} blobs hardlinked")


def update_systemd_configs():
    """Update systemd service configurations."""
    print_color(YELLOW, "Step 7: Updating systemd configs...")

    # GPU service override
    gpu_override = Path("/etc/systemd/system/ollama.service.d/override.conf")
    gpu_override.parent.mkdir(parents=True, exist_ok=True)

    with open(gpu_override, 'w') as f:
        f.write("[Service]\n")
        f.write("Environment=OLLAMA_KEEP_ALIVE=5m\n")
        f.write("Environment=OLLAMA_HOME=/var/lib/ollama\n")
        f.write("Environment=OLLAMA_MODELS=/var/lib/ollama/models-gpu\n")

    # CPU service - read, modify, write
    cpu_service = Path("/etc/systemd/system/ollama-cpu.service")
    if cpu_service.exists():
        with open(cpu_service, 'r') as f:
            lines = f.readlines()

        # Add OLLAMA_MODELS if not present
        with open(cpu_service, 'w') as f:
            models_added = False
            for line in lines:
                f.write(line)
                if 'Environment=OLLAMA_HOME=' in line and not models_added:
                    f.write("Environment=OLLAMA_MODELS=/var/lib/ollama/models-cpu\n")
                    models_added = True

    run_command(["systemctl", "daemon-reload"])
    print_color(GREEN, "✓ Configs updated")


def start_services():
    """Start both Ollama services."""
    print_color(YELLOW, "Step 8: Starting services...")
    run_command(["systemctl", "start", "ollama.service", "ollama-cpu.service"])

    # Give services time to start
    import time
    time.sleep(3)

    # Verify started
    gpu_status = run_command(["systemctl", "is-active", "ollama.service"], check=False)
    cpu_status = run_command(["systemctl", "is-active", "ollama-cpu.service"], check=False)

    if gpu_status.stdout.strip() != "active" or cpu_status.stdout.strip() != "active":
        print_color(RED, "✗ Service start failed - check logs with:")
        print("  sudo journalctl -u ollama.service -n 50")
        print("  sudo journalctl -u ollama-cpu.service -n 50")
        sys.exit(1)

    print_color(GREEN, "✓ Services started successfully")


def verify_split():
    """Verify the split worked correctly."""
    print_color(YELLOW, "Step 9: Verifying split...")

    import requests
    import time

    # Give APIs time to be ready
    time.sleep(2)

    try:
        gpu_response = requests.get("http://127.0.0.1:11436/api/tags", timeout=5)
        cpu_response = requests.get("http://127.0.0.1:11435/api/tags", timeout=5)

        gpu_models = [m['name'] for m in gpu_response.json()['models']]
        cpu_models = [m['name'] for m in cpu_response.json()['models']]

        print(f"\nGPU models (port 11436): {len(gpu_models)}")
        for model in sorted(gpu_models):
            print(f"  • {model}")

        print(f"\nCPU models (port 11435): {len(cpu_models)}")
        for model in sorted(cpu_models):
            print(f"  • {model}")

        # Check if split worked
        if len(gpu_models) == len(cpu_models) and set(gpu_models) == set(cpu_models):
            print_color(RED, "\n⚠ WARNING: Both instances have identical model lists!")
            print_color(RED, "The split may not have worked correctly.")
            return False
        else:
            print_color(GREEN, "\n✓ Split successful - different models on each instance")
            return True

    except Exception as e:
        print_color(RED, f"✗ Verification failed: {e}")
        return False


def main():
    """Main execution function."""
    # Check root
    if os.geteuid() != 0:
        print_color(RED, "Error: Must run as root (use sudo)")
        sys.exit(1)

    print_color(GREEN, "=== Ollama Model Split: GPU vs CPU (Python Edition) ===\n")

    try:
        stop_services()
        create_directories()
        process_gpu_models()
        process_cpu_models()

        # Set ownership on everything
        run_command(["chown", "-R", "ollama:ollama", str(GPU_MODELS), str(CPU_MODELS)])

        update_systemd_configs()
        start_services()

        success = verify_split()

        print_color(GREEN, "\n=== Migration Complete ===\n")

        if success:
            print("Next steps:")
            print("1. Test both instances work correctly")
            print("2. Once verified, remove old models directory:")
            print("   sudo rm -rf /var/lib/ollama/.ollama/models")
            print("\nUse the wrapper scripts to manage models:")
            print("  ollama-gpu pull <model>   # Adds to GPU instance")
            print("  ollama-cpu pull <model>   # Adds to CPU instance")
        else:
            print_color(YELLOW, "\nSplit may not have worked as expected.")
            print("Check the output above and verify model lists manually.")

    except Exception as e:
        print_color(RED, f"\n✗ Migration failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
