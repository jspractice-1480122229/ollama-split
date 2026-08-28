#!/usr/bin/env python3
"""
ollama-split-preflight — Pre-flight validation for ollama-split setup.
Run this BEFORE ollama-split-v2.py to catch problems early.
"""

import os
import sys
import shutil
import subprocess
import json
from pathlib import Path

# ANSI colors
RED    = '\033[0;31m'
GREEN  = '\033[0;32m'
YELLOW = '\033[1;33m'
CYAN   = '\033[0;36m'
NC     = '\033[0m'

OLLAMA_BASE   = Path("/var/lib/ollama")
OLD_MODELS    = OLLAMA_BASE / ".ollama" / "models"
GPU_MODELS    = OLLAMA_BASE / "models-gpu"
CPU_MODELS    = OLLAMA_BASE / "models-cpu"
GPU_PORT      = 11436  # moved off the 11434 default — reserved for a podman RAG container
CPU_PORT      = 11435

REQUIRED_BINS = ["ollama", "curl", "systemctl", "nvidia-smi"]

VRAM_MINIMUM_GB = 4  # Warn below this

passed  = []
warned  = []
failed  = []


def ok(msg):
    print(f"  {GREEN}✓{NC} {msg}")
    passed.append(msg)


def warn(msg):
    print(f"  {YELLOW}⚠{NC}  {msg}")
    warned.append(msg)


def fail(msg):
    print(f"  {RED}✗{NC} {msg}")
    failed.append(msg)


def section(title):
    print(f"\n{CYAN}── {title}{NC}")


def check_root():
    section("Permissions")
    if os.geteuid() == 0:
        ok("Running as root")
    else:
        fail("Must run as root (use: sudo python3 ollama-split-preflight.py)")


def check_binaries():
    section("Required binaries")
    for bin_name in REQUIRED_BINS:
        if shutil.which(bin_name):
            ok(f"{bin_name} found")
        else:
            if bin_name == "nvidia-smi":
                warn(f"{bin_name} not found — GPU inference may not be available")
            else:
                fail(f"{bin_name} not found — required")


def check_ollama_service():
    section("Ollama service (GPU / primary)")
    result = subprocess.run(
        ["systemctl", "is-active", "ollama.service"],
        capture_output=True, text=True
    )
    status = result.stdout.strip()
    if status == "active":
        ok("ollama.service is active")
    elif status == "inactive":
        warn("ollama.service is inactive — it will be started by the migration script")
    else:
        fail(f"ollama.service status: {status} — check: journalctl -u ollama.service -n 20")


def check_cpu_service():
    section("Ollama CPU service (secondary)")
    cpu_service = Path("/etc/systemd/system/ollama-cpu.service")
    if cpu_service.exists():
        ok("ollama-cpu.service unit file found")
        result = subprocess.run(
            ["systemctl", "is-active", "ollama-cpu.service"],
            capture_output=True, text=True
        )
        status = result.stdout.strip()
        if status == "active":
            ok("ollama-cpu.service is active")
        else:
            warn(f"ollama-cpu.service is not active (status: {status}) — migration will start it")
    else:
        fail(
            "ollama-cpu.service unit file not found at /etc/systemd/system/ollama-cpu.service\n"
            "    → Run install.sh first to install the service file"
        )


def check_model_directory():
    section("Model directory")
    if OLD_MODELS.exists():
        ok(f"Source model directory found: {OLD_MODELS}")
        manifests = list((OLD_MODELS / "manifests").rglob("*")) if (OLD_MODELS / "manifests").exists() else []
        blobs     = list((OLD_MODELS / "blobs").iterdir()) if (OLD_MODELS / "blobs").exists() else []
        ok(f"Found {len(manifests)} manifest entries, {len(blobs)} blob files")
        if len(blobs) == 0:
            warn("No blobs found — do you have any models pulled?")
    else:
        fail(
            f"Source model directory not found: {OLD_MODELS}\n"
            "    → Expected default Ollama install with models in /var/lib/ollama/.ollama/models"
        )


def check_split_directories():
    section("Split target directories")
    for label, path in [("GPU", GPU_MODELS), ("CPU", CPU_MODELS)]:
        if path.exists():
            warn(f"{label} target directory already exists: {path} — migration will WIPE and recreate it")
        else:
            ok(f"{label} target directory does not exist yet (will be created)")


def check_disk_space():
    section("Disk space")
    try:
        stat = os.statvfs(OLLAMA_BASE)
        free_gb = (stat.f_bavail * stat.f_frsize) / (1024 ** 3)
        total_gb = (stat.f_blocks * stat.f_frsize) / (1024 ** 3)

        if OLD_MODELS.exists():
            result = subprocess.run(
                ["du", "-sb", str(OLD_MODELS)],
                capture_output=True, text=True
            )
            model_bytes = int(result.stdout.split()[0]) if result.returncode == 0 else 0
            model_gb    = model_bytes / (1024 ** 3)
            ok(f"Current model directory: {model_gb:.1f} GB")
            ok(f"Free space on {OLLAMA_BASE.anchor}: {free_gb:.1f} GB / {total_gb:.1f} GB total")

            # Hardlinks don't duplicate data on the same filesystem — but warn if tight
            if free_gb < 5:
                warn(f"Less than 5 GB free — ensure source and targets are on the same filesystem (hardlinks = no copy)")
            else:
                ok("Sufficient free space (hardlinks share inodes — no duplication if same filesystem)")
        else:
            ok(f"Free space: {free_gb:.1f} GB")
    except Exception as e:
        warn(f"Could not check disk space: {e}")


def check_filesystem():
    section("Filesystem (hardlink compatibility)")
    try:
        result = subprocess.run(
            ["df", "--output=fstype", str(OLLAMA_BASE)],
            capture_output=True, text=True
        )
        lines = result.stdout.strip().splitlines()
        fstype = lines[-1].strip() if len(lines) > 1 else "unknown"

        hardlink_ok = fstype in ("ext4", "ext3", "xfs", "btrfs", "f2fs")
        if hardlink_ok:
            ok(f"Filesystem type: {fstype} (hardlinks supported)")
        else:
            warn(f"Filesystem type: {fstype} — hardlinks may not be supported. Migration may fail or fall back to copies.")
    except Exception as e:
        warn(f"Could not determine filesystem type: {e}")


def check_gpu():
    section("GPU / NVIDIA")
    if not shutil.which("nvidia-smi"):
        warn("nvidia-smi not available — skipping GPU checks")
        return

    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,driver_version",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True
        )
        if result.returncode == 0:
            for line in result.stdout.strip().splitlines():
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 3:
                    name, vram_mb, driver = parts[0], parts[1], parts[2]
                    vram_gb = int(vram_mb) / 1024
                    ok(f"GPU: {name}")
                    ok(f"Driver: {driver}")
                    if vram_gb >= VRAM_MINIMUM_GB:
                        ok(f"VRAM: {vram_gb:.1f} GB (sufficient for GPU instance)")
                    else:
                        warn(f"VRAM: {vram_gb:.1f} GB — low; GPU models must be ≤ ~{vram_gb - 0.5:.0f} GB to fit")
        else:
            warn("nvidia-smi returned an error — check NVIDIA driver installation")
    except Exception as e:
        warn(f"GPU check failed: {e}")


def check_ollama_api():
    section("Ollama API connectivity")
    try:
        result = subprocess.run(
            ["curl", "-sf", f"http://127.0.0.1:{GPU_PORT}/api/tags"],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0:
            data   = json.loads(result.stdout)
            models = data.get("models", [])
            ok(f"GPU Ollama API reachable (port {GPU_PORT}) — {len(models)} models currently loaded")
        else:
            warn(f"GPU Ollama API not reachable on port {GPU_PORT} — service may be stopped")
    except Exception as e:
        warn(f"GPU API check failed: {e}")

    try:
        result = subprocess.run(
            ["curl", "-sf", f"http://127.0.0.1:{CPU_PORT}/api/tags"],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0:
            data   = json.loads(result.stdout)
            models = data.get("models", [])
            ok(f"CPU Ollama API reachable (port {CPU_PORT}) — {len(models)} models currently loaded")
        else:
            warn(f"CPU Ollama API not reachable on port {CPU_PORT} — expected if not yet set up")
    except Exception as e:
        warn(f"CPU API check: {e} — expected if ollama-cpu not yet configured")


def print_summary():
    print(f"\n{CYAN}{'─' * 50}{NC}")
    print(f"  {GREEN}Passed : {len(passed)}{NC}")
    print(f"  {YELLOW}Warnings: {len(warned)}{NC}")
    print(f"  {RED}Failed : {len(failed)}{NC}")
    print(f"{CYAN}{'─' * 50}{NC}\n")

    if failed:
        print(f"{RED}✗ Pre-flight FAILED — resolve the issues above before running ollama-split-v2.py{NC}\n")
        sys.exit(1)
    elif warned:
        print(f"{YELLOW}⚠  Pre-flight passed with warnings — review above before proceeding{NC}\n")
        sys.exit(0)
    else:
        print(f"{GREEN}✓ All checks passed — ready to run ollama-split-v2.py{NC}\n")
        sys.exit(0)


def main():
    print(f"{CYAN}=== ollama-split pre-flight check ==={NC}")

    check_root()
    check_binaries()
    check_ollama_service()
    check_cpu_service()
    check_model_directory()
    check_split_directories()
    check_disk_space()
    check_filesystem()
    check_gpu()
    check_ollama_api()
    print_summary()


if __name__ == "__main__":
    main()
