import { useRef, useState } from "react";
import { FolderOpen, UploadCloud, Play } from "lucide-react";
import { collectDroppedFiles, filterFileList, FilteredFile } from "../utils/folderFilter";

interface Props {
  onStartLocal: (path: string) => void;
  onStartUpload: (files: FilteredFile[]) => void;
  busy: boolean;
}

export function DropZone({ onStartLocal, onStartUpload, busy }: Props) {
  const [dragOver, setDragOver] = useState(false);
  const [localPath, setLocalPath] = useState("D:\\ai-office\\workspaces\\sample-repo");
  const [statusNote, setStatusNote] = useState("");
  const folderRef = useRef<HTMLInputElement>(null);
  const zipRef = useRef<HTMLInputElement>(null);

  async function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    setDragOver(false);
    if (busy) return;
    setStatusNote("Filtering node_modules, .git, dist & binaries locally...");
    const kept = await collectDroppedFiles(e.dataTransfer);
    if (!kept.length) {
      setStatusNote("No indexable source files found.");
      return;
    }
    setStatusNote(`Uploading ${kept.length} filtered files...`);
    onStartUpload(kept);
  }

  return (
    <div className="max-w-3xl mx-auto mt-10 space-y-6">
      <div className="text-center space-y-2">
        <h1 className="text-3xl font-bold text-slate-800 tracking-tight">Local Coding Office</h1>
        <p className="text-sm text-slate-500">
          100% local read-and-answer audit · Stage 0 AST/SQL/CVE → Stage 1 Scout (9B GPU) → Stage 2 Architect (30B MoE)
        </p>
      </div>

      {/* Drag & Drop Zone */}
      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        className={`border-2 border-dashed rounded-2xl p-10 text-center transition shadow-sm ${
          dragOver
            ? "border-indigo-400 bg-indigo-50/80"
            : "border-indigo-200 bg-white/80 hover:border-indigo-300"
        }`}
      >
        <div className="w-14 h-14 mx-auto mb-3 rounded-2xl bg-indigo-50 flex items-center justify-center">
          <UploadCloud className="w-8 h-8 text-indigo-500" />
        </div>
        <p className="text-base font-semibold text-slate-700">
          Drag &amp; drop a project folder or <code className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-600">.zip</code> here
        </p>
        <p className="text-xs text-slate-500 mt-1.5">
          Automatically strips <code>node_modules/</code>, <code>.git/</code>, <code>dist/</code>, <code>.next/</code> &amp; binaries before upload
        </p>
        <div className="flex justify-center gap-3 mt-5">
          <button
            disabled={busy}
            onClick={() => folderRef.current?.click()}
            className="px-4 py-2 text-sm font-medium rounded-xl bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200/80 flex items-center gap-2 cursor-pointer transition"
          >
            <FolderOpen className="w-4 h-4" /> Pick Folder
          </button>
          <button
            disabled={busy}
            onClick={() => zipRef.current?.click()}
            className="px-4 py-2 text-sm font-medium rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200/80 cursor-pointer transition"
          >
            Pick .zip
          </button>
        </div>
        <input
          ref={folderRef}
          type="file"
          className="hidden"
          {...({ webkitdirectory: "", directory: "" } as any)}
          onChange={(e) => {
            if (!e.target.files) return;
            const kept = filterFileList(e.target.files);
            if (kept.length) onStartUpload(kept);
          }}
        />
        <input
          ref={zipRef}
          type="file"
          accept=".zip"
          className="hidden"
          onChange={(e) => {
            if (!e.target.files) return;
            const kept = filterFileList(e.target.files);
            if (kept.length) onStartUpload(kept);
          }}
        />
        {statusNote && <p className="text-xs text-indigo-600 font-medium mt-3">{statusNote}</p>}
      </div>

      {/* Zero-Copy Local Folder Path */}
      <div className="bg-white/85 border border-indigo-100 rounded-2xl p-5 space-y-3 shadow-sm">
        <label className="text-xs font-semibold uppercase tracking-wider text-slate-500">
          Or Zero-Copy Local Folder Path (Instant Scan on D: / Local Disk)
        </label>
        <div className="flex gap-2">
          <input
            value={localPath}
            onChange={(e) => setLocalPath(e.target.value)}
            placeholder="D:\projects\my-fullstack-app"
            className="flex-1 px-3.5 py-2 rounded-xl bg-slate-50 border border-slate-200 text-sm text-slate-800 focus:outline-none focus:border-indigo-400 focus:bg-white transition"
          />
          <button
            disabled={busy || !localPath.trim()}
            onClick={() => onStartLocal(localPath.trim())}
            className="px-5 py-2 rounded-xl bg-indigo-500 hover:bg-indigo-400 disabled:opacity-50 text-sm font-medium text-white flex items-center gap-2 cursor-pointer shadow-xs transition"
          >
            <Play className="w-4 h-4" /> Audit
          </button>
        </div>
      </div>
    </div>
  );
}