## Hardware context

This project was developed and tested on the following configuration. Documented here because the iGPU/dGPU split is non-obvious and directly affects how Ollama model routing works.

### Machine

| Component | Detail |
|---|---|
| **CPU** | Intel Core i7-10875H (8-core / 16-thread, up to 5.1 GHz) |
| **RAM** | 64 GB DDR4 |
| **iGPU** | Intel UHD Graphics (CometLake GT2) |
| **dGPU** | NVIDIA RTX 2060 Mobile — 6 GB VRAM |
| **Storage** | 1 TB NVMe (primary) + 512 GB NVMe + 1 TB SATA SSD |
| **OS** | CachyOS (Arch-based), kernel 6.x LTS |

### Why the iGPU/dGPU split matters

On this machine — and on many Optimus-based laptops — the **iGPU drives the display** while the **dGPU handles compute**. The RTX 2060 Mobile has no direct display output in active use; all rendering goes through the Intel UHD first. This is a hardware-level constraint of the NVIDIA Optimus architecture.

For Ollama this means:

- The **dGPU (RTX 2060, 6 GB VRAM)** is available for GPU-accelerated inference, but only for models that fit within 6 GB. Models exceeding that headroom will either fail to load or fall back to CPU silently.
- The **iGPU** is busy with display compositing and is not a practical inference target.
- The **CPU (i7-10875H) + 64 GB RAM** handles larger models comfortably via CPU-only inference — slower, but no VRAM ceiling.

This hardware reality is the direct motivation for running **two separate Ollama instances**: one GPU-accelerated instance (port `11436` — moved off the `11434` default, which is reserved on this host for a podman RAG container) for models ≤ ~5 GB, and one CPU-only instance (port `11435`) for larger models that would blow the VRAM budget.

### Model size guidelines for this rig

| Model size | Target instance | Notes |
|---|---|---|
| ≤ 5 GB | GPU (`11436`) | Fits in VRAM with headroom |
| 5–6 GB | GPU (`11436`) | Tight — monitor with `nvidia-smi` |
| > 6 GB | CPU (`11435`) | VRAM limit exceeded; CPU inference required |

> Models are classified and routed at setup time via `ollama-split`. See that project for details.
