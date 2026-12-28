import { useRef, useState, type FormEvent } from "react";
import { ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useOn, type FeatureName } from "../lib/features";
import { useAsk, useChat, useNotificationStatus, useSettings } from "../lib/queries";
import type { AssistantKind, ChatAnswer, ChatTurn } from "../lib/types";
import { s } from "../strings";
import { AnswerNotes } from "./AnswerNotes";

interface Msg { id: number; from: "you" | "bot"; text: string; basedOn?: string; plain?: boolean; answer?: ChatAnswer }
const KINDS: AssistantKind[] = ["expiring", "order", "sales_today", "dead_stock"];
const NEEDS: Record<AssistantKind, FeatureName> = { expiring: "expiry", order: "orders", sales_today: "sales", dead_stock: "dead_stock" };

/** Keyword match to one of the four fixed questions. No language model is called. */
function matchKind(text: string): AssistantKind | null {
  const t = text.toLowerCase().replace(/[\u064B-\u0652]/g, ""); // Arabic vowel marks do not matter
  if (/راكد|ركود|بطيء|لا يباع/.test(t)) return "dead_stock";
  if (/expir|date|shelf|صلاحي|[تين]نتهي|منتهي|انتها/.test(t)) return "expiring";
  if (/order|short|below|reorder|minimum|buy|طلب|نقص|ناقص|نواقص|الحد الأدنى|شراء|[أا]شتري/.test(t)) return "order";
  if (/sale|sold|today|revenue|income|مبيع|بيع|باع|بعنا|اليوم|[إا]يراد/.test(t)) return "sales_today";
  if (/dead|slow|stuck|not sell/.test(t)) return "dead_stock";
  return null;
}

export function AssistantPanel({ className = "" }: { className?: string }) {
  const { data: status } = useNotificationStatus();
  const { can } = useAuth();
  // Free-text questions are for pharmacists and owners; the fixed buttons stay for everyone.
  const aiOn = status?.ai_enabled === true && can("pharmacist");
  const [msgs, setMsgs] = useState<Msg[]>([{ id: 0, from: "bot", text: s.assistant.welcome, plain: true }]);
  const [text, setText] = useState("");
  const ask = useAsk();
  const on = useOn();
  const chat = useChat();
  const { data: settings } = useSettings();
  const idRef = useRef(1);
  const scrollRef = useRef<HTMLDivElement>(null);
  const push = (from: Msg["from"], t: string, extra: Partial<Msg> = {}) => {
    setMsgs((p) => [...p, { id: idRef.current++, from, text: t, ...extra }]);
    setTimeout(() => scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight }), 0);
  };
  // One question at a time: a second one would make the first answer disappear.
  const busy = ask.isPending || chat.isPending;
  const run = (kind: AssistantKind) => {
    if (busy) return;
    push("you", s.assistant.prompts[kind]);
    ask.mutate(kind, {
      onSuccess: (a) => push("bot", s.assistant.answer[kind](a.data, settings?.currency ?? null)),
      onError: () => push("bot", s.assistant.failed),
    });
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const t = text.trim();
    if (!t || busy) return;
    setText("");
    if (aiOn) { runChat(t); return; }
    const kind = matchKind(t);
    if (kind) run(kind);
    else { push("you", t); push("bot", s.assistant.unknown); }
  };
  /** Free text goes to the language model, which can only call fixed read-only queries. */
  const runChat = (question: string) => {
    // Last few turns as context (answers to errors and the welcome line are left out).
    const history: ChatTurn[] = msgs.filter((m) => !m.plain).slice(-6).map((m) => ({ role: m.from === "you" ? "user" : "assistant", content: m.text }));
    push("you", question);
    chat.mutate({ question, history }, {
      onSuccess: (a) => {
        if (a.refused || !a.answer) { push("bot", a.reason === "clinical" ? s.automation.clinical : s.assistant.chatRefused, { plain: true }); return; }
        const topics = [...new Set(a.tools_used.map((u) => s.assistant.tools[u.name] ?? u.name))].join(", ");
        push("bot", a.answer, { answer: a, ...(topics ? { basedOn: s.assistant.basedOn(topics) } : {}) });
      },
      onError: (e) => push("bot", e instanceof ApiError && e.status === 503 ? s.assistant.chatOff : e instanceof ApiError && e.status === 429 ? (e.detail.startsWith("Monthly") ? s.automation.monthLimit : s.assistant.chatLimit) : s.assistant.chatFailed, { plain: true }),
    });
  };
  return (
    <section aria-label={s.assistant.title} className={`flex min-h-[420px] flex-col overflow-hidden rounded-[18px] border border-line bg-surface shadow-card ${className}`}>
      <div className="flex items-center gap-2.5 border-b border-line bg-brand-soft px-[18px] py-4">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className="text-brand" aria-hidden="true"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z" /></svg>
        <div><h2 className="text-[15px] font-bold">{s.assistant.title}</h2><div className="text-xs text-muted">{s.assistant.subtitle}</div></div>
      </div>
      <div ref={scrollRef} role="log" aria-live="polite" className="flex min-h-[220px] flex-1 flex-col gap-2.5 overflow-y-auto p-[18px]">
        {msgs.map((m) => (
          <div key={m.id} className={`fade-up max-w-[88%] rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed ${m.from === "you" ? "self-end bg-brand text-onbrand" : "self-start bg-surface2 text-text"}`}>
            {/* Plain text only (never HTML). dir="auto" lets an Arabic or English answer align itself. */}
            <div dir="auto" className="whitespace-pre-wrap">{m.id === 0 ? (aiOn ? s.assistant.welcomeChat : s.assistant.welcome) : m.text}</div>
            {m.basedOn ? <div className="mt-1.5 text-xs text-muted">{m.basedOn}</div> : null}
            {m.answer ? <AnswerNotes a={m.answer} /> : null}
          </div>
        ))}
        {busy && <div className="self-start rounded-2xl bg-surface2 px-3.5 py-2.5 text-sm text-muted">{s.assistant.thinking}</div>}
      </div>
      <div className="flex flex-wrap gap-2 px-[18px] pb-3">
        {KINDS.filter((k) => on(NEEDS[k])).map((k) => (
          <button key={k} type="button" aria-disabled={busy} onClick={() => run(k)} className="aria-disabled:opacity-60 rounded-full border border-line px-3 py-2 text-xs font-semibold text-brand hover:bg-surface2">{s.assistant.prompts[k]}</button>
        ))}
      </div>
      <form onSubmit={submit} className="flex gap-2 border-t border-line px-[18px] pb-4 pt-3">
        <label htmlFor="assistant-input" className="sr-only">{s.assistant.inputLabel}</label>
        <input id="assistant-input" value={text} onChange={(e) => setText(e.target.value)} placeholder={s.assistant.inputPlaceholder}
          className="min-w-0 flex-1 rounded-xl border border-line bg-surface2 px-3.5 py-3 text-sm" />
        <button type="submit" aria-disabled={busy} aria-label={s.assistant.send} className="aria-disabled:opacity-60 grid w-11 place-items-center rounded-xl border-0 bg-brand text-onbrand">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="rtl:-scale-x-100"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
        </button>
      </form>
    </section>
  );
}
