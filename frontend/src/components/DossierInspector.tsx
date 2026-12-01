import { useState } from "react";
import { FileCode, Database, ShieldAlert, Layers, Search, KeyRound, Link2, AlertTriangle } from "lucide-react";

interface Props {
  mode: "FILES" | "SQL" | "FINDINGS" | "STACK";
  dossier: any;
  scout: any;
}

const SEV_STYLE: Record<string, string> = {
  CRITICAL: "bg-rose-100 text-rose-800 border-rose-200",
  HIGH: "bg-orange-100 text-orange-800 border-orange-200",
  MEDIUM: "bg-amber-100 text-amber-800 border-amber-200",
  LOW: "bg-sky-100 text-sky-800 border-sky-200",
  INFO: "bg-slate-100 text-slate-700 border-slate-200",
};

export function DossierInspector({ mode, dossier, scout }: Props) {
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();

  const scoutByPath = new Map<string, any>();
  for (const m of scout?.module_summaries || []) {
    scoutByPath.set(m.path, m);
  }
  const triageByRule = new Map<string, any>();
  for (const t of scout?.scanner_triage || []) {
    if (t.rule_id) triageByRule.set(t.rule_id, t);
  }

  if (mode === "FILES") {
    const astFiles: any[] = dossier?.ast_files || [];
    const exts: Record<string, number> = dossier?.files_by_extension || {};
    const filtered = astFiles.filter(
      (f) =>
        !q ||
        f.path.toLowerCase().includes(q) ||
        (f.routes || []).some((r: string) => r.toLowerCase().includes(q)) ||
        (f.functions || []).some((fn: string) => fn.toLowerCase().includes(q))
    );

    return (
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-bold text-slate-800 flex items-center gap-2">
            <FileCode className="w-5 h-5 text-sky-500" /> Indexed Files &amp; AST Map ({dossier?.total_files_indexed || 0} total · {astFiles.length} JS/TS parsed)
          </h2>
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter by filename, route, or function..."
              className="pl-8 pr-3 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-800 w-64 focus:outline-none focus:border-indigo-400"
            />
          </div>
        </div>

        {/* Extension Pills */}
        <div className="flex flex-wrap gap-1.5 text-[11px]">
          {Object.entries(exts).map(([ext, count]) => (
            <span key={ext} className="px-2.5 py-0.5 rounded-lg bg-sky-50 border border-sky-100 text-sky-800 font-medium">
              {ext}: <b>{count}</b>
            </span>
          ))}
        </div>

        {/* File Cards */}
        <div className="space-y-2.5 max-h-[60vh] overflow-y-auto pr-1">
          {filtered.map((f) => {
            const summary = scoutByPath.get(f.path);
            return (
              <div key={f.path} className="p-3.5 rounded-xl bg-slate-50/90 border border-slate-200/80 space-y-1.5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono font-semibold text-indigo-900">{f.path}</span>
                  <span className="text-[11px] text-slate-500">{f.language} · {f.lines} lines</span>
                </div>
                {summary && (
                  <div className="p-2.5 rounded-lg bg-indigo-50/60 border border-indigo-100 text-slate-700">
                    <span className="font-semibold text-indigo-800">[{summary.role}]</span> {summary.summary}
                  </div>
                )}
                {f.routes?.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {f.routes.map((r: string) => (
                      <span key={r} className="px-2 py-0.5 rounded bg-emerald-100/80 text-emerald-800 font-mono text-[11px]">{r}</span>
                    ))}
                  </div>
                )}
                <div className="flex flex-wrap gap-3 text-[11px] text-slate-500">
                  {f.exports?.length > 0 && <span><b>Exports:</b> {f.exports.slice(0, 8).join(", ")}</span>}
                  {f.functions?.length > 0 && <span><b>Functions:</b> {f.functions.slice(0, 10).join(", ")}</span>}
                  {f.classes?.length > 0 && <span><b>Classes:</b> {f.classes.join(", ")}</span>}
                </div>
              </div>
            );
          })}
          {!filtered.length && <p className="text-xs text-slate-400">No JS/TS files match your filter.</p>}
        </div>
      </div>
    );
  }

  if (mode === "SQL") {
    const tables: any[] = dossier?.sql_map?.tables || [];
    const antiPatterns: string[] = dossier?.sql_map?.anti_patterns || [];
    const queries: any[] = dossier?.sql_map?.queries || [];

    return (
      <div className="space-y-4">
        <h2 className="text-base font-bold text-slate-800 flex items-center gap-2">
          <Database className="w-5 h-5 text-emerald-500" /> SQL Schema &amp; Query Inspector ({tables.length} tables · {queries.length} queries)
        </h2>

        {antiPatterns.length > 0 && (
          <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 space-y-1 text-xs">
            <div className="font-semibold text-amber-900 flex items-center gap-1.5">
              <AlertTriangle className="w-4 h-4 text-amber-600" /> Detected SQL Anti-Patterns ({antiPatterns.length})
            </div>
            <ul className="list-disc ml-5 text-amber-800 space-y-0.5">
              {antiPatterns.map((ap, i) => <li key={i}>{ap}</li>)}
            </ul>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 max-h-[58vh] overflow-y-auto pr-1">
          {tables.map((t, idx) => (
            <div key={`${t.name}-${idx}`} className="p-4 rounded-xl bg-emerald-50/40 border border-emerald-100 space-y-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold text-sm text-emerald-950 font-mono">{t.name}</span>
                <span className="text-[11px] text-slate-500 font-mono truncate">{t.source_file}</span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {(t.columns || []).map((c: string) => {
                  const isPk = (t.primary_keys || []).includes(c);
                  return (
                    <span
                      key={c}
                      className={`px-2 py-0.5 rounded-md font-mono text-[11px] inline-flex items-center gap-1 ${
                        isPk ? "bg-indigo-100 text-indigo-800 font-semibold" : "bg-white border border-slate-200 text-slate-700"
                      }`}
                    >
                      {isPk && <KeyRound className="w-3 h-3" />} {c}
                    </span>
                  );
                })}
              </div>
              {t.foreign_keys?.length > 0 && (
                <div className="text-[11px] text-slate-600 flex items-center gap-1 pt-1">
                  <Link2 className="w-3.5 h-3.5 text-emerald-600" /> References: <b className="font-mono">{t.foreign_keys.join(", ")}</b>
                </div>
              )}
              {!t.primary_keys?.length && (
                <div className="text-[11px] text-amber-700 font-medium">No explicit PRIMARY KEY detected</div>
              )}
            </div>
          ))}
          {!tables.length && <p className="text-xs text-slate-400">No `.sql` CREATE TABLE definitions found in this repo.</p>}
        </div>
      </div>
    );
  }

  if (mode === "FINDINGS") {
    const findings: any[] = dossier?.security_findings || [];
    return (
      <div className="space-y-4">
        <h2 className="text-base font-bold text-slate-800 flex items-center gap-2">
          <ShieldAlert className="w-5 h-5 text-amber-500" /> Security &amp; Static Findings ({findings.length})
        </h2>
        <div className="space-y-2.5 max-h-[62vh] overflow-y-auto pr-1">
          {findings.map((f, i) => {
            const tri = triageByRule.get(f.rule_id);
            return (
              <div key={i} className="p-4 rounded-xl bg-slate-50 border border-slate-200/80 space-y-1.5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className={`px-2 py-0.5 rounded-md border font-bold text-[11px] ${SEV_STYLE[f.severity] || SEV_STYLE.INFO}`}>
                      {f.severity}
                    </span>
                    <span className="px-2 py-0.5 rounded-md bg-indigo-50 text-indigo-700 font-mono text-[11px]">{f.tool}</span>
                    <span className="font-semibold text-slate-800">{f.title}</span>
                  </div>
                  <span className="font-mono text-[11px] text-slate-500">{f.rule_id}</span>
                </div>
                {f.file_path && (
                  <div className="font-mono text-[11px] text-indigo-700">
                    {f.file_path}{f.line ? `:${f.line}` : ""}
                  </div>
                )}
                {f.detail && (
                  <pre className="p-2 rounded-lg bg-white border border-slate-200 text-[11px] font-mono text-slate-700 overflow-x-auto">
                    {f.detail}
                  </pre>
                )}
                {tri && (
                  <div className="text-[11px] text-slate-600 bg-violet-50/70 border border-violet-100 rounded-lg px-2.5 py-1.5">
                    <b>Scout Triage ({tri.verdict}):</b> {tri.reason}
                  </div>
                )}
              </div>
            );
          })}
          {!findings.length && <p className="text-xs text-emerald-700">No security findings detected by Stage 0 scanners.</p>}
        </div>
      </div>
    );
  }

  // STACK view
  const m = dossier?.manifest || {};
  return (
    <div className="space-y-4 text-xs">
      <h2 className="text-base font-bold text-slate-800 flex items-center gap-2">
        <Layers className="w-5 h-5 text-violet-500" /> Tech Stack, Scripts, Env &amp; Dependencies
      </h2>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <div className="p-4 rounded-xl bg-violet-50/50 border border-violet-100 space-y-2">
          <div className="font-semibold text-violet-900">Detected Frameworks &amp; ORMs</div>
          <div className="flex flex-wrap gap-1.5">
            {[...(m.tech_stack || []), ...(m.orms || [])].map((t: string) => (
              <span key={t} className="px-2.5 py-1 rounded-lg bg-white border border-violet-200 text-violet-800 font-medium">{t}</span>
            ))}
            {!(m.tech_stack?.length || m.orms?.length) && (
              <span className="text-slate-500">None detected yet — click <b>Re-run</b> to scan nested folders.</span>
            )}
          </div>
          {m.docker_services?.length > 0 && (
            <div className="pt-1 text-slate-600"><b>Docker Services:</b> {m.docker_services.join(", ")}</div>
          )}
          {m.ports?.length > 0 && (
            <div className="text-slate-600"><b>Ports:</b> {m.ports.join(", ")}</div>
          )}
        </div>

        <div className="p-4 rounded-xl bg-sky-50/50 border border-sky-100 space-y-2">
          <div className="font-semibold text-sky-900">Required Environment Variables ({m.env_vars?.length || 0})</div>
          <div className="flex flex-wrap gap-1.5">
            {(m.env_vars || []).map((v: string) => (
              <span key={v} className="px-2 py-0.5 rounded bg-white border border-sky-200 font-mono text-sky-800">{v}</span>
            ))}
            {!m.env_vars?.length && <span className="text-slate-500">No .env.example keys found.</span>}
          </div>
        </div>
      </div>

      {Object.keys(m.scripts || {}).length > 0 && (
        <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
          <div className="font-semibold text-slate-800">Package Scripts</div>
          <div className="space-y-1 font-mono text-[11px]">
            {Object.entries(m.scripts).map(([k, v]) => (
              <div key={k} className="flex gap-2">
                <span className="text-indigo-700 font-semibold min-w-[140px]">{k}</span>
                <span className="text-slate-600 truncate">{String(v)}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {(m.dependencies?.length > 0 || m.dev_dependencies?.length > 0) && (
        <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
          <div className="font-semibold text-slate-800">Dependencies ({m.dependencies?.length || 0}) &amp; DevDependencies ({m.dev_dependencies?.length || 0})</div>
          <div className="flex flex-wrap gap-1.5">
            {(m.dependencies || []).map((d: string) => (
              <span key={d} className="px-2 py-0.5 rounded bg-white border border-slate-200 font-mono text-slate-700">{d}</span>
            ))}
            {(m.dev_dependencies || []).map((d: string) => (
              <span key={d} className="px-2 py-0.5 rounded bg-slate-100 text-slate-500 font-mono">{d}</span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}