import { useRef, useState } from "react";
import { FolderOpen, UploadCloud } from "lucide-react";
import { collectDroppedFiles, filterFileList, FilteredFile } from "../utils/folderFilter";

interface Props {
  onStartUpload: (files: FilteredFile[]) => void;
  busy: boolean;
}

export function DropZone({ onStartUpload, busy }: Props) {
  const [dragOver, setDragOver] = useState(false);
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
    <div className="max-w-3xl mx-auto mt-16 space-y-6">
      <div className="text-center space-y-2">
        <h1 className="text-3xl font-bold text-slate-800 tracking-tight">Local Coding Office</h1>
        <p className="text-sm text-slate-500">
          100% local read-and-answer audit · Stage 0 AST/SQL/CVE → Stage 1 Scout (9B GPU) → Stage 2 Architect (30B MoE)
        </p>
      </div>

      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        className={`border-2 border-dashed rounded-2xl p-12 text-center transition shadow-sm ${
          dragOver
            ? "border-indigo-400 bg-indigo-50/80"
            : "border-indigo-200 bg-white/85 hover:border-indigo-300"
        }`}
      >
        <div className="w-16 h-16 mx-auto mb-4 rounded-2xl bg-indigo-50 flex items-center justify-center">
          <UploadCloud className="w-9 h-9 text-indigo-500" />
        </div>
        <p className="text-base font-semibold text-slate-700">
          Drag &amp; drop a project folder or <code className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-600">.zip</code> here
        </p>
        <p className="text-xs text-slate-500 mt-1.5">
          Automatically strips <code>node_modules/</code>, <code>.git/</code>, <code>dist/</code>, <code>.next/</code> &amp; binaries before upload
        </p>
        <div className="flex justify-center gap-3 mt-6">
          <button
            disabled={busy}
            onClick={() => folderRef.current?.click()}
            className="px-5 py-2.5 text-sm font-medium rounded-xl bg-indigo-500 hover:bg-indigo-400 text-white flex items-center gap-2 cursor-pointer shadow-xs transition"
          >
            <FolderOpen className="w-4 h-4" /> Pick Folder
          </button>
          <button
            disabled={busy}
            onClick={() => zipRef.current?.click()}
            className="px-5 py-2.5 text-sm font-medium rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200/80 cursor-pointer transition"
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
        {statusNote && <p className="text-xs text-indigo-600 font-medium mt-4">{statusNote}</p>}
      </div>
    </div>
  );
}