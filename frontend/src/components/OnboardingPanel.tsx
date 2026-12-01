import { useEffect, useState } from "react";
import { Cpu, HardDrive, Monitor, AlertTriangle, CheckCircle2, Copy, Check, Trash2, Sparkles } from "lucide-react";
import { getOnboarding } from "../api";

export function OnboardingPanel() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [copied, setCopied] = useState("");

  useEffect(() => {
    getOnboarding().then(setData).finally(() => setLoading(false));
  }, []);

  function copyText(label: string, txt: string) {
    navigator.clipboard.writeText(txt);
    setCopied(label);
    setTimeout(() => setCopied(""), 2000);
  }

  if (loading) {
    return <div className="max-w-4xl mx-auto p-10 text-center text-sm text-indigo-600">Scanning CPU, RAM, GPU VRAM &amp; NTFS drives...</div>;
  }
  if (!data) return null;

  const isInsufficient = data.tier === "insufficient";

  return (
    <div className="max-w-4xl mx-auto space-y-5">
      <div className="border-b border-indigo-100 pb-4">
        <h1 className="text-2xl font-bold text-slate-800 flex items-center gap-2">
          <Sparkles className="w-6 h-6 text-indigo-500" /> Hardware Scan &amp; Setup Advisor
        </h1>
        <p className="text-xs text-slate-500 mt-0.5">
          Automatically matches this PC&apos;s hardware to the right local LLM tier, backend, and setup instructions
        </p>
      </div>

      {/* Detected Hardware Strip */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
        <div className="p-4 rounded-2xl bg-sky-50/90 border border-sky-100 space-y-1">
          <div className="text-sky-700 font-semibold flex items-center gap-1.5"><Cpu className="w-4 h-4" /> CPU &amp; RAM</div>
          <div className="font-bold text-slate-800 truncate">{data.cpu.name}</div>
          <div className="text-slate-600">{data.cpu.physical_cores} cores / {data.cpu.logical_threads} threads · <b>{data.ram.total_gb} GB RAM</b></div>
        </div>
        <div className="p-4 rounded-2xl bg-violet-50/90 border border-violet-100 space-y-1">
          <div className="text-violet-700 font-semibold flex items-center gap-1.5"><Monitor className="w-4 h-4" /> Primary GPU</div>
          <div className="font-bold text-slate-800 truncate">{data.primary_gpu.name}</div>
          <div className="text-slate-600"><b>{data.primary_gpu.vram_gb} GB VRAM</b> · Backend: <b>{data.recommended_backend}</b></div>
        </div>
        <div className="p-4 rounded-2xl bg-emerald-50/90 border border-emerald-100 space-y-1">
          <div className="text-emerald-700 font-semibold flex items-center gap-1.5"><HardDrive className="w-4 h-4" /> Recommended Drive</div>
          <div className="font-bold text-slate-800">{data.recommended_drive}\ai-office\</div>
          <div className="text-slate-600">{data.drives.map((d: any) => `${d.drive} (${d.free_gb} GB free)`).join(" · ")}</div>
        </div>
      </div>

      {/* Verdict Banner */}
      <div className={`p-5 rounded-2xl border shadow-xs space-y-2 ${isInsufficient ? "bg-rose-50/90 border-rose-200" : "bg-white/90 border-indigo-100"}`}>
        <div className="flex items-center gap-2 font-bold text-base">
          {isInsufficient ? (
            <AlertTriangle className="w-5 h-5 text-rose-600" />
          ) : (
            <CheckCircle2 className="w-5 h-5 text-emerald-500" />
          )}
          <span className={isInsufficient ? "text-rose-800" : "text-slate-800"}>{data.tier_title}</span>
        </div>
        <p className="text-sm text-slate-600">{data.summary}</p>
        {data.blockers?.length > 0 && (
          <ul className="list-disc ml-5 text-xs text-rose-700 space-y-1 pt-1">
            {data.blockers.map((b: string, i: number) => <li key={i}>{b}</li>)}
          </ul>
        )}
      </div>

      {!isInsufficient ? (
        <>
          {/* Recommended Models */}
          <div className="bg-white/90 border border-indigo-100 rounded-2xl p-5 space-y-3 shadow-xs">
            <h2 className="font-semibold text-sm text-slate-800">Recommended GGUF Models</h2>
            <div className="space-y-2">
              {data.recommended_models.map((m: any) => (
                <div key={m.name} className="p-3 rounded-xl bg-indigo-50/50 border border-indigo-100 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div>
                    <div className="font-semibold text-slate-800">{m.role}: <code className="text-indigo-700">{m.name}</code></div>
                    <div className="text-slate-500">Size: ~{m.size_gb} GB</div>
                  </div>
                  <a href={m.url} target="_blank" rel="noreferrer" className="px-3 py-1.5 rounded-lg bg-white border border-indigo-200 text-indigo-700 hover:bg-indigo-50 font-medium">
                    Download GGUF
                  </a>
                </div>
              ))}
            </div>
          </div>

          {/* Step-by-Step Setup & Tailored models.ini */}
          <div className="bg-white/90 border border-indigo-100 rounded-2xl p-5 space-y-3 shadow-xs">
            <h2 className="font-semibold text-sm text-slate-800">Step-by-Step Setup for This Machine</h2>
            <ol className="space-y-1.5 text-xs text-slate-600">
              {data.setup_steps.map((s: string, i: number) => <li key={i}>{s}</li>)}
            </ol>

            <div className="pt-2">
              <div className="flex items-center justify-between mb-1.5">
                <span className="text-xs font-semibold text-slate-700">Auto-Tuned <code>models.ini</code></span>
                <button
                  onClick={() => copyText("ini", data.models_ini)}
                  className="px-2.5 py-1 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-700 text-xs flex items-center gap-1 cursor-pointer"
                >
                  {copied === "ini" ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                  {copied === "ini" ? "Copied" : "Copy models.ini"}
                </button>
              </div>
              <pre className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-[11px] font-mono text-slate-700 overflow-x-auto">
                {data.models_ini}
              </pre>
            </div>
          </div>
        </>
      ) : (
        /* Honest Exit: Stage-0-Only OR Clean Uninstall */
        <div className="bg-white/90 border border-rose-200 rounded-2xl p-5 space-y-3 shadow-xs">
          <h2 className="font-semibold text-sm text-rose-800 flex items-center gap-2">
            <Trash2 className="w-4 h-4" /> Options When Hardware Doesn&apos;t Have Enough Juice
          </h2>
          <p className="text-xs text-slate-600">
            You can either keep using <b>Stage 0 only</b> (instant 0-LLM AST, SQL, Trivy &amp; Gitleaks scanning), or cleanly uninstall everything in one PowerShell block:
          </p>
          <div className="flex justify-end">
            <button
              onClick={() => copyText("uninstall", data.uninstall_commands)}
              className="px-2.5 py-1 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 text-xs flex items-center gap-1 cursor-pointer"
            >
              {copied === "uninstall" ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
              {copied === "uninstall" ? "Copied" : "Copy Uninstall Commands"}
            </button>
          </div>
          <pre className="p-3.5 rounded-xl bg-rose-50/60 border border-rose-200 text-[11px] font-mono text-rose-900 overflow-x-auto">
            {data.uninstall_commands}
          </pre>
        </div>
      )}
    </div>
  );
}