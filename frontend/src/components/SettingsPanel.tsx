import { useEffect, useState } from "react";
import { Settings, Sparkles, Check, Power, Bomb, Cloud, Cpu, Zap, AlertTriangle } from "lucide-react";
import {
  AgentPreferences, LLMConfig, getLLMConfig, getPreferences,
  nukeApp, saveLLMConfig, savePreferences, shutdownApp, testLLMConfig,
} from "../api";

const PRESETS: Record<string, { label: string; base_url: string; scout: string; architect: string }> = {
  ollama: { label: "Ollama (Local Signed)", base_url: "http://127.0.0.1:11434/v1", scout: "qwen2.5-coder:7b", architect: "qwen2.5-coder:7b" },
  gemini: { label: "Google Gemini (BYOK)", base_url: "https://generativelanguage.googleapis.com/v1beta/openai", scout: "gemini-3.5-flash-lite", architect: "gemini-3-flash-preview" },
  openai: { label: "OpenAI (BYOK)", base_url: "https://api.openai.com/v1", scout: "gpt-4o-mini", architect: "gpt-4o" },
  openrouter: { label: "OpenRouter (BYOK)", base_url: "https://openrouter.ai/api/v1", scout: "qwen/qwen-2.5-coder-32b-instruct", architect: "anthropic/claude-3.5-sonnet" },
  custom: { label: "Custom OpenAI-Compatible", base_url: "", scout: "", architect: "" },
};

export function SettingsPanel() {
  const [prefs, setPrefs] = useState<AgentPreferences>({ include_tldr: true, include_code_fixes: true, tone: "balanced", custom_instructions: "" });
  const [llm, setLlm] = useState<LLMConfig>({ mode: "local", provider_preset: "ollama", base_url: "http://127.0.0.1:11434/v1", api_key: "", scout_model: "qwen2.5-coder:7b", architect_model: "qwen2.5-coder:7b" });
  const [savedToast, setSavedToast] = useState(false);
  const [llmSaved, setLlmSaved] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testRes, setTestRes] = useState<{ ok: boolean; text: string } | null>(null);
  const [powerMsg, setPowerMsg] = useState("");

  useEffect(() => {
    getPreferences().then(setPrefs).catch(() => {});
    getLLMConfig().then(setLlm).catch(() => {});
  }, []);

  function applyPreset(key: LLMConfig["provider_preset"]) {
    const p = PRESETS[key];
    setLlm((prev) => {
      const pkeys = { ...(prev.provider_keys || {}), [prev.provider_preset]: prev.api_key };
      return {
        ...prev,
        provider_preset: key,
        provider_keys: pkeys,
        api_key: key === "ollama" ? "" : (pkeys[key] || ""),
        base_url: p.base_url || (key === "custom" ? "" : prev.base_url),
        scout_model: p.scout || prev.scout_model,
        architect_model: p.architect || prev.architect_model,
      };
    });
  }

  async function handleSaveLLM(e: React.FormEvent) {
    e.preventDefault();
    const updated = await saveLLMConfig(llm);
    setLlm(updated);
    setLlmSaved(true);
    setTimeout(() => setLlmSaved(false), 2500);
  }

  async function handleTestLLM() {
    setTesting(true); setTestRes(null);
    try {
      const r = await testLLMConfig(llm);
      setTestRes(r.ok ? { ok: true, text: `Connected in ${r.latency_ms}ms (reply: "${r.reply}")` } : { ok: false, text: r.error || "Connection failed" });
    } catch (e: any) {
      setTestRes({ ok: false, text: e?.message || "Connection test failed" });
    } finally { setTesting(false); }
  }

  async function handleSavePrefs(e: React.FormEvent) {
    e.preventDefault();
    const updated = await savePreferences(prefs);
    setPrefs(updated);
    setSavedToast(true);
    setTimeout(() => setSavedToast(false), 2500);
  }

  async function handleShutdown() {
    if (!window.confirm("Shut down Local Coding Office (LLM Router, Backend & Frontend)?")) return;
    await shutdownApp();
    setPowerMsg("Coding Office is shutting down... You can close this browser tab.");
  }

  async function handleWipeShutdown() {
    const c = window.prompt("Shut down and wipe all saved audits, chats, and settings? Type WIPE to confirm:");
    if (c?.trim().toUpperCase() !== "WIPE") return;
    await nukeApp();
    setPowerMsg("All session data wiped and services shut down.");
  }

  return (
    <div className="max-w-4xl mx-auto space-y-5">
      <div className="border-b border-indigo-100 pb-4">
        <h1 className="text-2xl font-bold text-slate-800 flex items-center gap-2"><Settings className="w-6 h-6 text-indigo-500" /> Settings &amp; Personalization</h1>
        <p className="text-xs text-slate-500 mt-0.5">Choose Local llama.cpp or External API / Ollama (BYOK), customize reports, or manage power.</p>
      </div>

      {powerMsg && <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 text-amber-900 text-sm font-medium">{powerMsg}</div>}

      {/* LLM Engine & BYOK Fallback Card */}
      <form onSubmit={handleSaveLLM} className="bg-white/95 border border-indigo-100 rounded-2xl p-5 space-y-4 shadow-xs">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 font-semibold text-sm text-slate-800">
            {llm.mode === "local" ? <Cpu className="w-4 h-4 text-emerald-500" /> : <Cloud className="w-4 h-4 text-amber-500" />}
            AI Engine Mode (Local Offline vs. BYOK Cloud / Ollama Fallback)
          </div>
          {llmSaved && <span className="text-xs text-emerald-600 font-medium flex items-center gap-1"><Check className="w-3.5 h-3.5" /> Saved!</span>}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
          <button type="button" onClick={() => setLlm({ ...llm, mode: "local" })} className={`p-3.5 rounded-xl border text-left transition ${llm.mode === "local" ? "bg-emerald-50 border-emerald-300 ring-1 ring-emerald-200" : "bg-slate-50 border-slate-200 hover:bg-white"}`}>
            <div className="font-semibold text-slate-800 flex items-center gap-1.5"><Cpu className="w-4 h-4 text-emerald-600" /> 100% Local (llama.cpp)</div>
            <div className="text-slate-500 mt-0.5">Zero network calls. Best on 8+ GB GPU desktops.</div>
          </button>
          <button type="button" onClick={() => setLlm({ ...llm, mode: "external" })} className={`p-3.5 rounded-xl border text-left transition ${llm.mode === "external" ? "bg-amber-50 border-amber-300 ring-1 ring-amber-200" : "bg-slate-50 border-slate-200 hover:bg-white"}`}>
            <div className="font-semibold text-slate-800 flex items-center gap-1.5"><Cloud className="w-4 h-4 text-amber-600" /> External API / Ollama Fallback (BYOK)</div>
            <div className="text-slate-500 mt-0.5">Zero CPU load on thin laptops; supports Ollama, Gemini, OpenAI, OpenRouter.</div>
          </button>
        </div>

        {llm.mode === "external" && (
          <div className="space-y-3 pt-1">
            <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <span><strong>Privacy Notice:</strong> When using a cloud API endpoint, code snippets and summaries are sent to that provider. Use <strong>Ollama</strong> (<code>127.0.0.1:11434</code>) to stay 100% offline while bypassing Windows Smart App Control.</span>
            </div>

            <div className="flex flex-wrap gap-2">
              {(Object.keys(PRESETS) as LLMConfig["provider_preset"][]).map((k) => (
                <button key={k} type="button" onClick={() => applyPreset(k)} className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${llm.provider_preset === k ? "bg-indigo-600 text-white border-indigo-600" : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"}`}>
                  {PRESETS[k].label}
                </button>
              ))}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              <div>
                <label className="font-medium text-slate-600">OpenAI-Compatible Base URL</label>
                <input value={llm.base_url} onChange={(e) => setLlm({ ...llm, base_url: e.target.value })} placeholder="https://api.openai.com/v1" className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 font-mono text-slate-800" />
              </div>
              <div>
                <label className="font-medium text-slate-600">{llm.provider_preset === "ollama" ? "API Key (not needed for local Ollama)" : `${PRESETS[llm.provider_preset]?.label || "Provider"} API Key`}</label>
                <input type="password" value={llm.api_key} onChange={(e) => setLlm({ ...llm, api_key: e.target.value, provider_keys: { ...(llm.provider_keys || {}), [llm.provider_preset]: e.target.value } })} placeholder="sk-... / AIza..." className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 font-mono text-slate-800" />
              </div>
              <div>
                <label className="font-medium text-slate-600">Fast Model (Stage 1 Scout)</label>
                <input value={llm.scout_model} onChange={(e) => setLlm({ ...llm, scout_model: e.target.value })} className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 font-mono text-slate-800" />
              </div>
              <div>
                <label className="font-medium text-slate-600">Deep Model (Stage 2 Architect &amp; Q&amp;A)</label>
                <input value={llm.architect_model} onChange={(e) => setLlm({ ...llm, architect_model: e.target.value })} className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 font-mono text-slate-800" />
              </div>
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          <button type="button" onClick={handleTestLLM} disabled={testing} className="px-3.5 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-medium flex items-center gap-1.5">
            <Zap className="w-3.5 h-3.5 text-amber-500" /> {testing ? "Testing..." : "Test Connection"}
          </button>
          <button type="submit" className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium shadow-xs">
            Save Engine Mode
          </button>
        </div>
        {testRes && <div className={`text-xs px-3 py-2 rounded-xl border ${testRes.ok ? "bg-emerald-50 border-emerald-200 text-emerald-700" : "bg-rose-50 border-rose-200 text-rose-700"}`}>{testRes.text}</div>}
      </form>

      {/* Agent Personalization Card */}
      <form onSubmit={handleSavePrefs} className="bg-white/90 border border-indigo-100 rounded-2xl p-5 space-y-4 shadow-xs">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 font-semibold text-sm text-slate-800"><Sparkles className="w-4 h-4 text-violet-500" /> Agent Personalization</div>
          {savedToast && <span className="text-xs text-emerald-600 font-medium flex items-center gap-1"><Check className="w-3.5 h-3.5" /> Saved!</span>}
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <label className="flex items-center gap-2.5 p-3 rounded-xl bg-violet-50/60 border border-violet-100 cursor-pointer"><input type="checkbox" checked={prefs.include_tldr} onChange={(e) => setPrefs({ ...prefs, include_tldr: e.target.checked })} className="accent-indigo-500 w-4 h-4" /><span className="font-medium text-slate-700">Always start with a <b>TL;DR</b></span></label>
          <label className="flex items-center gap-2.5 p-3 rounded-xl bg-sky-50/60 border border-sky-100 cursor-pointer"><input type="checkbox" checked={prefs.include_code_fixes} onChange={(e) => setPrefs({ ...prefs, include_code_fixes: e.target.checked })} className="accent-indigo-500 w-4 h-4" /><span className="font-medium text-slate-700">Include before/after code fixes</span></label>
          <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/80 flex items-center justify-between gap-2">
            <span className="font-medium text-slate-600 pl-1">Style:</span>
            <select value={prefs.tone} onChange={(e) => setPrefs({ ...prefs, tone: e.target.value as AgentPreferences["tone"] })} className="bg-white border border-indigo-200 rounded-lg px-2.5 py-1 text-slate-700">
              <option value="concise">Concise &amp; Direct</option>
              <option value="balanced">Balanced (Default)</option>
              <option value="mentor">Deep-Dive Mentor</option>
            </select>
          </div>
        </div>
        <textarea rows={3} value={prefs.custom_instructions} onChange={(e) => setPrefs({ ...prefs, custom_instructions: e.target.value })} placeholder="Custom instructions (stack focus, priorities, language)..." className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-800" />
        <div className="flex justify-end"><button type="submit" className="px-4 py-2 rounded-xl bg-indigo-500 hover:bg-indigo-400 text-white text-xs font-medium shadow-xs">Save Preferences</button></div>
      </form>

      {/* Power Controls */}
      <div className="bg-rose-50/60 border border-rose-200 rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="font-semibold text-sm text-rose-900">Power &amp; Session Controls</h2>
          <p className="text-xs text-rose-700/80 mt-0.5">Shut down background servers, or shut down and wipe all local session data.</p>
        </div>
        <div className="flex items-center gap-2.5">
          <button onClick={handleShutdown} className="px-4 py-2 rounded-xl bg-white hover:bg-amber-50 border border-amber-300 text-amber-800 text-xs font-semibold flex items-center gap-1.5"><Power className="w-3.5 h-3.5" /> Shut Down App</button>
          <button onClick={handleWipeShutdown} className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-semibold flex items-center gap-1.5"><Bomb className="w-3.5 h-3.5" /> Shut Down &amp; Wipe Data</button>
        </div>
      </div>
    </div>
  );
}