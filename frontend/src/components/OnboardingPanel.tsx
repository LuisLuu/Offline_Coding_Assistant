import React, { useEffect, useState } from "react";
import {
  AlertTriangle, Check, CheckCircle2, Copy, Cpu, Download, ExternalLink,
  HardDrive, Play, RefreshCw, Save, ShieldCheck, Sparkles, Trash2, XCircle,
} from "lucide-react";
import { getOnboarding, restartRouter, saveModelsIni } from "../api";

export const OnboardingPanel: React.FC = () => {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copiedIni, setCopiedIni] = useState(false);
  const [savingIni, setSavingIni] = useState(false);
  const [startingRouter, setStartingRouter] = useState(false);
  const [actionMsg, setActionMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  const load = async (silent = false) => {
    if (!silent) setLoading(true);
    else setChecking(true);
    setError(null);
    try { setData(await getOnboarding()); }
    catch (e: any) { setError(e?.message || "Failed to scan hardware"); }
    finally { setLoading(false); setChecking(false); }
  };
  useEffect(() => { load(false); }, []);

  const handleCopyIni = () => {
    if (!data?.models_ini) return;
    navigator.clipboard.writeText(data.models_ini);
    setCopiedIni(true);
    setTimeout(() => setCopiedIni(false), 2000);
  };

  const handleSaveIni = async () => {
    if (!data?.models_ini) return;
    setSavingIni(true); setActionMsg(null);
    try {
      const res = await saveModelsIni(data.models_ini);
      setActionMsg({ kind: "ok", text: `Saved clean UTF-8 config to ${res.path}` });
      await load(true);
    } catch (e: any) {
      setActionMsg({ kind: "err", text: e?.message || "Failed to save models.ini" });
    } finally { setSavingIni(false); }
  };

  const handleRestartRouter = async () => {
    setStartingRouter(true); setActionMsg(null);
    try {
      const res = await restartRouter();
      setActionMsg(res.ok ? { kind: "ok", text: "LLM Router is online on port 8081." } : { kind: "err", text: res.router?.error || "Router did not respond on port 8081." });
      await load(true);
    } catch (e: any) {
      setActionMsg({ kind: "err", text: e?.message || "Failed to start LLM Router" });
    } finally { setStartingRouter(false); }
  };

  if (loading) return <div className="max-w-5xl mx-auto p-8 text-slate-600 flex items-center gap-3"><RefreshCw className="w-5 h-5 animate-spin text-indigo-500" />Scanning local hardware and running pre-flight checks...</div>;
  if (error || !data) return <div className="max-w-5xl mx-auto p-8"><div className="bg-rose-50 border border-rose-200 rounded-2xl p-5 text-rose-700">{error || "Unable to load Advisor."}</div></div>;

  const pf = data.preflight || {};
  const warnings: { level: string; title: string; detail: string }[] = pf.warnings || [];
  const modelChecks: any[] = pf.model_checks || [];
  const allModelsOk = modelChecks.length > 0 && modelChecks.every((m) => m.status === "ok");
  const allCoreReady = pf.llama_server_found && pf.models_ini_found && allModelsOk && pf.router_online && warnings.every((w) => w.level !== "error");
  const installRoot = pf.install_root || "your project folder";
  const assetHint = data.llama_asset_pattern || "*-bin-win-vulkan-x64.zip";
  return (
    <div className="max-w-5xl mx-auto p-6 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-800 flex items-center gap-2"><Sparkles className="w-6 h-6 text-indigo-500" />Hardware Scan &amp; Setup Advisor</h1>
          <p className="text-sm text-slate-500 mt-1">Matches this PC to the right local LLM tier and verifies every file before you run an audit.</p>
        </div>
        <button onClick={() => load(true)} disabled={checking} className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-white border border-slate-200 text-slate-700 text-sm font-medium hover:bg-slate-50 shadow-sm">
          <RefreshCw className={`w-4 h-4 ${checking ? "animate-spin text-indigo-500" : ""}`} />{checking ? "Checking..." : "Re-Check Setup"}
        </button>
      </div>

      <div className="bg-white/95 border border-slate-200 rounded-2xl p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-slate-800 flex items-center gap-2"><ShieldCheck className="w-5 h-5 text-indigo-500" />Live Setup Pre-Flight Checklist</h2>
          {allCoreReady ? <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200"><CheckCircle2 className="w-3.5 h-3.5" /> Ready to Audit</span> : <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-amber-50 text-amber-700 border border-amber-200"><AlertTriangle className="w-3.5 h-3.5" /> Action Needed</span>}
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/70 flex items-start gap-3">
            {pf.llama_server_found ? <CheckCircle2 className="w-5 h-5 text-emerald-500 shrink-0 mt-0.5" /> : <XCircle className="w-5 h-5 text-rose-500 shrink-0 mt-0.5" />}
            <div className="text-xs space-y-1 min-w-0">
              <div className="font-semibold text-slate-800">1. llama.cpp Engine (llama-server.exe)</div>
              {pf.llama_server_found ? <div className="text-emerald-700 truncate" title={pf.llama_server_path}>Found: {pf.llama_server_path}</div> : <div className="text-slate-600">Missing. Download <code className="px-1 bg-white rounded border">{assetHint}</code> into <code className="px-1 bg-white rounded border">{installRoot}\engine\llama-cpp\</code>.</div>}
            </div>
          </div>
          <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/70 flex items-start gap-3">
            {allModelsOk ? <CheckCircle2 className="w-5 h-5 text-emerald-500 shrink-0 mt-0.5" /> : <XCircle className="w-5 h-5 text-rose-500 shrink-0 mt-0.5" />}
            <div className="text-xs space-y-1 min-w-0">
              <div className="font-semibold text-slate-800">2. Verified GGUF Model Files</div>
              <ul className="space-y-0.5">{modelChecks.map((m: any) => (<li key={m.name} className="flex items-center gap-1.5 text-slate-700"><span className={`w-2 h-2 rounded-full shrink-0 ${m.status === "ok" ? "bg-emerald-500" : m.status === "missing" ? "bg-slate-400" : "bg-rose-500"}`} /><span className="truncate font-mono text-[11px]">{m.name}</span><span className="text-slate-500 shrink-0">{m.status === "ok" ? `(${m.actual_gb} GB)` : `(${m.status})`}</span></li>))}</ul>
            </div>
          </div>
          <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/70 flex items-start gap-3">
            {pf.models_ini_found && (!pf.stale_ini_paths || pf.stale_ini_paths.length === 0) ? <CheckCircle2 className="w-5 h-5 text-emerald-500 shrink-0 mt-0.5" /> : <AlertTriangle className="w-5 h-5 text-amber-500 shrink-0 mt-0.5" />}
            <div className="text-xs space-y-1 min-w-0">
              <div className="font-semibold text-slate-800">3. Auto-Tuned config\models.ini</div>
              <div className="text-slate-600">{pf.models_ini_found ? (pf.stale_ini_paths?.length ? "Paths outdated. Click Save models.ini below." : "Saved with valid paths.") : "Not saved yet. Click Save models.ini below."}</div>
            </div>
          </div>
          <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/70 flex items-start gap-3">
            {pf.router_online ? <CheckCircle2 className="w-5 h-5 text-emerald-500 shrink-0 mt-0.5" /> : <XCircle className="w-5 h-5 text-rose-500 shrink-0 mt-0.5" />}
            <div className="text-xs space-y-1 min-w-0">
              <div className="font-semibold text-slate-800">4. Local LLM Router (127.0.0.1:8081)</div>
              {pf.router_online ? <div className="text-emerald-700">Online ({(pf.router_models || []).map((m: any) => m.id).join(", ") || "ready"})</div> : <div className="text-slate-600">Offline. Click Start / Restart LLM Router below.</div>}
            </div>
          </div>
        </div>

        {warnings.length > 0 && (<div className="space-y-2 pt-1">{warnings.map((w, i) => (<div key={i} className={`p-3 rounded-xl border text-xs flex items-start gap-2.5 ${w.level === "error" ? "bg-rose-50 border-rose-200 text-rose-800" : "bg-amber-50 border-amber-200 text-amber-800"}`}><AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" /><div><div className="font-semibold">{w.title}</div><div className="opacity-90 mt-0.5">{w.detail}</div></div></div>))}</div>)}

        <div className="flex flex-wrap items-center gap-2.5 pt-1">
          <button onClick={handleSaveIni} disabled={savingIni} className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700 disabled:opacity-50 shadow-sm"><Save className="w-4 h-4" />{savingIni ? "Saving..." : "Save models.ini Automatically"}</button>
          <button onClick={handleRestartRouter} disabled={startingRouter || !pf.llama_server_found} className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-50 shadow-sm"><Play className="w-4 h-4" />{startingRouter ? "Starting Router..." : "Start / Restart LLM Router"}</button>
          <span className="text-xs text-slate-500 ml-auto">Optional Scanners: Trivy {pf.trivy_found ? "OK" : "Off"} &middot; Gitleaks {pf.gitleaks_found ? "OK" : "Off"}</span>
        </div>
        {actionMsg && <div className={`text-xs px-3.5 py-2 rounded-xl border ${actionMsg.kind === "ok" ? "bg-emerald-50 border-emerald-200 text-emerald-700" : "bg-rose-50 border-rose-200 text-rose-700"}`}>{actionMsg.text}</div>}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-sky-50/70 border border-sky-100 rounded-2xl p-4"><div className="text-xs font-semibold text-sky-700 flex items-center gap-1.5"><Cpu className="w-4 h-4" /> CPU &amp; RAM</div><div className="font-bold text-slate-800 mt-1 text-sm">{data.cpu?.name}</div><div className="text-xs text-slate-600 mt-0.5">{data.cpu?.physical_cores} cores / {data.cpu?.logical_threads} threads &middot; <strong>{data.ram?.total_gb} GB RAM</strong></div></div>
        <div className="bg-violet-50/70 border border-violet-100 rounded-2xl p-4"><div className="text-xs font-semibold text-violet-700">Primary GPU</div><div className="font-bold text-slate-800 mt-1 text-sm">{data.primary_gpu?.name || "Integrated / CPU"}</div><div className="text-xs text-slate-600 mt-0.5"><strong>{data.primary_gpu?.vram_gb ?? 0} GB VRAM</strong> &middot; <strong>{data.recommended_backend}</strong></div></div>
        <div className="bg-emerald-50/70 border border-emerald-100 rounded-2xl p-4"><div className="text-xs font-semibold text-emerald-700 flex items-center gap-1.5"><HardDrive className="w-4 h-4" /> Install Location</div><div className="font-bold text-slate-800 mt-1 text-xs font-mono break-all">{installRoot}</div><div className="text-xs text-slate-600 mt-0.5">Recommended drive: <strong>{data.recommended_drive}</strong></div></div>
      </div>

      <div className="bg-white/90 border border-slate-200 rounded-2xl p-5 shadow-sm"><div className="font-bold text-slate-800 flex items-center gap-2"><CheckCircle2 className="w-5 h-5 text-emerald-500" />{data.tier_title}</div><p className="text-sm text-slate-600 mt-1">{data.summary}</p></div>

      <div className="bg-white/90 border border-slate-200 rounded-2xl p-5 shadow-sm space-y-4">
        <h2 className="text-base font-semibold text-slate-800">Downloads for This Machine</h2>
        <div className="p-4 rounded-xl bg-indigo-50/60 border border-indigo-100 flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1 max-w-2xl">
            <div className="text-sm font-semibold text-slate-800">Step 1: Download llama.cpp (<code className="text-indigo-700">{assetHint}</code>)</div>
            <div className="text-xs text-slate-600">Pick <code className="bg-white px-1 rounded border">{assetHint}</code> (skip <code>cudart-*</code>, <code>ubuntu</code>, <code>macos</code>, <code>arm64</code>) and extract into <code className="bg-white px-1 rounded border">{installRoot}\engine\llama-cpp\</code>.</div>
          </div>
          <a href="https://github.com/ggml-org/llama.cpp/releases" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white border border-indigo-200 text-indigo-700 text-xs font-semibold hover:bg-indigo-50">Open Releases <ExternalLink className="w-3.5 h-3.5" /></a>
        </div>
        <div className="space-y-2.5">
          {(data.recommended_models || []).map((m: any) => (
            <div key={m.name} className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/60 flex flex-wrap items-center justify-between gap-3">
              <div><div className="text-sm font-medium text-slate-800">{m.role}: <code className="text-indigo-700 font-semibold">{m.name}</code></div><div className="text-xs text-slate-500 mt-0.5">Expected size: ~{m.size_gb} GB</div></div>
              <a href={m.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white border border-slate-200 text-indigo-700 text-xs font-semibold hover:bg-indigo-50"><Download className="w-3.5 h-3.5" /> Download GGUF</a>
            </div>
          ))}
        </div>
        <div className="pt-2 space-y-2">
          <div className="flex items-center justify-between"><div className="text-xs font-semibold text-slate-600">Step 3: Auto-Tuned <code>config\models.ini</code></div><button onClick={handleCopyIni} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-100 text-slate-700 text-xs font-medium hover:bg-slate-200">{copiedIni ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}{copiedIni ? "Copied" : "Copy"}</button></div>
          <pre className="p-3.5 rounded-xl bg-slate-900 text-slate-100 text-xs overflow-x-auto font-mono">{data.models_ini}</pre>
        </div>
      </div>

      {data.uninstall_commands && (<details className="bg-white/80 border border-slate-200 rounded-2xl p-4"><summary className="text-xs font-semibold text-slate-600 cursor-pointer flex items-center gap-1.5"><Trash2 className="w-3.5 h-3.5 text-slate-400" /> Clean Uninstall Commands</summary><pre className="mt-3 p-3 rounded-xl bg-slate-900 text-slate-200 text-xs overflow-x-auto font-mono">{data.uninstall_commands}</pre></details>)}
    </div>
  );
};