# ollama-split

Run two Ollama instances on one machine — one GPU-accelerated, one CPU-only — with models segregated by VRAM budget. No model duplication: shared blob storage via hardlinks.

Built for NVIDIA Optimus laptops and similar hybrid GPU setups where the dGPU handles inference but the iGPU drives the display.

---

## Why this exists

On Optimus-based laptops, the discrete GPU (dGPU) is available for compute but has a fixed VRAM ceiling. Models larger than that ceiling either fail silently or fall back to CPU inference without warning. Running a single Ollama instance forces you to manage this manually.

`ollama-split` solves this by running two separate Ollama instances:

| Instance | Port | Models | Notes |
|---|---|---|---|
| GPU (primary) | `11436`\* | ≤ ~5 GB | dGPU-accelerated inference |
| CPU (secondary) | `11435` | > 6 GB | System RAM, no VRAM limit |

\* Ollama's default port is `11434`. This deployment moves the GPU instance to `11436` because `11434` is reserved for a podman-based RAG container on this host that hardcodes it. If you don't have that conflict, `11434` works fine — just update `install.sh`/`install.fish`'s `OLLAMA_HOST` line and the port constants in the preflight/verify/migration scripts.

Models are assigned at setup time. The blob store is shared via hardlinks — no disk duplication.

---

## Hardware requirements

- NVIDIA dGPU with working drivers (`nvidia-smi` functional)
- 16+ GB system RAM (32+ GB recommended for large CPU models)
- Ollama installed via the [official installer](https://ollama.com/download)
- Linux with systemd
- Same filesystem for `/var/lib/ollama` source and split targets (required for hardlinks)
- `curl`, `python3` (3.8+)

> **Tested on:** Intel Core i7-10875H · RTX 2060 Mobile (6 GB VRAM) · 64 GB RAM · CachyOS (Arch-based) · kernel 6.x LTS

This will work on other distros with systemd (Ubuntu, Fedora, etc.) provided the Ollama install layout matches the expected paths.

---

## Project structure

```
ollama-split/
├── install.sh                  # Installer (bash — universal)
├── install.fish                # Installer (Fish shell)
├── ollama-split-preflight.py   # Pre-flight validation — run FIRST
├── ollama-split-v2.py          # Main migration script
├── verify-ollama-split.sh      # Post-migration verification (bash)
├── verify-ollama-split.fish    # Post-migration verification (Fish)
├── ollama-cpu.service          # systemd unit for CPU instance
├── ollama-gpu                  # Wrapper: routes commands to GPU instance
├── ollama-cpu                  # Wrapper: routes commands to CPU instance
└── hardware-context.md         # iGPU/dGPU background and tested hardware
```

---

## Installation

### 1. Clone

```bash
git clone https://github.com/jspractice-1480122229/ollama-split.git
cd ollama-split
```

### 2. Edit model lists

Before running anything, open `ollama-split-v2.py` and update the two model sets to match what you actually have pulled:

```python
GPU_MODEL_NAMES = {
    "qwen2.5-coder:7b",       # 4.7 GB — fits in 6 GB VRAM
    "nomic-embed-text:latest", # 274 MB
    # add your GPU models here
}

CPU_MODEL_NAMES = {
    "qwen3-coder:30b",         # 18 GB — CPU only
    # add your CPU models here
}
```

See [Model size guidelines](#model-size-guidelines) below.

### 3. Run the installer

```bash
sudo bash install.sh       # bash — works on any distro
sudo fish install.fish     # Fish shell alternative
```

This installs the `ollama-gpu` and `ollama-cpu` wrapper scripts to `/usr/local/bin`, deploys the `ollama-cpu.service` systemd unit, writes the GPU service override, and reloads systemd.

### 4. Run the pre-flight check

```bash
sudo python3 ollama-split-preflight.py
```

Validates: root access, required binaries, service states, model directory, split target directories, disk space, filesystem hardlink support, GPU/VRAM, and API connectivity. Fix any failures before proceeding.

### 5. Run the migration

```bash
sudo python3 ollama-split-v2.py
```

This will:
- Stop both Ollama services
- Create `/var/lib/ollama/models-gpu` and `/var/lib/ollama/models-cpu`
- Hardlink manifests and blobs into each
- Update systemd configs
- Start both services
- Verify the split

### 6. Verify

```bash
sudo bash verify-ollama-split.sh       # bash
sudo fish verify-ollama-split.fish     # Fish
```

### 7. Clean up (after verification)

```bash
sudo rm -rf /var/lib/ollama/.ollama/models
```

Only do this after confirming both instances load their models correctly.

---

## Daily usage

The wrapper scripts set `OLLAMA_HOST` before invoking Ollama:

```bash
ollama-gpu list          # models on GPU instance
ollama-cpu list          # models on CPU instance

ollama-gpu pull qwen3:8b           # pull to GPU instance
ollama-cpu pull qwen3-coder:30b    # pull to CPU instance

ollama-gpu run qwen3:8b            # run on GPU
ollama-cpu run qwen3-coder:30b     # run on CPU
```

For scripts and tools that respect `OLLAMA_HOST`:

```bash
OLLAMA_HOST=http://127.0.0.1:11436 your-tool   # GPU
OLLAMA_HOST=http://127.0.0.1:11435 your-tool   # CPU
```

---

## Model size guidelines

| Model size | Assign to | Notes |
|---|---|---|
| ≤ 5 GB | GPU (`11436`) | Fits with VRAM headroom |
| 5–6 GB | GPU (`11436`) | Tight — monitor with `nvidia-smi` |
| > 6 GB | CPU (`11435`) | Exceeds VRAM; CPU inference required |

Check a model's size before assigning:

```bash
ollama-gpu list
# or
ollama show <model> --verbose
```

---

## Troubleshooting

**`ollama-cpu.service` fails to start**
```bash
journalctl -u ollama-cpu.service -n 50
```
Check that `CUDA_VISIBLE_DEVICES=""` is set in the service file — this forces CPU-only mode.

**Both instances show the same models**
The split didn't apply. Re-run `ollama-split-v2.py` and check that `OLLAMA_MODELS` is correctly set in each service's environment:
```bash
systemctl show ollama.service | grep OLLAMA_MODELS
systemctl show ollama-cpu.service | grep OLLAMA_MODELS
```

**GPU model falls back to CPU silently**
Model is too large for available VRAM. Move it to the CPU instance. Monitor with:
```bash
watch -n1 nvidia-smi
```

**Pre-flight fails: "source model directory not found"**
Your Ollama install may use a non-default path. Check with:
```bash
systemctl show ollama.service | grep OLLAMA_HOME
```

---

## Hardware context

See [hardware-context.md](hardware-context.md) for the full iGPU/dGPU explanation and the machine this was developed on.

---

## License

MIT
