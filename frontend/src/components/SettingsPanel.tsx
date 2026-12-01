import { useEffect, useState } from "react";
import { Settings, Sparkles, Check, Power, Bomb } from "lucide-react";
import { AgentPreferences, getPreferences, nukeApp, savePreferences, shutdownApp } from "../api";

export function SettingsPanel() {
  const [prefs, setPrefs] = useState<AgentPreferences>({
    include_tldr: true,
    include_code_fixes: true,
    tone: "balanced",
    custom_instructions: "",
  });
  const [savedToast, setSavedToast] = useState(false);
  const [powerMsg, setPowerMsg] = useState("");

  useEffect(() => {
    getPreferences().then(setPrefs).catch(() => {});
  }, []);

  async function handleSavePrefs(e: React.FormEvent) {
    e.preventDefault();
    const updated = await savePreferences(prefs);
    setPrefs(updated);
    setSavedToast(true);
    setTimeout(() => setSavedToast(false), 2500);
  }

  async function handleShutdown() {
    if (!window.confirm("Shut down Local Coding Office (LLM Router, Backend & Frontend) and free GPU VRAM?")) return;
    await shutdownApp();
    setPowerMsg("Coding Office is shutting down... You can close this browser tab.");
  }

  async function handleWipeShutdown() {
    const confirmText = window.prompt(
      "This will shut down all services and wipe all saved audits, Q&A chats, preferences, and staged uploads (your app and GGUF models stay intact).\n\nType WIPE to confirm:"
    );
    if (confirmText?.trim().toUpperCase() !== "WIPE") return;
    await nukeApp();
    setPowerMsg("All session data, chats, and preferences wiped. Services shut down — you can close this tab.");
  }

  return (
    <div className="max-w-4xl mx-auto space-y-5">
      <div className="border-b border-indigo-100 pb-4">
        <h1 className="text-2xl font-bold text-slate-800 flex items-center gap-2">
          <Settings className="w-6 h-6 text-indigo-500" /> Settings &amp; Personalization
        </h1>
        <p className="text-xs text-slate-500 mt-0.5">
          Customize how your local Architect writes reports and Q&amp;A answers, or manage session power &amp; reset
        </p>
      </div>

      {powerMsg && (
        <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 text-amber-900 text-sm font-medium">
          {powerMsg}
        </div>
      )}

      {/* Agent Personalization Card */}
      <form onSubmit={handleSavePrefs} className="bg-white/90 border border-indigo-100 rounded-2xl p-5 space-y-4 shadow-xs">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 font-semibold text-sm text-slate-800">
            <Sparkles className="w-4 h-4 text-violet-500" /> Agent Personalization (Applies to Reports &amp; Q&amp;A)
          </div>
          {savedToast && (
            <span className="text-xs text-emerald-600 font-medium flex items-center gap-1">
              <Check className="w-3.5 h-3.5" /> Saved!
            </span>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <label className="flex items-center gap-2.5 p-3 rounded-xl bg-violet-50/60 border border-violet-100 cursor-pointer">
            <input
              type="checkbox"
              checked={prefs.include_tldr}
              onChange={(e) => setPrefs({ ...prefs, include_tldr: e.target.checked })}
              className="accent-indigo-500 w-4 h-4"
            />
            <span className="font-medium text-slate-700">Always start with a <b>TL;DR</b></span>
          </label>

          <label className="flex items-center gap-2.5 p-3 rounded-xl bg-sky-50/60 border border-sky-100 cursor-pointer">
            <input
              type="checkbox"
              checked={prefs.include_code_fixes}
              onChange={(e) => setPrefs({ ...prefs, include_code_fixes: e.target.checked })}
              className="accent-indigo-500 w-4 h-4"
            />
            <span className="font-medium text-slate-700">Include before/after code fixes</span>
          </label>

          <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/80 flex items-center justify-between gap-2">
            <span className="font-medium text-slate-600 pl-1">Style:</span>
            <select
              value={prefs.tone}
              onChange={(e) => setPrefs({ ...prefs, tone: e.target.value as AgentPreferences["tone"] })}
              className="bg-white border border-indigo-200 rounded-lg px-2.5 py-1 text-slate-700"
            >
              <option value="concise">Concise &amp; Direct</option>
              <option value="balanced">Balanced (Default)</option>
              <option value="mentor">Deep-Dive Mentor</option>
            </select>
          </div>
        </div>

        <div className="space-y-1.5">
          <label className="text-xs font-medium text-slate-600">
            Personal Instructions (role, stack preferences, language, priorities)
          </label>
          <textarea
            rows={4}
            value={prefs.custom_instructions}
            onChange={(e) => setPrefs({ ...prefs, custom_instructions: e.target.value })}
            placeholder="e.g., Focus on PostgreSQL indexing and Node/Express security. Highlight quick wins first and keep explanations practical."
            className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-800 focus:outline-none focus:border-indigo-400 focus:bg-white"
          />
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            className="px-4 py-2 rounded-xl bg-indigo-500 hover:bg-indigo-400 text-white text-xs font-medium cursor-pointer shadow-xs"
          >
            Save Preferences
          </button>
        </div>
      </form>

      {/* Power & Session Controls */}
      <div className="bg-rose-50/60 border border-rose-200 rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="font-semibold text-sm text-rose-900">Power &amp; Session Controls</h2>
          <p className="text-xs text-rose-700/80 mt-0.5">
            Shut down all background servers to free VRAM, or shut down and wipe all audits, chats, and preferences.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <button
            onClick={handleShutdown}
            className="px-4 py-2 rounded-xl bg-white hover:bg-amber-50 border border-amber-300 text-amber-800 text-xs font-semibold flex items-center gap-1.5 cursor-pointer shadow-2xs"
          >
            <Power className="w-3.5 h-3.5" /> Shut Down App
          </button>
          <button
            onClick={handleWipeShutdown}
            className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer shadow-xs"
          >
            <Bomb className="w-3.5 h-3.5" /> Shut Down &amp; Wipe Data
          </button>
        </div>
      </div>
    </div>
  );
}