import { BookOpen, Layers, MousePointerClick, Cpu, ShieldCheck } from "lucide-react";

export function GuidePanel() {
  return (
    <div className="max-w-4xl mx-auto space-y-5">
      <div className="border-b border-indigo-100 pb-4">
        <h1 className="text-2xl font-bold text-slate-800 flex items-center gap-2">
          <BookOpen className="w-6 h-6 text-indigo-500" /> User Guide &amp; How It Works
        </h1>
        <p className="text-xs text-slate-500 mt-0.5">
          Everything this local coding office does, what each button controls, and how to get the best results
        </p>
      </div>

      {/* 3-Stage Pipeline */}
      <div className="bg-white/90 border border-indigo-100 rounded-2xl p-5 space-y-3 shadow-xs">
        <h2 className="font-semibold text-sm text-slate-800 flex items-center gap-2">
          <Layers className="w-4 h-4 text-indigo-500" /> How the 3-Stage Local Audit Pipeline Works
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <div className="p-3.5 rounded-xl bg-sky-50/80 border border-sky-100 space-y-1">
            <div className="font-bold text-sky-900">Stage 0 — Deterministic Recon</div>
            <p className="text-slate-600 leading-relaxed">
              Runs in seconds with <b>0 LLMs</b>. Scans manifests, Tree-sitter JS/TS AST &amp; routes, <code>sqlglot</code> SQL tables/anti-patterns, Trivy CVEs, and Gitleaks secrets into <code>project_dossier.json</code>.
            </p>
          </div>
          <div className="p-3.5 rounded-xl bg-violet-50/80 border border-violet-100 space-y-1">
            <div className="font-bold text-violet-900">Stage 1 — Fast GPU Scout</div>
            <p className="text-slate-600 leading-relaxed">
              Loads <b>Qwen3.5-9B</b> 100% into VRAM to summarize key routes/modules and triage scanner findings, then <b>explicitly unloads</b> to keep VRAM clean.
            </p>
          </div>
          <div className="p-3.5 rounded-xl bg-emerald-50/80 border border-emerald-100 space-y-1">
            <div className="font-bold text-emerald-900">Stage 2 — Deep MoE Architect</div>
            <p className="text-slate-600 leading-relaxed">
              Loads <b>Qwen3-Coder-30B-A3B</b> (hybrid GPU + RAM) to write <code>START_HERE.md</code>, <code>ARCHITECTURE.md</code> (Mermaid), <code>SECURITY.md</code>, and <code>IMPROVEMENTS.md</code>.
            </p>
          </div>
        </div>
      </div>

      {/* Button & Controls Reference */}
      <div className="bg-white/90 border border-indigo-100 rounded-2xl p-5 space-y-3 shadow-xs">
        <h2 className="font-semibold text-sm text-slate-800 flex items-center gap-2">
          <MousePointerClick className="w-4 h-4 text-violet-500" /> What Each Button &amp; Section Does
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs text-slate-600">
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/70 space-y-1.5">
            <div className="font-semibold text-slate-800">Workspace &amp; Project Controls</div>
            <ul className="list-disc ml-4 space-y-1">
              <li><b>+ (New Audit):</b> Drag &amp; drop a folder/<code>.zip</code> (strips <code>node_modules</code> &amp; <code>.git</code> locally) or paste a local disk path for instant zero-copy scanning.</li>
              <li><b>Pencil / Trash (Sidebar):</b> Rename or delete any saved audit record (original local project folders are never deleted).</li>
              <li><b>Re-run:</b> Re-audits the project from scratch using your latest personalization preferences.</li>
              <li><b>Export .zip:</b> Downloads all 4 Markdown reports + <code>project_dossier.json</code> as a backup archive.</li>
              <li><b>Compact / Show Header:</b> Collapses the project KPI strip so Q&amp;A and reports expand to full height.</li>
            </ul>
          </div>
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/70 space-y-1.5">
            <div className="font-semibold text-slate-800">Q&amp;A, Vitals &amp; Settings</div>
            <ul className="list-disc ml-4 space-y-1">
              <li><b>Pin file (Q&amp;A):</b> Attach up to 4 exact source/SQL files so the AI reads them verbatim before answering.</li>
              <li><b>Stop (Q&amp;A):</b> Immediately cancels a live streaming response without refreshing the page.</li>
              <li><b>System Vitals:</b> Live LLM Router status, one-click <b>Unload</b> to free VRAM, scanner health, and 3-tier drive bars.</li>
              <li><b>Hardware &amp; Setup Advisor:</b> Scans CPU, RAM, GPU VRAM &amp; NTFS drives and generates a tailored <code>models.ini</code>.</li>
              <li><b>Settings &amp; Preferences:</b> Toggle <b>TL;DR</b>, code fixes, tone, custom rules, <b>Shut Down App</b>, or <b>Shut Down &amp; Wipe Data</b>.</li>
            </ul>
          </div>
        </div>
      </div>

      {/* Model Picker & Privacy */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
        <div className="bg-white/90 border border-indigo-100 rounded-2xl p-5 space-y-2 shadow-xs">
          <h2 className="font-semibold text-sm text-slate-800 flex items-center gap-2">
            <Cpu className="w-4 h-4 text-sky-500" /> Choosing a Model in Q&amp;A
          </h2>
          <p className="text-slate-600 leading-relaxed">
            Use <b>Architect (30B MoE)</b> for fast, direct answers (~17 t/s), deep refactors, and security fixes. Use <b>Scout (9B GPU)</b> when you want to watch a step-by-step collapsible <b>Reasoning Log</b>.
          </p>
        </div>

        <div className="bg-white/90 border border-indigo-100 rounded-2xl p-5 space-y-2 shadow-xs">
          <h2 className="font-semibold text-sm text-slate-800 flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-emerald-500" /> 100% Local &amp; Read-Only Guarantee
          </h2>
          <p className="text-slate-600 leading-relaxed">
            V1 never mutates your source code, never executes project scripts, and never sends code to cloud APIs. All weights, chats, and SQLite data stay strictly on your local hot drive.
          </p>
        </div>
      </div>
    </div>
  );
}