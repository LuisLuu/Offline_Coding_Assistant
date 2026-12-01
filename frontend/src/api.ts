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
  qa_history: { role: string; content: string; created_at: string }[];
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

export async function startUploadAudit(files: { file: File; relPath: string }[]): Promise<{ audit_id: string }> {
  const fd = new FormData();
  for (const item of files) {
    fd.append("files", item.file, item.relPath);
  }
  const r = await fetch(`${API_BASE}/api/audits/upload`, { method: "POST", body: fd });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function askQuestion(id: string, question: string, model: "architect" | "scout") {
  const r = await fetch(`${API_BASE}/api/audits/${id}/qa`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, model }),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<{ answer: string; referenced_files: string[] }>;
}