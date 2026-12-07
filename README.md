# Local Coding Office (V1)

A local-first, read-only **JavaScript / TypeScript + SQL** repository auditor and Q&A workbench built for consumer Windows hardware—powered by deterministic static analyzers and phase-batched local LLM inference via native `llama.cpp` (Vulkan / CUDA / CPU), with no Docker required.

## Why This Architecture?

Dumping an entire codebase straight into a small local LLM burns context, misses real CVEs, and invites hallucinations. Local Coding Office runs a **3-stage, phase-batched pipeline** so even an 8 GB VRAM + 32 GB RAM PC can audit full-stack repositories reliably without model-swapping thrash:

1. **Stage 0 — Deterministic Recon (Zero LLMs):** Parses manifests (`package.json`, `tsconfig.json`, Dockerfiles, `.env.example`, SQL schemas/queries) and builds an AST repo map while running local JS/SQL static rules (`SQLI`, `eval`, `dangerouslySetInnerHTML`, disabled TLS) plus optional **Trivy** (dependency CVEs & IaC misconfigs) and **Gitleaks** (hardcoded secrets).
2. **Stage 1 — Fast GPU Scout:** Batch-summarizes key modules and triages Stage 0 scanner noise inside VRAM, then unloads once finished.
3. **Stage 2 — Deep Architect + Interactive Q&A:** Loads the heavier coding model (using MoE CPU/RAM offloading when available) to synthesize actionable onboarding, architecture, security, and improvement reports—then lets you ask follow-up questions grounded in the dossier and targeted source snippets.

## Hardware Tiers (Auto-Detected)

Open **Hardware & Setup Advisor** in the dashboard to inspect your PC and generate a tuned `config\models.ini` automatically:

| Tier | Typical Hardware | Model Strategy | Approximate Model Storage |
| :--- | :--- | :--- | :--- |
| **Tier 3 — Workstation** | 12+ GB VRAM, 24+ GB RAM | `Qwen3.5-9B` (Scout) + `Qwen3-Coder-30B-A3B` (Architect, low/zero CPU MoE offload) | ~24.3 GB |
| **Tier 2 — Mid-Range Hybrid** | 6–8 GB VRAM, 24–32+ GB RAM, 30+ GB free NTFS | `Qwen3.5-9B` 100% in VRAM + `Qwen3-Coder-30B-A3B` hybrid MoE offload (`n-cpu-moe = 40`) | ~24.3 GB |
| **Tier 1 — Lightweight** | 16 GB RAM, ≤ 6 GB VRAM | Shared `Qwen2.5-Coder-7B-Instruct` for both Scout & Architect | ~4.7 GB |

*Minimum recommended baseline: 12–16 GB RAM, 4+ physical CPU cores, and at least 15–35 GB free on an internal NTFS drive.*

## Prerequisites & Folder Rules (Windows 10 / 11)

* **Python 3.11+**, **Node.js LTS**, and **Git** available on `PATH`.
* **Clone to a local NTFS drive** (for example `D:\Offline_Coding_Assistant`).
* **Avoid OneDrive / Dropbox / Google Drive folders:** cloud sync locks `node_modules` and SQLite database files.
* **Avoid `exFAT` external drives for the active app:** `exFAT` lacks symlink/permission semantics needed by `npm` and `.venv`. Use external drives only as cold storage for archived `.gguf` weights or exported reports.

## Quick Start

### 1. Clone the Repository
```powershell
git clone [https://github.com/LuisLuu/Offline_Coding_Assistant.git](https://github.com/LuisLuu/Offline_Coding_Assistant.git) D:\Offline_Coding_Assistant
cd D:\Offline_Coding_Assistant