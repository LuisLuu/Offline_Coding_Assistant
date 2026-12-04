import { useEffect, useRef, useState } from "react";
import { Send, Square, FileCode2, Loader2, BrainCircuit, ChevronDown, ChevronRight, Paperclip, X, ImagePlus, FileText } from "lucide-react";
import { API_BASE, getLLMConfig, LLMConfig, saveLLMConfig, getAudit } from "../api";
import { MarkdownView } from "./MarkdownView";

interface Msg {
  role: string;
  content: string;
  reasoning?: string;
  referenced_files?: string[];
  streaming?: boolean;
}

interface Attachment {
  id: string;
  filename: string;
  kind: "image" | "pdf" | "doc";
  chars: number;
}

export function QAPanel({ auditId, pipelineRunning, expanded }: { auditId: string; pipelineRunning?: boolean; expanded?: boolean }) {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [indexedFiles, setIndexedFiles] = useState<string[]>([]);
  const [pinned, setPinned] = useState<string[]>([]);
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [uploading, setUploading] = useState(false);
  const [input, setInput] = useState("");
  const [model, setModel] = useState<"architect" | "scout">("architect");
  const [llmCfg, setLlmCfg] = useState<LLMConfig | null>(null);
  useEffect(() => { getLLMConfig().then(setLlmCfg).catch(() => {}); }, []);
  const [loading, setLoading] = useState(false);
  const [statusText, setStatusText] = useState("");
  const [openLogs, setOpenLogs] = useState<Record<number, boolean>>({});
  const abortRef = useRef<AbortController | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  async function loadAttachments() {
    try {
      const r = await fetch(`${API_BASE}/api/audits/${auditId}/attachments`);
      if (r.ok) setAttachments((await r.json()).attachments || []);
    } catch {}
  }

  useEffect(() => {
    let active = true;
    getAudit(auditId)
      .then((a) => {
        if (!active) return;
        setMessages(a.qa_history || []);
        const astPaths = (a.dossier?.ast_files || []).map((f: any) => f.path);
        const sqlPaths = (a.dossier?.sql_map?.tables || []).map((t: any) => t.source_file);
        setIndexedFiles(Array.from(new Set([...astPaths, ...sqlPaths])).sort());
      })
      .catch(() => {});
    loadAttachments();
    return () => { active = false; };
  }, [auditId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, statusText]);

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const r = await fetch(`${API_BASE}/api/audits/${auditId}/attachments`, { method: "POST", body: fd });
      if (r.ok) {
        const added: Attachment = await r.json();
        setAttachments((prev) => [...prev, added]);
        if (added.kind === "image") setModel("scout");
      }
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function removeAttachment(attId: string) {
    await fetch(`${API_BASE}/api/audits/${auditId}/attachments/${attId}`, { method: "DELETE" });
    setAttachments((prev) => prev.filter((a) => a.id !== attId));
  }

  function stopGeneration() {
    abortRef.current?.abort();
    abortRef.current = null;
    setLoading(false);
    setStatusText("");
    setMessages((prev) =>
      prev.map((m) => (m.streaming ? { ...m, content: (m.content || "") + "\n\n_(Stopped by user)_", streaming: false } : m))
    );
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const q = input.trim();
    if (!q || loading) return;
    setInput("");
    setLoading(true);
    setStatusText(`Connecting to ${model}...`);

    const controller = new AbortController();
    abortRef.current = controller;

    const assistantIdx = messages.length + 1;
    const pinnedNow = [...pinned];
    setMessages((prev) => [
      ...prev,
      { role: "user", content: q, referenced_files: pinnedNow },
      { role: "assistant", content: "", reasoning: "", referenced_files: pinnedNow, streaming: true },
    ]);
    setOpenLogs((prev) => ({ ...prev, [assistantIdx]: true }));

    try {
      const resp = await fetch(`${API_BASE}/api/audits/${auditId}/qa/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q, model, pinned_files: pinnedNow }),
        signal: controller.signal,
      });
      if (!resp.ok || !resp.body) throw new Error(await resp.text());

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const lines = buf.split("\n");
        buf = lines.pop() || "";

        for (const line of lines) {
          if (!line.startsWith("data:")) continue;
          const payload = JSON.parse(line.slice(5).trim());

          if (payload.type === "status") {
            setStatusText(payload.text);
            if (payload.referenced_files?.length) {
              setMessages((prev) =>
                prev.map((m, idx) => (idx === assistantIdx ? { ...m, referenced_files: payload.referenced_files } : m))
              );
            }
          } else if (payload.type === "reasoning") {
            setStatusText(`${model} is reasoning...`);
            setMessages((prev) =>
              prev.map((m, idx) =>
                idx === assistantIdx ? { ...m, reasoning: (m.reasoning || "") + payload.text } : m
              )
            );
          } else if (payload.type === "token") {
            setStatusText(`${model} is streaming answer...`);
            setMessages((prev) =>
              prev.map((m, idx) =>
                idx === assistantIdx ? { ...m, content: m.content + payload.text } : m
              )
            );
          } else if (payload.type === "done") {
            setMessages((prev) =>
              prev.map((m, idx) =>
                idx === assistantIdx
                  ? { ...m, content: payload.answer, reasoning: payload.reasoning, referenced_files: payload.referenced_files, streaming: false }
                  : m
              )
            );
          } else if (payload.type === "error") {
            setMessages((prev) =>
              prev.map((m, idx) => (idx === assistantIdx ? { ...m, content: payload.text, streaming: false } : m))
            );
          }
        }
      }
    } catch (err: any) {
      if (err?.name !== "AbortError") {
        setMessages((prev) =>
          prev.map((m, idx) => (idx === assistantIdx ? { ...m, content: `Error: ${err}`, streaming: false } : m))
        );
      }
    } finally {
      abortRef.current = null;
      setLoading(false);
      setStatusText("");
    }
  }

  return (
    <div className={`flex flex-col ${expanded ? "h-[82vh]" : "h-[66vh]"} bg-white/85 border border-indigo-100 rounded-2xl overflow-hidden shadow-sm transition-all`}>
      <div className="px-4 py-3 bg-indigo-50/60 border-b border-indigo-100 flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-semibold text-indigo-900">Read-Only Repo Q&amp;A (Code + PDFs + Vision)</span>
        <div className="flex items-center gap-2">
          <span className="text-slate-500">{llmCfg && (<button type="button" title="Click to switch between Local llama.cpp and BYOK API" onClick={async () => { const next = { ...llmCfg, mode: (llmCfg.mode === "external" ? "local" : "external") as "local" | "external" }; setLlmCfg(await saveLLMConfig(next)); }} className={`px-2.5 py-0.5 rounded-full text-[10px] font-semibold border mr-1.5 cursor-pointer transition ${llmCfg.mode === "external" ? "bg-amber-50 hover:bg-amber-100 text-amber-700 border-amber-200" : "bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border-emerald-200"}`}>{llmCfg.mode === "external" ? `BYOK: ${llmCfg.provider_preset} (Switch to Local)` : "100% Local (Switch to API)"}</button>)}Model:</span>
          <select
            value={model}
            onChange={(e) => setModel(e.target.value as "architect" | "scout")}
            className="bg-white border border-indigo-200 rounded-lg px-2.5 py-1 text-slate-700"
          >
            <option value="architect">{llmCfg?.mode === "external" ? `Deep: ${llmCfg.architect_model} (${llmCfg.provider_preset})` : "Architect (Local Deep Model)"}</option>
            <option value="scout">{llmCfg?.mode === "external" ? `Fast: ${llmCfg.scout_model} (${llmCfg.provider_preset})` : "Scout (Local Fast Model)"}</option>
          </select>
        </div>
      </div>

      {pipelineRunning && (
        <div className="px-4 py-1.5 bg-amber-50 border-b border-amber-200 text-[11px] text-amber-800">
          Pipeline is actively running — Q&amp;A requests will queue behind the current stage.
        </div>
      )}

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {!messages.length && (
          <p className="text-sm text-slate-400 text-center mt-12">
            Pin repo files or attach a PDF spec / UI screenshot below, then ask anything about this project.
          </p>
        )}
        {messages.map((m, i) => {
          const isOpen = !!openLogs[i];
          return (
            <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
              <div
                className={`max-w-[88%] rounded-2xl px-4 py-3 text-sm shadow-2xs ${
                  m.role === "user"
                    ? "bg-indigo-100/90 border border-indigo-200 text-indigo-950"
                    : "bg-slate-50 border border-slate-200/80 text-slate-700"
                }`}
              >
                {m.referenced_files && m.referenced_files.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 mb-2">
                    {m.referenced_files.map((f) => (
                      <span key={f} className="inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-md bg-sky-100 text-sky-800">
                        <FileCode2 className="w-3 h-3" /> {f}
                      </span>
                    ))}
                  </div>
                )}

                {m.role === "assistant" && m.reasoning && (
                  <div className="mb-2.5 rounded-xl border border-indigo-100 bg-indigo-50/50 overflow-hidden">
                    <button
                      type="button"
                      onClick={() => setOpenLogs((prev) => ({ ...prev, [i]: !prev[i] }))}
                      className="w-full px-3 py-1.5 text-xs font-medium text-indigo-700 flex items-center justify-between hover:bg-indigo-100/50 cursor-pointer"
                    >
                      <span className="flex items-center gap-1.5">
                        <BrainCircuit className="w-3.5 h-3.5" />
                        {m.streaming && !m.content ? "Reasoning live..." : `Reasoning Log (${m.reasoning.length} chars)`}
                      </span>
                      {isOpen ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
                    </button>
                    {isOpen && (
                      <pre className="px-3 py-2 text-[11px] leading-relaxed text-slate-600 whitespace-pre-wrap font-mono max-h-48 overflow-y-auto border-t border-indigo-100 bg-white/60">
                        {m.reasoning}
                      </pre>
                    )}
                  </div>
                )}

                {m.role === "assistant" ? (
                  m.content ? (
                    <MarkdownView content={m.content} />
                  ) : (
                    <span className="text-xs text-slate-400 italic flex items-center gap-1.5">
                      <Loader2 className="w-3.5 h-3.5 animate-spin text-indigo-500" />
                      {statusText || "Thinking..."}
                    </span>
                  )
                ) : (
                  m.content
                )}
              </div>
            </div>
          );
        })}
        <div ref={bottomRef} />
      </div>

      {/* Pin Repo Files + Upload PDF/Images + Prompt Input */}
      <div className="p-3 bg-slate-50/70 border-t border-indigo-100 space-y-2">
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <button
            type="button"
            disabled={uploading}
            onClick={() => fileInputRef.current?.click()}
            className="px-2.5 py-1 rounded-lg bg-violet-50 hover:bg-violet-100 border border-violet-200 text-violet-800 font-medium flex items-center gap-1 cursor-pointer"
          >
            <ImagePlus className="w-3.5 h-3.5" /> {uploading ? "Uploading..." : "Add PDF / Image"}
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.png,.jpg,.jpeg,.webp,.md,.txt"
            className="hidden"
            onChange={handleFileUpload}
          />

          {indexedFiles.length > 0 && (
            <select
              value=""
              onChange={(e) => {
                const v = e.target.value;
                if (v && !pinned.includes(v) && pinned.length < 4) setPinned([...pinned, v]);
              }}
              className="bg-white border border-slate-200 rounded-lg px-2 py-1 text-xs text-slate-700 max-w-[220px]"
            >
              <option value="">+ Pin repo file...</option>
              {indexedFiles.map((f) => <option key={f} value={f}>{f}</option>)}
            </select>
          )}

          {attachments.map((att) => (
            <span
              key={att.id}
              className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-lg border ${
                att.kind === "image" ? "bg-rose-50 border-rose-200 text-rose-800" : "bg-emerald-50 border-emerald-200 text-emerald-800"
              }`}
            >
              {att.kind === "image" ? <ImagePlus className="w-3 h-3" /> : <FileText className="w-3 h-3" />}
              {att.filename}
              <button type="button" onClick={() => removeAttachment(att.id)} className="hover:text-rose-600 cursor-pointer">
                <X className="w-3 h-3" />
              </button>
            </span>
          ))}

          {pinned.map((f) => (
            <span key={f} className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-indigo-100 text-indigo-800">
              <Paperclip className="w-3 h-3" /> {f}
              <button type="button" onClick={() => setPinned(pinned.filter((x) => x !== f))} className="hover:text-rose-600 cursor-pointer">
                <X className="w-3 h-3" />
              </button>
            </span>
          ))}
        </div>

        <form onSubmit={submit} className="flex gap-2">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about your code, attached PDFs, or screenshots..."
            className="flex-1 px-3.5 py-2 rounded-xl bg-white border border-slate-200 text-sm text-slate-800 focus:outline-none focus:border-indigo-400"
          />
          {loading ? (
            <button
              type="button"
              onClick={stopGeneration}
              className="px-4 py-2 rounded-xl bg-rose-500 hover:bg-rose-400 text-white text-sm font-medium flex items-center gap-1.5 cursor-pointer"
            >
              <Square className="w-3.5 h-3.5 fill-current" /> Stop
            </button>
          ) : (
            <button
              disabled={!input.trim()}
              className="px-4 py-2 rounded-xl bg-indigo-500 hover:bg-indigo-400 disabled:opacity-50 text-white text-sm font-medium flex items-center gap-1.5 cursor-pointer"
            >
              <Send className="w-4 h-4" /> Ask
            </button>
          )}
        </form>
      </div>
    </div>
  );
}