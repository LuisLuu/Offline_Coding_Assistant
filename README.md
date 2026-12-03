# Local Coding Office (V1)

A 100% local, offline-first, read-only **JavaScript / TypeScript + SQL** repository auditor powered by native Windows `llama.cpp` (Vulkan / CUDA) - zero cloud APIs, zero Docker required.

## Quick Start (Windows 10 / 11)
1. **Clone to a local NTFS folder (outside OneDrive/Dropbox):**
   `git clone https://github.com/YOUR_HANDLE/Offline_Coding_Assistant.git D:\Offline_Coding_Assistant`
2. **First-time setup:** Double-click `setup.bat` (installs `backend\.venv` + `frontend\node_modules` and opens `http://127.0.0.1:5173`).
3. **Complete the Live Pre-Flight Checklist** in **Hardware & Setup Advisor**:
   - Download the Windows `llama.cpp` zip shown in the Advisor (skip `cudart-*`, `ubuntu`, `macos`, `arm64`) and extract into `engine\llama-cpp\`.
   - Download the recommended `.gguf` file(s) into `models-active\` (wait until downloads finish completely).
   - Click **Save models.ini Automatically** (writes clean UTF-8 `config\models.ini`).
   - Click **Start / Restart LLM Router** (brings port `8081` online).
4. **Daily use:** `start-coding-office.bat` / `stop-coding-office.bat`.