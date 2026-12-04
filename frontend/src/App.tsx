import { useEffect, useState } from "react";
import {
  Plus, Download, ShieldAlert, Database, FileCode, MessageSquare,
  Loader2, CheckCircle2, Activity, Trash2, Pencil, RotateCw, Check, X, Settings,
  ChevronUp, ChevronDown, BookOpen, PanelLeftClose, PanelLeftOpen
} from "lucide-react";
import {
  API_BASE, AuditDetail, AuditSummary, deleteAudit, getAudit,
  generateReport, getVitals, listAudits, renameAudit, rerunAudit, startUploadAudit, syncAuditFiles
} from "./api";
import { DropZone } from "./components/DropZone";
import { filterFileList } from "./utils/folderFilter";
import { MarkdownView } from "./components/MarkdownView";
import { QAPanel } from "./components/QAPanel";
import { VitalsPanel } from "./components/VitalsPanel";
import { OnboardingPanel } from "./components/OnboardingPanel";
import { SettingsPanel } from "./components/SettingsPanel";
import { GuidePanel } from "./components/GuidePanel";
import { DossierInspector } from "./components/DossierInspector";
import { FilteredFile } from "./utils/folderFilter";

const REPORT_TABS = ["START_HERE.md", "ARCHITECTURE.md", "SECURITY.md", "IMPROVEMENTS.md", "Q&A", "DOSSIER"];

export function App() {
  const [audits, setAudits] = useState<AuditSummary[]>([]);
  const [active, setActive] = useState<AuditDetail | null>(null);
  const [view, setView] = useState<"dropzone" | "audit" | "vitals" | "onboarding" | "guide" | "settings">("dropzone");
  const [tab, setTab] = useState<string>("START_HERE.md");
  const [headerCollapsed, setHeaderCollapsed] = useState(false);
  const [genReportBusy, setGenReportBusy] = useState<string | null>(null);
  const [syncMsg, setSyncMsg] = useState<string>("");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [logs, setLogs] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [llmOnline, setLlmOnline] = useState<boolean | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");

  async function refreshList() {
    try { setAudits(await listAudits()); } catch {}
  }

  async function checkLlm() {
    try {
      const v = await getVitals();
      setLlmOnline(v.llm_router.online);
    } catch {
      setLlmOnline(false);
    }
  }

  useEffect(() => {
    refreshList();
    checkLlm();
    const t = setInterval(checkLlm, 12000);
    return () => clearInterval(t);
  }, []);

  function watchAudit(id: string) {
    setLogs([]);
    setBusy(true);
    const es = new EventSource(`${API_BASE}/api/audits/${id}/events`);
    es.onmessage = async (ev) => {
      const data = JSON.parse(ev.data);
      setLogs((prev) => [...prev, data.message]);
      if (data.event === "stage0_done" || data.event === "stage2_report") {
        setActive(await getAudit(id));
      }
      if (data.event === "done" || data.event === "error") {
        es.close();
        setBusy(false);
        setActive(await getAudit(id));
        refreshList();
      }
    };
    es.onerror = () => { es.close(); setBusy(false); };
  }

  async function handleUpload(files: FilteredFile[], selectedReports: string[] = []) {
    setError("");
    try {
      const { audit_id } = await startUploadAudit(files, selectedReports);
      if (selectedReports.length === 0) { setTab("Q&A"); setHeaderCollapsed(true); }
      setActive(await getAudit(audit_id));
      setView("audit");
      setTab("START_HERE.md");
      watchAudit(audit_id);
      refreshList();
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function selectAudit(id: string) {
    setError("");
    setLogs([]);
    const detail = await getAudit(id);
    setActive(detail);
    setView("audit");
    setTab("START_HERE.md");
    if (detail.status === "running") watchAudit(id);
  }

  async function handleDelete(id: string, name: string, e?: React.MouseEvent) {
    e?.stopPropagation();
    if (!window.confirm(`Delete audit "${name}"? (Original local project files are never deleted.)`)) return;
    await deleteAudit(id);
    if (active?.id === id) {
      setActive(null);
      setView("dropzone");
    }
    refreshList();
  }

  
  async function handleGenerateSingleReport(reportName: string) {
    if (!active) return;
    setGenReportBusy(reportName);
    try {
      await generateReport(active.id, reportName);
      setActive(await getAudit(active.id));
    } catch (e: any) {
      alert(e?.message || "Failed to generate report");
    } finally {
      setGenReportBusy(null);
    }
  }

  async function handleSyncFolder(fileList: FileList | null) {
    if (!active || !fileList) return;
    const kept = filterFileList(fileList);
    if (!kept.length) return;
    setSyncMsg("Syncing updated files...");
    try {
      const res = await syncAuditFiles(active.id, kept);
      setActive(await getAudit(active.id));
      setSyncMsg(`Synced ${res.files_indexed} files in ${res.duration_seconds}s (Q&A updated!)`);
      setTimeout(() => setSyncMsg(""), 4000);
    } catch (e: any) {
      setSyncMsg(`Sync failed: ${e?.message || e}`);
    }
  }

  async function handleRerun(id: string) {
    setError("");
    try {
      await rerunAudit(id);
      setActive(await getAudit(id));
      setView("audit");
      setTab("START_HERE.md");
      watchAudit(id);
      refreshList();
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function saveRename(id: string) {
    if (!editName.trim()) { setEditingId(null); return; }
    await renameAudit(id, editName.trim());
    setEditingId(null);
    if (active?.id === id) setActive({ ...active, project_name: editName.trim() });
    refreshList();
  }

  return (
    <div className="flex h-screen overflow-hidden">
      {/* Collapsible Soft Pastel Sidebar */}
      {sidebarOpen && (
        <aside className="w-72 shrink-0 bg-white/80 backdrop-blur border-r border-indigo-100 flex flex-col">
          <div className="p-4 border-b border-indigo-100 flex items-center justify-between">
            <span className="font-bold text-sm tracking-wide text-indigo-600">CODING OFFICE V1</span>
            <div className="flex items-center gap-1.5">
              <button
                onClick={() => { setActive(null); setLogs([]); setView("dropzone"); }}
                className="p-1.5 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-600 border border-indigo-200/70 cursor-pointer transition"
                title="New Audit"
              >
                <Plus className="w-4 h-4" />
              </button>
              <button
                onClick={() => setSidebarOpen(false)}
                className="p-1.5 rounded-lg bg-slate-50 hover:bg-indigo-50 text-slate-500 hover:text-indigo-600 border border-slate-200/70 cursor-pointer transition"
                title="Hide sidebar for maximum space"
              >
                <PanelLeftClose className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-2.5 space-y-1.5">
            {audits.map((a) => (
              <div
                key={a.id}
                onClick={() => editingId !== a.id && selectAudit(a.id)}
                className={`group w-full text-left px-3 py-2.5 rounded-xl text-xs transition cursor-pointer ${
                  view === "audit" && active?.id === a.id
                    ? "bg-indigo-100/80 border border-indigo-200 text-indigo-950 shadow-2xs"
                    : "hover:bg-indigo-50/70 text-slate-600 border border-transparent"
                }`}
              >
                {editingId === a.id ? (
                  <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                    <input
                      autoFocus
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                      onKeyDown={(e) => e.key === "Enter" && saveRename(a.id)}
                      className="flex-1 min-w-0 px-2 py-0.5 rounded bg-white border border-indigo-300 text-xs text-slate-800"
                    />
                    <button onClick={() => saveRename(a.id)} className="p-1 text-emerald-600 hover:bg-emerald-50 rounded cursor-pointer"><Check className="w-3.5 h-3.5" /></button>
                    <button onClick={() => setEditingId(null)} className="p-1 text-slate-400 hover:bg-slate-100 rounded cursor-pointer"><X className="w-3.5 h-3.5" /></button>
                  </div>
                ) : (
                  <div className="flex items-center justify-between gap-1">
                    <div className="font-semibold truncate">{a.project_name}</div>
                    <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition">
                      <button
                        onClick={(e) => { e.stopPropagation(); setEditingId(a.id); setEditName(a.project_name); }}
                        className="p-1 rounded hover:bg-white text-slate-500 hover:text-indigo-600 cursor-pointer"
                        title="Rename"
                      >
                        <Pencil className="w-3 h-3" />
                      </button>
                      <button
                        onClick={(e) => handleDelete(a.id, a.project_name, e)}
                        className="p-1 rounded hover:bg-white text-slate-500 hover:text-rose-600 cursor-pointer"
                        title="Delete Audit"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                  </div>
                )}
                <div className="flex items-center justify-between text-[11px] text-slate-400 mt-0.5">
                  <span className={a.status === "completed" ? "text-emerald-600 font-medium" : a.status === "failed" ? "text-rose-500 font-medium" : "text-indigo-500"}>
                    {a.status}
                  </span>
                  <span>{a.id.slice(0, 6)}</span>
                </div>
              </div>
            ))}
          </div>

          {/* Bottom Navigation: System Vitals -> Hardware -> Guide -> Settings */}
          <div className="p-3 border-t border-indigo-100 space-y-1.5">
            <button
              onClick={() => setView("vitals")}
              className={`w-full px-3 py-2 rounded-xl text-xs font-medium flex items-center justify-between cursor-pointer transition ${
                view === "vitals" ? "bg-indigo-500 text-white shadow-xs" : "bg-indigo-50/70 hover:bg-indigo-100/80 text-indigo-800"
              }`}
            >
              <span className="flex items-center gap-2"><Activity className="w-4 h-4" /> System Vitals</span>
              <span className="flex items-center gap-1.5 text-[11px]">
                <span className={`w-2 h-2 rounded-full ${llmOnline ? "bg-emerald-400" : "bg-rose-400"}`} />
                {llmOnline ? "LLM OK" : "LLM Off"}
              </span>
            </button>

            <button
              onClick={() => setView("onboarding")}
              className={`w-full px-3 py-2 rounded-xl text-xs font-medium flex items-center gap-2 cursor-pointer transition ${
                view === "onboarding" ? "bg-indigo-500 text-white shadow-xs" : "bg-violet-50/70 hover:bg-violet-100/80 text-violet-800"
              }`}
            >
              <FileCode className="w-4 h-4" /> Hardware &amp; Setup Advisor
            </button>

            <button
              onClick={() => setView("guide")}
              className={`w-full px-3 py-2 rounded-xl text-xs font-medium flex items-center gap-2 cursor-pointer transition ${
                view === "guide" ? "bg-indigo-500 text-white shadow-xs" : "bg-emerald-50/70 hover:bg-emerald-100/80 text-emerald-900"
              }`}
            >
              <BookOpen className="w-4 h-4" /> User Guide &amp; Help
            </button>

            <button
              onClick={() => setView("settings")}
              className={`w-full px-3 py-2 rounded-xl text-xs font-medium flex items-center gap-2 cursor-pointer transition ${
                view === "settings" ? "bg-indigo-500 text-white shadow-xs" : "bg-sky-50/70 hover:bg-sky-100/80 text-sky-900"
              }`}
            >
              <Settings className="w-4 h-4" /> Settings &amp; Preferences
            </button>
          </div>
        </aside>
      )}

      {/* Main Workspace */}
      <main className="flex-1 overflow-y-auto p-5">
        {!sidebarOpen && (
          <button
            onClick={() => setSidebarOpen(true)}
            className="mb-3 px-3 py-1.5 rounded-xl bg-white/90 hover:bg-indigo-50 border border-indigo-200 text-indigo-700 text-xs font-medium inline-flex items-center gap-1.5 shadow-2xs cursor-pointer"
          >
            <PanelLeftOpen className="w-4 h-4" /> Show Menu
          </button>
        )}

        {error && (
          <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm">{error}</div>
        )}

        {view === "guide" ? (
          <GuidePanel />
        ) : view === "settings" ? (
          <SettingsPanel />
        ) : view === "onboarding" ? (
          <OnboardingPanel />
        ) : view === "vitals" ? (
          <VitalsPanel />
        ) : view === "dropzone" || !active ? (
          <DropZone onStartUpload={handleUpload} busy={busy} />
        ) : (
          <div className={`${sidebarOpen ? "max-w-5xl" : "max-w-none"} mx-auto space-y-4 transition-all`}>
            {!headerCollapsed && (
              <>
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-indigo-100 pb-4">
                  <div>
                    <h1 className="text-2xl font-bold text-slate-800">{active.project_name}</h1>
                    <p className="text-xs text-slate-500 font-mono mt-0.5">{active.repo_path}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      disabled={busy}
                      onClick={() => handleRerun(active.id)}
                      className="px-3 py-2 rounded-xl bg-indigo-50 hover:bg-indigo-100 border border-indigo-200 text-xs font-medium text-indigo-700 flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                    >
                      <RotateCw className="w-3.5 h-3.5" /> Re-run
                    </button>
                    <label className="px-3 py-1.5 text-xs font-medium rounded-xl bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 flex items-center gap-1.5 cursor-pointer transition">
                      Sync Files
                      <input type="file" className="hidden" {...({ webkitdirectory: "", directory: "" } as any)} onChange={(e) => handleSyncFolder(e.target.files)} />
                    </label>
                    <a
                      href={`${API_BASE}/api/audits/${active.id}/export`}
                      className="px-3 py-2 rounded-xl bg-white hover:bg-indigo-50 border border-indigo-200 text-xs font-medium text-indigo-700 flex items-center gap-1.5 shadow-2xs"
                    >
                      <Download className="w-3.5 h-3.5" /> Export .zip
                    </a>
                    <button
                      disabled={busy}
                      onClick={() => handleDelete(active.id, active.project_name)}
                      className="px-3 py-2 rounded-xl bg-rose-50 hover:bg-rose-100 border border-rose-200 text-xs font-medium text-rose-700 flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                    >
                      <Trash2 className="w-3.5 h-3.5" /> Delete
                    </button>
                  </div>
                </div>

                {(busy || logs.length > 0) && (
                  <div className="bg-white/85 border border-indigo-100 rounded-2xl p-4 space-y-2 shadow-xs">
                    <div className="flex items-center gap-2 text-xs font-semibold text-indigo-600">
                      {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle2 className="w-4 h-4 text-emerald-500" />}
                      {busy ? "Phase-Batched Pipeline Running (Single-Model Slot Active)" : "Pipeline Complete"}
                    </div>
                    <div className="max-h-36 overflow-y-auto font-mono text-xs text-slate-600 space-y-1">
                      {logs.map((l, i) => <div key={i}>› {l}</div>)}
                    </div>
                  </div>
                )}

                {active.dossier && (
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
                    <button
                      onClick={() => setTab("FILES")}
                      className={`text-left p-3.5 rounded-2xl bg-sky-50/90 border transition cursor-pointer hover:shadow-sm ${
                        tab === "FILES" ? "border-sky-400 ring-2 ring-sky-200" : "border-sky-100 hover:border-sky-300"
                      }`}
                    >
                      <div className="text-sky-700 flex items-center justify-between font-medium">
                        <span className="flex items-center gap-1"><FileCode className="w-3.5 h-3.5" /> Files Indexed</span>
                        <span className="text-[10px] opacity-70">Inspect →</span>
                      </div>
                      <div className="text-xl font-bold text-slate-800 mt-1">{active.dossier.total_files_indexed}</div>
                    </button>

                    <button
                      onClick={() => setTab("SQL")}
                      className={`text-left p-3.5 rounded-2xl bg-emerald-50/90 border transition cursor-pointer hover:shadow-sm ${
                        tab === "SQL" ? "border-emerald-400 ring-2 ring-emerald-200" : "border-emerald-100 hover:border-emerald-300"
                      }`}
                    >
                      <div className="text-emerald-700 flex items-center justify-between font-medium">
                        <span className="flex items-center gap-1"><Database className="w-3.5 h-3.5" /> SQL Tables</span>
                        <span className="text-[10px] opacity-70">Inspect →</span>
                      </div>
                      <div className="text-xl font-bold text-slate-800 mt-1">{active.dossier.sql_map?.tables?.length || 0}</div>
                    </button>

                    <button
                      onClick={() => setTab("FINDINGS")}
                      className={`text-left p-3.5 rounded-2xl bg-amber-50/90 border transition cursor-pointer hover:shadow-sm ${
                        tab === "FINDINGS" ? "border-amber-400 ring-2 ring-amber-200" : "border-amber-100 hover:border-amber-300"
                      }`}
                    >
                      <div className="text-amber-700 flex items-center justify-between font-medium">
                        <span className="flex items-center gap-1"><ShieldAlert className="w-3.5 h-3.5" /> Findings</span>
                        <span className="text-[10px] opacity-70">Inspect →</span>
                      </div>
                      <div className="text-xl font-bold text-amber-700 mt-1">{active.dossier.security_findings?.length || 0}</div>
                    </button>

                    <button
                      onClick={() => setTab("STACK")}
                      className={`text-left p-3.5 rounded-2xl bg-violet-50/90 border transition cursor-pointer hover:shadow-sm ${
                        tab === "STACK" ? "border-violet-400 ring-2 ring-violet-200" : "border-violet-100 hover:border-violet-300"
                      }`}
                    >
                      <div className="text-violet-700 flex items-center justify-between font-medium">
                        <span>Tech Stack</span>
                        <span className="text-[10px] opacity-70">Inspect →</span>
                      </div>
                      <div className="font-semibold mt-1 truncate text-violet-900">
                        {(active.dossier.manifest?.tech_stack || []).join(", ") || "—"}
                      </div>
                    </button>
                  </div>
                )}
              </>
            )}

            {/* Tabs + Compact Toggle */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-indigo-100 pb-2.5">
              <div className="flex flex-wrap gap-1.5 items-center">
                {headerCollapsed && (
                  <span className="font-bold text-sm text-slate-800 mr-2 truncate max-w-[180px]">{active.project_name}</span>
                )}
                {REPORT_TABS.map((t) => (
                  <button
                    key={t}
                    onClick={() => setTab(t)}
                    className={`px-3.5 py-1.5 rounded-xl text-xs font-medium flex items-center gap-1.5 cursor-pointer transition ${
                      tab === t ? "bg-indigo-500 text-white shadow-xs" : "bg-white/80 text-slate-600 border border-indigo-100 hover:bg-indigo-50"
                    }`}
                  >
                    {t === "Q&A" && <MessageSquare className="w-3.5 h-3.5" />}
                    {t}
                  </button>
                ))}
              </div>
              <button
                onClick={() => setHeaderCollapsed((v) => !v)}
                className="px-2.5 py-1.5 rounded-xl bg-white/80 hover:bg-indigo-50 border border-indigo-100 text-xs text-slate-600 flex items-center gap-1 cursor-pointer"
              >
                {headerCollapsed ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronUp className="w-3.5 h-3.5" />}
                {headerCollapsed ? "Show Header" : "Compact"}
              </button>
            </div>

            {/* Tab Content */}
            <div className={tab === "Q&A" ? "" : "hidden"}>
              {active.dossier && (<div className="mb-3 px-3.5 py-2 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex flex-wrap items-center justify-between gap-2"><span><strong>Ready to chat now:</strong> Indexed {active.dossier.total_files_indexed} files &amp; {active.dossier.sql_map?.tables?.length || 0} SQL tables.{syncMsg ? ` - ${syncMsg}` : ""}</span><span className="text-emerald-600">Use Sync Files above anytime you edit your project.</span></div>)}
              <QAPanel key={active.id} auditId={active.id} pipelineRunning={busy} expanded={headerCollapsed} />
            </div>
            {tab === "DOSSIER" && (
              <pre className="p-4 rounded-2xl bg-white/90 border border-indigo-100 text-xs text-slate-700 overflow-x-auto max-h-[75vh] shadow-xs">
                {JSON.stringify(active.dossier, null, 2)}
              </pre>
            )}
            {(tab === "FILES" || tab === "SQL" || tab === "FINDINGS" || tab === "STACK") && active.dossier && (
              <div className="p-6 rounded-2xl bg-white/90 border border-indigo-100 min-h-[55vh] shadow-xs">
                <DossierInspector mode={tab} dossier={active.dossier} scout={active.scout} />
              </div>
            )}
            {!["Q&A", "DOSSIER", "FILES", "SQL", "FINDINGS", "STACK"].includes(tab) && (
              <div className="p-6 rounded-2xl bg-white/90 border border-indigo-100 min-h-[55vh] shadow-xs">
                {active.reports?.[tab] ? (
                    <>
                      <div className="flex justify-end mb-2">
                        <button
                          disabled={genReportBusy !== null}
                          onClick={() => handleGenerateSingleReport(tab)}
                          className="px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-indigo-50 text-slate-700 hover:text-indigo-700 border border-slate-200 text-xs font-medium disabled:opacity-50 cursor-pointer"
                        >
                          {genReportBusy === tab ? `Regenerating ${tab}...` : `Regenerate ${tab}`}
                        </button>
                      </div>
                      <MarkdownView content={active.reports[tab]} />
                    </>
                  ) : busy ? (
                    <p className="text-sm text-slate-400">{`Waiting for Architect to generate ${tab}...`}</p>
                  ) : (
                    <div className="text-center py-10 space-y-3">
                      <p className="text-sm text-slate-500">{tab} has not been generated yet.</p>
                      <button
                        disabled={genReportBusy !== null}
                        onClick={() => handleGenerateSingleReport(tab)}
                        className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold disabled:opacity-50 cursor-pointer"
                      >
                        {genReportBusy === tab ? `Generating ${tab}...` : `Generate ${tab} Now`}
                      </button>
                    </div>
                  )}
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}