export const API_BASE = "http://127.0.0.1:8000";

export interface AuditSummary {
  id: string;
  project_name: string;
  repo_path: string;
  status: string;
  stage: string;
  created_at: string;
  error?: string | null;
}

export interface AuditDetail extends AuditSummary {
  dossier: any | null;
  scout: any | null;
  reports: Record<string, string>;
  qa_history: {
    role: string;
    content: string;
    reasoning?: string;
    referenced_files?: string[];
    created_at: string;
  }[];
}

export interface SystemVitals {
  backend: string;
  llm_router: {
    url: string;
    online: boolean;
    models: { id: string; status: string }[];
    error: string | null;
  };
  scanners: { trivy: boolean; gitleaks: boolean };
  storage: {
    drive: string;
    role: string;
    present: boolean;
    total_gb?: number;
    used_gb?: number;
    free_gb?: number;
    used_pct?: number;
  }[];
  audits: { total: number; completed: number; running: number; failed: number };
}

export interface AgentPreferences {
  include_tldr: boolean;
  include_code_fixes: boolean;
  tone: "concise" | "balanced" | "mentor";
  custom_instructions: string;
}

export async function getVitals(): Promise<SystemVitals> {
  const r = await fetch(`${API_BASE}/api/system/vitals`);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function unloadModel(model: string): Promise<void> {
  await fetch(`${API_BASE}/api/system/unload`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model }),
  });
}

export async function getPreferences(): Promise<AgentPreferences> {
  const r = await fetch(`${API_BASE}/api/system/preferences`);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function savePreferences(prefs: AgentPreferences): Promise<AgentPreferences> {
  const r = await fetch(`${API_BASE}/api/system/preferences`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(prefs),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function getOnboarding(): Promise<any> {
  const r = await fetch(`${API_BASE}/api/system/onboarding`);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function shutdownApp(): Promise<void> {
  await fetch(`${API_BASE}/api/system/shutdown`, { method: "POST" });
}

export async function nukeApp(): Promise<void> {
  await fetch(`${API_BASE}/api/system/wipe-shutdown`, { method: "POST" });
}

export async function listAudits(): Promise<AuditSummary[]> {
  const r = await fetch(`${API_BASE}/api/audits`);
  return (await r.json()).audits || [];
}

export async function getAudit(id: string): Promise<AuditDetail> {
  const r = await fetch(`${API_BASE}/api/audits/${id}`);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function startLocalAudit(repoPath: string): Promise<{ audit_id: string }> {
  const r = await fetch(`${API_BASE}/api/audits/local`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ repo_path: repoPath }),
  });
  if (!r.ok) throw new Error((await r.json()).detail || "Failed to start audit");
  return r.json();
}

export async function startUploadAudit(files: { file: File; relPath: string }[], selectedReports: string[] = []): Promise<{ audit_id: string }> {
  const fd = new FormData();
  for (const item of files) {
    fd.append("files", item.file, item.relPath);
  }
  fd.append("reports", selectedReports.join(","));
  const r = await fetch(`${API_BASE}/api/audits/upload`, { method: "POST", body: fd });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function renameAudit(id: string, project_name: string): Promise<void> {
  const r = await fetch(`${API_BASE}/api/audits/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project_name }),
  });
  if (!r.ok) throw new Error(await r.text());
}

export async function rerunAudit(id: string): Promise<void> {
  const r = await fetch(`${API_BASE}/api/audits/${id}/rerun`, { method: "POST" });
  if (!r.ok) throw new Error((await r.json()).detail || "Failed to re-run audit");
}

export async function deleteAudit(id: string): Promise<void> {
  const r = await fetch(`${API_BASE}/api/audits/${id}`, { method: "DELETE" });
  if (!r.ok) throw new Error(await r.text());
}

export async function askQuestion(id: string, question: string, model: "architect" | "scout") {
  const r = await fetch(`${API_BASE}/api/audits/${id}/qa`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, model }),
  });
  if (!r.ok) {
    let msg = await r.text();
    try { msg = JSON.parse(msg).detail || msg; } catch {}
    throw new Error(msg);
  }
  return r.json() as Promise<{ answer: string; referenced_files: string[] }>;
}
export async function saveModelsIni(content: string): Promise<{ ok: boolean; path: string }> {
  const r = await fetch(`${API_BASE}/api/system/save-models-ini`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content }),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function restartRouter(): Promise<{ ok: boolean; router: any }> {
  const r = await fetch(`${API_BASE}/api/system/restart-router`, { method: "POST" });
  if (!r.ok) {
    let msg = await r.text();
    try { msg = JSON.parse(msg).detail || msg; } catch {}
    throw new Error(msg);
  }
  return r.json();
}
export interface LLMConfig {
  mode: "local" | "external";
  provider_preset: "ollama" | "gemini" | "openai" | "openrouter" | "custom";
  base_url: string;
  api_key: string;
  provider_keys?: Record<string, string>;
  scout_model: string;
  architect_model: string;
}

export async function getLLMConfig(): Promise<LLMConfig> {
  const r = await fetch(`${API_BASE}/api/system/llm-config`);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function saveLLMConfig(cfg: LLMConfig): Promise<LLMConfig> {
  const r = await fetch(`${API_BASE}/api/system/llm-config`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(cfg),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function testLLMConfig(cfg: LLMConfig): Promise<{ ok: boolean; latency_ms: number; reply: string; error: string | null }> {
  const r = await fetch(`${API_BASE}/api/system/llm-config/test`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(cfg),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}
export async function generateReport(id: string, reportName: string): Promise<{ ok: boolean; content: string }> {
  const r = await fetch(`${API_BASE}/api/audits/${id}/generate-report`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ report_name: reportName }),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function syncAuditFiles(id: string, files: { file: File; relPath: string }[]): Promise<{ ok: boolean; files_indexed: number; duration_seconds: number }> {
  const fd = new FormData();
  for (const item of files) fd.append("files", item.file, item.relPath);
  const r = await fetch(`${API_BASE}/api/audits/${id}/sync`, { method: "POST", body: fd });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}
