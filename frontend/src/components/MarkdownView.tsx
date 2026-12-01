import { useEffect, useId, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import mermaid from "mermaid";

mermaid.initialize({
  startOnLoad: false,
  theme: "base",
  themeVariables: {
    primaryColor: "#e0e7ff",
    primaryTextColor: "#1e293b",
    primaryBorderColor: "#a5b4fc",
    lineColor: "#64748b",
    secondaryColor: "#fce7f3",
    tertiaryColor: "#ecfdf5",
  },
  securityLevel: "loose",
});

function MermaidBlock({ chart }: { chart: string }) {
  const uid = useId().replace(/:/g, "");
  const [svg, setSvg] = useState<string>("");
  const [err, setErr] = useState<string>("");

  useEffect(() => {
    let active = true;
    mermaid
      .render(`mmd_${uid}`, chart.trim())
      .then((res) => active && setSvg(res.svg))
      .catch((e) => active && setErr(String(e)));
    return () => { active = false; };
  }, [chart, uid]);

  if (err) {
    return (
      <pre className="text-xs text-amber-800 bg-amber-50 p-3 rounded-lg border border-amber-200">
        {chart}
      </pre>
    );
  }
  return (
    <div
      className="my-4 p-4 bg-white border border-indigo-100 rounded-xl overflow-x-auto flex justify-center shadow-xs"
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  );
}

export function MarkdownView({ content }: { content: string }) {
  return (
    <div className="md-body">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          code({ className, children, ...props }) {
            const lang = /language-(\w+)/.exec(className || "")?.[1];
            const text = String(children).replace(/\n$/, "");
            if (lang === "mermaid") return <MermaidBlock chart={text} />;
            return <code className={className} {...props}>{children}</code>;
          },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}