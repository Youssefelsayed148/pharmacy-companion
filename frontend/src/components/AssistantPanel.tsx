import { useRef, useState, type FormEvent } from "react";
import { useAsk, useSettings } from "../lib/queries";
import type { AssistantKind } from "../lib/types";
import { s } from "../strings/en";

interface Msg { id: number; from: "you" | "bot"; text: string }
const KINDS: AssistantKind[] = ["expiring", "order", "sales_today", "dead_stock"];

/** Keyword match to one of the four fixed questions. No language model is called. */
function matchKind(text: string): AssistantKind | null {
  const t = text.toLowerCase();
  if (/expir|date|shelf/.test(t)) return "expiring";
  if (/order|short|below|reorder|minimum|buy/.test(t)) return "order";
  if (/sale|sold|today|revenue|income/.test(t)) return "sales_today";
  if (/dead|slow|stuck|not sell/.test(t)) return "dead_stock";
  return null;
}

export function AssistantPanel({ className = "" }: { className?: string }) {
  const [msgs, setMsgs] = useState<Msg[]>([{ id: 0, from: "bot", text: s.assistant.welcome }]);
  const [text, setText] = useState("");
  const ask = useAsk();
  const { data: settings } = useSettings();
  const idRef = useRef(1);
  const scrollRef = useRef<HTMLDivElement>(null);
  const push = (from: Msg["from"], t: string) => {
    setMsgs((p) => [...p, { id: idRef.current++, from, text: t }]);
    setTimeout(() => scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight }), 0);
  };
  const run = (kind: AssistantKind) => {
    push("you", s.assistant.prompts[kind]);
    ask.mutate(kind, {
      onSuccess: (a) => push("bot", s.assistant.answer[kind](a.data, settings?.currency ?? null)),
      onError: () => push("bot", s.assistant.failed),
    });
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const t = text.trim();
    if (!t) return;
    setText("");
    const kind = matchKind(t);
    if (kind) run(kind);
    else { push("you", t); push("bot", s.assistant.unknown); }
  };
  return (
    <section aria-label={s.assistant.title} className={`flex min-h-[420px] flex-col overflow-hidden rounded-[18px] border border-line bg-surface shadow-card ${className}`}>
      <div className="flex items-center gap-2.5 border-b border-line bg-brand-soft px-[18px] py-4">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className="text-brand" aria-hidden="true"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z" /></svg>
        <div><h2 className="text-[15px] font-bold">{s.assistant.title}</h2><div className="text-xs text-muted">{s.assistant.subtitle}</div></div>
      </div>
      <div ref={scrollRef} role="log" aria-live="polite" className="flex min-h-[220px] flex-1 flex-col gap-2.5 overflow-y-auto p-[18px]">
        {msgs.map((m) => (
          <div key={m.id} className={`fade-up max-w-[88%] rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed ${m.from === "you" ? "self-end bg-brand text-onbrand" : "self-start bg-surface2 text-text"}`}>{m.text}</div>
        ))}
        {ask.isPending && <div className="self-start rounded-2xl bg-surface2 px-3.5 py-2.5 text-sm text-muted">{s.assistant.thinking}</div>}
      </div>
      <div className="flex flex-wrap gap-2 px-[18px] pb-3">
        {KINDS.map((k) => (
          <button key={k} type="button" onClick={() => run(k)} className="rounded-full border border-line px-3 py-2 text-xs font-semibold text-brand hover:bg-surface2">{s.assistant.prompts[k]}</button>
        ))}
      </div>
      <form onSubmit={submit} className="flex gap-2 border-t border-line px-[18px] pb-4 pt-3">
        <label htmlFor="assistant-input" className="sr-only">{s.assistant.inputLabel}</label>
        <input id="assistant-input" value={text} onChange={(e) => setText(e.target.value)} placeholder={s.assistant.inputPlaceholder}
          className="min-w-0 flex-1 rounded-xl border border-line bg-surface2 px-3.5 py-3 text-sm" />
        <button type="submit" aria-label={s.assistant.send} className="grid w-11 place-items-center rounded-xl border-0 bg-brand text-onbrand">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
        </button>
      </form>
    </section>
  );
}
