import { useRef, useState } from "react";
import { FolderOpen, MessageSquare, Sparkles, UploadCloud } from "lucide-react";
import { collectDroppedFiles, filterFileList, FilteredFile } from "../utils/folderFilter";

const ALL_REPORTS = ["START_HERE.md", "ARCHITECTURE.md", "SECURITY.md", "IMPROVEMENTS.md"];

interface Props {
  onStartUpload: (files: FilteredFile[], selectedReports: string[]) => void;
  busy: boolean;
}

export function DropZone({ onStartUpload, busy }: Props) {
  const [dragOver, setDragOver] = useState(false);
  const [statusNote, setStatusNote] = useState("");
  const [selectedReports, setSelectedReports] = useState<string[]>([]);
  const folderRef = useRef<HTMLInputElement>(null);
  const zipRef = useRef<HTMLInputElement>(null);

  function toggleReport(name: string) {
    setSelectedReports((prev) =>
      prev.includes(name) ? prev.filter((r) => r !== name) : [...prev, name]
    );
  }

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
    setStatusNote(`Indexing ${kept.length} filtered files...`);
    onStartUpload(kept, selectedReports);
  }

  return (
    <div className="max-w-3xl mx-auto mt-10 space-y-5">
      <div className="text-center space-y-2">
        <h1 className="text-3xl font-bold text-slate-800 tracking-tight">Local Coding Office</h1>
        <p className="text-sm text-slate-500">
          Fast Stage 0 AST/SQL/Syntax index (&lt;1s) &rarr; Instant Q&amp;A or optional deep Markdown reports
        </p>
      </div>

      {/* Report Toggles Card */}
      <div className="bg-white/90 border border-indigo-100 rounded-2xl p-4 shadow-xs space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="text-xs font-semibold text-slate-700 flex items-center gap-1.5">
            <Sparkles className="w-4 h-4 text-indigo-500" />
            Optional Reports on Import (leave unchecked for instant Q&amp;A)
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setSelectedReports([])}
              className={`px-2.5 py-1 rounded-lg text-[11px] font-medium border ${selectedReports.length === 0 ? "bg-emerald-50 text-emerald-700 border-emerald-200" : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"}`}
            >
              <MessageSquare className="w-3 h-3 inline mr-1" />Quick Chat Only
            </button>
            <button
              type="button"
              onClick={() => setSelectedReports(ALL_REPORTS)}
              className={`px-2.5 py-1 rounded-lg text-[11px] font-medium border ${selectedReports.length === ALL_REPORTS.length ? "bg-indigo-50 text-indigo-700 border-indigo-200" : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"}`}
            >
              Select All 4
            </button>
          </div>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
          {ALL_REPORTS.map((r) => {
            const on = selectedReports.includes(r);
            return (
              <button
                key={r}
                type="button"
                onClick={() => toggleReport(r)}
                className={`px-3 py-2 rounded-xl text-xs font-medium border text-left transition flex items-center justify-between ${
                  on ? "bg-indigo-600 text-white border-indigo-600 shadow-2xs" : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-white"
                }`}
              >
                <span className="truncate">{r.replace(".md", "")}</span>
                <span className={`text-[10px] font-bold ${on ? "text-indigo-100" : "text-slate-400"}`}>{on ? "ON" : "OFF"}</span>
              </button>
            );
          })}
        </div>
        <p className="text-[11px] text-slate-500">
          {selectedReports.length === 0
            ? "Quick Chat Mode: Stage 0 indexes your repo in ~1s and opens Q&A immediately. You can still generate any .md report later with one click."
            : `Will auto-generate ${selectedReports.join(", ")} after Stage 0 indexing.`}
        </p>
      </div>

      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        className={`border-2 border-dashed rounded-2xl p-10 text-center transition shadow-sm ${
          dragOver ? "border-indigo-400 bg-indigo-50/80" : "border-indigo-200 bg-white/85 hover:border-indigo-300"
        }`}
      >
        <div className="w-14 h-14 mx-auto mb-3 rounded-2xl bg-indigo-50 flex items-center justify-center">
          <UploadCloud className="w-8 h-8 text-indigo-500" />
        </div>
        <p className="text-base font-semibold text-slate-700">
          Drag &amp; drop a project folder or <code className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-600">.zip</code> here
        </p>
        <p className="text-xs text-slate-500 mt-1">
          Automatically strips <code>node_modules/</code>, <code>.git/</code>, <code>dist/</code>, <code>.next/</code> &amp; binaries locally
        </p>
        <div className="flex justify-center gap-3 mt-5">
          <button disabled={busy} onClick={() => folderRef.current?.click()} className="px-5 py-2.5 text-sm font-medium rounded-xl bg-indigo-500 hover:bg-indigo-400 text-white flex items-center gap-2 cursor-pointer shadow-xs transition">
            <FolderOpen className="w-4 h-4" /> Pick Folder
          </button>
          <button disabled={busy} onClick={() => zipRef.current?.click()} className="px-5 py-2.5 text-sm font-medium rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200/80 cursor-pointer transition">
            Pick .zip
          </button>
        </div>
        <input ref={folderRef} type="file" className="hidden" {...({ webkitdirectory: "", directory: "" } as any)} onChange={(e) => { if (!e.target.files) return; const kept = filterFileList(e.target.files); if (kept.length) onStartUpload(kept, selectedReports); }} />
        <input ref={zipRef} type="file" accept=".zip" className="hidden" onChange={(e) => { if (!e.target.files) return; const kept = filterFileList(e.target.files); if (kept.length) onStartUpload(kept, selectedReports); }} />
        {statusNote && <p className="text-xs text-indigo-600 font-medium mt-4">{statusNote}</p>}
      </div>
    </div>
  );
}