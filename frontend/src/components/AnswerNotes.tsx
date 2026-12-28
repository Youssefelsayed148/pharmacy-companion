import { Link } from "react-router-dom";
import { dateTime } from "../lib/format";
import type { ChatAnswer } from "../lib/types";
import { s } from "../strings";

/** Under a free-text answer: numbers our data does not confirm, the age of the data, and drafts to review. */
export function AnswerNotes({ a }: { a: ChatAnswer }) {
  const t = s.automation;
  const when = a.data_until ? dateTime(a.data_until) : null;
  return (
    <div className="mt-1.5 flex flex-col gap-1.5 text-xs">
      {a.unverified_numbers.length ? <p className="rounded-lg bg-warn-bg p-2 text-warn">{t.unverified(a.unverified_numbers.join(", "))}</p> : null}
      {a.stale ? <p className="text-warn">{t.stale(when)}</p> : when ? <p className="text-muted">{t.dataUntil(when)}</p> : null}
      {a.drafts.length ? <Link to="/tasks" className="font-semibold text-brand underline">{t.draftReady}</Link> : null}
    </div>
  );
}
