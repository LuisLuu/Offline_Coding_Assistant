import { useState } from "react";
import { Send, FileCode2, Loader2 } from "lucide-react";
import { askQuestion } from "../api";
import { MarkdownView } from "./MarkdownView";

interface Msg {
  role: string;
  content: string;
  referenced_files?: string[];
}

export function QAPanel({ auditId, initialHistory }: { auditId: string; initialHistory: Msg[] }) {
  const [messages, setMessages] = useState<Msg[]>(initialHistory);
  const [input, setInput] = useState("");
  const [model, setModel] = useState<"architect" | "scout">("architect");
  const [loading, setLoading] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const q = input.trim();
    if (!q || loading) return;
    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: q }]);
    setLoading(true);
    try {
      const res = await askQuestion(auditId, q, model);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: res.answer, referenced_files: res.referenced_files },
      ]);
    } catch (err) {
      setMessages((prev) => [...prev, { role: "assistant", content: `Error: ${err}` }]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex flex-col h-[68vh] bg-white/85 border border-indigo-100 rounded-2xl overflow-hidden shadow-sm">
      <div className="px-4 py-3 bg-indigo-50/60 border-b border-indigo-100 flex items-center justify-between text-xs">
        <span className="font-semibold text-indigo-900">Read-Only Repo Q&amp;A (Dossier + Targeted File Retrieval)</span>
        <div className="flex items-center gap-2">
          <span className="text-slate-500">Model:</span>
          <select
            value={model}
            onChange={(e) => setModel(e.target.value as "architect" | "scout")}
            className="bg-white border border-indigo-200 rounded-lg px-2.5 py-1 text-slate-700"
          >
            <option value="architect">Architect (30B MoE — Deep)</option>
            <option value="scout">Scout (9B GPU — Fast)</option>
          </select>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {!messages.length && (
          <p className="text-sm text-slate-400 text-center mt-12">
            Ask about any file, route, SQL table, or vulnerability (e.g., &ldquo;Explain the auth flow in server.ts&rdquo;).
          </p>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm shadow-2xs ${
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
              {m.role === "assistant" ? <MarkdownView content={m.content} /> : m.content}
            </div>
          </div>
        ))}
        {loading && (
          <div className="flex items-center gap-2 text-xs text-indigo-600">
            <Loader2 className="w-4 h-4 animate-spin" /> Querying {model}...
          </div>
        )}
      </div>

      <form onSubmit={submit} className="p-3 bg-slate-50/70 border-t border-indigo-100 flex gap-2">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask a follow-up question about this codebase..."
          className="flex-1 px-3.5 py-2 rounded-xl bg-white border border-slate-200 text-sm text-slate-800 focus:outline-none focus:border-indigo-400"
        />
        <button
          disabled={loading || !input.trim()}
          className="px-4 py-2 rounded-xl bg-indigo-500 hover:bg-indigo-400 disabled:opacity-50 text-white text-sm font-medium flex items-center gap-1.5 cursor-pointer"
        >
          <Send className="w-4 h-4" /> Ask
        </button>
      </form>
    </div>
  );
}