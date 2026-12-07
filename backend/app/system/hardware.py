from __future__ import annotations
import ctypes, json, os, platform, re, shutil, subprocess
from pathlib import Path
from typing import Any

class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]

def _get_ram_gb() -> tuple[float, float]:
    try:
        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
        gb = 1024 ** 3
        return round(stat.ullTotalPhys / gb, 1), round(stat.ullAvailPhys / gb, 1)
    except Exception:
        return 0.0, 0.0

def _run_ps_json(script: str) -> Any:
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True, text=True, timeout=8, check=False,
        )
        out = proc.stdout.strip()
        return json.loads(out) if out else None
    except Exception:
        return None

def _detect_cpu() -> dict:
    data = _run_ps_json(
        "Get-CimInstance Win32_Processor | Select-Object -First 1 Name, NumberOfCores, NumberOfLogicalProcessors | ConvertTo-Json"
    )
    if isinstance(data, dict):
        return {
            "name": (data.get("Name") or platform.processor() or "Unknown CPU").strip(),
            "physical_cores": int(data.get("NumberOfCores") or 4),
            "logical_threads": int(data.get("NumberOfLogicalProcessors") or (os.cpu_count() or 4)),
        }
    return {"name": platform.processor() or "Unknown CPU", "physical_cores": max(2, (os.cpu_count() or 4) // 2), "logical_threads": os.cpu_count() or 4}

def _detect_gpus() -> list[dict]:
    cleaned: list[dict] = []
    llama_dir = Path(__file__).resolve().parents[3] / "engine" / "llama-cpp"
    llama = llama_dir / "llama-server.exe"
    if not llama.is_file() and llama_dir.is_dir():
        llama = next(llama_dir.rglob("llama-server.exe"), llama)
    if llama.is_file():
        try:
            proc = subprocess.run([str(llama), "--list-devices"], capture_output=True, text=True, timeout=6, check=False)
            for line in (proc.stdout + "\n" + proc.stderr).splitlines():
                m = re.search(r"(?:Vulkan|CUDA)\d+:\s*(.+?)\s*\((\d+)\s*MiB", line, re.I)
                if m:
                    name = m.group(1).strip()
                    vram_gb = round(int(m.group(2)) / 1024.0, 1)
                    low = name.lower()
                    vendor = "nvidia" if "nvidia" in low else ("amd" if ("amd" in low or "radeon" in low) else ("intel" if "intel" in low else "other"))
                    cleaned.append({"name": name, "vendor": vendor, "vram_gb": vram_gb})
        except Exception:
            pass
    if cleaned:
        cleaned.sort(key=lambda x: x["vram_gb"], reverse=True)
        return cleaned

    ps = r'''
    $list = @()
    Get-ItemProperty "HKLM:\SYSTEM\ControlSet001\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*" -ErrorAction SilentlyContinue |
      Where-Object { $_.DriverDesc } | ForEach-Object {
        $mem = 0
        if ($_."HardwareInformation.qwMemorySize") { $mem = [int64]$_."HardwareInformation.qwMemorySize" }
        elseif ($_."HardwareInformation.MemorySize" -is [int] -or $_."HardwareInformation.MemorySize" -is [int64]) { $mem = [int64]$_."HardwareInformation.MemorySize" }
        $list += [PSCustomObject]@{ name = $_.DriverDesc; vram_gb = [math]::Round($mem / 1GB, 1) }
      }
    if (-not $list.Count) {
      Get-CimInstance Win32_VideoController | ForEach-Object {
        $list += [PSCustomObject]@{ name = $_.Name; vram_gb = [math]::Round([double]$_.AdapterRAM / 1GB, 1) }
      }
    }
    $list | ConvertTo-Json
    '''
    raw = _run_ps_json(ps)
    gpus = raw if isinstance(raw, list) else ([raw] if isinstance(raw, dict) else [])
    for g in gpus:
        name = str(g.get("name") or "Unknown GPU")
        low = name.lower()
        vendor = "nvidia" if "nvidia" in low else ("amd" if ("amd" in low or "radeon" in low) else ("intel" if "intel" in low else "other"))
        cleaned.append({"name": name, "vendor": vendor, "vram_gb": float(g.get("vram_gb") or 0.0)})
    cleaned.sort(key=lambda x: x["vram_gb"], reverse=True)
    return cleaned

def _detect_drives() -> list[dict]:
    ps = r'''
    Get-Volume | Where-Object { $_.DriveLetter -and $_.DriveType -eq 'Fixed' } |
      Select-Object @{N='drive';E={$_.DriveLetter + ':'}},
                    @{N='fs';E={$_.FileSystem}},
                    @{N='label';E={$_.FileSystemLabel}},
                    @{N='total_gb';E={[math]::Round($_.Size / 1GB, 1)}},
                    @{N='free_gb';E={[math]::Round($_.SizeRemaining / 1GB, 1)}} |
      ConvertTo-Json
    '''
    raw = _run_ps_json(ps)
    drives = raw if isinstance(raw, list) else ([raw] if isinstance(raw, dict) else [])
    if drives:
        return drives
    fallback = []
    for letter in "CDEFGH":
        p = Path(f"{letter}:\\")
        if p.exists():
            total, _, free = shutil.disk_usage(p)
            gb = 1024 ** 3
            fallback.append({"drive": f"{letter}:", "fs": "NTFS", "label": "", "total_gb": round(total / gb, 1), "free_gb": round(free / gb, 1)})
    return fallback

def analyze_hardware() -> dict[str, Any]:
    app_root = Path(__file__).resolve().parents[3]
    cpu = _detect_cpu()
    ram_total, ram_avail = _get_ram_gb()
    gpus = _detect_gpus()
    drives = _detect_drives()
    primary_gpu = gpus[0] if gpus else {"name": "None detected", "vendor": "none", "vram_gb": 0.0}
    vram = primary_gpu["vram_gb"]
    vendor = primary_gpu["vendor"]

    ntfs_drives = [d for d in drives if str(d.get("fs", "")).upper() == "NTFS"]
    non_c = [d for d in ntfs_drives if d.get("drive") != "C:" and (d.get("free_gb") or 0) >= 35]
    best_drive = (sorted(non_c, key=lambda d: d["free_gb"], reverse=True)[0]["drive"]
                  if non_c else (sorted(ntfs_drives, key=lambda d: d["free_gb"], reverse=True)[0]["drive"] if ntfs_drives else app_root.drive))
    max_free_gb = max((float(d.get("free_gb") or 0) for d in ntfs_drives), default=0.0)

    backend_choice = "win-cuda-12.4-x64" if vendor == "nvidia" else ("win-vulkan-x64" if vendor in ("amd", "intel") else "win-cpu-x64")
    backend_label = "CUDA (NVIDIA)" if vendor == "nvidia" else ("Vulkan (AMD / Intel)" if vendor in ("amd", "intel") else "CPU-only")

    blockers: list[str] = []
    if ram_total < 12:
        blockers.append(f"Only {ram_total} GB system RAM detected (minimum 16 GB recommended for local coding LLMs).")
    if max_free_gb < 15:
        blockers.append(f"Largest NTFS drive has only {max_free_gb} GB free (need at least 15-35 GB for models + workspaces).")
    if cpu["physical_cores"] < 4:
        blockers.append(f"Only {cpu['physical_cores']} CPU cores detected (local inference will be very slow).")

    if blockers:
        tier, tier_title = "insufficient", "Insufficient Hardware for Local LLMs"
        summary = "Your PC doesn't have enough RAM, free NTFS storage, or CPU/GPU headroom to run local coding models smoothly."
        models, models_ini, steps = [], "", []
    elif vram >= 12 and ram_total >= 24:
        tier, tier_title = "tier3_workstation", "Tier 3 - Workstation (Full GPU / High-Speed Hybrid)"
        summary = "Plenty of VRAM and RAM to run the full 2-tier Scout + 30B MoE Architect stack at high speed."
        ncmoe = 0 if vram >= 22 else 24
        models = [
            {"role": "Stage 1 Scout", "name": "Qwen3.5-9B-Q4_K_M.gguf", "size_gb": 5.7, "url": "https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/resolve/main/Qwen3.5-9B-Q4_K_M.gguf"},
            {"role": "Stage 2 Architect", "name": "Qwen3-Coder-30B-A3B-Instruct-Q4_K_M.gguf", "size_gb": 18.6, "url": "https://huggingface.co/unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF/resolve/main/Qwen3-Coder-30B-A3B-Instruct-Q4_K_M.gguf"},
        ]
        models_ini = f"""[*]
flash-attn = on
cache-type-k = q8_0
cache-type-v = q8_0
parallel = 1
threads = {cpu['physical_cores']}
batch-size = 1024
ubatch-size = 512
load-on-startup = false

[scout]
model = {app_root}\\models-active\\Qwen3.5-9B-Q4_K_M.gguf
n-gpu-layers = 99
ctx-size = 16384
temp = 0.2

[architect]
model = {app_root}\\models-active\\Qwen3-Coder-30B-A3B-Instruct-Q4_K_M.gguf
n-gpu-layers = 99
n-cpu-moe = {ncmoe}
ctx-size = 32768
temp = 0.2"""
        steps = [
            f"1. Download llama.cpp (*-{backend_choice}.zip) and extract into {app_root}\\engine\\llama-cpp\\.",
            f"2. Download both GGUF models (~24.3 GB total) into {app_root}\\models-active\\.",
            f"3. Save the generated models.ini into {app_root}\\config\\models.ini.",
            "4. Restart via stop-coding-office.bat then start-coding-office.bat.",
        ]
    elif vram >= 6 and ram_total >= 24 and max_free_gb >= 30:
        tier, tier_title = "tier2_hybrid", "Tier 2 - Mid-Range Hybrid (8 GB GPU + 32 GB RAM)"
        summary = "Sweet spot for phase-batched auditing: 9B Scout runs 100% in VRAM, 30B MoE Architect streams routed experts from RAM."
        models = [
            {"role": "Stage 1 Scout", "name": "Qwen3.5-9B-Q4_K_M.gguf", "size_gb": 5.7, "url": "https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/resolve/main/Qwen3.5-9B-Q4_K_M.gguf"},
            {"role": "Stage 2 Architect", "name": "Qwen3-Coder-30B-A3B-Instruct-Q4_K_M.gguf", "size_gb": 18.6, "url": "https://huggingface.co/unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF/resolve/main/Qwen3-Coder-30B-A3B-Instruct-Q4_K_M.gguf"},
        ]
        models_ini = f"""[*]
flash-attn = on
cache-type-k = q8_0
cache-type-v = q8_0
parallel = 1
threads = {cpu['physical_cores']}
batch-size = 1024
ubatch-size = 512
load-on-startup = false

[scout]
model = {app_root}\\models-active\\Qwen3.5-9B-Q4_K_M.gguf
n-gpu-layers = 99
ctx-size = 16384
temp = 0.2

[architect]
model = {app_root}\\models-active\\Qwen3-Coder-30B-A3B-Instruct-Q4_K_M.gguf
n-gpu-layers = 99
n-cpu-moe = 40
ctx-size = 32768
temp = 0.2"""
        steps = [
            f"1. Download llama.cpp (*-{backend_choice}.zip) and extract into {app_root}\\engine\\llama-cpp\\.",
            f"2. Download Qwen3.5-9B (5.7 GB) and Qwen3-Coder-30B-A3B (18.6 GB) into {app_root}\\models-active\\.",
            f"3. Save the generated models.ini into {app_root}\\config\\models.ini.",
            "4. Restart via stop-coding-office.bat then start-coding-office.bat.",
        ]
    else:
        tier, tier_title = "tier1_lightweight", "Tier 1 - Lightweight Single-Model Mode (16 GB RAM / <= 6 GB VRAM)"
        summary = "Uses a single compact 7B coder model for both Scout and Architect to avoid RAM pressure."
        ngl = 99 if vram >= 5 else (20 if vram >= 3 else 0)
        models = [
            {"role": "Scout & Architect (Shared)", "name": "Qwen2.5-Coder-7B-Instruct-Q4_K_M.gguf", "size_gb": 4.7, "url": "https://huggingface.co/bartowski/Qwen2.5-Coder-7B-Instruct-GGUF/resolve/main/Qwen2.5-Coder-7B-Instruct-Q4_K_M.gguf"},
        ]
        models_ini = f"""[*]
flash-attn = on
cache-type-k = q8_0
cache-type-v = q8_0
parallel = 1
threads = {cpu['physical_cores']}
batch-size = 512
ubatch-size = 256
load-on-startup = false

[scout]
model = {app_root}\\models-active\\Qwen2.5-Coder-7B-Instruct-Q4_K_M.gguf
n-gpu-layers = {ngl}
ctx-size = 8192
temp = 0.2

[architect]
model = {app_root}\\models-active\\Qwen2.5-Coder-7B-Instruct-Q4_K_M.gguf
n-gpu-layers = {ngl}
ctx-size = 16384
temp = 0.2"""
        steps = [
            f"1. Download llama.cpp (*-{backend_choice}.zip) and extract into {app_root}\\engine\\llama-cpp\\.",
            f"2. Download Qwen2.5-Coder-7B-Instruct Q4_K_M (4.7 GB) into {app_root}\\models-active\\.",
            f"3. Save the generated single-model models.ini into {app_root}\\config\\models.ini.",
            "4. Restart via stop-coding-office.bat then start-coding-office.bat.",
        ]

    uninstall_commands = (
        f'# 1. Stop any running Coding Office background services\n'
        f'powershell -ExecutionPolicy Bypass -File "{app_root}\\engine\\launcher.ps1" -Action stop\n\n'
        f'# 2. Remove the entire project folder cleanly\n'
        f'Remove-Item -Path "{app_root}" -Recurse -Force'
    )

    return {
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "cpu": cpu,
        "ram": {"total_gb": ram_total, "available_gb": ram_avail},
        "gpus": gpus,
        "primary_gpu": primary_gpu,
        "drives": drives,
        "recommended_drive": best_drive,
        "recommended_backend": backend_label,
        "llama_asset_pattern": f"*-bin-{backend_choice}.zip",
        "tier": tier,
        "tier_title": tier_title,
        "summary": summary,
        "blockers": blockers,
        "recommended_models": models,
        "models_ini": models_ini,
        "setup_steps": steps,
        "uninstall_commands": uninstall_commands,
    }