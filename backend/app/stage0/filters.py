from __future__ import annotations
from pathlib import Path

IGNORE_DIRS = {
    "node_modules", ".git", "dist", "build", ".next", ".nuxt", ".svelte-kit",
    "coverage", ".cache", ".turbo", ".venv", "venv", "__pycache__", "out",
}
IGNORE_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg", ".pdf",
    ".zip", ".tar", ".gz", ".7z", ".exe", ".dll", ".so", ".dylib",
    ".woff", ".woff2", ".ttf", ".eot", ".mp4", ".mp3", ".gguf", ".bin", ".map",
}
MAX_FILE_BYTES = 512 * 1024  # 512 KB cap to skip minified bundles

def iter_project_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for p in root.rglob("*"):
        if any(part in IGNORE_DIRS for part in p.relative_to(root).parts):
            continue
        if not p.is_file():
            continue
        if p.suffix.lower() in IGNORE_EXTS:
            continue
        try:
            if p.stat().st_size > MAX_FILE_BYTES:
                continue
        except OSError:
            continue
        files.append(p)
    return sorted(files)