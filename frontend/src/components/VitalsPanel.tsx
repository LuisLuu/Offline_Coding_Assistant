import { useEffect, useState } from "react";
import { Activity, Cpu, HardDrive, RefreshCw, ShieldCheck, PowerOff } from "lucide-react";
import { getVitals, SystemVitals, unloadModel } from "../api";

export function VitalsPanel() {
  const [vitals, setVitals] = useState<SystemVitals | null>(null);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);

  async function load() {
    setLoading(true);
    setErr("");
    try {
      setVitals(await getVitals());
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
    const timer = setInterval(load, 8000);
    return () => clearInterval(timer);
  }, []);

  async function handleUnload(modelId: string) {
    await unloadModel(modelId);
    load();
  }

  return (
    <div className="max-w-4xl mx-auto space-y-5">
      <div className="flex items-center justify-between border-b border-indigo-100 pb-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-800 flex items-center gap-2">
            <Activity className="w-6 h-6 text-indigo-500" /> System Vitals
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Live health for Vulkan LLM Router, Stage 0 scanners, and 3-tier storage (C: / D: / F:)
          </p>
        </div>
        <button
          onClick={load}
          disabled={loading}
          className="px-3.5 py-2 rounded-xl bg-white hover:bg-indigo-50 border border-indigo-200 text-xs font-medium text-indigo-700 flex items-center gap-1.5 cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
        </button>
      </div>

      {err && <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm">{err}</div>}

      {vitals && (
        <>
          <div className="bg-white/90 border border-indigo-100 rounded-2xl p-5 space-y-3 shadow-xs">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 font-semibold text-sm text-slate-800">
                <Cpu className="w-4 h-4 text-indigo-500" /> Vulkan LLM Router ({vitals.llm_router.url})
              </div>
              <span
                className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                  vitals.llm_router.online ? "bg-emerald-100 text-emerald-700" : "bg-rose-100 text-rose-700"
                }`}
              >
                {vitals.llm_router.online ? "Online" : "Offline"}
              </span>
            </div>

            {vitals.llm_router.error && (
              <p className="text-xs text-rose-600 font-mono bg-rose-50 p-2 rounded-lg">{vitals.llm_router.error}</p>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {vitals.llm_router.models.map((m) => (
                <div key={m.id} className="p-3 rounded-xl bg-indigo-50/50 border border-indigo-100 flex items-center justify-between">
                  <div>
                    <div className="font-semibold text-sm text-slate-800">{m.id}</div>
                    <div className="text-xs text-slate-500">Status: <span className="font-medium text-indigo-700">{m.status}</span></div>
                  </div>
                  <button
                    onClick={() => handleUnload(m.id)}
                    className="px-2.5 py-1.5 rounded-lg bg-white hover:bg-rose-50 border border-slate-200 text-xs text-slate-600 hover:text-rose-700 flex items-center gap-1 cursor-pointer"
                    title="Unload model to free RX 6600 VRAM"
                  >
                    <PowerOff className="w-3.5 h-3.5" /> Unload
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-white/90 border border-indigo-100 rounded-2xl p-5 space-y-3 shadow-xs">
            <div className="flex items-center gap-2 font-semibold text-sm text-slate-800">
              <HardDrive className="w-4 h-4 text-sky-500" /> 3-Tier Storage Health
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {vitals.storage.map((d) => (
                <div key={d.drive} className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-800">{d.drive}</span>
                    <span className="text-[11px] text-slate-500">{d.role}</span>
                  </div>
                  {d.present ? (
                    <>
                      <div className="w-full h-2 bg-slate-200 rounded-full overflow-hidden">
                        <div
                          className={`h-full rounded-full ${
                            (d.used_pct || 0) > 85 ? "bg-rose-400" : d.drive === "D:" ? "bg-indigo-400" : "bg-sky-400"
                          }`}
                          style={{ width: `${d.used_pct}%` }}
                        />
                      </div>
                      <div className="text-xs text-slate-600 flex justify-between">
                        <span>{d.free_gb} GB free</span>
                        <span>{d.total_gb} GB total</span>
                      </div>
                    </>
                  ) : (
                    <div className="text-xs text-slate-400">Drive not mounted</div>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="bg-white/90 border border-indigo-100 rounded-2xl p-5 space-y-2.5 shadow-xs">
              <div className="flex items-center gap-2 font-semibold text-sm text-slate-800">
                <ShieldCheck className="w-4 h-4 text-emerald-500" /> Stage 0 Scanners
              </div>
              <div className="flex gap-3 text-xs">
                <span className={`px-3 py-1 rounded-lg font-medium ${vitals.scanners.trivy ? "bg-emerald-50 text-emerald-700 border border-emerald-200" : "bg-rose-50 text-rose-700"}`}>
                  Trivy: {vitals.scanners.trivy ? "Ready" : "Missing"}
                </span>
                <span className={`px-3 py-1 rounded-lg font-medium ${vitals.scanners.gitleaks ? "bg-emerald-50 text-emerald-700 border border-emerald-200" : "bg-rose-50 text-rose-700"}`}>
                  Gitleaks: {vitals.scanners.gitleaks ? "Ready" : "Missing"}
                </span>
              </div>
            </div>

            <div className="bg-white/90 border border-indigo-100 rounded-2xl p-5 space-y-2.5 shadow-xs">
              <div className="font-semibold text-sm text-slate-800">Audit Database Summary</div>
              <div className="flex gap-3 text-xs">
                <span className="px-2.5 py-1 rounded-lg bg-slate-100 text-slate-700">Total: <b>{vitals.audits.total}</b></span>
                <span className="px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-700">Done: <b>{vitals.audits.completed}</b></span>
                <span className="px-2.5 py-1 rounded-lg bg-rose-50 text-rose-700">Failed: <b>{vitals.audits.failed}</b></span>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}