import { useEffect, useState } from "react";
import { Plus, Download, ShieldAlert, Database, FileCode, MessageSquare, Loader2, CheckCircle2 } from "lucide-react";
import { API_BASE, AuditDetail, AuditSummary, getAudit, listAudits, startLocalAudit, startUploadAudit } from "./api";
import { DropZone } from "./components/DropZone";
import { MarkdownView } from "./components/MarkdownView";
import { QAPanel } from "./components/QAPanel";
import { FilteredFile } from "./utils/folderFilter";

const REPORT_TABS = ["START_HERE.md", "ARCHITECTURE.md", "SECURITY.md", "IMPROVEMENTS.md", "Q&A", "DOSSIER"];

export function App() {
  const [audits, setAudits] = useState<AuditSummary[]>([]);
  const [active, setActive] = useState<AuditDetail | null>(null);
  const [tab, setTab] = useState<string>("START_HERE.md");
  const [logs, setLogs] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function refreshList() {
    setAudits(await listAudits());
  }

  useEffect(() => { refreshList(); }, []);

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

  async function handleLocal(path: string) {
    setError("");
    try {
      const { audit_id } = await startLocalAudit(path);
      setActive(await getAudit(audit_id));
      setTab("START_HERE.md");
      watchAudit(audit_id);
      refreshList();
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function handleUpload(files: FilteredFile[]) {
    setError("");
    try {
      const { audit_id } = await startUploadAudit(files);
      setActive(await getAudit(audit_id));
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
    setTab("START_HERE.md");
    if (detail.status === "running") watchAudit(id);
  }

  return (
    <div className="flex h-screen overflow-hidden">
      {/* Soft Pastel Sidebar */}
      <aside className="w-64 bg-white/75 backdrop-blur border-r border-indigo-100 flex flex-col">
        <div className="p-4 border-b border-indigo-100 flex items-center justify-between">
          <span className="font-bold text-sm tracking-wide text-indigo-600">CODING OFFICE V1</span>
          <button
            onClick={() => { setActive(null); setLogs([]); }}
            className="p-1.5 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-600 border border-indigo-200/70 cursor-pointer transition"
            title="New Audit"
          >
            <Plus className="w-4 h-4" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-2.5 space-y-1.5">
          {audits.map((a) => (
            <button
              key={a.id}
              onClick={() => selectAudit(a.id)}
              className={`w-full text-left px-3 py-2.5 rounded-xl text-xs transition cursor-pointer ${
                active?.id === a.id
                  ? "bg-indigo-100/80 border border-indigo-200 text-indigo-950 shadow-2xs"
                  : "hover:bg-indigo-50/70 text-slate-600"
              }`}
            >
              <div className="font-semibold truncate">{a.project_name}</div>
              <div className="flex items-center justify-between text-[11px] text-slate-400 mt-0.5">
                <span className={a.status === "completed" ? "text-emerald-600 font-medium" : ""}>{a.status}</span>
                <span>{a.id.slice(0, 6)}</span>
              </div>
            </button>
          ))}
        </div>
      </aside>

      {/* Main Workspace */}
      <main className="flex-1 overflow-y-auto p-6">
        {error && (
          <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm">{error}</div>
        )}

        {!active ? (
          <DropZone onStartLocal={handleLocal} onStartUpload={handleUpload} busy={busy} />
        ) : (
          <div className="max-w-5xl mx-auto space-y-5">
            {/* Header */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-indigo-100 pb-4">
              <div>
                <h1 className="text-2xl font-bold text-slate-800">{active.project_name}</h1>
                <p className="text-xs text-slate-500 font-mono mt-0.5">{active.repo_path}</p>
              </div>
              <a
                href={`${API_BASE}/api/audits/${active.id}/export`}
                className="px-3.5 py-2 rounded-xl bg-white hover:bg-indigo-50 border border-indigo-200 text-xs font-medium text-indigo-700 flex items-center gap-1.5 shadow-2xs transition"
              >
                <Download className="w-3.5 h-3.5" /> Export .zip
              </a>
            </div>

            {/* Live SSE Telemetry */}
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

            {/* Pastel KPI Strip */}
            {active.dossier && (
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
                <div className="p-3.5 rounded-2xl bg-sky-50/90 border border-sky-100">
                  <div className="text-sky-700 flex items-center gap-1 font-medium"><FileCode className="w-3.5 h-3.5" /> Files Indexed</div>
                  <div className="text-xl font-bold text-slate-800 mt-1">{active.dossier.total_files_indexed}</div>
                </div>
                <div className="p-3.5 rounded-2xl bg-emerald-50/90 border border-emerald-100">
                  <div className="text-emerald-700 flex items-center gap-1 font-medium"><Database className="w-3.5 h-3.5" /> SQL Tables</div>
                  <div className="text-xl font-bold text-slate-800 mt-1">{active.dossier.sql_map?.tables?.length || 0}</div>
                </div>
                <div className="p-3.5 rounded-2xl bg-amber-50/90 border border-amber-100">
                  <div className="text-amber-700 flex items-center gap-1 font-medium"><ShieldAlert className="w-3.5 h-3.5" /> Findings</div>
                  <div className="text-xl font-bold text-amber-700 mt-1">{active.dossier.security_findings?.length || 0}</div>
                </div>
                <div className="p-3.5 rounded-2xl bg-violet-50/90 border border-violet-100">
                  <div className="text-violet-700 font-medium">Tech Stack</div>
                  <div className="font-semibold mt-1 truncate text-violet-900">
                    {(active.dossier.manifest?.tech_stack || []).join(", ") || "—"}
                  </div>
                </div>
              </div>
            )}

            {/* Tabs */}
            <div className="flex flex-wrap gap-1.5 border-b border-indigo-100 pb-2.5">
              {REPORT_TABS.map((t) => (
                <button
                  key={t}
                  onClick={() => setTab(t)}
                  className={`px-3.5 py-1.5 rounded-xl text-xs font-medium flex items-center gap-1.5 cursor-pointer transition ${
                    tab === t
                      ? "bg-indigo-500 text-white shadow-xs"
                      : "bg-white/80 text-slate-600 border border-indigo-100 hover:bg-indigo-50"
                  }`}
                >
                  {t === "Q&A" && <MessageSquare className="w-3.5 h-3.5" />}
                  {t}
                </button>
              ))}
            </div>

            {/* Tab Content */}
            {tab === "Q&A" ? (
              <QAPanel key={active.id} auditId={active.id} initialHistory={active.qa_history || []} />
            ) : tab === "DOSSIER" ? (
              <pre className="p-4 rounded-2xl bg-white/90 border border-indigo-100 text-xs text-slate-700 overflow-x-auto max-h-[68vh] shadow-xs">
                {JSON.stringify(active.dossier, null, 2)}
              </pre>
            ) : (
              <div className="p-6 rounded-2xl bg-white/90 border border-indigo-100 min-h-[50vh] shadow-xs">
                {active.reports?.[tab] ? (
                  <MarkdownView content={active.reports[tab]} />
                ) : (
                  <p className="text-sm text-slate-400">
                    {busy ? `Waiting for Architect to generate ${tab}...` : `${tab} not generated yet.`}
                  </p>
                )}
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}