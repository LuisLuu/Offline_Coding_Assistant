const IGNORE_DIRS = new Set([
  "node_modules", ".git", "dist", "build", ".next", ".nuxt",
  "coverage", ".cache", ".turbo", ".venv", "venv", "__pycache__", "out",
]);
const IGNORE_EXTS = new Set([
  ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg", ".pdf",
  ".exe", ".dll", ".so", ".dylib", ".woff", ".woff2", ".ttf",
  ".mp4", ".mp3", ".gguf", ".bin", ".map",
]);
const MAX_BYTES = 512 * 1024;

export interface FilteredFile {
  file: File;
  relPath: string;
}

export function shouldKeep(relPath: string, size: number): boolean {
  const norm = relPath.replace(/\\/g, "/");
  if (norm.toLowerCase().endsWith(".zip")) return true;
  const parts = norm.split("/");
  if (parts.some((p) => IGNORE_DIRS.has(p))) return false;
  const dot = norm.lastIndexOf(".");
  if (dot >= 0 && IGNORE_EXTS.has(norm.slice(dot).toLowerCase())) return false;
  return size <= MAX_BYTES;
}

async function walkEntry(entry: any, prefix = ""): Promise<FilteredFile[]> {
  if (entry.isFile) {
    const file: File = await new Promise((res, rej) => entry.file(res, rej));
    const relPath = prefix ? `${prefix}/${entry.name}` : entry.name;
    return shouldKeep(relPath, file.size) ? [{ file, relPath }] : [];
  }
  if (entry.isDirectory) {
    if (IGNORE_DIRS.has(entry.name)) return [];
    const reader = entry.createReader();
    const out: FilteredFile[] = [];
    const nextPrefix = prefix ? `${prefix}/${entry.name}` : entry.name;
    while (true) {
      const batch: any[] = await new Promise((res, rej) => reader.readEntries(res, rej));
      if (!batch.length) break;
      for (const child of batch) {
        out.push(...(await walkEntry(child, nextPrefix)));
      }
    }
    return out;
  }
  return [];
}

export async function collectDroppedFiles(dt: DataTransfer): Promise<FilteredFile[]> {
  const items = Array.from(dt.items || []);
  const results: FilteredFile[] = [];
  for (const item of items) {
    const entry = (item as any).webkitGetAsEntry?.();
    if (entry) {
      results.push(...(await walkEntry(entry)));
    } else {
      const f = item.getAsFile();
      if (f && shouldKeep(f.name, f.size)) results.push({ file: f, relPath: f.name });
    }
  }
  return results;
}

export function filterFileList(list: FileList): FilteredFile[] {
  const out: FilteredFile[] = [];
  for (const f of Array.from(list)) {
    const relPath = (f as any).webkitRelativePath || f.name;
    if (shouldKeep(relPath, f.size)) out.push({ file: f, relPath });
  }
  return out;
}